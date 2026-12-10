from difflib import SequenceMatcher

from rich.syntax import Syntax
from rich.text import Text
from textual.containers import Horizontal
from textual.widgets import Button, RichLog, Static
from textual.widget import Widget


def terminal_text(value):
    return "".join(
        char if char in "\n\t" or (ord(char) >= 32 and not 127 <= ord(char) <= 159)
        else f"\\x{ord(char):02x}"
        for char in value
    )


class EditPreview(Widget):
    DEFAULT_CSS = """
    EditPreview { height: auto; border: round #748990; background: #142027; }
    EditPreview Static { height: auto; padding: 0 1; }
    EditPreview Horizontal { height: 3; padding: 0 1; }
    EditPreview Button { min-width: 6; margin-right: 1; }
    EditPreview RichLog { height: 8; padding: 0 1; }
    """

    def __init__(self, path, before, after, diff):
        super().__init__()
        self.path, self.before, self.after, self.diff = str(path), before or "", after, diff
        self.view = "diff"

    def compose(self):
        yield Static(terminal_text(self.path), markup=False)
        with Horizontal():
            yield Button("Diff", classes="view-diff", variant="primary")
            yield Button("Code", classes="view-code")
            yield Button("Copy", classes="view-copy")
        yield RichLog(auto_scroll=False, min_width=1)

    def on_mount(self):
        self.refresh_view()

    def on_button_pressed(self, event):
        event.stop()
        if event.button.has_class("view-copy"):
            self.app.copy_to_clipboard(self.after if self.view == "code" else self.diff)
            self.notify("Copied " + self.view)
        else:
            self.view = "code" if event.button.has_class("view-code") else "diff"
            self.refresh_view()

    def refresh_view(self):
        viewer = self.query_one(RichLog)
        viewer.clear()
        for view in ("code", "diff"):
            self.query_one(f".view-{view}", Button).variant = "primary" if view == self.view else "default"
        if self.view == "code":
            source = terminal_text(self.after)
            viewer.write(Syntax(source, Syntax.guess_lexer(self.path, source), line_numbers=True,
                                background_color="default"))
        else:
            viewer.write(self.diff_text())

    def diff_text(self):
        before = self.before.splitlines(keepends=True)
        after = self.after.splitlines(keepends=True)
        text = Text(no_wrap=True, overflow="ignore")
        width = len(str(max(len(before), len(after))))

        def row(old, new, mark, line, color):
            text.append(f"{old:>{width}} {new:>{width}} ", "#82999d")
            text.append(mark + terminal_text(line.rstrip("\n")) + "\n", color)
            if mark.strip() and not line.endswith("\n"):
                text.append("\\ No newline at end of file\n", "#82999d")

        for tag, old_start, old_end, new_start, new_end in SequenceMatcher(None, before, after).get_opcodes():
            if tag == "equal":
                for old, new in zip(range(old_start, old_end), range(new_start, new_end)):
                    row(old + 1, new + 1, "  ", after[new], None)
            if tag in ("replace", "delete"):
                for old in range(old_start, old_end):
                    row(old + 1, "", "- ", before[old], "#ffaaa4")
            if tag in ("replace", "insert"):
                for new in range(new_start, new_end):
                    row("", new + 1, "+ ", after[new], "#98dfbb")
        return text or Text("No line changes", style="#a3b7ba")

