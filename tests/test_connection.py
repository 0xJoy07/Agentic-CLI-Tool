import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lunar_cli.commands import WorkspaceState, dispatch, saved_route
from lunar_cli.engine import database, session
from lunar_cli.providers import DEFAULT, models, reply
from lunar_cli.tui import Picker, Workspace


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, LUNAR_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.db = database()
        self.addCleanup(self.db.close)
        self.state = WorkspaceState(self.root, session(self.db, self.root, None), DEFAULT, "approval")

    def test_removed_provider_migrates_and_new_selection_persists(self):
        self.db.execute("INSERT INTO config VALUES('model','ollama:old')")
        self.assertEqual(saved_route(self.db), DEFAULT)
        dispatch(self.db, self.state, "/provider opencode")
        with patch("lunar_cli.commands.models", return_value=["opencode/example"]):
            dispatch(self.db, self.state, "/model opencode/example")
        self.assertEqual(saved_route(self.db), "opencode:opencode/example")
        with self.assertRaises(ValueError):
            dispatch(self.db, self.state, "/provider ollama")

    def test_opencode_catalog_filters_other_integrations(self):
        with patch("lunar_cli.providers.captured", return_value="openai/other\nopencode/example\n"):
            self.assertEqual(models("opencode"), ["opencode/example"])

    def test_nim_catalog_and_request_use_selected_model(self):
        with patch.dict(os.environ, NVIDIA_API_KEY="unit-test"), patch(
                "lunar_cli.providers.requests.get") as get, patch(
                "lunar_cli.providers.requests.post") as post:
            get.return_value.json.return_value = {"data": [{"id": "vendor/chat"}]}
            self.assertEqual(models("nvidia"), ["vendor/chat"])
            post.return_value.json.return_value = {"choices": [{"message": {"content": '{"answer":"ok"}'}}]}
            self.assertEqual(reply("nvidia:vendor/chat", []), {"answer": "ok"})
            self.assertEqual(post.call_args.kwargs["json"]["model"], "vendor/chat")
            self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer unit-test"})

    def test_opencode_reads_text_events(self):
        import json
        event = json.dumps({"type": "text", "part": {"text": '{"answer":"done"}'}})
        with patch("lunar_cli.providers.captured", return_value=event):
            self.assertEqual(reply("opencode:opencode/example", []), {"answer": "done"})

    def test_chatgpt_catalog_filters_hidden(self):
        with patch("lunar_cli.providers.require_chatgpt"), patch("lunar_cli.providers.captured",
                return_value='{"models":[{"slug":"a","visibility":"list"},{"slug":"b","visibility":"hide"}]}'):
            self.assertEqual(models("chatgpt"), ["a"])


class PickerTests(unittest.IsolatedAsyncioTestCase):
    async def test_select_model_in_tui(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LUNAR_HOME=tmp), patch(
                "lunar_cli.commands.models", return_value=["first", "second"]):
            app = Workspace("test-session", Path(tmp), DEFAULT, "approval")
            async with app.run_test() as pilot:
                await pilot.press("/", "m", "o", "d", "e", "l", "enter")
                await pilot.pause()
                self.assertIsInstance(app.screen, Picker)
                await pilot.press("down", "enter")
                await pilot.pause()
                self.assertEqual(app.route, "chatgpt:second")
