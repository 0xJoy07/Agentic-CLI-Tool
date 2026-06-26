#!/usr/bin/env python3
"""
Infinite Void

A colorful NVIDIA free-endpoint CLI assistant.

Run:
    python infinite_void.py

This tool keeps API keys in memory only. The key stays available during
the current terminal session and is cleared on /clear-key or exit. Chat
history is saved with secret-like strings redacted.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

try:
    import requests
except ImportError:
    requests = None


APP_NAME = "Infinite Void"
NVIDIA_CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
API_KEY_LINK = "https://build.nvidia.com/models?filters=nimType%3Anim_type_preview"

DATA_DIR = Path(".infinite_void_data")
OUTPUTS_DIR = Path("outputs")
CHAT_FILE = DATA_DIR / "chat_history.jsonl"
SKILLS_DIR = DATA_DIR / "skills"
MCP_FILE = DATA_DIR / "mcp_servers.json"
FREE_ENDPOINTS_FILE = Path(os.environ.get("INFINITE_VOID_ENDPOINTS", "freenedpoints.txt"))
USE_COLOR = os.environ.get("NO_COLOR") is None


DEFAULT_MODELS = [
    #  Flash / speed-optimised 
    "deepseek-ai/deepseek-v4-flash",
    "stepfun-ai/step-3.7-flash",
    "stepfun-ai/step-3.5-flash",
    "minimaxai/minimax-m3",
    # MoE (large total, small active → fast)
    "qwen/qwen3.5-122b-a10b",
    "nvidia/nemotron-3-super-120b-a12b",
    "qwen/qwen3-next-80b-a3b-instruct",
    "mistralai/mixtral-8x7b-instruct-v0.1",
    "nvidia/nemotron-3-nano-30b-a3b",
    # Small dense (≤36 B)
    "bytedance/seed-oss-36b-instruct",
    "google/gemma-4-31b-it",
    "openai/gpt-oss-20b",
    "mistralai/ministral-14b-instruct-2512",
    "nvidia/nemotron-nano-12b-v2-vl",
    "meta/llama-3.1-8b-instruct",
    "microsoft/phi-4-mini-instruct",
    "nvidia/nemotron-mini-4b-instruct",
    "meta/llama-3.2-3b-instruct",
    "google/gemma-2-2b-it",
    "meta/llama-3.2-1b-instruct",
]


FEATURED_MODELS = [
    "deepseek-ai/deepseek-v4-flash",
    "minimaxai/minimax-m3",
    "qwen/qwen3.5-122b-a10b",
    "nvidia/nemotron-3-super-120b-a12b",
    "stepfun-ai/step-3.7-flash",
    "mistralai/mixtral-8x7b-instruct-v0.1",
]


class Ansi:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    VOID_PURPLE = "\033[38;2;156;81;255m"
    SOFT_WHITE = "\033[38;2;220;210;240m"
    DARK_PURPLE = "\033[38;2;90;45;153m"
    GREEN = "\033[38;2;80;250;123m"
    YELLOW = "\033[38;2;241;250;140m"
    RED = "\033[38;2;255;85;85m"
    CYAN = "\033[38;2;139;233;253m"
    MAGENTA = VOID_PURPLE
    WHITE = SOFT_WHITE
    BRIGHT_MAGENTA = VOID_PURPLE


def c(text: str, code: str) -> str:
    if not USE_COLOR:
        return text
    return f"{code}{text}{Ansi.RESET}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")



def banner() -> None:
    w = 60
    print(c("\u256d" + "\u2500" * w + "\u256e", Ansi.DARK_PURPLE))
    title = "\u221e  I N F I N I T E   V O I D"
    pad = w - len(title)
    left = pad // 2
    right = pad - left
    print(c("\u2502", Ansi.DARK_PURPLE) + c(" " * left + title + " " * right, Ansi.BOLD + Ansi.VOID_PURPLE) + c("\u2502", Ansi.DARK_PURPLE))
    sub = "AI coding agent \u00b7 NVIDIA free endpoints"
    pad2 = w - len(sub)
    l2 = pad2 // 2
    r2 = pad2 - l2
    print(c("\u2502", Ansi.DARK_PURPLE) + c(" " * l2 + sub + " " * r2, Ansi.SOFT_WHITE) + c("\u2502", Ansi.DARK_PURPLE))
    ver = "v0.1.0"
    pad3 = w - len(ver)
    l3 = pad3 // 2
    r3 = pad3 - l3
    print(c("\u2502", Ansi.DARK_PURPLE) + c(" " * l3 + ver + " " * r3, Ansi.DIM + Ansi.SOFT_WHITE) + c("\u2502", Ansi.DARK_PURPLE))
    print(c("\u2570" + "\u2500" * w + "\u256f", Ansi.DARK_PURPLE))


class Spinner:
    BRAILLE = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, message: str) -> None:
        self.message = message
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def __enter__(self) -> "Spinner":
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=0.2)
        sys.stdout.write("\r" + " " * (len(self.message) + 8) + "\r")
        sys.stdout.flush()

    def _spin(self) -> None:
        i = 0
        while not self.stop_event.is_set():
            frame = self.BRAILLE[i % len(self.BRAILLE)]
            sys.stdout.write("\r" + c(f"{frame} {self.message}", Ansi.VOID_PURPLE))
            sys.stdout.flush()
            time.sleep(0.08)
            i += 1


def rainbow_status(message: str) -> None:
    for i in range(12):
        frame = Spinner.BRAILLE[i % len(Spinner.BRAILLE)]
        sys.stdout.write("\r" + c(f"{frame} {message}", Ansi.GREEN))
        sys.stdout.flush()
        time.sleep(0.04)
    sys.stdout.write("\n")
    sys.stdout.flush()


SECRET_PATTERNS = [
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9_\-\.=]{12,}"),
    re.compile(r"(?i)(api[_\-\s]?key\s*[:=]\s*)[A-Za-z0-9_\-\.=]{12,}"),
    re.compile(r"(?i)(authorization\s*[:=]\s*)[A-Za-z0-9_\-\.= ]{12,}"),
]


def redact_secrets(text: str, api_key: str | None = None) -> str:
    value = text
    if api_key:
        value = value.replace(api_key, "[API_KEY_REMOVED]")
    for pattern in SECRET_PATTERNS:
        value = pattern.sub(lambda m: m.group(1) + "[REDACTED]", value)
    return value


def ensure_requests() -> None:
    if requests is None:
        raise RuntimeError("The requests package is required. Install it with: pip install requests")


def safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("._")
    return cleaned or "untitled"


def looks_like_provider_slug(value: str) -> bool:
    if not value or " " in value:
        return False
    if value.lower() in {"free", "endpoint", "downloadable"}:
        return False
    if re.match(r"^[0-9]", value.lower()):
        return False
    if re.match(r"^[0-9.]+[km]?$", value.lower()):
        return False
    if re.match(r"^[0-9]+(d|mo|y)$", value.lower()):
        return False
    return bool(re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$", value))


def looks_like_model_slug(value: str) -> bool:
    lower = value.lower()
    if not looks_like_provider_slug(value):
        return False
    if re.match(r"^[0-9.]+[km]?$", lower):
        return False
    if re.match(r"^[0-9]+(d|mo|y)$", lower):
        return False
    if lower.startswith("+"):
        return False
    return True


def normalize_provider(value: str) -> str:
    mapped = {
        "abacus.ai": "abacusai",
        "z.ai": "z-ai",
        "mistral.ai": "mistralai",
        "deepseek.ai": "deepseek-ai",
    }
    lower = value.lower()
    return mapped.get(lower, lower)


def parse_free_endpoint_models(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines = [x.strip() for x in path.read_text(encoding="utf-8", errors="replace").splitlines()]
    found: list[str] = []
    for i, text in enumerate(lines):
        if text != "Free Endpoint":
            continue
        provider_candidates = [
            lines[j]
            for j in range(i - 1, max(-1, i - 5), -1)
            if looks_like_provider_slug(lines[j])
        ]
        provider = next((x for x in provider_candidates if x == x.lower()), None)
        if not provider and provider_candidates:
            provider = provider_candidates[0]
        if not provider:
            continue
        model_text = lines[i + 1] if i + 1 < len(lines) else ""
        if not looks_like_model_slug(model_text):
            continue
        model_id = f"{normalize_provider(provider)}/{model_text.lower()}"
        if model_id not in found:
            found.append(model_id)
    return found


def load_free_models() -> list[str]:
    parsed = parse_free_endpoint_models(FREE_ENDPOINTS_FILE)
    models = parsed or DEFAULT_MODELS
    ordered: list[str] = []
    for model in DEFAULT_MODELS + models:
        if model not in ordered:
            ordered.append(model)
    return ordered


@dataclass
class ChatStore:
    root: Path = DATA_DIR
    chat_file: Path = CHAT_FILE

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, model: str, role: str, content: str, session_id: str, api_key: str | None = None) -> None:
        self.ensure()
        record = {
            "time": now_iso(),
            "session": session_id,
            "model": model,
            "role": role,
            "content": redact_secrets(content, api_key),
        }
        with self.chat_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def tail(self, count: int = 12) -> list[dict[str, Any]]:
        if not self.chat_file.exists():
            return []
        lines = self.chat_file.read_text(encoding="utf-8", errors="replace").splitlines()
        rows: list[dict[str, Any]] = []
        for line_text in lines[-count:]:
            try:
                rows.append(json.loads(line_text))
            except json.JSONDecodeError:
                continue
        return rows


class SkillManager:
    def __init__(self, folder: Path = SKILLS_DIR) -> None:
        self.folder = folder
        self.active: set[str] = set()
        self.folder.mkdir(parents=True, exist_ok=True)

    def add(self, name: str, content: str) -> Path:
        path = self.folder / f"{safe_name(name)}.md"
        path.write_text(content.strip() + "\n", encoding="utf-8")
        self.active.add(path.stem)
        return path

    def load_file(self, path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")

    def import_file(self, path_text: str, name: str | None = None) -> Path:
        source = Path(path_text).expanduser().resolve()
        if not source.exists():
            raise FileNotFoundError(source)
        skill_name = name or source.stem
        return self.add(skill_name, self.load_file(source))

    def list_names(self) -> list[str]:
        names = [p.stem for p in self.folder.glob("*.md")]
        return sorted(set(names))

    def activate(self, name: str) -> None:
        path = self.folder / f"{safe_name(name)}.md"
        if not path.exists():
            raise FileNotFoundError(path)
        self.active.add(path.stem)

    def deactivate(self, name: str) -> None:
        self.active.discard(safe_name(name))

    def context(self, max_chars: int = 5000) -> str:
        parts = []
        remaining = max_chars
        for name in sorted(self.active):
            path = self.folder / f"{safe_name(name)}.md"
            if not path.exists():
                continue
            content = path.read_text(encoding="utf-8", errors="replace")
            chunk = f"\nSkill: {name}\n{content}\n"
            if len(chunk) > remaining:
                chunk = chunk[:remaining]
            parts.append(chunk)
            remaining -= len(chunk)
            if remaining <= 0:
                break
        if not parts:
            return ""
        return "Active skill instructions for this session:\n" + "\n".join(parts)


class MCPRegistry:
    def __init__(self, path: Path = MCP_FILE) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.servers: dict[str, dict[str, str]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        if isinstance(data, dict):
            self.servers = {str(k): dict(v) for k, v in data.items() if isinstance(v, dict)}

    def save(self) -> None:
        self.path.write_text(json.dumps(self.servers, indent=2), encoding="utf-8")

    def add(self, name: str, command: str) -> None:
        self.servers[safe_name(name)] = {"command": command}
        self.save()

    def remove(self, name: str) -> None:
        self.servers.pop(safe_name(name), None)
        self.save()

    def list_text(self) -> str:
        if not self.servers:
            return "No MCP servers registered."
        return "\n".join(f"- {name}: {info.get('command', '')}" for name, info in sorted(self.servers.items()))

    def context(self) -> str:
        if not self.servers:
            return ""
        return (
            "Registered MCP servers. Treat these as optional external tool bridges. "
            "This demo stores the command definitions and does not auto-launch them:\n"
            + self.list_text()
        )


class LocalTools:
    def __init__(self, cwd: Path) -> None:
        self.cwd = cwd.resolve()

    def _path(self, value: str) -> Path:
        if not value:
            raise ValueError("Missing path.")
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = self.cwd / candidate
        candidate = candidate.resolve()
        try:
            candidate.relative_to(self.cwd)
        except ValueError as exc:
            raise ValueError(f"Refusing path outside workspace: {candidate}") from exc
        return candidate

    def list_files(self, path: str = ".", limit: int = 80) -> str:
        target = self._path(path)
        if not target.exists():
            return f"Path not found: {target}"
        if target.is_file():
            return str(target.relative_to(self.cwd))
        rows = []
        for item in sorted(target.rglob("*")):
            rel = item.relative_to(self.cwd)
            if any(part in {".git", ".infinite_void_data", "__pycache__"} for part in rel.parts):
                continue
            suffix = "/" if item.is_dir() else ""
            rows.append(str(rel) + suffix)
            if len(rows) >= limit:
                rows.append(f"... limited to {limit} items")
                break
        return "\n".join(rows) if rows else "(empty)"

    def workspace_info(self) -> str:
        return (
            f"workspace: {self.cwd}\n"
            "filesystem_scope: file tools are restricted to this workspace\n"
            "important: create directories before writing nested files"
        )

    def make_dir(self, path: str) -> str:
        target = self._path(path)
        target.mkdir(parents=True, exist_ok=True)
        return f"Directory ready: {target.relative_to(self.cwd)}"

    def read_file(self, path: str, max_chars: int = 12000) -> str:
        target = self._path(path)
        if not target.exists() or not target.is_file():
            return f"File not found: {target}"
        content = target.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars:
            return content[:max_chars] + f"\n... truncated at {max_chars} chars"
        return content

    def write_file(self, path: str, content: str) -> str:
        target = self._path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} characters to {target.relative_to(self.cwd)}"

    def append_file(self, path: str, content: str) -> str:
        target = self._path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(content)
        return f"Appended {len(content)} characters to {target.relative_to(self.cwd)}"

    def replace_in_file(self, path: str, old: str, new: str, count: int = 1) -> str:
        target = self._path(path)
        if not target.exists() or not target.is_file():
            return f"File not found: {target}"
        if old == "":
            return "Old text must not be empty."
        content = target.read_text(encoding="utf-8", errors="replace")
        if old not in content:
            return "Old text was not found. Read the file first and try a more exact replacement."
        replace_count = count if count > 0 else content.count(old)
        next_content = content.replace(old, new, replace_count)
        target.write_text(next_content, encoding="utf-8")
        replacements = min(content.count(old), replace_count)
        return f"Replaced {replacements} occurrence(s) in {target.relative_to(self.cwd)}"

    def search_files(self, query: str, path: str = ".", limit: int = 80) -> str:
        if not query:
            return "Missing search query."
        root = self._path(path)
        if not root.exists():
            return f"Path not found: {root}"
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        matches: list[str] = []
        files = [root] if root.is_file() else sorted(root.rglob("*"))
        for item in files:
            if not item.is_file():
                continue
            rel = item.relative_to(self.cwd)
            if any(part in {".git", ".infinite_void_data", "__pycache__"} for part in rel.parts):
                continue
            if pattern.search(str(rel)):
                matches.append(f"{rel}: filename")
            try:
                lines = item.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line_no, line_text in enumerate(lines, start=1):
                if pattern.search(line_text):
                    preview = line_text.strip()
                    if len(preview) > 160:
                        preview = preview[:157] + "..."
                    matches.append(f"{rel}:{line_no}: {preview}")
                    if len(matches) >= limit:
                        return "\n".join(matches) + f"\n... limited to {limit} matches"
            if len(matches) >= limit:
                return "\n".join(matches) + f"\n... limited to {limit} matches"
        return "\n".join(matches) if matches else "No matches."

    def run_command(self, command: str, timeout: int = 30) -> str:
        if not command:
            return "Missing command."
        try:
            completed = subprocess.run(
                command,
                shell=True,
                cwd=str(self.cwd),
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return f"Command timed out after {timeout} seconds: {command}"
        out = completed.stdout.strip()
        err = completed.stderr.strip()
        chunks = [f"exit_code={completed.returncode}"]
        if out:
            chunks.append("stdout:\n" + out)
        if err:
            chunks.append("stderr:\n" + err)
        return "\n".join(chunks)

    def search_web(self, query: str, limit: int = 5) -> str:
        if not query:
            return "Missing search query."
        url = "https://duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
        request = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/1.0"})
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read().decode("utf-8", errors="replace")
        matches = re.findall(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            raw,
            flags=re.IGNORECASE | re.DOTALL,
        )
        rows = []
        for href, title_html in matches[:limit]:
            title = re.sub(r"<[^>]+>", "", title_html)
            title = html.unescape(re.sub(r"\s+", " ", title)).strip()
            link = html.unescape(href)
            if link.startswith("//"):
                link = "https:" + link
            parsed = urllib.parse.urlparse(link)
            if parsed.path == "/l/":
                qs = urllib.parse.parse_qs(parsed.query)
                link = qs.get("uddg", [link])[0]
            rows.append(f"- {title}\n  {link}")
        return "\n".join(rows) if rows else "No results parsed."


class NvidiaClient:
    def chat(
        self,
        api_key: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.7,
        stream: bool = False,
        timeout: int = 300,
    ) -> tuple[str, dict[str, Any]]:
        ensure_requests()
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "text/event-stream" if stream else "application/json",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": 0.95,
            "stream": stream,
        }
        response = requests.post(NVIDIA_CHAT_URL, headers=headers, json=payload, stream=stream, timeout=timeout)
        response.raise_for_status()
        if stream:
            chunks = []
            for line_bytes in response.iter_lines():
                if not line_bytes:
                    continue
                line_text = line_bytes.decode("utf-8", errors="replace")
                print(c(line_text, Ansi.WHITE))
                chunks.append(line_text)
            return "\n".join(chunks), {"stream": True}
        data = response.json()
        content = self._extract_content(data)
        return content, data

    def _extract_content(self, data: dict[str, Any]) -> str:
        choices = data.get("choices") or []
        if choices:
            choice = choices[0]
            message = choice.get("message") or {}
            content = message.get("content")
            if isinstance(content, list):
                pieces = []
                for part in content:
                    if isinstance(part, dict):
                        pieces.append(str(part.get("text", "")))
                    else:
                        pieces.append(str(part))
                return "\n".join(x for x in pieces if x)
            if content is not None:
                return str(content)
            if choice.get("text"):
                return str(choice["text"])
        return json.dumps(data, indent=2)


def estimate_steps(goal: str) -> int:
    """Estimate max_steps based on goal complexity."""
    g = goal.lower()
    length = len(g)
    # Huge prompts with lots of instructions → large project
    if length > 1500:
        return 30
    if length > 600:
        return 24
    # Multi-file / scaffold keywords
    if any(kw in g for kw in ("scaffold", "project", "app", "application", "full", "complete", "entire", "website", "portfolio")):
        return 24
    # Multi-file tasks
    if any(kw in g for kw in ("multiple", "several", "refactor", "migrate", "upgrade", "html", "css", "js", "react")):
        return 20
    # Single-file create/edit
    if any(kw in g for kw in ("create", "write", "generate", "build", "fix", "add", "implement")):
        return 16
    # Read-only / search / explain
    if any(kw in g for kw in ("find", "search", "show", "list", "explain", "what", "how", "why")):
        return 6
    return 16  # generous default


class AgentRunner:
    def __init__(
        self,
        client: NvidiaClient,
        tools: LocalTools,
        store: ChatStore,
        skills: SkillManager,
        mcp: MCPRegistry,
        confirm: Callable[[str], bool],
        session_id: str,
    ) -> None:
        self.client = client
        self.tools = tools
        self.store = store
        self.skills = skills
        self.mcp = mcp
        self.confirm = confirm
        self.session_id = session_id

    def system_prompt(self) -> str:
        core = (
            "You are Infinite Void, a coding agent. "
            "RESPOND WITH EXACTLY ONE JSON OBJECT PER TURN. NO PROSE. NO MARKDOWN.\n\n"
            "FORMAT: {\"action\":\"ACTION_NAME\",\"args\":{...},\"reason\":\"why\"}\n\n"
            "ACTIONS:\n"
            "- make_dir: {\"path\":\"dir\"}\n"
            "- write_file: {\"path\":\"file\",\"content\":\"full content\"}\n"
            "- append_file: {\"path\":\"file\",\"content\":\"text\"}\n"
            "- replace_in_file: {\"path\":\"file\",\"old\":\"old text\",\"new\":\"new text\"}\n"
            "- read_file: {\"path\":\"file\"}\n"
            "- list_files: {\"path\":\".\"}\n"
            "- search_files: {\"query\":\"text\"}\n"
            "- run_command: {\"command\":\"cmd\"}\n"
            "- search_web: {\"query\":\"text\"}\n"
            "- final: {\"answer\":\"summary of what was done\"}\n\n"
            "RULES:\n"
            "1. ONE action per response, pure JSON only\n"
            "2. Build/create tasks: use make_dir then write_file for EACH file\n"
            "3. Write ALL files needed — HTML, CSS, JS, etc. — one per step\n"
            "4. Use final ONLY when ALL files are written and task is complete\n"
            "5. NEVER return plain text or explanations — ONLY JSON"
        )
        parts = [core, self.skills.context(), self.mcp.context()]
        return "\n\n".join(part for part in parts if part)

    def _call_with_retry(
        self,
        api_key: str,
        model: str,
        messages: list[dict[str, str]],
        max_retries: int = 2,
    ) -> str:
        """Call the NVIDIA API with automatic retry on timeout. Raises on 401."""
        last_exc: Exception | None = None
        for attempt in range(1, max_retries + 2):
            try:
                reply, _ = self.client.chat(
                    api_key, model, messages,
                    max_tokens=4096,
                    temperature=0.15,
                    timeout=180,
                )
                return reply
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if "401" in msg or "unauthorized" in msg or "forbidden" in msg:
                    raise
                is_timeout = "timed out" in msg or "timeout" in msg
                if is_timeout and attempt <= max_retries:
                    wait = attempt * 5
                    print(c(f"\nTimeout — retrying in {wait}s (attempt {attempt}/{max_retries})...", Ansi.DARK_PURPLE))
                    time.sleep(wait)
                    continue
                break
        raise last_exc  # type: ignore[misc]

    @staticmethod
    def _trim_messages(
        messages: list[dict[str, str]], system_msg: dict[str, str], keep_exchanges: int = 6
    ) -> list[dict[str, str]]:
        """Keep only the most recent N tool exchanges to reduce context size.

        When history is truncated a notice is injected so the model knows
        earlier steps existed but are no longer visible.  The tail is also
        aligned so it always starts with an assistant message to keep the
        alternating role structure intact.
        """
        # head = [system, initial-user-goal]
        head = [system_msg, messages[1]] if len(messages) > 1 else list(messages)
        tail = messages[2:]
        max_tail = keep_exchanges * 2
        was_trimmed = len(tail) > max_tail
        if was_trimmed:
            tail = tail[-max_tail:]
            # Ensure tail starts on an assistant turn so roles alternate
            if tail and tail[0].get("role") != "assistant":
                tail = tail[1:]
        result = head[:]
        if was_trimmed:
            trimmed_count = len(messages) - 2 - len(tail)
            result.append({
                "role": "user",
                "content": (
                    f"[System note: {trimmed_count} earlier tool interactions were "
                    "truncated from context to save memory. You have already "
                    "completed those steps successfully. Continue from here.]"
                ),
            })
        result.extend(tail)
        return result

    def run(self, goal: str, api_key: str, model: str, max_steps: int | None = None) -> str:
        if max_steps is None:
            max_steps = estimate_steps(goal)

        if len(goal) > 2000:
            user_content = (
                f"Goal (user's full request below — read carefully and execute ALL parts):\n"
                f"{goal}"
            )
        else:
            user_content = f"Goal: {goal}"

        system_msg: dict[str, str] = {"role": "system", "content": self.system_prompt()}
        messages: list[dict[str, str]] = [
            system_msg,
            {"role": "user", "content": user_content},
        ]
        self.store.save(model, "user", goal, self.session_id, api_key)
        final_answer = ""
        plain_text_retries = 0
        self_review_done = False

        for step in range(1, max_steps + 1):
            print(c(f"\n  [{step}/{max_steps}] ", Ansi.DIM + Ansi.SOFT_WHITE), end="")

            trimmed = self._trim_messages(messages, system_msg)
            with Spinner("thinking"):
                try:
                    reply = self._call_with_retry(api_key, model, trimmed)
                except Exception as exc:
                    msg = str(exc).lower()
                    if "401" in msg or "unauthorized" in msg:
                        print(c("\n  ✗ 401 Unauthorized", Ansi.RED))
                        print(c("  Get a fresh key: " + API_KEY_LINK, Ansi.DIM + Ansi.SOFT_WHITE))
                    else:
                        print(c(f"\n  ✗ {exc}", Ansi.RED))
                        print(c("  Tip: try /model to switch models.", Ansi.DIM + Ansi.SOFT_WHITE))
                    break

            action = self.parse_action(reply)

            if action.get("_plain_text"):
                plain_text_retries += 1
                if plain_text_retries <= 2 and step < max_steps:
                    print(c("  ↻ nudging model to use JSON", Ansi.DARK_PURPLE))
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": (
                            "RESPOND WITH JSON ONLY. Example:\n"
                            '{"action":"write_file","args":{"path":"app.js","content":"console.log(1)"},"reason":"create file"}'
                        ),
                    })
                    continue
                else:
                    final_answer = reply
                    print(c("\n  ∞ Infinite Void:", Ansi.BOLD + Ansi.VOID_PURPLE))
                    print(c(final_answer[:3000], Ansi.SOFT_WHITE))
                    break

            plain_text_retries = 0

            reason = str(action.get("reason", "")).strip()
            if reason:
                print(c(f"  {reason}", Ansi.SOFT_WHITE))
            name = str(action.get("action", "final"))
            args = action.get("args") if isinstance(action.get("args"), dict) else {}

            if name == "final":
                final_answer = str(args.get("answer") or action.get("answer") or reply)
                # ── Self-review gate ──────────────────────────────────
                # The first time the model tries to finish we ask it to
                # review its own work.  Only the second "final" is accepted.
                if not self_review_done and step < max_steps:
                    self_review_done = True
                    print(c("  ⟳ requesting self-review before completing", Ansi.VOID_PURPLE))
                    messages.append({"role": "assistant", "content": json.dumps(action)})
                    messages.append({
                        "role": "user",
                        "content": (
                            "Before finishing, perform a self-review of ALL changes you made. "
                            "Re-read modified files to check for: syntax errors, missing "
                            "requirements from the original goal, incomplete logic, broken "
                            "imports, or placeholder content. "
                            "If you find issues, fix them with your tools. "
                            "If everything looks correct, call the 'final' action again "
                            "with a confirmed summary."
                        ),
                    })
                    continue
                # Accepted — self-review passed (or last step)
                print(c("\n  ∞ Infinite Void:", Ansi.BOLD + Ansi.VOID_PURPLE))
                print(c(final_answer, Ansi.SOFT_WHITE))
                break

            observation = self.execute_action(name, args)
            obs_preview = observation[:2000]
            print(c(f"  → {obs_preview[:200]}", Ansi.DIM + Ansi.SOFT_WHITE))
            messages.append({"role": "assistant", "content": json.dumps(action)})
            messages.append({"role": "user", "content": f"Observation:\n{obs_preview}"})

        if not final_answer:
            final_answer = "Agent stopped — use /agent with a narrower goal or try /model."
            print(c(f"  {final_answer}", Ansi.YELLOW))
        self.store.save(model, "assistant", final_answer, self.session_id, api_key)
        return final_answer

    def parse_action(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```\s*$", "", cleaned)
        cleaned = cleaned.strip()

        parsed = self._try_parse_json(cleaned)
        if parsed:
            return parsed

        for match in re.finditer(r'\{[^{}]*"action"[^{}]*\}', cleaned):
            parsed = self._try_parse_json(match.group())
            if parsed:
                return parsed

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            parsed = self._try_parse_json(cleaned[start : end + 1])
            if parsed:
                return parsed

        return {"action": "final", "args": {"answer": text}, "reason": "Model returned plain text.", "_plain_text": True}

    @staticmethod
    def _try_parse_json(text: str) -> dict[str, Any] | None:
        try:
            data = json.loads(text)
            if isinstance(data, dict) and "action" in data:
                return data
        except json.JSONDecodeError:
            pass
        return None

    def arg(self, args: dict[str, Any], *names: str, default: Any = "") -> Any:
        for name in names:
            value = args.get(name)
            if value is not None:
                return value
        return default

    def execute_action(self, name: str, args: dict[str, Any]) -> str:
        action_aliases = {
            "pwd": "workspace_info",
            "ls": "list_files",
            "dir": "list_files",
            "grep": "search_files",
            "find": "search_files",
            "search": "search_files",
            "cat": "read_file",
            "open_file": "read_file",
            "mkdir": "make_dir",
            "create_dir": "make_dir",
            "create_directory": "make_dir",
            "create_folder": "make_dir",
            "new_folder": "make_dir",
            "create_file": "write_file",
            "new_file": "write_file",
            "save_file": "write_file",
            "edit_file": "replace_in_file",
            "modify_file": "replace_in_file",
            "replace": "replace_in_file",
            "shell": "run_command",
            "terminal": "run_command",
            "bash": "run_command",
            "powershell": "run_command",
            "web_search": "search_web",
            "internet_search": "search_web",
        }
        name = action_aliases.get(name.strip().lower(), name.strip().lower())
        try:
            if name == "workspace_info":
                return self.tools.workspace_info()
            if name == "list_files":
                return self.tools.list_files(str(self.arg(args, "path", "dir", "directory", "folder", default=".")), int(self.arg(args, "limit", default=80)))
            if name == "search_files":
                return self.tools.search_files(
                    str(self.arg(args, "query", "q", "pattern", "text")),
                    str(self.arg(args, "path", "dir", "directory", "folder", default=".")),
                    int(self.arg(args, "limit", default=80)),
                )
            if name == "read_file":
                return self.tools.read_file(
                    str(self.arg(args, "path", "file", "file_path", "filename")),
                    int(self.arg(args, "max_chars", "limit", default=12000)),
                )
            if name == "make_dir":
                path = str(self.arg(args, "path", "dir", "directory", "folder", "name"))
                if not self.confirm(f"Allow make_dir: {path}?"):
                    return "User denied make_dir."
                return self.tools.make_dir(path)
            if name == "write_file":
                path = str(self.arg(args, "path", "file", "file_path", "filename", "name"))
                content = str(self.arg(args, "content", "text", "data", "code", "body"))
                if not self.confirm(f"Allow write_file: {path}?"):
                    return "User denied write_file."
                return self.tools.write_file(path, content)
            if name == "append_file":
                path = str(self.arg(args, "path", "file", "file_path", "filename", "name"))
                content = str(self.arg(args, "content", "text", "data", "code", "body"))
                if not self.confirm(f"Allow append_file: {path}?"):
                    return "User denied append_file."
                return self.tools.append_file(path, content)
            if name == "replace_in_file":
                path = str(self.arg(args, "path", "file", "file_path", "filename", "name"))
                old = str(self.arg(args, "old", "old_text", "find", "search"))
                new = str(self.arg(args, "new", "new_text", "replace", "replacement"))
                count = int(self.arg(args, "count", default=1))
                if not self.confirm(f"Allow replace_in_file: {path}?"):
                    return "User denied replace_in_file."
                return self.tools.replace_in_file(path, old, new, count)
            if name == "run_command":
                command = str(self.arg(args, "command", "cmd", "shell"))
                if not self.confirm(f"Allow run_command: {command}?"):
                    return "User denied run_command."
                timeout = max(1, min(int(self.arg(args, "timeout", default=60)), 180))
                return self.tools.run_command(command, timeout=timeout)
            if name == "search_web":
                return self.tools.search_web(str(self.arg(args, "query", "q", "text")))
            return f"Unknown action: {name}"
        except Exception as exc:
            return f"{type(exc).__name__}: {exc}"


def _read_key() -> str:
    """Read a single keypress. Returns 'up', 'down', 'enter', 'escape', or the character."""
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\r", "\n"):
            return "enter"
        if ch == "\x1b":
            return "escape"
        if ch == "q":
            return "escape"
        if ch in ("\x00", "\xe0"):
            ch2 = msvcrt.getwch()
            if ch2 == "H":
                return "up"
            if ch2 == "P":
                return "down"
            return ""
        return ch
    else:
        import tty
        import termios
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == "\r" or ch == "\n":
                return "enter"
            if ch == "\x1b":
                ch2 = sys.stdin.read(1)
                if ch2 == "[":
                    ch3 = sys.stdin.read(1)
                    if ch3 == "A":
                        return "up"
                    if ch3 == "B":
                        return "down"
                return "escape"
            if ch == "q":
                return "escape"
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


def interactive_select(
    items: list[str],
    current: str | None = None,
    title: str = "Select model",
    descriptions: dict[str, str] | None = None,
) -> str | None:
    """Arrow-key driven selector. Returns chosen item or None on escape."""
    if not items:
        return None
    cursor = 0
    if current and current in items:
        cursor = items.index(current)

    # Determine visible window (max 12 items shown at a time)
    page_size = min(len(items), 12)

    while True:
        # Calculate viewport
        if cursor < page_size // 2:
            start = 0
        elif cursor >= len(items) - page_size // 2:
            start = max(0, len(items) - page_size)
        else:
            start = cursor - page_size // 2
        end = min(start + page_size, len(items))

        # Render
        lines_out: list[str] = []
        lines_out.append(c(f"\n  {title}  " + c("(↑/↓ navigate, Enter select, Esc cancel)", Ansi.DIM + Ansi.SOFT_WHITE), Ansi.BOLD + Ansi.VOID_PURPLE))
        lines_out.append(c("  " + "\u2500" * 56, Ansi.DARK_PURPLE))
        for i in range(start, end):
            is_current = items[i] == current
            is_cursor = i == cursor
            prefix = c(" \u25b8 ", Ansi.VOID_PURPLE) if is_cursor else "   "
            marker = c(" \u2713", Ansi.GREEN) if is_current else ""
            idx = c(f"{i + 1:2d}. ", Ansi.DIM + Ansi.SOFT_WHITE)
            name_style = Ansi.BOLD + Ansi.VOID_PURPLE if is_cursor else Ansi.SOFT_WHITE
            name = c(items[i], name_style)
            desc = ""
            if descriptions and items[i] in descriptions:
                desc = c(f"  {descriptions[items[i]]}", Ansi.DIM + Ansi.SOFT_WHITE)
            lines_out.append(f"{prefix}{idx}{name}{marker}{desc}")
        if len(items) > page_size:
            lines_out.append(c(f"  showing {start+1}-{end} of {len(items)}", Ansi.DIM + Ansi.SOFT_WHITE))
        lines_out.append(c("  " + "\u2500" * 56, Ansi.DARK_PURPLE))

        # Clear and print
        output = "\n".join(lines_out)
        sys.stdout.write(output + "\n")
        sys.stdout.flush()

        key = _read_key()
        # Calculate how many lines to clear (move up and overwrite)
        line_count = len(lines_out) + 1
        sys.stdout.write(f"\033[{line_count}A\033[J")
        sys.stdout.flush()

        if key == "up":
            cursor = (cursor - 1) % len(items)
        elif key == "down":
            cursor = (cursor + 1) % len(items)
        elif key == "enter":
            selected = items[cursor]
            print(c(f"  \u2713 Selected: {selected}", Ansi.GREEN))
            return selected
        elif key == "escape":
            print(c("  \u2717 Cancelled", Ansi.DIM + Ansi.SOFT_WHITE))
            return None

class InfiniteVoidCLI:
    def __init__(self, cwd: Path | None = None) -> None:
        self.cwd = (cwd or Path.cwd()).resolve()
        # Data and outputs live inside the chosen workspace
        self.data_dir = self.cwd / ".infinite_void_data"
        self.outputs_dir = self.cwd / "outputs"
        self.chat_file = self.data_dir / "chat_history.jsonl"
        self.skills_dir = self.data_dir / "skills"
        self.mcp_file = self.data_dir / "mcp_servers.json"
        self.models = load_free_models()
        self.featured_models = [model for model in FEATURED_MODELS if model in self.models]
        self.model = self.featured_models[0] if self.featured_models else self.models[0]
        self.api_key: str | None = None
        self.client = NvidiaClient()
        self.store = ChatStore(root=self.data_dir, chat_file=self.chat_file)
        self.skills = SkillManager(folder=self.skills_dir)
        self.mcp = MCPRegistry(path=self.mcp_file)
        self.tools = LocalTools(self.cwd)
        self.session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        # Ensure outputs folder exists right away
        self.outputs_dir.mkdir(parents=True, exist_ok=True)

    def run(self) -> None:
        clear_screen()
        banner()
        print(c(f"  Workspace  {self.cwd}", Ansi.DIM + Ansi.SOFT_WHITE))
        print(c(f"  Outputs    {self.outputs_dir}", Ansi.DIM + Ansi.SOFT_WHITE))
        print()
        self.initial_setup()
        print(c("\n  Type a goal to start agent mode, /chat for conversation, /help for commands.", Ansi.SOFT_WHITE))
        while True:
            try:
                model_short = self.model.split("/")[-1]
                prompt = c(f"\n\u221e ", Ansi.VOID_PURPLE) + c(f"[{model_short}]", Ansi.DIM + Ansi.SOFT_WHITE) + c(" \u276f ", Ansi.VOID_PURPLE)
                text = read_input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                self.clear_api_key()
                break
            if not text:
                continue
            if text.startswith("/"):
                should_continue = self.handle_command(text)
                if not should_continue:
                    break
            else:
                self.agent(text)

    def initial_setup(self) -> None:
        if not sys.stdin.isatty():
            print(c(f"  Model: {self.model}", Ansi.SOFT_WHITE))
            return
        descriptions = self._model_descriptions()
        selected = interactive_select(
            self.featured_models[:6] or self.models[:6],
            current=self.model,
            title="Select model",
            descriptions=descriptions,
        )
        if selected:
            self.model = selected
        print(c(f"\n  Model: {self.model}", Ansi.GREEN))
        print(c(f"  API key page: {API_KEY_LINK}", Ansi.DIM + Ansi.SOFT_WHITE))
        load_key = input(c("  Paste NVIDIA API key now? [y/N]: ", Ansi.VOID_PURPLE)).strip().lower()
        if load_key == "y":
            self.set_api_key()

    @staticmethod
    def _model_descriptions() -> dict[str, str]:
        return {
            "deepseek-ai/deepseek-v4-flash": "fastest smart model",
            "minimaxai/minimax-m3": "fast multimodal",
            "qwen/qwen3.5-122b-a10b": "smart MoE, fast",
            "nvidia/nemotron-3-super-120b-a12b": "NVIDIA best fast",
            "stepfun-ai/step-3.7-flash": "flash speed",
            "mistralai/mixtral-8x7b-instruct-v0.1": "proven MoE",
            "stepfun-ai/step-3.5-flash": "flash speed",
            "nvidia/nemotron-3-nano-30b-a3b": "tiny MoE",
            "qwen/qwen3-next-80b-a3b-instruct": "ultra-light MoE",
            "bytedance/seed-oss-36b-instruct": "36B dense",
            "google/gemma-4-31b-it": "31B dense",
            "openai/gpt-oss-20b": "20B dense",
            "meta/llama-3.1-8b-instruct": "8B instant",
            "microsoft/phi-4-mini-instruct": "mini",
            "nvidia/nemotron-mini-4b-instruct": "4B instant",
            "meta/llama-3.2-3b-instruct": "3B instant",
            "google/gemma-2-2b-it": "2B instant",
            "meta/llama-3.2-1b-instruct": "1B instant",
        }

    def handle_command(self, text: str) -> bool:
        parts = shlex.split(text)
        command = parts[0].lower()
        args = parts[1:]
        if command in {"/exit", "/quit"}:
            self.clear_api_key()
            print(c("  ∞ Goodbye.", Ansi.DIM + Ansi.VOID_PURPLE))
            return False
        if command == "/help":
            self.help()
        elif command == "/models":
            self.show_models()
        elif command == "/model":
            self.set_model(" ".join(args))
        elif command == "/key":
            self.set_api_key()
        elif command == "/chat":
            self.chat(" ".join(args) if args else self.ask_multiline())
        elif command == "/agent":
            self.agent(" ".join(args) if args else self.ask_multiline("Goal"))
        elif command == "/tools":
            self.show_agent_tools()
        elif command == "/run":
            self.run_shell(" ".join(args))
        elif command == "/search":
            self.search(" ".join(args))
        elif command == "/history":
            self.show_history()
        elif command == "/skills":
            self.handle_skills(args)
        elif command == "/mcp":
            self.handle_mcp(args)
        elif command == "/clear-key":
            self.clear_api_key()
        else:
            print(c(f"Unknown command: {command}", Ansi.WHITE))
        return True

    def help(self) -> None:
        print(c("\n  Commands", Ansi.BOLD + Ansi.VOID_PURPLE))
        print(c("  " + "\u2500" * 56, Ansi.DARK_PURPLE))
        rows = [
            ("text",               "Run agent mode (default)"),
            ("/model",             "Interactive model selector (\u2191\u2193)"),
            ("/models",            "Browse all fast models"),
            ("/key",               "Enter NVIDIA API key"),
            ("/chat <prompt>",     "Single chat request"),
            ("/agent <goal>",      "Run agent task with tools"),
            ("/tools",             "Show agent tool actions"),
            ("/run <cmd>",         "Run shell command"),
            ("/search <query>",    "Web search (DuckDuckGo)"),
            ("/skills",            "Manage skill instructions"),
            ("/mcp",               "Manage MCP servers"),
            ("/history",           "Show recent chat history"),
            ("/clear-key",         "Forget API key from memory"),
            ("/exit",              "Quit"),
        ]
        for name, desc in rows:
            print(c(f"  {name:22}", Ansi.VOID_PURPLE) + c(desc, Ansi.SOFT_WHITE))
        print(c("  " + "\u2500" * 56, Ansi.DARK_PURPLE))

    def show_agent_tools(self) -> None:
        print(c("\n  Agent Tools", Ansi.BOLD + Ansi.VOID_PURPLE))
        print(c("  " + "\u2500" * 56, Ansi.DARK_PURPLE))
        rows = [
            ("workspace_info", "Show workspace path and scope"),
            ("list_files", "List files and directories"),
            ("search_files", "Search filenames and content"),
            ("read_file", "Read a file"),
            ("make_dir", "Create directories"),
            ("write_file", "Create or rewrite a file"),
            ("append_file", "Append content to a file"),
            ("replace_in_file", "Targeted text replacement"),
            ("run_command", "Run shell command (approval)"),
            ("search_web", "Web search via DuckDuckGo"),
        ]
        for name, desc in rows:
            print(c(f"  {name:22}", Ansi.CYAN) + c(desc, Ansi.SOFT_WHITE))
        print(c("  " + "\u2500" * 56, Ansi.DARK_PURPLE))

    def show_models(self, limit: int | None = None) -> None:
        rows = self.models if limit is None else self.models[:limit]
        descriptions = self._model_descriptions()
        if sys.stdin.isatty():
            selected = interactive_select(rows, current=self.model, title="All models (fast only)", descriptions=descriptions)
            if selected:
                self.model = selected
                print(c(f"  Model: {self.model}", Ansi.GREEN))
        else:
            print(c("\n  Fast endpoint models", Ansi.BOLD + Ansi.VOID_PURPLE))
            for i, model in enumerate(rows, start=1):
                marker = c("\u2713", Ansi.GREEN) if model == self.model else " "
                desc = descriptions.get(model, "")
                desc_str = c(f"  {desc}", Ansi.DIM + Ansi.SOFT_WHITE) if desc else ""
                print(f"  {marker} {c(f'{i:2d}. {model}', Ansi.SOFT_WHITE)}{desc_str}")

    def set_model(self, choice: str) -> None:
        if not choice:
            # Interactive selector for /model with no args
            self.show_models()
            return
        selected = None
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(self.models):
                selected = self.models[index]
        elif choice in self.models:
            selected = choice
        elif "/" in choice:
            print(c("  Model not in fast list.", Ansi.YELLOW))
            return
        if not selected:
            print(c("  Model not found. Use /model to browse.", Ansi.YELLOW))
            return
        self.model = selected
        print(c(f"  \u2713 Model: {self.model}", Ansi.GREEN))

    def set_api_key(self) -> None:
        print(c("  Paste your NVIDIA API key below (not saved to disk).", Ansi.SOFT_WHITE))
        key = input(c("  API key: ", Ansi.VOID_PURPLE)).strip()
        if not key:
            print(c("  No key loaded.", Ansi.YELLOW))
            return
        self.api_key = key
        preview = key[:8] + "..." + key[-4:] if len(key) > 16 else key[:4] + "..."
        rainbow_status("API key loaded (memory only)")
        print(c(f"  Key: {preview}  ({len(key)} chars) — /key to re-enter", Ansi.DIM + Ansi.SOFT_WHITE))

    def require_key(self) -> str | None:
        if self.api_key:
            return self.api_key
        print(c(f"  API key needed: {API_KEY_LINK}", Ansi.DIM + Ansi.SOFT_WHITE))
        self.set_api_key()
        return self.api_key

    def clear_api_key(self) -> None:
        if self.api_key:
            self.api_key = None
            print(c("  ✓ API key cleared.", Ansi.GREEN))

    def chat(self, prompt: str) -> None:
        if not prompt:
            print(c("  Prompt is empty.", Ansi.YELLOW))
            return
        key = self.require_key()
        if not key:
            return
        messages = [
            {"role": "system", "content": self.system_context()},
            {"role": "user", "content": prompt},
        ]
        self.store.save(self.model, "user", prompt, self.session_id, key)
        try:
            with Spinner("thinking"):
                answer, _raw = self.client.chat(key, self.model, messages, max_tokens=4096, temperature=0.7)
            print(c("\n  \u221e Infinite Void:", Ansi.BOLD + Ansi.VOID_PURPLE))
            print(c(answer, Ansi.SOFT_WHITE))
            self.store.save(self.model, "assistant", answer, self.session_id, key)
            self._save_output("chat", prompt, answer)
        except Exception as exc:
            msg = str(exc).lower()
            if "401" in msg or "unauthorized" in msg:
                print(c("\n  401 Unauthorized \u2014 API key rejected.", Ansi.RED))
                print(c("  Get a fresh key: " + API_KEY_LINK, Ansi.DIM + Ansi.SOFT_WHITE))
            else:
                print(c(f"  Request failed: {exc}", Ansi.RED))

    def _save_output(self, mode: str, prompt: str, answer: str) -> None:
        """Save a response to outputs/ as a timestamped markdown file."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = re.sub(r"[^A-Za-z0-9]+", "_", prompt[:40]).strip("_").lower()
        filename = f"{ts}_{mode}_{slug}.md"
        path = self.outputs_dir / filename
        content = (
            f"# {mode.capitalize()} — {now_iso()}\n\n"
            f"**Model:** {self.model}\n\n"
            f"**Prompt:**\n{prompt}\n\n"
            f"**Response:**\n{answer}\n"
        )
        try:
            path.write_text(content, encoding="utf-8")
            print(c(f"  \u2713 Saved: outputs/{filename}", Ansi.DIM + Ansi.SOFT_WHITE))
        except OSError:
            pass  # Non-fatal; don't interrupt the session

    def agent(self, goal: str) -> None:
        if not goal:
            print(c("Goal is empty.", Ansi.SOFT_WHITE))
            return
        key = self.require_key()
        if not key:
            return
        runner = AgentRunner(
            self.client,
            self.tools,
            self.store,
            self.skills,
            self.mcp,
            self.confirm,
            self.session_id,
        )
        try:
            answer = runner.run(goal, key, self.model)
            self._save_output("agent", goal, answer)
        except Exception as exc:
            print(c(f"Agent failed: {exc}", Ansi.SOFT_WHITE))

    def system_context(self) -> str:
        parts = [
            "You are Infinite Void, a helpful CLI coding assistant. Be concise and practical.",
            self.skills.context(),
            self.mcp.context(),
        ]
        return "\n\n".join(x for x in parts if x)

    def run_shell(self, command: str) -> None:
        if not command:
            print(c("Usage: /run <command>", Ansi.WHITE))
            return
        print(c(f"Running: {command}", Ansi.BRIGHT_MAGENTA))
        try:
            print(c(self.tools.run_command(command, timeout=60), Ansi.WHITE))
        except Exception as exc:
            print(c(f"Command failed: {exc}", Ansi.WHITE))

    def search(self, query: str) -> None:
        if not query:
            print(c("Usage: /search <query>", Ansi.WHITE))
            return
        try:
            with Spinner("Searching web"):
                result = self.tools.search_web(query)
            print(c(result, Ansi.WHITE))
        except Exception as exc:
            print(c(f"Search failed: {exc}", Ansi.WHITE))

    def show_history(self) -> None:
        rows = self.store.tail()
        if not rows:
            print(c("No chat history saved yet.", Ansi.WHITE))
            return
        for row in rows:
            role = row.get("role", "?")
            model = row.get("model", "?")
            content = str(row.get("content", ""))
            print(c(f"\n[{role}] {model} {row.get('time', '')}", Ansi.BRIGHT_MAGENTA))
            print(c(content[:1000], Ansi.WHITE))

    def handle_skills(self, args: list[str]) -> None:
        if not args:
            print(c("Usage: /skills add|import|list|use|off", Ansi.WHITE))
            return
        sub = args[0].lower()
        try:
            if sub == "add":
                name = args[1] if len(args) > 1 else input("Skill name: ").strip()
                print(c("Paste skill text. Finish with a line containing only END.", Ansi.WHITE))
                lines = []
                while True:
                    line_text = input()
                    if line_text.strip() == "END":
                        break
                    lines.append(line_text)
                path = self.skills.add(name, "\n".join(lines))
                print(c(f"Skill saved and activated: {path}", Ansi.WHITE))
            elif sub == "import":
                if len(args) < 2:
                    print(c("Usage: /skills import <path> [name]", Ansi.WHITE))
                    return
                path = self.skills.import_file(args[1], args[2] if len(args) > 2 else None)
                print(c(f"Skill imported and activated: {path}", Ansi.WHITE))
            elif sub == "list":
                names = self.skills.list_names()
                if not names:
                    print("No skills added.")
                for name in names:
                    marker = "*" if name in self.skills.active else " "
                    print(f"{marker} {name}")
            elif sub == "use":
                if len(args) < 2:
                    print(c("Usage: /skills use <name>", Ansi.WHITE))
                    return
                self.skills.activate(args[1])
                print(c(f"Skill active: {args[1]}", Ansi.WHITE))
            elif sub == "off":
                if len(args) < 2:
                    print(c("Usage: /skills off <name>", Ansi.WHITE))
                    return
                self.skills.deactivate(args[1])
                print(c(f"Skill inactive: {args[1]}", Ansi.WHITE))
            else:
                print(c("Unknown /skills action.", Ansi.WHITE))
        except Exception as exc:
            print(c(f"Skills error: {exc}", Ansi.WHITE))

    def handle_mcp(self, args: list[str]) -> None:
        if not args:
            print(c("Usage: /mcp add|list|remove", Ansi.WHITE))
            return
        sub = args[0].lower()
        if sub == "list":
            print(self.mcp.list_text())
        elif sub == "add":
            if len(args) < 3:
                print(c("Usage: /mcp add <name> <command>", Ansi.WHITE))
                return
            self.mcp.add(args[1], " ".join(args[2:]))
            print(c(f"MCP server registered: {args[1]}", Ansi.WHITE))
        elif sub == "remove":
            if len(args) < 2:
                print(c("Usage: /mcp remove <name>", Ansi.WHITE))
                return
            self.mcp.remove(args[1])
            print(c(f"MCP server removed: {args[1]}", Ansi.WHITE))
        else:
            print(c("Unknown /mcp action.", Ansi.WHITE))

    def ask_multiline(self, label: str = "Prompt") -> str:
        print(c(f"{label}: enter text. Finish with a line containing only END.", Ansi.WHITE))
        lines = []
        while True:
            line_text = input()
            if line_text.strip() == "END":
                break
            lines.append(line_text)
        return "\n".join(lines).strip()

    def confirm(self, question: str) -> bool:
        answer = input(c(f"  {question} [Y/n]: ", Ansi.YELLOW)).strip().lower()
        return answer != "n"


def read_input(prompt: str) -> str:
    """
    Read user input and collect all lines pasted at once into a single message.

    On all platforms we read sys.stdin at the file-descriptor level so we can
    do a non-blocking drain after the first newline arrives.  The drain window
    extends by 120 ms after every new line, so even very large pastes are fully
    captured before returning.

    Interactive single-line input is not affected — the drain thread simply
    times out and exits after 150 ms with nothing extra to collect.
    """
    sys.stdout.write(prompt)
    sys.stdout.flush()

    # Read the very first line (blocks until Enter is pressed or paste starts)
    first = sys.stdin.readline().rstrip("\n")

    collected: list[str] = []

    def _drain() -> None:
        fd = sys.stdin.fileno()
        deadline = time.monotonic() + 0.15
        while time.monotonic() < deadline:
            try:
                # os.read is available on both Windows and Unix
                # We use a select/poll with a short timeout to avoid blocking
                if os.name == "nt":
                    # Windows: os.get_blocking / select don't work on stdin fd.
                    # Use a raw read via the Windows API through msvcrt.
                    import msvcrt
                    if not msvcrt.kbhit():
                        time.sleep(0.008)
                        continue
                    # stdin has data — read one full line
                    chunk = sys.stdin.readline()
                    if not chunk:
                        break
                    collected.append(chunk.rstrip("\n"))
                    deadline = time.monotonic() + 0.12
                else:
                    import select as _sel
                    ready, _, _ = _sel.select([fd], [], [], 0.02)
                    if not ready:
                        time.sleep(0.005)
                        continue
                    chunk = os.read(fd, 65536).decode("utf-8", errors="replace")
                    if not chunk:
                        break
                    for ln in chunk.splitlines():
                        collected.append(ln)
                    deadline = time.monotonic() + 0.12
            except (OSError, ValueError):
                break

    t = threading.Thread(target=_drain, daemon=True)
    t.start()
    t.join(timeout=0.40)

    return "\n".join([first] + collected).strip()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} — AI coding agent for NVIDIA free endpoints")
    parser.add_argument("--models", action="store_true", help="Print fast model list and exit")
    parser.add_argument(
        "--cwd",
        metavar="DIR",
        default=None,
        help="Workspace directory (default: current directory)",
    )
    parser.add_argument(
        "--endpoints",
        metavar="FILE",
        default=None,
        help="Path to freenedpoints.txt (overrides INFINITE_VOID_ENDPOINTS env var)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    # Allow --endpoints to override the env-var-based default
    if args.endpoints:
        global FREE_ENDPOINTS_FILE
        FREE_ENDPOINTS_FILE = Path(args.endpoints)
    cwd = Path(args.cwd).resolve() if args.cwd else None
    app = InfiniteVoidCLI(cwd=cwd)
    if args.models:
        for model in app.models:
            print(model)
        return
    app.run()


if __name__ == "__main__":
    main()
