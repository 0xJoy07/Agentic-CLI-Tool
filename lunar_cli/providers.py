import base64
import hashlib
import json
import os
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import keyring
import requests

# API root, example model, credential environment variable
PROVIDERS = {
    "chatgpt": ("", "default", None),
    "opencode": ("https://opencode.ai/inference/openai/v1", "big-pickle", "OPENCODE_API_KEY"),
    "kilo": ("https://ai-gateway.kilo.ai/api/v1", "anthropic/claude-sonnet-4.5", "KILO_API_KEY"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini", "OPENAI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "openai/gpt-4o-mini", "OPENROUTER_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash", "GEMINI_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "meta/llama-3.3-70b-instruct", "NVIDIA_API_KEY"),
    "anthropic": ("https://api.anthropic.com/v1", "claude-sonnet-4-5", "ANTHROPIC_API_KEY"),
    "ollama": ("http://127.0.0.1:11434/v1", "qwen2.5-coder:7b", None),
    "fake": ("", "offline", None),
}


def credential(provider):
    variable = PROVIDERS[provider][2]
    if variable:
        return os.getenv(variable) or keyring.get_password("lunar-cli", provider)


def browser_key():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    path = "/callback/" + secrets.token_urlsafe(24)

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urlparse(self.path)
            codes = parse_qs(url.query).get("code", [])
            if url.path != path or len(codes) != 1:
                self.send_error(400)
                return
            from .auth import page
            try:
                response = requests.post(PROVIDERS["openrouter"][0] + "/auth/keys",
                    json=dict(code=codes[0], code_verifier=verifier, code_challenge_method="S256"), timeout=30)
                response.raise_for_status()
                keyring.set_password("lunar-cli", "openrouter", response.json()["key"])
                body = page("Authentication successful", "OpenRouter granted access and Lunar saved the connection.")
                status = 200
            except Exception:
                self.server.error = "OpenRouter connection failed. Retry login and check your keyring."
                body = page("Connection failed", self.server.error)
                status = 400
            self.server.finished = True
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body.encode())

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 1
        params = dict(callback_url=f"http://127.0.0.1:{server.server_port}{path}",
                      code_challenge=challenge, code_challenge_method="S256")
        link = "https://openrouter.ai/auth?" + urlencode(params)
        print(link)
        webbrowser.open(link)
        deadline = time.monotonic() + 180
        while not hasattr(server, "finished"):
            if time.monotonic() >= deadline:
                raise ValueError("Browser login expired.")
            server.handle_request()
        if hasattr(server, "error"):
            raise ValueError(server.error)


def reply(route, messages):
    provider, model = route.split(":", 1)
    if provider == "chatgpt":
        import subprocess
        import tempfile
        from pathlib import Path
        from .auth import codex
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory, "answer.json")
            command = [codex(), "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                       "--sandbox", "read-only", "--output-last-message", str(output)]
            if model != "default":
                command.extend(["--model", model])
            result = subprocess.run(command + ["-"], cwd=directory, input=json.dumps(messages),
                                    capture_output=True, encoding="utf8", errors="replace", timeout=180)
            if result.returncode:
                raise ValueError("Codex request failed. Check codex login status and model access.")
            return json.loads(output.read_text(encoding="utf8").strip().removeprefix("```json").removesuffix("```"))
    if provider == "fake":
        last = messages[-1]["content"]
        if last != "Tool result: offline echo":
            return {"tool": "echo", "text": "offline echo"}
        return {"answer": "Offline tool round trip succeeded."}
    root, _, variable = PROVIDERS[provider]
    key = credential(provider)
    if variable and not key:
        raise ValueError(f"Set {variable} or run lunar auth login {provider}.")
    if provider == "anthropic":
        result = requests.post(root + "/messages", headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                               json=dict(model=model, system=messages[0]["content"], messages=messages[1:],
                                         max_tokens=4096), timeout=120)
        result.raise_for_status()
        content = result.json()["content"][0]["text"]
    else:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        result = requests.post(root + "/chat/completions", headers=headers,
                               json=dict(model=model, messages=messages), timeout=120)
        result.raise_for_status()
        content = result.json()["choices"][0]["message"]["content"]
    return json.loads(content.strip().removeprefix("```json").removesuffix("```").strip())
