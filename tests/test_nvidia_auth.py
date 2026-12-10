import io
import os
import subprocess
import unittest
from unittest.mock import patch

import requests

from lunar_cli.auth import NVIDIA_KEYS_URL, account, nvidia_login
from lunar_cli.providers import NvidiaKeyRequired, nim_headers, nvidia_save_key


class NvidiaAuthTests(unittest.TestCase):
    def setUp(self):
        nvidia_save_key(None)
        self.addCleanup(nvidia_save_key, None)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("NVIDIA_API_KEY", None)

    def test_keyring_timeout_provides_setup_link_without_prompting_nonterminal(self):
        with patch("lunar_cli.providers.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("keyring", 2)) as run, patch(
            "lunar_cli.auth.sys.stdin", io.StringIO()
        ), patch("lunar_cli.auth.getpass.getpass") as getpass:
            with self.assertRaisesRegex(NvidiaKeyRequired, NVIDIA_KEYS_URL):
                account("nvidia", True)
        self.assertEqual(run.call_args.kwargs["timeout"], 2)
        getpass.assert_not_called()

    def test_catalog_verification_never_replaces_session_key_implicitly(self):
        os.environ["NVIDIA_API_KEY"] = "original"
        with patch("lunar_cli.providers.requests.get") as get:
            get.return_value.json.return_value = {"data": [{"id": "vendor/model"}]}
            self.assertIn("catalog access", nvidia_login("candidate"))
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer candidate"})
        self.assertEqual(nim_headers(), {"Authorization": "Bearer original"})

    def test_api_failure_does_not_echo_rejected_key(self):
        response = requests.Response()
        response.status_code = 401
        with patch("lunar_cli.providers.requests.get", return_value=response):
            with self.assertRaisesRegex(NvidiaKeyRequired, "denied access") as raised:
                nvidia_login("key-value")
        self.assertNotIn("key-value", str(raised.exception))

    def test_standalone_login_saves_verified_key_in_keyring(self):
        terminal = io.StringIO()
        terminal.isatty = lambda: True
        with patch("lunar_cli.auth.sys.stdin", terminal), patch(
            "lunar_cli.providers.nvidia_keyring", return_value=""
        ), patch("lunar_cli.auth.nvidia_keyring", return_value="") as keyring, patch(
            "lunar_cli.auth.getpass.getpass", return_value="candidate"
        ), patch("lunar_cli.auth.nvidia_open_browser") as browser, patch(
            "lunar_cli.auth.sys.stderr", io.StringIO()
        ), patch("lunar_cli.providers.requests.get") as get:
            get.return_value.json.return_value = {"data": [{"id": "vendor/model"}]}
            self.assertIn("Saved the NVIDIA key", account("nvidia", True, standalone=True))
        browser.assert_called_once()
        keyring.assert_called_once_with("set", "candidate")
