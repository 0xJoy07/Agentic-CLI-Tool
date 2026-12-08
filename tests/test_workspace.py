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
