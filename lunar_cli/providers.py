import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import keyring
import requests

PROVIDERS = {"chatgpt": "ChatGPT", "opencode": "OpenCode", "nvidia": "NVIDIA NIM"}
NIM = "https://integrate.api.nvidia.com/v1"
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
        raise ValueError(f"{PROVIDERS[provider]} command failed. Check /login {provider}, "
                         "your client version, connection, and model access.")
    return result.stdout


def nim_headers():
    key = os.getenv("NVIDIA_API_KEY") or keyring.get_password("lunar-cli", "nvidia")
    if not key:
        raise ValueError("Hosted NIM requires NVIDIA_API_KEY. Set it before launching Lunar.")
    return {"Authorization": "Bearer " + key}


def models(provider):
    if provider == "chatgpt":
        require_chatgpt()
        catalog = json.loads(captured(provider, ["debug", "models"]))["models"]
        ids = [m["slug"] for m in catalog if m.get("visibility") == "list"]
    elif provider == "opencode":
        output = captured(provider, ["--standalone", "models"])
        output = re.sub(r"\x1b\[[0-9;]*m", "", output)
        ids = re.findall(r"(?m)^\s*(opencode/[\w./:-]+)\s*$", output)
    elif provider == "nvidia":
        response = requests.get(NIM + "/models", headers=nim_headers(), timeout=20)
        response.raise_for_status()
        ids = [m["id"] for m in response.json()["data"]]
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
            and (provider != "opencode" or model == "default" or model.startswith("opencode/")))


def reply(route, messages):
    if not valid_route(route):
        raise ValueError("Choose a supported model with /model.")
    provider, model = route.split(":", 1)
    if provider == "nvidia":
        if model == "default":
            raise ValueError("Choose a NVIDIA NIM model with /model.")
        response = requests.post(NIM + "/chat/completions", headers=nim_headers(),
                                 json={"model": model, "messages": messages, "stream": False}, timeout=120)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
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
                if model == "default":
                    raise ValueError("Choose an OpenCode model with /model.")
                config = {"agents": {"lunar": {"mode": "primary", "permissions": [
                    {"action": "*", "resource": "*", "effect": "deny"}]}}}
                (root / "opencode.jsonc").write_text(json.dumps(config), encoding="utf8")
                (root / "task.json").write_text(json.dumps(messages), encoding="utf8")
                events = captured(provider, ["--standalone", "run", "--format", "json", "--agent", "lunar",
                    "--model", model, "--file", "task.json", "--", "Answer the attached conversation. "
                    "Return only the JSON action requested in its system message."], cwd=root, timeout=180)
                parts = []
                for line in events.splitlines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event.get("type") == "error":
                        raise ValueError("OpenCode request failed. Check account access and /model.")
                    if event.get("type") == "text":
                        parts.append(event.get("part", {}).get("text") or event.get("text", ""))
                content = "".join(parts)
                if not content:
                    raise ValueError("OpenCode returned no answer. Check /login and /model.")
    return json.loads(content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip())
