import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from lunar_cli.mcp_client import manage


class LocalMcp(unittest.IsolatedAsyncioTestCase):
    async def test_register_discover_call_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            server = root / "test server.py"
            server.write_text('''import sys, json
for line in sys.stdin:
    req = json.loads(line)
    method = req["method"]
    if method == "notifications/initialized":
        continue
    if method == "initialize":
        result = {"protocolVersion": req["params"]["protocolVersion"], "capabilities": {"tools": {}}}
    elif method == "tools/list":
        result = {"tools": [{"name": "echo", "inputSchema": {"type":"object"}}]}
    else:
        result = {"content": [{"type":"text", "text": req["params"]["arguments"]["text"]}]}
    print(json.dumps({"jsonrpc":"2.0","id":req["id"],"result":result}), flush=True)
''', encoding="utf8")
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            db.execute("CREATE TABLE config (name TEXT PRIMARY KEY,value TEXT)")
            await manage(db, root, "add local " + json.dumps([sys.executable, str(server)]))
            self.assertIn("echo", await manage(db, root, "tools local"))
            output = await manage(db, root, 'call local echo {"text":"hello"}')
            self.assertEqual(json.loads(output)["content"][0]["text"], "hello")
            await manage(db, root, "remove local")
            self.assertIn("none", await manage(db, root, "list"))
