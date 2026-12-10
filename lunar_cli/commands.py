from dataclasses import dataclass
from pathlib import Path

from .auth import account
from .engine import edit_diff, session, undo
from .providers import DEFAULT, PROVIDERS, models, valid_route

HELP = {
    "/clear": "Start an empty session and keep the previous history",
    "/diff": "Show changes applied in this session",
    "/connect": "Connect a provider account",
    "/mcps": "Configure MCP servers, browse tools, or invoke a tool",
    "/help": "Show these commands",
    "/provider": "Choose the active provider",
    "/login": "Connect an account for the active provider",
    "/logout": "Sign out of the active provider",
    "/model": "Choose a model from the provider catalog",
    "/status": "Show workspace, session, model, and permissions",
    "/mode": "Choose plan, approval, or full access",
    "/new": "Start a fresh session in this workspace",
    "/sessions": "Browse sessions in this workspace",
    "/resume ID": "Return to a saved session",
    "/history": "Show the last 20 messages",
    "/undo": "Undo the latest applied edit in this session",
    "/exit": "Close Lunar",
}
MODES = ("plan", "approval", "full")


@dataclass
class WorkspaceState:
    root: Path
    sid: str
    route: str
    mode: str

    @property
    def provider(self):
        return self.route.split(":", 1)[0]

    def select(self, db, route):
        if not valid_route(route):
            raise ValueError("Choose a supported provider and model with /model.")
        with db:
            db.execute("INSERT OR REPLACE INTO config VALUES('model',?)", (route,))
        self.route = route
        return f"Selected {route}."


def saved_route(db):
    row = db.execute("SELECT value FROM config WHERE name='model'").fetchone()
    return row[0] if row and valid_route(row[0]) else DEFAULT


@dataclass
class Choices:
    title: str
    items: list
    command: str


def dispatch(db, state, line, authenticate=account):
    cmd, _, arg = line.strip().partition(" ")
    arg = arg.strip()
    if cmd == "/clear":
        cmd = "/new"
    if cmd == "/diff":
        rows = db.execute("SELECT path,before,after FROM edits WHERE session=? AND status='applied' ORDER BY rowid",
                          (state.sid,))
        changes = []
        for path, before, after in rows:
            changes.append(edit_diff(path, before, after) or f"{path} (no changed lines)")
        return "\n\n".join(changes) or "No applied edits in this session."
    if cmd == "/connect":
        if not arg:
            return Choices("Connect a provider", list(PROVIDERS), "/login")
        cmd = "/login"
    if cmd == "/mcps":
        import asyncio
        from .mcp_client import manage
        return asyncio.run(manage(db, state.root, arg))
    if cmd in ("/login", "/logout"):
        provider = arg or state.provider
        result = authenticate(provider, cmd == "/login")
        if cmd == "/login" and provider != state.provider:
            state.select(db, provider + ":default")
        return result
    if cmd == "/provider":
        if not arg:
            return Choices("Choose provider", list(PROVIDERS), cmd)
        if arg not in PROVIDERS:
            raise ValueError("Choose chatgpt, opencode, or nvidia.")
        if arg != state.provider:
            state.select(db, arg + ":default")
        if arg == "opencode" and state.route == "opencode:default":
            return "OpenCode selected. Send a prompt to try a free model or use /model to choose one."
        return f"{PROVIDERS[arg]} selected. Use /login or /model."
    if cmd in ("/model", "/models"):
        catalog = models(state.provider)
        if not arg:
            return Choices("Choose model", catalog, "/model")
        if arg not in catalog:
            raise ValueError("Model missing from this provider's catalog. Use /model.")
        return state.select(db, state.provider + ":" + arg)
    if cmd == "/mode":
        if not arg:
            return Choices("Choose permissions", list(MODES), cmd)
        if arg not in MODES:
            raise ValueError("Choose plan, approval, or full.")
        state.mode = arg
        return "Permissions: " + arg
    if cmd == "/sessions":
        rows = db.execute("SELECT id FROM sessions WHERE root=? ORDER BY rowid DESC", (str(state.root),))
        return Choices("Resume session", [r[0] for r in rows], "/resume")
    if cmd in ("/new", "/resume"):
        if cmd == "/resume" and not arg:
            return dispatch(db, state, "/sessions")
        state.sid = session(db, state.root, arg if cmd == "/resume" else None)
        return "Session " + state.sid
    if cmd == "/history":
        rows = db.execute("SELECT role,content FROM messages WHERE session=? ORDER BY rowid DESC LIMIT 20",
                          (state.sid,)).fetchall()
        return "\n".join(f"{r}: {c}" for r, c in reversed(rows)) or "This session has no messages."
    if cmd == "/status":
        return f"{state.root}\nSession {state.sid}\nModel {state.route}\nPermissions {state.mode}"
    if cmd == "/undo":
        return undo(db, state.sid, state.root)
    if cmd == "/help":
        return "\n".join(f"{name:14} {description}" for name, description in HELP.items())
    if cmd in ("/quit", "/exit"):
        return None
    raise ValueError("Unknown command. Type /help.")
