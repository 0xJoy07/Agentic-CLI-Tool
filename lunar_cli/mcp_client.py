"""User-invoked MCP tools over a local stdio transport."""
import asyncio
import json
import re

USAGE = ('/mcps add NAME ["executable", "argument"]\n/mcps tools NAME\n'
         '/mcps call NAME TOOL {"argument":"value"}\n/mcps remove NAME')


def servers(db):
    rows = db.execute("SELECT name,value FROM config WHERE name LIKE 'mcp:%' ORDER BY name")
    return {key[4:]: json.loads(value) for key, value in rows}


async def exchange(argv, root, method, params):
    proc = await asyncio.create_subprocess_exec(*argv, cwd=root, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=1024 * 1024)

    async def send(message):
        proc.stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
        await proc.stdin.drain()

    async def request(number, name, arguments):
        await send({"id": number, "method": name, "params": arguments})
        while line := await proc.stdout.readline():
            message = json.loads(line)
            if "method" in message:
                if "id" in message:
                    response = ({"result": {}} if message["method"] == "ping" else
                                {"error": {"code": -32601, "message": "Unsupported client method"}})
                    await send({"id": message["id"], **response})
                continue
            if message.get("id") == number:
                if "error" in message:
                    raise ValueError(message["error"].get("message", "MCP request failed"))
                return message["result"]
        raise ValueError("MCP server closed its output before replying.")

    try:
        async with asyncio.timeout(30):
            hello = await request(1, "initialize", {"protocolVersion": "2025-06-18",
                "capabilities": {}, "clientInfo": {"name": "lunar-cli", "version": "0.1.0"}})
            if hello.get("protocolVersion") not in {"2024-11-05", "2025-03-26", "2025-06-18"}:
                raise ValueError("This server requires an unsupported MCP protocol version.")
            await send({"method": "notifications/initialized"})
            result = await request(2, method, params)
            if method == "tools/list":
                tools = list(result["tools"])
                number = 2
                while cursor := result.get("nextCursor"):
                    number += 1
                    result = await request(number, method, {"cursor": cursor})
                    tools.extend(result["tools"])
                return "\n".join(f"{tool['name']}  {tool.get('description', '')}\n"
                                 f"  {json.dumps(tool.get('inputSchema', {}))}" for tool in tools) or "No tools."
            return json.dumps(result, ensure_ascii=False, indent=2)
    finally:
        proc.stdin.close()
        if proc.returncode is None:
            try:
                await asyncio.wait_for(proc.wait(), 0.5)
            except TimeoutError:
                if proc.returncode is None:
                    proc.kill()
                await proc.wait()


async def manage(db, root, arg):
    entries = servers(db)
    if not arg or arg == "list":
        return "Configured MCP servers: " + (", ".join(entries) or "none") + "\n\n" + USAGE
    operation, _, rest = arg.partition(" ")
    name, _, value = rest.strip().partition(" ")
    if not re.fullmatch(r"[\w.-]+", name):
        raise ValueError(USAGE)
    if operation == "add":
        argv = json.loads(value)
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
            raise ValueError("Supply an executable and its arguments as a JSON string array.")
        with db:
            db.execute("INSERT OR REPLACE INTO config VALUES(?,?)", ("mcp:" + name, json.dumps(argv)))
        return f"Configured {name}. Use /mcps tools {name} to connect."
    if name not in entries:
        raise ValueError(f"No MCP server named {name}.")
    if operation == "remove":
        with db:
            db.execute("DELETE FROM config WHERE name=?", ("mcp:" + name,))
        return f"Removed {name}."
    if operation == "tools":
        method, params = "tools/list", {}
    elif operation == "call":
        tool, _, raw = value.strip().partition(" ")
        arguments = json.loads(raw or "{}")
        if not tool or not isinstance(arguments, dict):
            raise ValueError(USAGE)
        method, params = "tools/call", {"name": tool, "arguments": arguments}
    else:
        raise ValueError(USAGE)
    try:
        return await exchange(entries[name], root, method, params)
    except TimeoutError:
        raise ValueError(f"{name} timed out after 30 seconds.") from None
