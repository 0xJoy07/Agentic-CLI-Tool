import getpass
import os
import subprocess
import sys
import tempfile
import warnings
import webbrowser
from pathlib import Path
from threading import Thread

from .providers import (
    NVIDIA_KEYS_URL, PROVIDERS, NvidiaKeyRequired, executable, nim_catalog, nvidia_keyring,
    nvidia_save_key, opencode_major, require_chatgpt,
)


def nvidia_login(key=None):
    nim_catalog(key)
    return "NVIDIA NIM catalog access confirmed. Use /model to choose a model."


def nvidia_open_browser():
    def open_page():
        try:
            subprocess.run(
                [sys.executable, "-I", "-m", "webbrowser", "-t", NVIDIA_KEYS_URL],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                start_new_session=os.name != "nt",
            )
        except (OSError, subprocess.TimeoutExpired):
            pass

    if sys.platform in ("win32", "darwin") or os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"):
        Thread(target=open_page, daemon=True).start()


def nvidia_logout():
    nvidia_save_key(None)
    saved = nvidia_keyring("get")
    status = "Cleared the Lunar session key."
    if saved and nvidia_keyring("delete") is not None:
        status += " Removed the NVIDIA credential from your OS keyring."
    elif saved != "":
        status += " If your OS keyring has a lunar-cli / nvidia entry, remove it there."
    if os.getenv("NVIDIA_API_KEY"):
        status += " Unset NVIDIA_API_KEY in your shell and restart Lunar."
    return status


def nvidia_terminal_login(standalone):
    try:
        return nvidia_login()
    except NvidiaKeyRequired as exc:
        if not sys.stdin.isatty():
            raise
        print(str(exc), file=sys.stderr)
    print(f"Sign in and create an NVIDIA API key at {NVIDIA_KEYS_URL}", file=sys.stderr, flush=True)
    nvidia_open_browser()
    if standalone:
        print("Lunar will save the key in your OS keyring for future launches.", file=sys.stderr)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("NVIDIA API key (hidden, Enter to cancel): ").strip()
    except (EOFError, KeyboardInterrupt):
        raise ValueError("NVIDIA NIM login canceled.") from None
    except getpass.GetPassWarning:
        raise ValueError("Hidden input is unavailable. Set NVIDIA_API_KEY before launching Lunar.") from None
    if not key:
        raise ValueError("NVIDIA NIM login canceled.")
    try:
        status = nvidia_login(key)
    except KeyboardInterrupt:
        raise ValueError("NVIDIA NIM login canceled.") from None
    if not standalone:
        nvidia_save_key(key)
        return status + " Key available for this Lunar process."
    if nvidia_keyring("set", key) is None:
        raise ValueError("Lunar could not save the key in your OS keyring. Set NVIDIA_API_KEY "
                         "before launching Lunar or paste the key via /login nvidia inside Lunar.")
    if os.getenv("NVIDIA_API_KEY"):
        return "Saved the NVIDIA key in your OS keyring. Unset NVIDIA_API_KEY to use the saved key."
    return "Saved the NVIDIA key in your OS keyring. Use /model in Lunar to choose a model."


def account(provider, login, *, standalone=False):
    if provider not in PROVIDERS:
        raise ValueError("Choose chatgpt, opencode, or nvidia.")
    if provider == "nvidia":
        return nvidia_terminal_login(standalone) if login else nvidia_logout()
    if provider == "chatgpt":
        args = ["login" if login else "logout"]
    elif opencode_major(executable(provider)) == 1:
        args = ["auth", "login", "--provider", "opencode"] if login else ["auth", "logout"]
    else:
        args = ["auth", "login" if login else "logout", "opencode"]
    subprocess.run([executable(provider), *args], check=True)
    if not login:
        return f"Completed {PROVIDERS[provider]} sign-out."
    if provider == "chatgpt":
        require_chatgpt()
    with tempfile.NamedTemporaryFile(mode="w", suffix=".html", encoding="utf8", delete=False) as page:
        page.write(f"""<!doctype html><meta charset=utf-8><title>Connected | Lunar CLI</title>
<style>body{{background:#101318;color:#eee8dd;font:20px system-ui;max-width:32em;margin:16vh auto;padding:2em}}small{{color:#ffbf80}}</style>
<small>LUNAR CLI</small><h1>Account connected</h1><p>Return to Lunar and type <b>/model</b> to choose a {PROVIDERS[provider]} model.</p>""")
    webbrowser.open(Path(page.name).as_uri())
    return f"Connected to {PROVIDERS[provider]}. Use /model to choose a model."
