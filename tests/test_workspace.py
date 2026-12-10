import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lunar_cli.engine import database, run, session, undo


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        with patch.dict(os.environ, LUNAR_HOME=str(self.root / ".state")):
            self.db = database()
        self.addCleanup(self.db.close)
        self.sid = session(self.db, self.root, None)
        self.path = self.root / "hello.txt"
        self.path.write_bytes(b"before\r\n")

    def edit(self, mode="approval", allow=True, name="hello.txt"):
        actions = [{"tool":"read","path":name}, {"tool":"write","path":name,"text":"after\n"}, {"answer":"done"}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            run(self.db, self.sid, self.root, "fake:offline", mode, "edit", lambda diff: allow)

    def test_approved_edit_and_exact_undo(self):
        self.edit()
        self.assertEqual(self.path.read_bytes(), b"after\n")
        undo(self.db, self.sid, self.root)
        self.assertEqual(self.path.read_bytes(), b"before\r\n")

    def test_decline_and_plan(self):
        self.edit(allow=False)
        self.edit(mode="plan")
        self.assertEqual(self.path.read_bytes(), b"before\r\n")
        self.assertEqual(self.db.execute("SELECT count(*) FROM edits").fetchone()[0], 0)

    def test_undo_preserves_manual_change(self):
        self.edit()
        self.path.write_text("manual")
        with self.assertRaises(ValueError):
            undo(self.db, self.sid, self.root)

    def test_traversal_rejected(self):
        self.edit(mode="full", name="../outside.txt")
        self.assertEqual(self.db.execute("SELECT count(*) FROM edits").fetchone()[0], 0)

    def test_creates_nested_file_without_read_and_reports_real_steps(self):
        events = []
        previews = []
        actions = [{"tool": "write", "path": "src/new.py", "text": "print('hello')\n"},
                   {"answer": "Created the program."}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            result = run(self.db, self.sid, self.root, "fake:offline", "full", "create src/new.py",
                         lambda _: self.fail("Full mode must not ask permission"),
                         step=lambda *event: events.append(event), preview=lambda *p: previews.append(p))
        self.assertEqual((self.root / "src/new.py").read_bytes(), b"print('hello')\n")
        self.assertIn("Workspace: saved src/new.py.", result)
        self.assertIn(("write", "src/new.py", "succeeded", "Saved src/new.py"), events)
        self.assertEqual(previews[0][:3], ("src/new.py", None, "print('hello')\n"))
        undo(self.db, self.sid, self.root)
        self.assertFalse((self.root / "src/new.py").exists())

    def test_answer_only_gets_one_retry_and_no_false_receipt(self):
        with patch("lunar_cli.engine.reply", side_effect=[{"answer": "Created it"}, {"answer": "Created it"}]) as model:
            result = run(self.db, self.sid, self.root, "fake:offline", "full", "create app.py", lambda _: True)
        self.assertEqual(model.call_count, 2)
        self.assertIn("no files were saved this turn", result)
        self.assertNotIn("Created it", result)
        self.assertFalse((self.root / "app.py").exists())

    def test_answer_only_retry_can_create_requested_file(self):
        actions = [{"answer": "Here is your code"}, {"tool": "write", "path": "app.py", "text": "pass\n"},
                   {"answer": "Done"}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            run(self.db, self.sid, self.root, "fake:offline", "approval", "create app.py", lambda _: True)
        self.assertEqual((self.root / "app.py").read_bytes(), b"pass\n")

    def test_new_file_declined_or_plan_never_saved(self):
        for mode in ("approval", "plan"):
            actions = [{"tool": "write", "path": "new.txt", "text": "hello"}, {"answer": "Saved"}]
            with patch("lunar_cli.engine.reply", side_effect=actions):
                result = run(self.db, self.sid, self.root, "fake:offline", mode, "create new.txt", lambda _: False)
            self.assertFalse((self.root / "new.txt").exists())
            self.assertIn("no files were saved", result)
            self.assertIn("Failed actions:", result)

    def test_approval_revalidates_symlink_parent(self):
        outside = self.root / ".outside"
        outside.mkdir()
        directory = self.root / "src"
        directory.mkdir()
        def approve(_):
            directory.rmdir()
            try:
                directory.symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest("Symlink creation unavailable: " + str(exc))
            return True
        actions = [{"tool": "write", "path": "src/new.txt", "text": "hello"}, {"answer": "Done"}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            result = run(self.db, self.sid, self.root, "fake:offline", "approval", "create src/new.txt", approve)
        self.assertFalse((outside / "new.txt").exists())
        self.assertIn("Linked paths are excluded", result)
        self.assertEqual(self.db.execute("SELECT status FROM edits").fetchone()[0], "failed")

    def test_discussion_and_explicit_nonwrite_do_not_trigger_retry(self):
        for prompt in ("Explain how to create a file", "do not write anything", "what does git build do?",
                       "Create a file example, but don't write anything", "How can I fix a file?"):
            with self.subTest(prompt=prompt), patch("lunar_cli.engine.reply", return_value={"answer": "Explanation"}) as model:
                run(self.db, self.sid, self.root, "fake:offline", "full", prompt, lambda _: True)
                self.assertEqual(model.call_count, 1)

    def test_preview_unterminated_new_and_replaced_files(self):
        self.path.write_bytes(b"old")
        previews = []
        actions = [{"tool": "read", "path": "hello.txt"},
                   {"tool": "write", "path": "hello.txt", "text": "new"},
                   {"tool": "write", "path": "nested/new.txt", "text": "created"},
                   {"answer": "Done"}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            result = run(self.db, self.sid, self.root, "fake:offline", "full", "update hello.txt",
                         lambda _: True, preview=lambda *p: previews.append(p))
        self.assertIn("-old\n\\ No newline at end of file\n+new\n", previews[0][3])
        self.assertIn("--- /dev/null\n", previews[1][3])
        self.assertIn("+created\n\\ No newline at end of file\n", previews[1][3])
        self.assertEqual(self.path.read_bytes(), b"new")
        self.assertEqual((self.root / "nested/new.txt").read_bytes(), b"created")
        self.assertNotIn("changed afterward", result)

    def test_dirty_file_during_approval_reports_failure_and_preserves_change(self):
        def approve(_):
            self.path.write_text("manual")
            return True
        actions = [{"tool": "read", "path": "hello.txt"},
                   {"tool": "write", "path": "hello.txt", "text": "new"}, {"answer": "Saved"}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            result = run(self.db, self.sid, self.root, "fake:offline", "approval", "update hello.txt", approve)
        self.assertEqual(self.path.read_text(), "manual")
        self.assertIn("File changed during approval", result)
        self.assertIn("no files were saved", result)
        self.assertEqual(self.db.execute("SELECT status FROM edits").fetchone()[0], "failed")

    def test_default_route_is_resolved_once_for_task(self):
        actions = [{"tool": "write", "path": "new.txt", "text": "hello"}, {"answer": "Done"}]
        with patch("lunar_cli.engine.resolve_route", return_value="opencode:opencode/example") as resolve, \
             patch("lunar_cli.engine.reply", side_effect=actions) as model:
            run(self.db, self.sid, self.root, "opencode:default", "full", "create new.txt", lambda _: True)
        resolve.assert_called_once_with("opencode:default")
        self.assertEqual([call.args[0] for call in model.call_args_list],
                         ["opencode:opencode/example", "opencode:opencode/example"])
