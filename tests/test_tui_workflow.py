import asyncio
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from lunar_cli.auth import NvidiaKeyRequired
from lunar_cli.tui import NvidiaKeyDialog, Picker, Workspace
from lunar_cli.tui_preview import EditPreview


class TerminalWorkflow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, LUNAR_HOME=str(self.root / ".state")))
        self.app = Workspace("session", self.root, "nvidia:default", "approval")

    async def until(self, predicate):
        async with asyncio.timeout(10):
            while not predicate():
                await asyncio.sleep(0.03)

    async def test_escape_cancels_verification_without_saving_key(self):
        pending = threading.Event()
        release = threading.Event()

        def verify(key=None):
            if key is None:
                raise NvidiaKeyRequired("Connect your account")
            pending.set()
            release.wait(15)
            return "Verified"

        with patch("lunar_cli.auth.nvidia_login", side_effect=verify), patch(
                "lunar_cli.auth.nvidia_open_browser") as browser, patch(
                "lunar_cli.auth.nvidia_save_key") as save:
            async with self.app.run_test() as pilot:
                self.app.command("/login")
                try:
                    await self.until(lambda: isinstance(self.app.screen, NvidiaKeyDialog)
                                     and browser.called)
                    key = self.app.screen.query_one("#nvidia-key")
                    self.assertTrue(key.password)
                    key.value = "test-only"
                    await pilot.press("enter")
                    await self.until(pending.is_set)
                    await pilot.press("escape")
                    await self.until(lambda: not self.app.busy)
                    self.assertFalse(self.app.query_one("#task").disabled)
                finally:
                    release.set()
                browser.assert_called_once()
                save.assert_not_called()

    async def test_quit_while_credentials_are_still_loading(self):
        pending = threading.Event()
        release = threading.Event()

        def slow_check():
            pending.set()
            release.wait(15)
            return "Done"

        try:
            with patch("lunar_cli.auth.nvidia_login", side_effect=slow_check):
                async with self.app.run_test() as pilot:
                    self.app.command("/login nvidia")
                    await self.until(pending.is_set)
                    await pilot.press("ctrl+q")
                    await self.until(lambda: not self.app.is_running)
        finally:
            release.set()

    async def test_search_commands_without_losing_draft(self):
        async with self.app.run_test() as pilot:
            task = self.app.query_one("#task")
            task.value = "unfinished task"
            await pilot.press("ctrl+p")
            await self.until(lambda: isinstance(self.app.screen, Picker))
            await pilot.press("m", "c", "p")
            self.assertEqual(len(self.app.screen.matches), 1)
            self.assertIn("/mcps", self.app.screen.matches[0])
            await pilot.press("escape")
            self.assertEqual(task.value, "unfinished task")

    async def test_approve_new_file_from_live_step_view(self):
        actions = [{"tool": "write", "path": "src/hello.py", "text": "print(42)\n"},
                   {"answer": "Created src/hello.py"}]
        with patch("lunar_cli.engine.reply", side_effect=actions):
            async with self.app.run_test(size=(120, 30)) as pilot:
                self.assertTrue(self.app.query_one("#brand").display)
                self.assertFalse(self.app.query_one("#side").display)
                self.app.query_one("#task").value = "Create src/hello.py"
                await pilot.press("enter")
                await self.until(lambda: self.app.pending is not None)
                self.assertTrue(self.app.query(EditPreview))
                self.assertTrue(self.app.query_one("#side").display)
                self.assertFalse(self.app.query_one("#brand").display)
                self.assertFalse((self.root / "src/hello.py").exists())
                await pilot.click("#apply")
                await self.until(lambda: not self.app.busy)
                self.assertEqual((self.root / "src/hello.py").read_text(), "print(42)\n")
                self.assertGreaterEqual(len(self.app.steps), 3)
                await pilot.resize_terminal(76, 24)
                await self.until(lambda: not self.app.query_one("#side").display)
                self.assertFalse(self.app.query_one("#side").display)
