import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from lunar_cli.cli import main


class LocalWriteCommand(unittest.TestCase):
    def test_run_and_undo_in_selected_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "my project"
            root.mkdir()
            actions = [
                {"tool": "write", "path": "src/hello.py", "text": "print('hello')\n"},
                {"answer": "Created the greeting."},
            ]
            out, err = StringIO(), StringIO()
            with patch.dict(os.environ, LUNAR_HOME=str(Path(folder) / "state")), \
                    redirect_stdout(out), redirect_stderr(err), \
                    patch("lunar_cli.engine.reply", side_effect=actions):
                self.assertEqual(main(["run", "Create src/hello.py", "--workspace", str(root),
                                       "--mode", "full"]), 0)
                self.assertEqual((root / "src/hello.py").read_text(), "print('hello')\n")
                self.assertIn("src/hello.py", err.getvalue().replace("\\", "/"))
                self.assertEqual(main(["--workspace", str(root), "undo"]), 0)
                self.assertFalse((root / "src/hello.py").exists())
