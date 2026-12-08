"""Provider connection flows. OAuth credentials remain in the provider-owned client or keyring."""
import getpass
import html
import secrets
import shutil
import subprocess
import tempfile
import webbrowser
from pathlib import Path

import keyring

from .providers import browser_key

PORTALS = {
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://platform.claude.com/settings/keys",
    "nvidia": "https://build.nvidia.com/",
    "kilo": "https://app.kilo.ai/",
    "opencode": "https://opencode.ai/auth",
    "groq": "https://console.groq.com/keys",
    "gemini": "https://aistudio.google.com/apikey",
    "openrouter": "https://openrouter.ai/settings/keys",
}
ALIASES = {"claude": "anthropic", "nim": "nvidia", "nvidia-nim": "nvidia"}


def page(title, message):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)} | Lunar CLI</title>
    <style>*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#11141b;color:#f5f0df;font:18px system-ui}}
    main{{max-width:32rem;padding:3rem;border-top:3px solid #f7ad65}}small{{color:#f7ad65;letter-spacing:.15em}}p{{line-height:1.6;color:#ccd1db}}</style>
    <main><small>LUNAR CLI</small><h1>{html.escape(title)}</h1><p>{html.escape(message)}</p><p>You can close this tab and return to your terminal.</p></main></html>"""


def codex():
    executable = shutil.which("codex")
    if not executable:
        raise ValueError("Install the official Codex CLI to connect ChatGPT.")
    return executable


def connect(provider, browser):
    if provider == "chatgpt":
        subprocess.run([codex(), "login"], check=True)
        subprocess.run([codex(), "login", "status"], check=True)
        title, detail = "Authentication successful", "Codex confirmed your account connection."
    elif provider == "openrouter" and browser:
        browser_key()
        return
    else:
        if browser:
            webbrowser.open(PORTALS[provider])
        key = getpass.getpass(f"{provider} API key: ").strip()
        if not key:
            raise ValueError("Empty API key.")
        keyring.set_password("lunar-cli", provider, key)
        title, detail = "API key saved", f"Lunar will use your {provider} key on the next request."
    if browser or provider == "chatgpt":
        path = Path(tempfile.gettempdir()) / ("lunar-connection-" + secrets.token_hex(8) + ".html")
        path.write_text(page(title, detail), encoding="utf8")
        webbrowser.open(path.as_uri())
    print(title)
