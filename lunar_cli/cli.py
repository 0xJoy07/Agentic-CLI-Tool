import argparse
import subprocess
import sys
from pathlib import Path

import keyring
from rich.console import Console

from .engine import database, run, session, undo
from .providers import PROVIDERS
from .auth import ALIASES, PORTALS, codex, connect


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
        sub.add_argument("provider", choices=sorted(set(PORTALS) | set(ALIASES) | {"chatgpt"}))
        if action == "login":
            sub.add_argument("--browser", action="store_true")
    models = commands.add_parser("models").add_subparsers(dest="operation", required=True)
    models.add_parser("list")
    models.add_parser("use").add_argument("route")
    commands.add_parser("sessions")
    commands.add_parser("undo")
    args = parser.parse_args(argv)
    db = database()
    root = Path.cwd().resolve()
    try:
        if args.command == "auth":
            if args.operation == "list":
                print("chatgpt    Codex browser sign-in")
                for provider in PORTALS:
                    method = "API key or browser grant" if provider == "openrouter" else "API key"
                    print(f"{provider:12} {method}   {PROVIDERS[provider][2]}")
            else:
                provider = ALIASES.get(args.provider, args.provider)
                if args.operation == "login":
                    connect(provider, args.browser)
                elif provider == "chatgpt":
                    subprocess.run([codex(), "logout"], check=True)
                else:
                    keyring.delete_password("lunar-cli", provider)
            return 0
        if args.command == "models" and args.operation == "list":
            for name, (_, model, _) in PROVIDERS.items():
                print(f"{name}:{model}")
            return 0
        row = db.execute("SELECT value FROM config WHERE name='model'").fetchone()
        route = getattr(args, "route", None) or args.model or (row[0] if row else "ollama:" + PROVIDERS["ollama"][1])
        provider, sep, model = route.partition(":")
        if provider not in PROVIDERS or not sep or not model:
            raise ValueError("Choose provider:model from lunar models list.")
        if args.command == "models":
            with db:
                db.execute("INSERT OR REPLACE INTO config VALUES('model',?)", (route,))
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
        def ask(prompt):
            return run(db, sid, root, route, args.mode, prompt, approve)
        if args.command == "run":
            print(ask(args.prompt))
        elif args.ui == "tui":
            from .tui import chat
            chat(sid, root, route, args.mode)
        else:
            console = Console(markup=False, highlight=False)
            print(f"Lunar CLI | {route} | {args.mode} | {sid}\n/undo  /exit")
            while True:
                prompt = input("lunar> ").strip()
                if prompt == "/exit":
                    break
                if prompt:
                    answer = undo(db, sid, root) if prompt == "/undo" else ask(prompt)
                    (print if args.ui == "plain" else console.print)(answer)
        return 0
    except (EOFError, KeyboardInterrupt):
        return 130
    except Exception as exc:
        print(f"Lunar: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
