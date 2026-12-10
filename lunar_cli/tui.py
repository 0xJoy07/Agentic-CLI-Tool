import asyncio
import json
from contextlib import closing, suppress
from time import monotonic
import threading

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Collapsible, Input, Link, OptionList, Static
from textual.widgets.option_list import Option
from textual.worker import get_current_worker

from . import auth, mcp_client
from .commands import Choices, HELP as SHARED_HELP, WorkspaceState, dispatch
from .engine import database, run
from .providers import PROVIDERS
from .tui_preview import EditPreview, terminal_text


HELP = {**SHARED_HELP, "/copy": "Copy the latest assistant response"}
COMMAND_GROUPS = {
    "Workspace commands": ("/status", "/mode", "/undo", "/help"),
    "Provider commands": ("/connect", "/provider", "/login", "/logout", "/model", "/mcps"),
    "Session commands": ("/new", "/sessions", "/resume ID", "/history", "/exit"),
}
KEY_GROUPS = {
    "Composer": (("/", "Show slash commands"), ("↑ / ↓", "Navigate matches"), ("Tab", "Fill command"),
                 ("Enter", "Submit task or command"), ("Esc", "Close matches or decline an edit")),
    "Workspace keys": (("Ctrl+X / Ctrl+K", "Open shortcuts"), ("Ctrl+L", "Select provider"),
                       ("Ctrl+P", "Open Lunar commands"), ("Ctrl+Q", "Quit")),
}
APPROVAL_TIMEOUT = 120


def command_name(usage):
    return usage.split()[0]


async def provider_io(operation):
    # A cancelled waiter can return promptly even if a provider SDK is still blocked.
    loop = asyncio.get_running_loop()
    future = loop.create_future()

    def resolve(result, error):
        if not future.done():
            if error is None:
                future.set_result(result)
            else:
                future.set_exception(error)

    def run_operation():
        try:
            result, error = operation(), None
        except Exception as exc:
            result, error = None, exc
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(resolve, result, error)

    threading.Thread(target=run_operation, daemon=True, name="lunar-provider").start()
    return await future


class Dialog(ModalScreen):
    BINDINGS = [Binding("escape", "cancel", "Cancel", priority=True),
                Binding("ctrl+q", "quit_lunar", "Quit", priority=True)]
    DEFAULT_CSS = """
    Dialog { align: center middle; }
    Dialog > Vertical { width: 75%; height: auto; max-height: 80%; background: #142027;
                        border: round #748990; padding: 1 2; }
    Dialog Static { height: auto; margin-bottom: 1; }
    Details VerticalScroll { height: auto; max-height: 16; }
    Dialog OptionList { height: auto; max-height: 12; }
    """

    def action_cancel(self):
        self.dismiss(None)

    def action_quit_lunar(self):
        self.app.exit()


class Details(Dialog):
    def __init__(self, title, text):
        super().__init__()
        self.heading, self.body = title, text

    def compose(self):
        with Vertical():
            yield Static(self.heading + "   ·   Esc to close")
            with VerticalScroll():
                yield Static(terminal_text(self.body), markup=False)


class Picker(Dialog):
    def __init__(self, choices, provider=None):
        super().__init__()
        self.choices = choices
        self.provider = provider
        self.favorites = set()
        if provider:
            with closing(database()) as db:
                prefix = f"favorite:{provider}:"
                self.favorites = {row[0][len(prefix):] for row in db.execute(
                    "SELECT name FROM config WHERE name LIKE ?", (prefix + "%",))}

    BINDINGS = [Binding("up", "move(-1)", show=False, priority=True),
                Binding("down", "move(1)", show=False, priority=True),
                Binding("enter", "pick", show=False, priority=True),
                Binding("ctrl+f", "favorite", show=False, priority=True)]

    def compose(self):
        with Vertical():
            yield Static(terminal_text(self.choices.title), markup=False)
            yield Input(placeholder="Filter choices", id="filter")
            yield OptionList(id="choices")
            yield Static(id="choice-hint", markup=False)

    def on_mount(self):
        self.filter_items("")
        self.query_one(Input).focus()

    def on_input_changed(self, event):
        self.filter_items(event.value)

    def filter_items(self, query):
        menu = self.query_one(OptionList)
        menu.clear_options()
        self.matches = [item for item in self.choices.items if query.casefold() in item.casefold()]
        self.matches.sort(key=lambda item: item not in self.favorites)
        menu.add_options(Option(Text(("★ " if item in self.favorites else "") + terminal_text(item)))
                         for item in self.matches)
        self.query_one("#choice-hint", Static).update("No matches" if not self.matches else
            ("Ctrl+F Favorite   ·   Esc Close" if self.provider else "Esc Close"))
        if self.matches:
            menu.highlighted = 0

    def action_move(self, direction):
        menu = self.query_one(OptionList)
        if self.matches:
            menu.highlighted = ((menu.highlighted or 0) + direction) % len(self.matches)

    def action_pick(self):
        index = self.query_one(OptionList).highlighted
        if index is not None:
            self.dismiss(self.matches[index])

    def action_favorite(self):
        index = self.query_one(OptionList).highlighted
        if self.provider and index is not None:
            item = self.matches[index]
            key = f"favorite:{self.provider}:{item}"
            with closing(database()) as db, db:
                if item in self.favorites:
                    db.execute("DELETE FROM config WHERE name=?", (key,))
                    self.favorites.remove(item)
                else:
                    db.execute("INSERT OR REPLACE INTO config VALUES(?,?)", (key, "1"))
                    self.favorites.add(item)
            self.filter_items(self.query_one(Input).value)
            self.query_one(OptionList).highlighted = self.matches.index(item)

    def on_option_list_option_selected(self, event):
        self.dismiss(self.matches[event.option_index])


class NvidiaKeyDialog(Dialog):
    def __init__(self, message):
        super().__init__()
        self.message = message

    def compose(self):
        with Vertical():
            yield Static("Connect NVIDIA NIM")
            yield Static(terminal_text(self.message), markup=False)
            yield Link("Open NVIDIA API keys in your browser", url=auth.NVIDIA_KEYS_URL)
            yield Input(placeholder="Paste NVIDIA API key", password=True, id="nvidia-key")
            yield Static("Enter Verify    Esc Cancel    Ctrl+Q Quit")

    def on_mount(self):
        self.query_one(Input).focus()
        auth.nvidia_open_browser()

    def on_input_submitted(self, event):
        key = event.value.strip()
        if key:
            event.input.value = ""
            self.dismiss(key)


class Shortcuts(Dialog):
    BINDINGS = [Binding("ctrl+x,ctrl+k", "cancel", "Close", priority=True),
                Binding("up", "move(-1)", show=False, priority=True),
                Binding("down", "move(1)", show=False, priority=True),
                Binding("enter", "choose", show=False, priority=True)]
    DEFAULT_CSS = """
    Shortcuts { align: right middle; }
    Shortcuts > Vertical { width: 54; max-width: 100%; height: 100%; max-height: 100%;
                           border-left: tall #78b6ac; }
    Shortcuts OptionList { height: 1fr; max-height: 100%; background: #142027; }
    """

    def __init__(self):
        super().__init__()
        self.collapsed = set()

    def compose(self):
        with Vertical():
            yield Static("Shortcuts  ·  Esc to close")
            yield Input(placeholder="Search shortcuts or commands")
            yield OptionList()
            yield Static("↑ ↓ Navigate    Enter Toggle group or use command")

    def on_mount(self):
        self.populate("")
        self.query_one(Input).focus()

    def on_input_changed(self, event):
        self.populate(event.value.strip().casefold())

    def populate(self, query, active_group=None):
        options = self.query_one(OptionList)
        options.clear_options()
        commands = ((group, tuple((key, HELP[key]) for key in keys if key in HELP))
                    for group, keys in COMMAND_GROUPS.items())
        for index, (group, entries) in enumerate([*KEY_GROUPS.items(), *commands]):
            matches = [(key, label) for key, label in entries if query in f"{group} {key} {label}".casefold()]
            if not matches:
                continue
            group_id = f"group-{index}"
            expanded = query or group_id not in self.collapsed
            options.add_option(Option(Text(("▾ " if expanded else "▸ ") + group, style="bold #9bdfd1"),
                                      id=group_id))
            if expanded:
                options.add_options(Option(Text(f"  {key}  {label}"), id=key if key in HELP else None)
                                    for key, label in matches)
        if active_group:
            options.highlighted = options.get_option_index(active_group)
        elif options.option_count:
            options.highlighted = 1 if query and options.option_count > 1 else 0

    def action_move(self, direction):
        options = self.query_one(OptionList)
        if options.option_count:
            options.action_cursor_down() if direction > 0 else options.action_cursor_up()

    def action_choose(self):
        options = self.query_one(OptionList)
        if options.highlighted is not None:
            self.choose(options.get_option_at_index(options.highlighted))

    def on_option_list_option_selected(self, event):
        self.choose(event.option)

    def choose(self, option):
        if option.id in HELP:
            self.dismiss(command_name(option.id))
        elif option.id and option.id.startswith("group-"):
            self.query_one(Input).value = ""
            self.collapsed.symmetric_difference_update({option.id})
            self.populate("", active_group=option.id)


class ActivityStep(Vertical):
    DEFAULT_CSS = """
    ActivityStep { height: auto; }
    ActivityStep Collapsible { height: auto; padding: 0; border: none; background: #142027; }
    ActivityStep Static { height: auto; padding: 0 1; }
    """

    def __init__(self, number, name, detail):
        super().__init__()
        self.number, self.step_name, self.detail = number, name, detail
        self.summary = Static(self.label("running"))
        self.output = Static(markup=False)
        self.details = Collapsible(self.output, title="Show output")
        self.details.display = False

    def compose(self):
        yield self.summary
        yield self.details

    def label(self, status):
        marker, color = {"running": ("◌", "#edd18f"), "succeeded": ("✓", "#9bddb9"),
                         "failed": ("×", "#ffaaa4")}[status]
        label = Text(f"{self.number:>2} {marker} {status.title()}  ", style=color)
        label.append(terminal_text(f"{self.step_name}  {self.detail}".rstrip()))
        return label

    def update_status(self, status, output):
        self.summary.update(self.label(status))
        if output:
            self.output.update(terminal_text(output))
            self.details.display = True


class Workspace(App):
    TITLE = "Lunar CLI"
    BINDINGS = [
        Binding("ctrl+x,ctrl+k", "shortcuts", "Shortcuts", priority=True),
        Binding("ctrl+p", "commands", "Commands", priority=True),
        Binding("shift+tab", "modes", "Permission mode", priority=True),
        Binding("ctrl+l", "providers", "Provider"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("up", "move_slash(-1)", show=False, priority=True),
        Binding("down", "move_slash(1)", show=False, priority=True),
        Binding("tab", "complete_slash", show=False, priority=True),
        Binding("escape", "escape_workspace", show=False, priority=True),
    ]
    CSS = """
    Screen { background: #101015; color: #e9e7ef; }
    #bar { height: 1; padding: 0 2; background: #1a1922; color: #bcb4d9; }
    #main { height: 1fr; padding: 1; }
    #work { width: 1fr; padding: 0 1; }
    #work.home { align: center middle; width: 74; max-width: 100%; }
    #main { align-horizontal: center; }
    #brand { height: 5; color: #c5b7fe; text-align: center; text-style: bold; }
    #activity { height: 1fr; padding: 0 1; }
    #composer { height: auto; background: #201f28; border-left: thick #bba7ef; padding: 0 1; }
    .home #composer { width: 74; max-width: 100%; }
    .entry { height: auto; }
    .user-entry { background: #24222c; border-left: tall #aa99db; padding: 0 1; margin-top: 1; }
    .answer-entry { margin: 1 0; }
    .error-entry { color: #ffaaa4; }
    #side { width: 28; padding: 1 2; background: #191820; overflow-y: auto; }
    #context { height: auto; color: #d3cbe8; }
    #review { height: 3; display: none; }
    #review Button { margin-right: 1; }
    #slash-menu { display: none; height: auto; max-height: 8; background: #262530; }
    #slash-preview { display: none; height: auto; max-height: 2; color: #c5bdd4; }
    #task, #task:focus { height: 3; padding: 1 0; border: none; background: #201f28; }
    #status { height: auto; color: #c9bedf; }
    #foot { height: 1; color: #aaa5b5; padding: 0 2; }
    """
    def __init__(self, sid, root, route, mode):
        super().__init__()
        self.sid, self.root, self.route, self.mode = sid, root, route, mode
        self.busy = False
        self.pending = None
        self.accepted = False
        self.started_at = None
        self.phase = "Ready"
        self.steps = []
        self.slash_dismissed = None
        self.provider_worker = None

    def compose(self) -> ComposeResult:
        yield Static(id="bar", markup=False)
        with Horizontal(id="main"):
            with Vertical(id="work", classes="home"):
                yield Static("╷    ╷  ╷  ╭╮ ╷  ╭─╮  ╭─╮\n│    │  │  │╰╮│  ├─┤  ├┬╯\n╰──  ╰──╯  ╵ ╰╯  ╵ ╵  ╵╰─",
                             id="brand")
                yield VerticalScroll(id="activity")
                with Horizontal(id="review"):
                    yield Button("Apply edit", id="apply", variant="success")
                    yield Button("Decline", id="decline")
                with Vertical(id="composer"):
                    yield OptionList(id="slash-menu")
                    yield Static(id="slash-preview", markup=False)
                    yield Input(placeholder="Ask Lunar to work on this project…", id="task")
                    yield Static(id="status", markup=False)
            with Vertical(id="side"):
                yield Static(id="context", markup=False)
        yield Static(id="foot", markup=False)

    def get_system_commands(self, screen):
        yield from super().get_system_commands(screen)
        yield SystemCommand("Select provider", "Focus the workspace provider", self.action_providers)
        yield SystemCommand("Undo last edit", "Restore the previous file contents", self.undo_edit)
        yield SystemCommand("Shortcuts", "Browse keys and slash commands", self.action_shortcuts)

    def on_mount(self):
        self.restore_session()
        self.set_interval(1, self.refresh_status)
        self.query_one("#task").focus()

    def restore_session(self):
        self.query_one("#activity").remove_children()
        self.session_title = ""
        with closing(database()) as db:
            rows = db.execute("SELECT role,content FROM messages WHERE session=? ORDER BY rowid", (self.sid,))
            for role, content in rows:
                if role == "user" and not content.startswith("Tool result:"):
                    self.session_title = self.session_title or content.splitlines()[0][:56]
                    self.log_line(content, "user-entry")
                elif role == "assistant":
                    try:
                        answer = json.loads(content).get("answer")
                    except (ValueError, AttributeError):
                        continue
                    if isinstance(answer, str):
                        self.log_line(answer, "answer-entry")
        self.refresh_context()

    def layout_session(self, width=None):
        active = bool(self.session_title)
        self.query_one("#work").set_class(not active, "home")
        self.query_one("#brand").display = not active
        self.query_one("#activity").display = active
        self.query_one("#side").display = active and (self.size.width if width is None else width) >= 104

    def on_resize(self, event):
        if hasattr(self, "session_title") and self.query("#side"):
            self.layout_session(event.size.width)

    def refresh_context(self):
        with closing(database()) as db:
            names = list(mcp_client.servers(db))
            count = db.execute("SELECT COUNT(*) FROM messages WHERE session=?", (self.sid,)).fetchone()[0]
        title = self.session_title or self.root.name
        self.query_one("#bar").update(terminal_text(f"LUNAR   /   {title}"))
        self.query_one("#context").update(terminal_text(
            f"{title}\n\nSession\n{self.sid[:8]} · {count} stored messages\n\nWorkspace\n{self.root}"
            + "\n\nMCP servers\n" + ("\n".join(names) or "None configured")))
        self.query_one("#foot").update(f"{len(names)} MCP  /mcps      /model Models      Ctrl+P Commands")
        self.layout_session()
        self.refresh_status()

    def action_commands(self):
        entries = [f"{usage:<14} {description}" for usage, description in HELP.items()]
        self.push_screen(Picker(Choices("Lunar commands", entries, "")),
                         lambda item: self.command(command_name(item)) if item else None)

    def refresh_status(self):
        for status in self.screen.query("#status"):
            elapsed = f" {int(monotonic() - self.started_at)}s" if self.started_at is not None else ""
            cancel_hint = "  ·  Esc cancel / Ctrl+Q quit" if self.provider_worker else ""
            status.update(terminal_text(f"{self.phase}{elapsed}{cancel_hint}  ·  {self.mode.title()}  ·  {self.route}"))

    def set_phase(self, phase):
        self.phase = phase
        self.refresh_status()

    def action_shortcuts(self):
        self.hide_slash()
        self.push_screen(Shortcuts(), self.run_shortcut)

    def run_shortcut(self, command):
        if command:
            self.command(command)

    def action_providers(self):
        self.command("/provider")

    def action_modes(self):
        self.command("/mode")

    def check_action(self, action, parameters):
        if action in {"modes", "commands", "move_slash", "complete_slash", "escape_workspace", "quit", "shortcuts", "providers"}:
            if isinstance(self.screen, ModalScreen):
                return False
            if action == "quit":
                return not self.busy or self.provider_worker is not None
            if action == "modes":
                return not self.busy and self.focused is not None and self.focused.id == "task"
            if action in {"commands", "shortcuts", "providers"}:
                return not self.busy
            if action == "escape_workspace" and (self.pending is not None or self.provider_worker is not None):
                return True
            return self.focused is not None and self.focused.id == "task" and self.query_one("#slash-menu").display
        return super().check_action(action, parameters)

    @on(Input.Changed, "#task")
    def update_slash(self, event):
        value = event.value
        if value == self.slash_dismissed:
            return
        self.slash_dismissed = None
        if self.busy or not value.startswith("/") or any(char.isspace() for char in value):
            self.hide_slash()
            return
        matches = [usage for usage in HELP if command_name(usage).startswith(value.lower())]
        menu = self.query_one("#slash-menu", OptionList)
        menu.clear_options()
        menu.add_options(Option(Text(f"{usage:<14} {HELP[usage]}", no_wrap=True, overflow="ellipsis"), id=usage)
                         for usage in matches)
        menu.display = True
        menu.highlighted = 0 if matches else None
        self.highlight_slash()

    @on(OptionList.OptionHighlighted, "#slash-menu")
    def highlight_slash(self):
        menu = self.query_one("#slash-menu", OptionList)
        preview = self.query_one("#slash-preview", Static)
        preview.display = menu.display
        usage = self.highlighted_usage()
        preview.update(f"{HELP[usage]}  ·  ↑ ↓ Navigate  ·  Tab Fill  ·  Esc Close" if usage
                       else "No matching commands  ·  Esc Close")

    def action_move_slash(self, direction):
        menu = self.query_one("#slash-menu", OptionList)
        menu.action_cursor_down() if direction > 0 else menu.action_cursor_up()

    def action_complete_slash(self):
        usage = self.highlighted_usage()
        if usage:
            task = self.query_one("#task", Input)
            text = command_name(usage) + (" " if " " in usage else "")
            self.slash_dismissed = text
            task.value = text
            task.cursor_position = len(text)
            self.hide_slash()

    def action_escape_workspace(self):
        if self.pending is not None:
            self.resolve_review(False)
        elif self.provider_worker is not None:
            self.provider_worker.cancel()
        else:
            self.slash_dismissed = self.query_one("#task", Input).value
            self.hide_slash()

    def highlighted_usage(self):
        menu = self.query_one("#slash-menu", OptionList)
        if menu.display and menu.highlighted is not None:
            return menu.get_option_at_index(menu.highlighted).id
        return None

    def hide_slash(self):
        self.query_one("#slash-menu").display = False
        self.query_one("#slash-preview").display = False

    @on(OptionList.OptionSelected, "#slash-menu")
    def choose_slash(self, event):
        self.query_one("#task", Input).value = ""
        self.hide_slash()
        self.command(command_name(event.option.id))

    def append_activity(self, widget):
        transcript = self.query_one("#activity", VerticalScroll)
        transcript.mount(widget)
        self.call_after_refresh(transcript.scroll_end, animate=False)

    def log_line(self, text, tone=""):
        self.append_activity(Static(terminal_text(text), markup=False, classes=f"entry {tone}"))

    def record_step(self, name, detail, status, output):
        if status == "running":
            step = ActivityStep(len(self.steps) + 1, name, detail)
            self.steps.append(step)
            self.append_activity(step)
        elif self.steps:
            self.steps[-1].update_status(status, output)

    def undo_edit(self):
        self.command("/undo")

    def on_button_pressed(self, event):
        button = event.button.id
        if button in ("apply", "decline"):
            self.resolve_review(button == "apply")

    def begin_task(self, phase):
        self.busy = True
        self.started_at = monotonic()
        self.hide_slash()
        self.query_one("#side").disabled = True
        self.query_one("#task").disabled = True
        self.set_phase(phase)

    async def login_nvidia(self):
        self.set_phase("Checking NVIDIA credentials")
        try:
            return await provider_io(auth.nvidia_login)
        except auth.NvidiaKeyRequired as exc:
            key = await self.push_screen_wait(NvidiaKeyDialog(str(exc)))
        if key:
            self.set_phase("Verifying NVIDIA API key")
            result = await provider_io(lambda: auth.nvidia_login(key=key))
            auth.nvidia_save_key(key)
            return result
        return None

    @work(group="commands")
    async def command(self, line):
        if self.busy:
            return
        command, _, arg = line.partition(" ")
        state = WorkspaceState(self.root, self.sid, self.route, self.mode)
        nvidia_auth = command in ("/login", "/logout") and (arg.strip() or state.provider) == "nvidia"
        if command == "/connect":
            if not arg.strip():
                self.busy = True
                try:
                    arg = await self.push_screen_wait(Picker(Choices("Connect an account", list(PROVIDERS), "/login")))
                finally:
                    self.busy = False
                if not arg:
                    return
            command, line = "/login", "/login " + arg
            nvidia_auth = arg.strip() == "nvidia"
        catalog = command in ("/model", "/models")
        if catalog or nvidia_auth or command == "/mcps":
            self.provider_worker = get_current_worker()
        self.begin_task("Loading model catalog" if catalog else f"Running {command}")

        def authenticate(provider, login):
            with self.suspend():
                return auth.account(provider, login)

        try:
            with closing(database()) as db:
                if catalog:
                    catalog_provider = state.provider
                    if not arg.strip() or arg.strip() in PROVIDERS:
                        catalog_provider = arg.strip() or await self.push_screen_wait(
                            Picker(Choices("Browse models by provider", list(PROVIDERS.values()), "")))
                        if not catalog_provider:
                            return
                        catalog_provider = next((key for key, label in PROVIDERS.items()
                                                 if label == catalog_provider), catalog_provider)
                        arg = ""
                    catalog_state = WorkspaceState(self.root, self.sid, catalog_provider + ":default", self.mode)
                    # The registry call may block, so only read the catalog in the
                    # worker. Apply a selected route on the UI thread afterwards.
                    def load_catalog():
                        with closing(database()) as worker_db:
                            return dispatch(worker_db, catalog_state, command)
                    self.set_phase(f"Loading {PROVIDERS[catalog_provider]} models")
                    try:
                        result = await provider_io(load_catalog)
                    except auth.NvidiaKeyRequired:
                        if not await self.login_nvidia():
                            return
                        result = await provider_io(load_catalog)
                    if arg.strip() and isinstance(result, Choices):
                        if arg.strip() not in result.items:
                            raise ValueError("Model missing from this provider's catalog. Use /model.")
                        result = state.select(db, state.provider + ":" + arg.strip())
                elif command == "/copy":
                    rows = db.execute("SELECT content FROM messages WHERE session=? AND role='assistant' "
                                      "ORDER BY rowid DESC", (self.sid,))
                    for (content,) in rows:
                        answer = json.loads(content).get("answer")
                        if isinstance(answer, str) and answer:
                            self.copy_to_clipboard(answer)
                            self.notify("Copied latest response")
                            break
                    else:
                        self.notify("This session has no response to copy.")
                    return
                elif command == "/mcps":
                    result = await mcp_client.manage(db, self.root, arg.strip())
                elif nvidia_auth:
                    if command == "/login":
                        result = await self.login_nvidia()
                        if result is None:
                            return
                        if state.provider != "nvidia":
                            state.select(db, "nvidia:default")
                    else:
                        result = await provider_io(lambda: auth.account("nvidia", False))
                else:
                    result = dispatch(db, state, line, authenticate)
                if isinstance(result, Choices):
                    self.set_phase(result.title)
                    item = await self.push_screen_wait(Picker(result, catalog_provider if result.command == "/model" else None))
                    if item is None:
                        return
                    if result.command == "/model":
                        result = state.select(db, catalog_provider + ":" + item)
                    else:
                        result = dispatch(db, state, result.command + " " + item)
                if result is None:
                    self.exit()
                else:
                    switched = self.sid != state.sid
                    self.sid, self.route, self.mode = state.sid, state.route, state.mode
                    if switched:
                        self.restore_session()
                    else:
                        self.refresh_context()
                        if self.session_title:
                            self.log_line(result)
                        elif command in ("/mcps", "/help", "/history", "/status", "/diff"):
                            await self.push_screen_wait(Details(command, result))
                        else:
                            self.notify(result)
        except asyncio.CancelledError:
            if self.is_running:
                self.log_line("Provider request cancelled.")
        except Exception as exc:
            self.notify(str(exc), severity="error")
            self.log_line(str(exc), "error-entry")
        finally:
            self.provider_worker = None
            self.finish_task()

    @on(Input.Submitted, "#task")
    def submit_task(self, event):
        prompt = event.value.strip()
        if self.busy or not prompt:
            return
        usage = self.highlighted_usage()
        event.input.value = ""
        self.hide_slash()
        if prompt.startswith("/"):
            self.command(command_name(usage) if usage else prompt)
        else:
            self.session_title = self.session_title or prompt.splitlines()[0][:56]
            self.refresh_context()
            self.steps = []
            self.begin_task("Working")
            self.log_line("› " + prompt, "user-entry")
            self.answer(prompt)

    def show_review(self, pending):
        self.accepted = False
        self.pending = pending
        self.set_phase("Awaiting edit approval")
        self.query_one("#review").display = True
        self.query_one("#decline").focus()
        self.call_after_refresh(self.query_one("#activity").scroll_end, animate=False)

    def resolve_review(self, accepted):
        if self.pending is not None:
            pending, self.pending = self.pending, None
            self.accepted = accepted
            self.query_one("#review").display = False
            self.set_phase("Working")
            pending.set()

    def expire_review(self, pending):
        if self.pending is pending:
            self.resolve_review(False)
            self.log_line("Edit approval expired.", "error-entry")

    @work(thread=True)
    def answer(self, prompt):
        def report_step(name, detail, status, output):
            self.call_from_thread(self.record_step, name, detail, status, output)

        def preview(path, before, after, diff):
            self.call_from_thread(lambda: self.append_activity(EditPreview(path, before, after, diff)))

        def approve(diff):
            pending = threading.Event()
            self.call_from_thread(self.show_review, pending)
            if pending.wait(APPROVAL_TIMEOUT):
                return self.accepted
            self.call_from_thread(self.expire_review, pending)
            return False

        failed = False
        try:
            with closing(database()) as db:
                result = run(db, self.sid, self.root, self.route, self.mode, prompt, approve,
                             step=report_step, preview=preview)
            self.call_from_thread(self.log_line, result, "answer-entry")
        except Exception as exc:
            failed = True
            self.call_from_thread(self.log_line, f"Task failed: {exc}", "error-entry")
        finally:
            self.call_from_thread(self.finish_task, "Failed" if failed else "Complete")

    def finish_task(self, phase="Ready"):
        self.busy = False
        self.pending = None
        self.started_at = None
        self.set_phase(phase)
        self.refresh_context()
        self.query_one("#review").display = False
        self.query_one("#side").disabled = False
        task = self.query_one("#task")
        task.disabled = False
        task.focus()


def chat(sid, root, route, mode):
    Workspace(sid, root, route, mode).run()
