import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import requests

PROVIDERS = {"chatgpt": "ChatGPT", "opencode": "OpenCode", "nvidia": "NVIDIA NIM"}
NIM = "https://integrate.api.nvidia.com/v1"
NVIDIA_KEYS_URL = "https://build.nvidia.com/settings/api-keys"
_nvidia_key = None
DEFAULT = "chatgpt:default"


def executable(provider):
    name = {"chatgpt": "codex", "opencode": "opencode"}[provider]
    path = shutil.which(name)
    if not path:
        raise ValueError(f"Install the official {name} CLI, then use /login {provider}.")
    return path


def captured(provider, args, **kwargs):
    result = subprocess.run([executable(provider), *args], capture_output=True,
                            encoding="utf8", errors="replace", timeout=kwargs.pop("timeout", 45),
                            **kwargs)
    if result.returncode:
        if provider == "opencode" and args[:1] == ["run"]:
            for line in result.stdout.splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("type") == "error":
                    raise opencode_error(event)
        raise ValueError(f"{PROVIDERS[provider]} command failed. Check /login {provider}, "
                         "your client version, connection, and model access.")
    return result.stdout


def opencode_error(event):
    error = event.get("error") or {}
    data = error.get("data") or {}
    if error.get("type") == "provider.free-limit" or error.get("status") == 429 or data.get("statusCode") == 429:
        return ValueError("OpenCode usage limit reached. Retry later or choose another available model with /model.")
    message = error.get("message") or data.get("message") or "Check your connection and model access."
    return ValueError(f"OpenCode request failed: {message}")


@lru_cache(maxsize=4)
def opencode_major(path):
    version = subprocess.check_output([path, "--version"], encoding="utf8", timeout=15)
    match = re.search(r"(?m)^\s*(?:opencode\s+)?v?([12])\.\d+\.\d+", version)
    if not match:
        raise ValueError("Lunar supports OpenCode CLI versions 1 and 2. Check opencode --version.")
    return int(match.group(1))


def trial_model(model):
    return model.endswith("-free") or model == "opencode/big-pickle"


class NvidiaKeyRequired(ValueError):
    pass


def nvidia_keyring(action, key=None):
    # A desktop credential backend can wait on a locked wallet or an unavailable
    # DBus service. Run it without the workspace terminal and bound the wait.
    scripts = {
        "get": "print(keyring.get_password('lunar-cli', 'nvidia') or '')",
        "set": "keyring.set_password('lunar-cli', 'nvidia', sys.stdin.read())",
        "delete": "keyring.delete_password('lunar-cli', 'nvidia')",
    }
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", "import keyring, sys; " + scripts[action]],
            input=key or "", capture_output=True, text=True, timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=os.name != "nt",
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def nvidia_save_key(key):
    global _nvidia_key
    _nvidia_key = key.strip() if key is not None else None


def nim_headers(key=None):
    if key is None:
        key = _nvidia_key or os.getenv("NVIDIA_API_KEY") or nvidia_keyring("get")
    key = (key or "").strip()
    if not key:
        raise NvidiaKeyRequired(f"Hosted NIM requires an API key. Create one at {NVIDIA_KEYS_URL} "
                                "and use /login nvidia or set NVIDIA_API_KEY.")
    if not key.isascii() or not all(32 < ord(char) < 127 for char in key):
        raise NvidiaKeyRequired("The NVIDIA API key contains invalid characters. Copy the key again.")
    return {"Authorization": "Bearer " + key}


def nim_response(request, endpoint, key=None, *, timeout, **kwargs):
    headers = nim_headers(key)
    try:
        response = request(NIM + endpoint, headers=headers, timeout=timeout, allow_redirects=False, **kwargs)
        response.raise_for_status()
        if response.status_code in range(300, 400):
            raise ValueError("NVIDIA NIM returned an unexpected HTTP response.")
        return response.json()
    except requests.Timeout:
        raise ValueError("NVIDIA NIM did not respond in time. Check your connection and retry.") from None
    except requests.HTTPError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise NvidiaKeyRequired("NVIDIA NIM denied access. Check your API key and model access.") from None
        if status == 429:
            raise ValueError("NVIDIA NIM usage limit reached. Retry later or check your account.") from None
        raise ValueError(f"NVIDIA NIM returned HTTP {status}. Check service availability and retry.") from None
    except (requests.RequestException, UnicodeError):
        raise ValueError("NVIDIA NIM request failed. Check your connection and retry.") from None


def nim_catalog(key=None):
    payload = nim_response(requests.get, "/models", key, timeout=(3, 8))
    try:
        ids = [model["id"] for model in payload["data"]]
    except (KeyError, TypeError):
        raise ValueError("NVIDIA NIM returned an invalid model catalog.") from None
    if not ids or any(not isinstance(model, str) or not model for model in ids):
        raise ValueError("NVIDIA NIM returned an empty or invalid model catalog.")
    return ids


def models(provider):
    if provider == "chatgpt":
        require_chatgpt()
        catalog = json.loads(captured(provider, ["debug", "models"]))["models"]
        ids = [m["slug"] for m in catalog if m.get("visibility") == "list"]
    elif provider == "opencode":
        args = ["models", "--standalone"] if opencode_major(executable(provider)) == 2 else ["models"]
        output = captured(provider, args)
        output = re.sub(r"\x1b\[[0-9;]*m", "", output)
        ids = re.findall(r"(?m)^\s*(opencode(?:-go)?/[\w./:-]+)\s*$", output)
        ids.sort(key=lambda model: (not trial_model(model), model != "opencode/big-pickle"))
    elif provider == "nvidia":
        ids = nim_catalog()
    else:
        raise ValueError("Unknown provider.")
    if not ids:
        raise ValueError(f"No models reported. Use /login {provider} and retry /model.")
    return list(dict.fromkeys(ids))


def require_chatgpt():
    status = subprocess.run([executable("chatgpt"), "login", "status"], capture_output=True,
                            encoding="utf8", errors="replace", timeout=15)
    message = (status.stdout + status.stderr).lower()
    if status.returncode or not re.search(r"logged in (?:using|with) chatgpt", message):
        raise ValueError("Use /login chatgpt to sign in with a ChatGPT account.")


def valid_route(route):
    provider, _, model = route.partition(":")
    return (provider in PROVIDERS and bool(re.fullmatch(r"[\w./:-]+", model))
            and (provider != "opencode" or model == "default" or model.startswith(("opencode/", "opencode-go/"))))


def resolve_route(route):
    if route == "opencode:default":
        for model in models("opencode"):
            if trial_model(model):
                return f"opencode:{model}"
        raise ValueError("OpenCode lists no recognized free trial model. Choose one with /model.")
    return route


def reply(route, messages):
    route = resolve_route(route)
    if not valid_route(route):
        raise ValueError("Choose a supported model with /model.")
    provider, model = route.split(":", 1)
    if provider == "nvidia":
        if model == "default":
            raise ValueError("Choose a NVIDIA NIM model with /model.")
        payload = nim_response(requests.post, "/chat/completions", timeout=(3, 120),
                               json={"model": model, "messages": messages, "stream": False})
        content = payload["choices"][0]["message"]["content"]
    else:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if provider == "chatgpt":
                require_chatgpt()
                output = root / "answer.json"
                args = ["exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                        "--sandbox", "read-only", "--output-last-message", str(output)]
                if model != "default":
                    args.extend(["--model", model])
                captured(provider, args + ["-"], cwd=root, input=json.dumps(messages), timeout=180)
                content = output.read_text(encoding="utf8")
            else:
                major = opencode_major(executable(provider))
                if major == 1:
                    config = {"agent": {"lunar": {"mode": "primary", "permission": {"*": "deny"}}}}
                else:
                    config = {"agents": {"lunar": {"mode": "primary", "permissions": [
                        {"action": "*", "resource": "*", "effect": "deny"}]}}}
                (root / "opencode.jsonc").write_text(json.dumps(config), encoding="utf8")
                run = ["run", "--format", "json", "--agent", "lunar", "--model", model]
                prompt = "Answer this conversation. Return only the JSON action requested in its system message."
                if major == 1:
                    run.extend(["--dir", str(root), prompt])
                    events = captured(provider, run, cwd=root, input=json.dumps(messages), timeout=180)
                else:
                    attachment = root / "task.json"
                    attachment.write_text(json.dumps(messages), encoding="utf8")
                    run.extend(["--standalone", "--file", str(attachment), "--", prompt])
                    events = captured(provider, run, cwd=root, stdin=subprocess.DEVNULL, timeout=180)
                parts = []
                for line in events.splitlines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event.get("type") == "error":
                        raise opencode_error(event)
                    if event.get("type") == "text":
                        parts.append(event.get("part", {}).get("text") or event.get("text", ""))
                content = "".join(parts)
                if not content:
                    raise ValueError("OpenCode returned no answer. Check /login and /model.")
    return json.loads(content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip())
