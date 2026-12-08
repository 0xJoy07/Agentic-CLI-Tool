import subprocess
import tempfile
import webbrowser
from pathlib import Path

from .providers import PROVIDERS, executable, models, require_chatgpt


def account(provider, login):
    if provider not in PROVIDERS:
        raise ValueError("Choose chatgpt, opencode, or nvidia.")
    if provider == "nvidia":
        if not login:
            return "Remove NVIDIA_API_KEY from your environment or the saved nvidia entry from your OS keyring."
        models(provider)
        return "NVIDIA NIM catalog access confirmed."
    if provider == "chatgpt":
        args = ["login" if login else "logout"]
    else:
        args = ["--standalone", "auth", "login" if login else "logout", "opencode"]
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
