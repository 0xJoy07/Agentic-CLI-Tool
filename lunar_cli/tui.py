import threading

from textual import work
from textual.app import App, ComposeResult, SystemCommand
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, Input, RichLog, Select, Static

from .auth import PORTALS, connect
from .engine import database, run, undo
from .providers import PROVIDERS

LABELS = {"chatgpt": "ChatGPT / Codex", "anthropic": "Claude", "opencode": "OpenCode",
          "kilo": "Kilo Gateway", "nvidia": "NVIDIA NIM", "openrouter": "OpenRouter",
          "fake": "Offline demo"}


class Workspace(App):
    TITLE = "Lunar CLI"
    BINDINGS = [("ctrl+p", "command_palette", "Commands"), ("ctrl+l", "providers", "Providers"),
                ("ctrl+q", "quit", "Quit")]
    CSS = """
    Screen { background: #101318; color: #eee8dd; }
    #bar { height: 3; background: #222732; color: #ffbf80; padding: 1 2; text-style: bold; }
    #main { height: 1fr; }
    #work { width: 1fr; padding: 1; }
    #activity { height: 1fr; border: round #475264; padding: 0 1; }
    #side { width: 31; padding: 1; background: #191e26; }
    #context { height: auto; margin-bottom: 1; }
    Select, #connect { width: 100%; margin-bottom: 1; }
    #review { height: 3; display: none; }
    #task { border: tall #d99969; }
    """
    def __init__(self, sid, root, route, mode):
        super().__init__()
        self.sid, self.root, self.route, self.mode = sid, root, route, mode
        self.busy = False
        self.pending = None
        self.accepted = False

    def compose(self) -> ComposeResult:
        yield Static(f"LUNAR   /   {self.root.name}", id="bar", markup=False)
        with Horizontal(id="main"):
            with Vertical(id="work"):
                yield RichLog(id="activity", wrap=True, markup=False)
                with Horizontal(id="review"):
                    yield Button("Apply", id="apply", variant="success")
                    yield Button("Decline", id="decline")
                yield Input(placeholder="Describe a change or inspection", id="task")
            with Vertical(id="side"):
                yield Static(f"Session  {self.sid[:8]}\n{self.route}", id="context", markup=False)
                yield Static("Provider")
                yield Select([(LABELS.get(k,k.title()), k) for k in PROVIDERS],
                             value=self.route.partition(":")[0], allow_blank=False, id="provider")
                yield Button("Connect account", id="connect")
                yield Static("Permissions")
                yield Select([(k.title(),k) for k in ("plan","approval","full")],
                             value=self.mode, allow_blank=False, id="mode")
                yield Button("Undo last edit", id="undo")
        yield Footer()

    def get_system_commands(self, screen):
        yield from super().get_system_commands(screen)
        yield SystemCommand("Select provider", "Choose the model provider for this workspace", self.action_providers)
        yield SystemCommand("Undo last edit", "Restore the previous file contents", self.undo_edit)

    def on_mount(self):
        self.query_one("#activity").border_title = "Task activity"
        self.query_one("#task").focus()

    def action_providers(self):
        self.query_one("#provider").focus()

    def log_line(self, text):
        self.query_one(RichLog).write(text)

    def on_select_changed(self, event):
        if not isinstance(event.value, str):
            return
        if event.select.id == "mode":
            self.mode = event.value
        elif event.value != self.route.partition(":")[0]:
            self.route = event.value + ":" + PROVIDERS[event.value][1]
            db = database()
            try:
                with db:
                    db.execute("INSERT OR REPLACE INTO config VALUES('model',?)", (self.route,))
            finally:
                db.close()
            self.query_one("#context").update(f"Session  {self.sid[:8]}\n{self.route}")

    def undo_edit(self):
        if self.busy:
            return
        db = database()
        try:
            self.log_line(undo(db,self.sid,self.root))
        except Exception as exc:
            self.log_line(str(exc))
        finally:
            db.close()

    def on_button_pressed(self, event):
        button = event.button.id
        if button in ("apply", "decline") and self.pending:
            self.accepted = button == "apply"
            self.pending.set()
            self.query_one("#review").display = False
        elif button == "undo":
            self.undo_edit()
        elif button == "connect":
            provider = self.route.partition(":")[0]
            if provider not in PORTALS and provider != "chatgpt":
                self.log_line("This provider runs locally.")
                return
            try:
                with self.suspend():
                    connect(provider, True)
                self.log_line(f"{provider} setup completed.")
            except Exception as exc:
                self.log_line(f"Connection failed: {exc}")

    def on_input_submitted(self, event):
        prompt = event.value.strip()
        if self.busy or not prompt:
            return
        event.input.value = ""
        self.busy = True
        self.query_one("#side").disabled = True
        event.input.disabled = True
        self.log_line("Task  /  " + prompt)
        self.answer(prompt)

    @work(thread=True)
    def answer(self, prompt):
        def activity(text):
            self.call_from_thread(self.log_line, text)
        def approve(diff):
            self.accepted = False
            self.pending = threading.Event()
            activity(diff)
            self.call_from_thread(setattr, self.query_one("#review"), "display", True)
            self.pending.wait(120)
            self.pending = None
            return self.accepted
        db = database()
        try:
            activity(run(db,self.sid,self.root,self.route,self.mode,prompt,approve,activity))
        except Exception as exc:
            activity(f"Task failed: {exc}")
        finally:
            db.close()
            self.call_from_thread(self.finish_task)

    def finish_task(self):
        self.busy = False
        self.query_one("#review").display = False
        self.query_one("#side").disabled = False
        task = self.query_one("#task")
        task.disabled = False
        task.focus()


def chat(sid, root, route, mode):
    Workspace(sid, root, route, mode).run()
