from io import BytesIO
import unittest
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from unittest.mock import MagicMock, patch

from lunar_cli.providers import browser_key


class CallbackTests(unittest.TestCase):
    def grant(self, fail=False):
        server = SimpleNamespace(server_port=12345)
        handler = None
        def make_server(address, callback):
            nonlocal handler
            handler = object.__new__(callback)
            handler.server = server
            handler.wfile = BytesIO()
            handler.send_response = MagicMock()
            handler.send_header = MagicMock()
            handler.end_headers = MagicMock()
            server.handle_request = handler.do_GET
            context = MagicMock()
            context.__enter__.return_value = server
            return context
        def launch(url):
            callback = parse_qs(urlparse(url).query)["callback_url"][0]
            handler.path = urlparse(callback).path + "?code=sample"
        with patch("lunar_cli.providers.HTTPServer", side_effect=make_server), \
             patch("lunar_cli.providers.webbrowser.open", side_effect=launch), \
             patch("lunar_cli.providers.requests.post") as post, \
             patch("lunar_cli.providers.keyring.set_password") as save:
            post.return_value.json.return_value = {"key":"test-secret"}
            if fail:
                save.side_effect = ValueError("simulated failure")
                with self.assertRaises(ValueError):
                    browser_key()
            else:
                browser_key()
            save.assert_called_once_with("lunar-cli", "openrouter", "test-secret")
        return handler.send_response.call_args.args[0], handler.wfile.getvalue().decode()

    def test_success_after_storage(self):
        status, body = self.grant()
        self.assertEqual(status, 200)
        self.assertIn("Authentication successful", body)
        self.assertNotIn("test-secret", body)

    def test_storage_failure(self):
        status, body = self.grant(True)
        self.assertEqual(status, 400)
        self.assertIn("Connection failed", body)
