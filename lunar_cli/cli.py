import argparse
import sys
from pathlib import Path

from rich.console import Console

from .engine import database, run, session, undo
from .providers import PROVIDERS, models as model_catalog, valid_route
from .auth import account
from .commands import Choices, WorkspaceState, dispatch, saved_route


def main(argv=None):
    parser = argparse.ArgumentParser(prog="lunar", description="Lunar CLI coding assistant")
    parser.add_argument("--continue", dest="resume", action="store_const", const="latest")
    parser.add_argument("--resume")
    parser.add_argument("--model", help="provider:model")
    parser.add_argument("--mode", choices=("approval","plan","full"), default="approval")
    parser.add_argument("--ui", choices=("rich","plain","tui"), default="tui")
    commands = parser.add_subparsers(dest="command")
    once = commands.add_parser("run")
    once.add_argument("prompt")
    for name in ("mode","model"):
        opts = {"choices":("approval","plan","full")} if name == "mode" else {}
        once.add_argument("--" + name, default=argparse.SUPPRESS, **opts)
    auth = commands.add_parser("auth").add_subparsers(dest="operation", required=True)
    auth.add_parser("list")
    for action in ("login","logout"):
        sub = auth.add_parser(action)
        sub.add_argument("provider", choices=list(PROVIDERS))
        if action == "login":
            sub.add_argument("--browser", action="store_true")
    models = commands.add_parser("models").add_subparsers(dest="operation", required=True)
    models.add_parser("list").add_argument("provider", nargs="?", choices=list(PROVIDERS))
    models.add_parser("use").add_argument("route")
    commands.add_parser("sessions")
    commands.add_parser("undo")
    args = parser.parse_args(argv)
    db = database()
    root = Path.cwd().resolve()
    try:
        if args.command == "auth":
            if args.operation == "list":
                for provider, label in PROVIDERS.items():
                    print(f"{provider:12} {label}")
            else:
                print(account(args.provider, args.operation == "login"))
            return 0
        route = getattr(args, "route", None) or args.model or saved_route(db)
        if not valid_route(route):
            raise ValueError("Choose a provider:model from lunar models list.")
        provider, model = route.split(":", 1)
        if args.command == "models":
            if args.operation == "list":
                provider = args.provider or provider
                for identifier in model_catalog(provider):
                    print(f"{provider}:{identifier}")
            else:
                if model not in model_catalog(provider):
                    raise ValueError("Choose a model listed by this provider.")
                WorkspaceState(root, "", route, args.mode).select(db, route)
            return 0
        if args.command == "sessions":
            for (identifier,) in db.execute("SELECT id FROM sessions WHERE root=? ORDER BY rowid DESC", (str(root),)):
                print(identifier)
            return 0
        sid = session(db, root, args.resume or ("latest" if args.command == "undo" else None))
        if args.command == "undo":
            print(undo(db, sid, root))
            return 0
        def approve(diff):
            print(ascii(diff)[1:-1].replace("\\n","\n"))
            return sys.stdin.isatty() and input("Apply this edit? [y/N] ").lower() == "y"
        state = WorkspaceState(root, sid, route, args.mode)
        def ask(prompt):
            return run(db, state.sid, root, state.route, state.mode, prompt, approve)
        if args.command == "run":
            print(ask(args.prompt))
        elif args.ui == "tui":
            from .tui import chat
            chat(sid, root, route, args.mode)
        else:
            console = Console(markup=False, highlight=False)
            print(f"Lunar CLI | {route} | {args.mode} | {sid}\n/provider  /login  /model  /help")
            while True:
                prompt = input("lunar> ").strip()
                if not prompt:
                    continue
                try:
                    answer = dispatch(db, state, prompt) if prompt.startswith("/") else ask(prompt)
                    if isinstance(answer, Choices):
                        print(answer.title)
                        for number, item in enumerate(answer.items, 1):
                            print(f"{number}. {item}")
                        selection = input("Number (Enter to cancel): ").strip()
                        if not selection:
                            continue
                        if not selection.isdecimal() or not 1 <= int(selection) <= len(answer.items):
                            raise ValueError("Choose a number from the list.")
                        item = answer.items[int(selection)-1]
                        if answer.command == "/model":
                            answer = state.select(db, state.provider + ":" + item)
                        else:
                            answer = dispatch(db, state, answer.command + " " + item)
                    if answer is None:
                        break
                    (print if args.ui == "plain" else console.print)(answer)
                except Exception as exc:
                    print(f"Lunar: {exc}")
        return 0
    except (EOFError, KeyboardInterrupt):
        return 130
    except Exception as exc:
        print(f"Lunar: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
