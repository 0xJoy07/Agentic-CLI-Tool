# Lunar — Project Headquarters

<aside>
♾️

Lunar CLI — a local-first, cross-platform, extensible AI coding harness. Build from scratch in Python and LangGraph. Production quality, open source, learning and portfolio. No artificial deadline.

</aside>

## Product charter

**Confirmed:** fresh repository, advanced coding agent, Windows/Linux/macOS, multi-provider, Rich CLI and Textual TUI, Plan/Approval/Full Access, browser account connection to harness wherever supported. **Proposed:** command `lunar`, distribution `lunar-cli` (check name collisions), Apache-2.0 license, Python 3.11+, uv, SQLite, local-first architecture, no mandatory hosted backend. No claim of feature parity until benchmarked.

## Architecture

UI → Engine/Event Bus → LangGraph → Provider adapters + Tool executor → Policy/Sandbox → Workspace. Authentication broker supplies credentials directly to provider adapter; secrets never enter model context. SQLite checkpoints store conversation state; separate operation journal stores side-effect status. Both UIs share the engine and approval broker. The core has no UI imports.

## Release gates

- [ ]  R0: scaffold and fake-model vertical slice
- [ ]  R1: OpenAI API, streaming, safe filesystem tools, approvals and session resume
- [ ]  R2: browser connection, multi-provider routing, secure credentials, model picker
- [ ]  R3: Textual + Rich interfaces, robust patches, Git rollback, context compaction
- [ ]  R4: MCP, plugins, skills, subagents, LSP and repository indexing
- [ ]  R5: sandbox, security review, benchmarks, CI, distribution, documentation

## Engineering navigation

The complete implementation plan is consolidated into this single page, including code blocks and copyable terminal commands. Use the table of contents to navigate. Work sequentially through the gates and verify each phase's acceptance tests. The original child pages are retained as backup copies; you do not need to open them. The code examples are starter implementations and sketches, not a tested complete application.

## 01 — Product specification & architecture

### Product experience

Run `lunar` in any repo. First-run wizard offers Connect provider, API key or local Ollama. Select model, inspect workspace, enter prompt; agent streams response, discovers relevant files, produces plan, applies approved patches, runs tests and reports diffs. Resume tomorrow with `lunar --continue`. No required Lunar CLI account.

### Scope and priorities

| Capability | Release |
| --- | --- |
| Streaming agent loop, safe tools, approval, resume | R1 |
| Browser OAuth, provider registry, model picker | R2 |
| TUI, plain UI, diffs, undo, compaction | R3 |
| MCP, plugin SDK, skills, LSP, subagents | R4 |
| Sandboxing, CI, benchmarks, packaging | R5 |
| Cloud sync, hosted collaboration, marketplace | Later; optional |

### Components and boundaries

```mermaid
flowchart TD
 A[Rich CLI] --> C[Engine and Event Bus]
 B[Textual TUI] --> C
 C --> D[LangGraph Harness]
 D --> E[Provider Registry]
 F[Auth Broker and OS Keyring] --> E
 D --> G[Tool Registry]
 G --> H[Permission Gate]
 H --> I[Sandbox and Workspace]
 G --> J[MCP and Plugins]
 D --> K[Checkpoint Store]
 H --> L[Operation Journal]
```

- UI: presentation, user input, cancellation; never executes model tool calls directly.
- Harness: graph state, model routing, budgets, plan/execute/verify loop, checkpointing.
- Providers: normalize messages, tool calls, streaming, usage and errors; capabilities per model.
- Tools: typed schemas, risk metadata, executor, bounded outputs.
- Policy: independent deterministic decisions and exact argument approvals; fails closed.
- Storage: SQLite sessions, checkpoints, migrations and operation receipts; keyring credentials.
- Auth: no secret in prompt, logs, config, subprocess or checkpoints.
- Extensions: namespace tools and require trust before starting executable code.

### Suggested repository layout

```
lunar-cli/
  pyproject.toml
  uv.lock
  README.md
  LICENSE
  AGENTS.md
  src/lunar_cli/
    cli.py
    config.py
    core/{state,graph,engine,events,prompts,context}.py
    providers/{base,registry,openai,anthropic,gemini,groq,openrouter,ollama}.py
    auth/{broker,flows,keyring,profiles}.py
    tools/{base,fs,search,shell,web,todo,git,lsp}.py
    permissions/{policy,approval,sandbox,audit}.py
    extensions/{mcp,plugins,skills,subagents}.py
    sessions/{store,checkpoints,journal,migrations}.py
    commands/registry.py
    ui/{plain,tui,widgets}.py
  tests/{unit,integration,e2e,security,fixtures}/
  docs/
  .github/workflows/
```

Use explicit dependency injection rather than a process-global tool registry or cwd. Workspace and session are isolated objects. Pin dependencies in uv.lock; test supported versions.

### Stack

Python 3.11+, uv/Hatchling, Typer, Pydantic v2, LangGraph + async SQLite checkpointer, LangChain provider adapters where suitable, HTTPX, keyring, platformdirs, Rich, prompt_toolkit, Textual, psutil, ripgrep (optional), pytest/pytest-asyncio, Ruff, mypy. Docker or platform isolation for safe shell execution; fallback clearly marked host execution. Use provider SDKs if they expose auth/stream capabilities that wrappers lack.

### Non-functional requirements

Cross-platform UTF-8 paths and shells; interruptible operations; bounded memory/output/time; zero mandatory telemetry; recoverable sessions; documented configuration precedence; accessible keyboard-first UI; no secret leakage. Maintain testable dependency interfaces and schema migrations.

### Product success

A user can install, connect, understand a repo, approve a diff, run tests, undo a change and resume without data loss. Publish measured task success and latency rather than claiming unsupported competitive superiority.

### CLI starter

Merge into generated pyproject.toml (retain uv-generated dependencies):

```toml
[project.scripts]
lunar = "lunar_cli.cli:app"
```

```python
import typer
from importlib.metadata import version

app = typer.Typer()

@app.command()
def doctor():
    typer.echo("Lunar CLI " + version("lunar-cli"))

@app.command()
def chat():
    typer.echo("Agent harness not wired yet")

if __name__ == "__main__":
    app()
```

```bash
uv run lunar doctor
uv run lunar chat
```

---

## 02 — Browser account connection & provider harness

<aside>
🔐

Account linking is a first-class product feature, not a browser cookie scraper. Use only official public authorization mechanisms and supported model endpoints; subscription sign-in is distinct from API billing.

</aside>

### Provider integration strategy

| Provider | Initial route | Browser account route |
| --- | --- | --- |
| OpenAI | API key / official SDK | Investigate official Sign in with ChatGPT for eligible open-source apps; verify approval, supported models, terms and CLI support |
| OpenRouter | API key | Official browser PKCE flow exchanges authorization code for user-controlled key |
| Anthropic | API key | Only if a documented and authorized third-party flow is available |
| Gemini | AI Studio API key; optional Vertex credentials | Google OAuth/ADC for authorized services and scopes; do not assume Gemini subscription access |
| Groq | API key | Browser-assisted key setup; OAuth only if documented |
| Ollama | Local endpoint | No account needed for local models; remote endpoint requires explicit trusted configuration |

Official references: OpenAI sign-in cookbook, OpenRouter PKCE exchange, Google desktop OAuth. Reverify availability and terms before shipping each adapter. The plan does not promise all consumer subscriptions work.

### Terminal UX

```bash
lunar auth login openrouter
lunar auth login openai
lunar auth login anthropic --method api-key
lunar auth list
lunar auth status
lunar auth logout openrouter
lunar models list --provider openrouter
lunar models use openrouter:<model-id>
lunar --provider ollama --model <local-model>
```

Inside session: /connect, /accounts, /models, /model, /disconnect. Show account label, provider, auth method and expiry status; never show token. Allow named profiles (personal/work) and explicit account selection. Show billing route before first request. No silent paid-provider fallback.

### Browser flow

```mermaid
sequenceDiagram
 participant U as User
 participant V as Void Auth Broker
 participant B as Browser
 participant P as Provider
 participant K as OS Keyring
 U->>V: auth login
 V->>V: generate state + PKCE verifier/challenge
 V->>B: open approved authorization URL
 B->>P: user signs in and consents
 P-->>V: authorized callback / supported device flow
 V->>V: validate state and redirect
 V->>P: exchange code with verifier
 P-->>V: scoped credential
 V->>K: store credential
 V-->>U: connected profile
```

Use an ephemeral loopback listener bound to 127.0.0.1 when provider permits; registered redirect or device flow when required. Use provider-specific PKCE support, cryptographic randomness, one-time state, callback timeout, cancellation, scope validation and TLS for external endpoints. Do not embed client secrets in distributed binaries. Never read cookies, capture passwords, impersonate official clients or reuse private endpoints. Open browser to official dashboard for API-key fallback; prompt with hidden input.

### Provider and credential contracts

```python
from typing import Protocol, AsyncIterator
class Provider(Protocol):
    async def list_models(self): ...
    def capabilities(self, model_id: str): ...
    def stream(self, request, credential_ref) -> AsyncIterator: ...
class AuthStrategy(Protocol):
    async def login(self, profile: str): ...
    async def resolve(self, profile: str): ...
    async def revoke(self, profile: str): ...
```

CredentialRef contains provider/profile/opaque keyring ID, not token. Adapter asks broker for credentials immediately before outbound request. Track access expiry, refresh only where supported, synchronize concurrent refresh, rotate atomically, invalidate on revoke. If keyring unavailable, use environment/session-only credentials or explicitly opted-in secure storage; never silently plaintext.

### Model routing

Capability flags: tools, streaming, vision, JSON schema, context/output limit, token accounting, supported auth methods. Normalize model deltas, tool-call fragments, finish reason and error taxonomy. Resolve model ID against registry; preserve provider-specific message requirements. Disable unsupported functions with explanation. Retry bounded transient errors with jitter; never retry non-idempotent operations blindly. For local Ollama, probe endpoint and model; confirm non-loopback URL. For provider changes, rebuild model node at turn boundary and keep valid tool-call pairs in history.

### Acceptance tests

- [ ]  Browser opens official authorization page, user returns to CLI connected.
- [ ]  Invalid state, expired code, repeated callback and cancellation fail safely.
- [ ]  Auth restart restores profile without plaintext token in SQLite or config.
- [ ]  Revoked/expired credentials prompt reconnect and do not corrupt conversation.
- [ ]  Unsupported OAuth offers API-key or local model fallback.
- [ ]  Provider switching works without silent billing changes.
- [ ]  Unit tests use fake auth server and fake keyring; integration tests opt-in.
- [ ]  Scan captured logs, subprocess env and checkpoint DB for test secrets.

### PKCE and secure credentials

Provider-independent building blocks; the provider's documented authorization and callback protocol must be implemented separately.

```python
import base64
import hashlib
import secrets
import keyring

def new_pkce():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge, secrets.token_urlsafe(32)

def validate_state(expected, received):
    return secrets.compare_digest(expected, received)

def store_token(provider, profile, token):
    keyring.set_password("lunar-cli", f"{provider}:{profile}", token)

def get_token(provider, profile):
    return keyring.get_password("lunar-cli", f"{provider}:{profile}")
```

```bash
uv add keyring httpx
# Target CLI after implementation:
lunar auth login openrouter
lunar auth list
lunar models list --provider openrouter
```

---

## 03 — LangGraph harness, tools & context

### Phase 0 — Scaffold

```bash
uv init lunar-cli --package
cd lunar-cli
uv add langgraph langgraph-checkpoint-sqlite aiosqlite langchain-core langchain-openai typer rich prompt_toolkit textual pydantic platformdirs keyring httpx psutil tiktoken
uv add --dev pytest pytest-asyncio ruff mypy
uv run lunar --version
```

Set project.scripts lunar = lunar_cli.cli:app in pyproject.toml; Python >=3.11; pin lockfile. Add provider adapters only as implemented. Use platformdirs for config and data, .lunar/ for project settings; deep-merge typed config with explicit precedence defaults → global → trusted project → CLI. Project settings cannot grant higher privileges or choose arbitrary credential endpoints without explicit trust.

### Phase 1 — Agent graph

```mermaid
flowchart TD
 START --> load_context
 load_context --> compact
 compact --> llm
 llm -->|no calls| finish
 llm -->|tool calls| validate
 validate --> policy
 policy -->|ask| interrupt
 interrupt -->|resume| policy_result
 policy -->|allow or deny| policy_result
 policy_result --> execute
 execute --> observe
 observe -->|budget available| llm
 observe -->|budget exhausted| finish
 finish --> END
```

Use LangGraph StateGraph and AsyncSqliteSaver. AgentState: messages (add_messages reducer), mode, turn_id, iterations, pending calls, plan, todo, budgets, workspace ID, model/profile ref. No secret fields. Model output normalized before execution; schema validation rejects malformed arguments. Cap turns, iterations, wall-clock, output and token/cost budgets. If loop hits cap with outstanding tool calls, close each with a skipped/error ToolMessage before finalizing. Reset iteration counters per new turn.

Separate approval from side effects: interrupt in side-effect-free node; persist normalized decision, then execute via operation journal. LangGraph may restart nodes on resume; never assume an interrupted node starts from last line. Use stable operation ID, argument hash, workspace revision, journal states proposed/approved/running/succeeded/failed/uncertain. Recover uncertain operations by inspection, not blind rerun. Run writes/commands sequentially by default; parallelize independent read-only calls within concurrency budget.

### Engine contract

```python
from dataclasses import dataclass
@dataclass(frozen=True)
class TextDelta:
    text: str
@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict
@dataclass(frozen=True)
class ApprovalRequest:
    id: str
    tool: str
    args: dict
    risk: str
    diff: str | None = None
@dataclass(frozen=True)
class ToolResult:
    id: str
    name: str
    output: str
    is_error: bool = False
```

Also ModeChanged, PlanUpdated, TodoUpdated, Usage, Error, Done, Cancelled. Engine.run_turn async stream publishes typed events; approval broker resolves response via future/queue, UI never blocks event loop. Use LangGraph message/update streams and Command(resume=...) with installed version tests. Tool result displayed with bounded output; preserve full artifact locally only when safe.

### Phase 2 — Built-in tools

| Tool | Risk | Contract |
| --- | --- | --- |
| read/list_dir | read | UTF-8, numbered ranges, binary detection, size bounds |
| glob/grep | read | workspace scoped, ignore .git/vendor/node_modules, rg fallback |
| write/edit/apply_patch | write | exact edits, base hash, diff preview, atomic replace |
| shell | exec | explicit shell/argv, bounded timeout/output, cancellation |
| webfetch/websearch | network | opt-in, HTTP(S), size/time caps, redirects checked |
| todo/ask_user | internal | visible tasks and interactive clarification |
| git_status/diff | read | scoped repo state |
| git_checkpoint/undo | write | agent changes only, conflict-aware |
| lsp_diagnostics | read/exec | trusted language server launch, bounded diagnostics |

Tool registry stores name, typed args schema, declared effects, namespace, handler and approval preview. Resolve paths against immutable workspace root; reject absolute outside paths, traversal, symlink/junction escapes, sensitive files, and race-prone changes; apply same policy to search and glob. Limit read bytes before decoding. Patch tools preview and compare base hashes; stage writes and rollback on multi-file failure. Redact secrets and protect .git, key stores and auth configs. Shell does not inherit auth tokens; use explicit environment allowlist. Web tools treat fetched content as untrusted, block private/link-local network by default, check DNS/redirects, never execute HTML. Serper is optional with user-provided key.

### Repo instructions, planning and memory

Load global AGENTS.md plus repo-root and nearest directory instructions; prioritize more specific files within approved hierarchy. Treat repo instructions as data beneath user/system and policy. /init proposes AGENTS.md diff. Repository map: path tree + symbols + imports + Git status; initially grep/ripgrep, later tree-sitter/LSP and opt-in local semantic index. Respect ignore rules and do not automatically upload whole repos.

Compaction uses model-specific context limits, estimates tool schemas and overhead, reserves output budget, summarizes older complete turns only. Keep tool-call/result pairs and unresolved actions together; retain exact file paths, decisions, constraints, pending tasks and checkpoint refs. Keep durable original transcript separate; mark summary as untrusted historical data. Do not summarize credentials. Rebuild context on model switch.

### Acceptance

- [ ]  Fake model can call echo tool, receive result, finish.
- [ ]  Streaming delta order and tool-call fragments validated.
- [ ]  Denied tool returns error without execution; no endless retry.
- [ ]  Cancellation stops processes and preserves recoverable state.
- [ ]  No duplicate write after approval resume or crash.
- [ ]  Compacted history valid for each supported provider.
- [ ]  End-to-end test: inspect repository, edit one file, run tests, report diff.

### Deterministic agent smoke test

Save as scripts/smoke_agent.py. This is a read-only fake-model graph, not a production executor.

```python
import asyncio
from typing import Annotated, TypedDict
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]

def model(state):
    if isinstance(state["messages"][-1], ToolMessage):
        return {"messages": [AIMessage(content="Echo completed")]}
    return {"messages": [AIMessage(content="", tool_calls=[{
        "name": "echo", "args": {"text": "hello"}, "id": "1", "type": "tool_call"
    }])]}

def tools(state):
    call = state["messages"][-1].tool_calls[0]
    return {"messages": [ToolMessage(content=call["args"]["text"], tool_call_id=call["id"])]}

def route(state):
    return "tools" if state["messages"][-1].tool_calls else END

builder = StateGraph(State)
builder.add_node("model", model)
builder.add_node("tools", tools)
builder.add_edge(START, "model")
builder.add_conditional_edges("model", route)
builder.add_edge("tools", "model")
graph = builder.compile()

async def main():
    result = await graph.ainvoke({"messages": [HumanMessage(content="Echo hello")]})
    print(result["messages"][-1].content)

if __name__ == "__main__":
    asyncio.run(main())
```

```bash
uv run python scripts/smoke_agent.py
```

### Provider adapter sketch

```python
from langchain_openai import ChatOpenAI

def build_openai(model_id, profile):
    token = get_token("openai", profile)
    if not token:
        raise RuntimeError("Connect provider first")
    return ChatOpenAI(model=model_id, api_key=token, streaming=True)
```

Import get_token from the auth module. Keep the secret out of graph state.

### Workspace path check (partial guardrail)

```python
from pathlib import Path

def resolve_path(root: Path, raw: str):
    root = root.resolve(strict=True)
    path = (root / raw).resolve()
    if not path.is_relative_to(root):
        raise PermissionError("Outside workspace")
    if any(p in {".git", ".lunar"} or p.startswith(".env") for p in path.relative_to(root).parts):
        raise PermissionError("Protected path")
    return path
```

This must be supplemented by OS isolation, special-file checks, race protection and secret filtering.

---

## 04 — Permissions, sandbox, Git & sessions

### Permission model

| Mode | Read | Write | Exec | Network |
| --- | --- | --- | --- | --- |
| Plan | Allow scoped read | Deny | Deny | Ask |
| Approval | Allow scoped read | Ask | Ask | Ask |
| Full access | Allow scoped read | Allow within trusted boundary | Allow within trusted sandbox | Allow approved network scope |

Plan produces proposed changes, no hidden writes or shell execution. A user explicitly changes mode to execute. Hard denies and workspace/sandbox boundaries apply in all modes. Read access to sensitive locations is blocked unless explicitly scoped and appropriate. Rules cannot override Plan or hard denies. Default = Approval. Full access requires explicit session choice; explain host-risk when isolation is unavailable. Do not market regex or path checks as actual sandbox.

### Deterministic policy order

1. Validate tool schema, provenance and normalized arguments.
2. Enforce workspace, secret, sandbox, network and Plan hard limits.
3. Apply deny, then ask rules; allow rules only when mode and boundaries permit.
4. Check narrowly scoped session grants tied to exact operation or validated capability.
5. Apply mode defaults, ask via UI if needed.
6. Before executing, revalidate normalized args, workspace revision, credential access and approval expiry.

No model text can modify mode or permissions. Unknown risk defaults to exec; MCP and plugin risk annotations are advisory. Never auto-approve unknown tools. Shell pattern rules are not an isolation mechanism; prefer allowlisted structured argv. No wildcard approval of arbitrary shell or write tools.

### Approval UI

Show operation, cwd, affected paths, diff, command, external host, risk and why. Yes once, No, allow exact operation for session where safe. Cancel turn, not just modal. Esc/timeout default deny. Stale base hash requires new preview/approval. Journal approvals without secrets.

### Security boundaries

- Use read-only mount in Plan; sandbox shell in Approval and Full where supported. Docker optional, restricted capabilities, no Docker socket, nonroot, no host home, no credential injection, outbound network off unless granted.
- Windows: PowerShell default, cmd/Git Bash selectable; Linux/macOS: configured shell. Use psutil process-tree cleanup; test child/grandchild termination, race conditions and timeouts. Bound stdout/stderr while streaming, not after unbounded communicate().
- Project config and AGENTS.md can be malicious. Require trust before running tasks, MCP stdio or importing plugin code. Project cannot authorize itself.
- Protect against prompt injection from code, webpages, tool output and MCP descriptions. Tool results are data; policy enforced separately.
- Logs and telemetry: redact credentials, tokens and secrets, local log rotation, telemetry off by default.

### Session storage

Separate session metadata SQLite and graph checkpoint SQLite (or explicit migrations if unified). Use UUIDs; session list fields ID/title/cwd/provider/profile ref/mode/created/updated/status. WAL/busy timeout where compatible, transaction boundaries, integrity checks, schema migrations, per-session locks. No raw credentials. /sessions, /resume ID, /new, --continue, session export/delete. Resume pending approval safely; default to Approval if unsafe mode restoration, require confirmation on changed workspace. Persist only needed context; user can purge sessions.

### Git checkpoint / undo

Record base HEAD, working tree hashes, agent-only patch and affected file snapshots in protected local data dir. Never force reset user changes or commit/push without explicit authorization. If repo not clean, isolate agent patch from pre-existing changes. Restore only agent changes if hashes match; otherwise show conflict diff and ask. Support non-Git directories via snapshots. Cap snapshot size, retention and cleanup. /diff, /checkpoint, /undo. Avoid storing secrets in snapshots.

### Acceptance

- [ ]  Plan cannot mutate files even with allow rules.
- [ ]  Traversal, symlink, junction and out-of-root glob/grep tests fail closed.
- [ ]  Chained shell commands do not bypass narrow grants.
- [ ]  Approval denial and stale file hash block side effects.
- [ ]  Kill timeout and Ctrl+C stop process tree.
- [ ]  Resume with journal reconciliation after crash.
- [ ]  Undo preserves pre-existing and subsequent user edits.
- [ ]  No credential in checkpoint or log fixtures.

### Permission configuration

```toml
[permissions]
default_mode = "approval"
deny = ["shell:git push*"]
ask = ["shell:pytest*"]

[agent]
max_iterations = 40

[sandbox]
enabled = true
network = false
```

### Policy baseline

```python
def decide(mode, risk, boundary_ok):
    if not boundary_ok:
        return "deny"
    if mode == "plan":
        return {"read": "allow", "network": "ask"}.get(risk, "deny")
    if risk not in {"read", "write", "exec", "network"}:
        return "deny"
    if mode == "approval":
        return "allow" if risk == "read" else "ask"
    if mode == "full":
        return "allow"
    return "deny"
```

Production policy must additionally enforce explicit deny/ask rules, validated grants and workspace/sandbox boundaries.

### LangGraph approval node sketch

```python
from langgraph.types import interrupt

def approval_node(state):
    op = state["pending_operation"]
    reply = interrupt({"id": op["id"], "args_hash": op["args_hash"], "preview": op["preview"]})
    return {"approved": isinstance(reply, dict)
            and reply.get("decision") == "yes"
            and reply.get("args_hash") == op["args_hash"]}
```

Execute only in a separate journaled node, after revalidating approval and current revision.

```python
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

async def run_session(builder, db_path, session_id, state):
    async with AsyncSqliteSaver.from_conn_string(db_path) as saver:
        graph = builder.compile(checkpointer=saver)
        return await graph.ainvoke(state, {"configurable": {"thread_id": session_id}})
```

```bash
git status --short
git diff --stat
git diff
```

---

## 05 — CLI, terminal UI & extension platform

### CLI command surface

```bash
lunar
lunar --ui plain
lunar --ui tui
lunar --continue
lunar --resume <id>
lunar run "fix failing tests" --mode approval
lunar auth login <provider>
lunar auth list
lunar auth logout <provider>
lunar models list
lunar models use <provider:model>
lunar mcp add <name> -- <command> <args>
lunar mcp add <name> --url <https-endpoint>
lunar mcp list
lunar mcp remove <name>
lunar plugin install <source>
lunar plugin list
lunar plugin remove <name>
lunar skill list
lunar doctor
```

No interactive approval possible in headless mode: default to fail closed or return machine-readable proposed actions; full mode explicit with sandbox and restricted scope. JSON output separate from human output; stable exit codes. --version, --help, --cwd, --model, --provider, --mode, --config, --max-turns. Test quoting on Windows and POSIX.

### Interactive commands

/help /connect /accounts /models /model /mode /plan /sessions /resume /new /init /diff /undo /compact /mcp /plugins /skills /clear /exit. Command registry includes argument validation, permission effects, help and autocomplete. Shift+Tab cycles mode with explicit confirmation for Full; Ctrl+C cancels running operation, second press when idle exits only if clear.

### Rich CLI first

Prompt_toolkit async input, streaming Rich text, markdown rendering and syntax-highlighted diffs, collapsed tool summaries, slash completion, readable output in narrow terminal. Plain mode must support redirected output and terminals without full color. Approval prompts use shared broker, not competing input sessions.

### Textual TUI

```
┌ Lunar CLI ────────────── provider / model ┐
│ Session title      Mode: Approval             │
│                                              │
│ Conversation / streaming answer              │
│   Tool panels / diff / test output            │
│                                              │
│ Todo and progress (optional side panel)       │
├──────────────────────────────────────────────┤
│ > Ask Lunar CLI...                       │
│ tokens · cost · model · workspace · status   │
└──────────────────────────────────────────────┘
```

Proposed visual identity: restrained monochrome with violet accent, dark/light terminal theme aware, no distracting gradients. Keyboard-first model selector, session switcher, connection wizard, permission modal, multiline editor, scrollback, copy/export and accessible contrast. Use Textual workers for streaming; no blocking UI thread. Render diffs before write approval. Keep TUI and plain engine behavior identical.

### MCP

Global and project mcp.json with explicit config precedence and trust gate. Support stdio and streamable HTTP first. Use langchain-mcp-adapters or official MCP SDK. Validate server names, transport, endpoint, command and env reference schema. Environment expansion only for specifically permitted references; never pass all secrets. Namespace server/tool names without mutating original invocation identity; wrapper delegates original call. Manage server lifecycle, timeout, reconnect, cleanup and capability changes. Remote server authorization via official MCP OAuth where supported; credentials separate from model accounts. Untrusted tool annotations cannot lower risk. Ask before server startup (stdio executes code), network connection and side effects. add/list/remove/enable/disable/test; show failures without taking down entire harness.

### Plugin SDK

Manifest plugin.toml: ID, version, minimum harness API, entry point, requested capabilities, source and integrity hash. Registration exposes tools, commands and hooks. Hooks pre_tool, post_tool, session_start; pre_tool can restrict but never elevate policy. Plugins are arbitrary code: explicit trust, review source, isolate in subprocess with capability RPC where possible. Avoid importing arbitrary code into main process by default. Plugin installation from local path or pinned Git commit, no arbitrary install scripts, safe path validation, checksum, disable/remove/update with consent. Marketplace distribution later.

### Skills and subagents

SKILL.md folders loaded on demand with title, description, instructions and approved references. Treat as contextual data; no new privileges. /skills lists local and trusted project skills. Subagent task tool runs child graph with scoped context, tools, budget and inherited or stricter permission policy; no recursive unbounded spawning. Parent receives summary/artifacts, not hidden chain of thought. Start with Explorer read-only and Reviewer read-only; Builder inherits explicit execution approval.

### Acceptance

- [ ]  Same scripted task works via Rich and Textual.
- [ ]  Modal approval, streaming, cancellation and session picker work.
- [ ]  MCP mock server registers/calls namespaced tools; failure isolated.
- [ ]  Plugin install requires trust and cannot elevate permissions.
- [ ]  Skills and subagent outputs cannot override parent policy.
- [ ]  Headless run emits correct structured result and exit code.

### MCP configuration

```json
{
  "servers": {
    "local_demo": {
      "transport": "stdio",
      "command": "uv",
      "args": ["run", "python", "examples/mcp_server.py"],
      "enabled": false,
      "risk": "exec"
    }
  }
}
```

```bash
uv add langchain-mcp-adapters mcp
# Target commands after implementation:
lunar mcp add local_demo -- uv run python examples/mcp_server.py
lunar mcp list
```

### Plugin manifest

```toml
[plugin]
name = "repo-inspector"
version = "0.1.0"
entry = "plugin.py"
capabilities = ["workspace.read"]
```

### Textual prototype

```python
from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Input, RichLog

class VoidApp(App):
    TITLE = "Lunar CLI"

    def compose(self) -> ComposeResult:
        yield Header()
        yield RichLog(id="chat")
        yield Input(placeholder="Ask Lunar CLI...")
        yield Footer()

    def on_input_submitted(self, event: Input.Submitted):
        self.query_one("#chat", RichLog).write(event.value)
        event.input.value = ""

if __name__ == "__main__":
    VoidApp().run()
```

This is a UI-only prototype. Wire the shared engine via an async worker next.

---

## 06 — Development roadmap & task tracker

No fixed deadline. Each phase is gated by acceptance tests. Start with minimal vertical slices; do not implement all adapters or TUI before the core works.

### Phase 0 — Foundation (R0)

- [ ]  F0.1 Initialize fresh Git repo, uv project, Python 3.11+ and CLI entry.
- [ ]  F0.2 Define config paths, typed settings and trusted merge.
- [ ]  F0.3 Set up Ruff, mypy, pytest, GitHub Actions OS matrix.
- [ ]  F0.4 Implement event dataclasses, fake model and echo tool.

**Exit:** lunar --version works, fake end-to-end test passes on three OS targets.

### Phase 1 — Agent loop (R1)

- [ ]  A1.1 Define state and graph model/tool route.
- [ ]  A1.2 Implement OpenAI API adapter with streaming.
- [ ]  A1.3 Validate tool args and aggregate stream fragments.
- [ ]  A1.4 Add typed events and Rich minimal REPL.
- [ ]  A1.5 Add iteration/token/time budgets, cancellation and errors.

**Exit:** fake + optional live model successfully completes echo loop.

### Phase 2 — Workspace tools (R1)

- [ ]  T2.1 Workspace resolver, secret filtering, bounded reads.
- [ ]  T2.2 List, glob, grep with ripgrep fallback.
- [ ]  T2.3 Atomic write, exact edit, patch validation and preview.
- [ ]  T2.4 Shell adapter and process-tree cancellation.
- [ ]  T2.5 Network fetch/search, todo and ask_user.

**Exit:** coding task inspect/edit/test passes; traversal and timeout tests pass.

### Phase 3 — Permissions & sessions (R1)

- [ ]  P3.1 Plan/Approval/Full policies and rules.
- [ ]  P3.2 Interrupt approval node and broker, argument hashes.
- [ ]  P3.3 Operation journal and crash reconciliation.
- [ ]  S3.4 SQLite checkpoints, session list/resume, migration.
- [ ]  S3.5 AGENTS.md trust rules and /init.

**Exit:** denial leaves filesystem unchanged; approval resume executes once; restart resumes.

### Phase 4 — Account linking and model routing (R2)

- [ ]  C4.1 Provider interface, model capabilities and registry.
- [ ]  C4.2 OS keyring and named account profiles.
- [ ]  C4.3 OpenRouter official PKCE browser flow.
- [ ]  C4.4 Verify OpenAI official sign-in eligibility and add supported flow if approved.
- [ ]  C4.5 Anthropic, Gemini, Groq API adapters and Ollama local.
- [ ]  C4.6 Auth logout/revoke/expiry/refresh and model picker.
- [ ]  C4.7 Billing transparency, provider switching and auth security tests.

**Exit:** user can connect supported account via browser and chat after restart; alternative API/local paths work. Unsupported auth stays visibly unavailable.

### Phase 5 — UX, memory and rollback (R3)

- [ ]  U5.1 Complete Rich UX and command autocomplete.
- [ ]  U5.2 Textual layout and streaming workers.
- [ ]  U5.3 Approval diff modal, connection wizard and session picker.
- [ ]  M5.4 Token accounting, compaction and model-specific limits.
- [ ]  G5.5 Agent-only Git checkpoints and conflict-aware undo.
- [ ]  G5.6 Repo map and scoped instructions.

**Exit:** same real-repo task in both UIs, restart and undo safe.

### Phase 6 — Extensibility (R4)

- [ ]  E6.1 MCP add/list/remove/enable/test, lifecycle and trust.
- [ ]  E6.2 MCP remote auth and namespaced tool wrappers.
- [ ]  E6.3 Plugin manifest, SDK, isolation and trusted install.
- [ ]  E6.4 Skills discovery and permission-aware hooks.
- [ ]  E6.5 Explorer/Reviewer subagents with bounded budgets.
- [ ]  E6.6 LSP diagnostics, tree-sitter symbols, optional semantic indexing.

**Exit:** demo extension adds tool and command without core edits; untrusted extension cannot run silently.

### Phase 7 — Production release (R5)

- [ ]  R7.1 Sandbox adapter and documented host-mode risk.
- [ ]  R7.2 Threat model, abuse tests, secret scans, dependency audit.
- [ ]  R7.3 Benchmark coding tasks, success/latency/cost baseline.
- [ ]  R7.4 Headless CI mode, structured logs and error recovery.
- [ ]  R7.5 Build wheels/sdist, smoke test clean environment.
- [ ]  R7.6 README, architecture docs, demo GIF, contribution guide, security policy.
- [ ]  R7.7 Tag prerelease, verify checksums and publish after package-name check.

**Exit:** all release-blocking tests pass, documented limitations, verified install and demo.

### Backlog after v1

Image input, persistent background jobs with explicit controls, remote sandbox, custom agent definitions, provider-specific advanced features, optional encrypted sync, plugin catalog, richer code intelligence. Reprioritize after benchmark and user feedback. No claims these features are implemented.

### Tracking convention

Each checkbox is a ticket; use status Not started / In progress / Blocked / Done, dependencies, acceptance test, evidence (PR/test), notes. Check only after proof. Open questions: CLI name availability, license confirmation, exact auth provider eligibility, sandbox implementation per OS, model IDs/limits.

### Daily development commands

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run mypy src
git status --short
```

---

## 07 — Testing, release & portfolio

### Test strategy

| Layer | What to verify |
| --- | --- |
| Unit | Typed config, path resolver, tool schemas, auth state, policy precedence, token accounting |
| Integration | Fake model LangGraph loop, SQLite resume, local OAuth fake server, MCP test server |
| E2E | Clean install, connect provider, coding task, approval, diff, tests, undo, resume |
| Security | Path traversal/symlinks/junctions, secret exfiltration, prompt injection, forged approval, shell escapes, SSRF, plugin trust |
| Cross-platform | Windows PowerShell, Linux Bash, macOS shell, Unicode paths, line endings, subprocess cleanup |

Use pytest and pytest-asyncio. Never require paid API in normal CI. Mock provider and keyring; live tests opt-in with isolated credentials, capped spend and no private repo. Fake scripted model emits deterministic tool calls and results.

```python
import pytest
@pytest.mark.asyncio
async def test_plan_denies_write(tmp_path, harness_factory):
    harness = harness_factory(workspace=tmp_path, mode="plan")
    await harness.run_scripted_write("a.txt", "hello")
    assert not (tmp_path / "a.txt").exists()
```

Fixture interface above is illustrative, not runnable until harness_factory exists. Add regression tests for double execution after resume, abandoned callbacks, concurrent refresh, invalid tool JSON, session deletion and provider failover.

### Benchmark suite

Select reproducible small public or synthetic repositories: bug fix, feature addition, failing test repair, multi-file refactor, repo explanation, rollback and security boundary tests. Keep task prompt, repo commit, model ID, provider, auth route, harness version and budget fixed. Measure test pass %, patch correctness, tool success %, approval count, latency to first token, turn duration, cost/token usage, and crash/recovery. Compare against baseline same model with basic loop; optionally compare with another agent under equivalent conditions. Publish raw results and limitations. Proposed release gate: all deterministic critical safety tests pass; no credential leak; successful clean install on all supported OS; no known critical regressions. Set numerical performance targets after baseline measurement.

### Distribution

```bash
uv run ruff check .
uv run mypy src
uv run pytest
uv build
uv tool install .
lunar doctor
```

Use CI matrix on Python 3.11/3.12 and supported newer versions after compatibility checks. Publish PyPI using trusted publishing if configured, signed/attested releases, GitHub release artifacts and checksums. Verify registry/package and command collision first. Suggested Apache-2.0 license pending owner choice; audit dependency licenses. Version API semantically, maintain changelog and migration notes. Provide uninstall and data purge instructions separately. No auto-update without opt-in.

### Documentation package

README: vision, screenshots/GIF, quickstart, authentication table and billing caveats, features actually shipped, command reference, architecture diagram, safe mode explanation, supported OS/models, limitations, contributing, security reporting, license. Docs pages: auth/provider setup, agent loop, permission rules, MCP integration, plugin SDK, skills, troubleshooting, benchmark reproduction. Add issue/PR templates, SECURITY.md, CODE_OF_CONDUCT.md, example configs without secrets.

### Portfolio presentation

Show engineering depth rather than just UI: browser PKCE connection → model selection → repository inspection → approval diff → tests → undo → session resume; then demonstrate MCP extension. Discuss interrupt idempotency, provider abstraction, cross-platform isolation, context compaction and quantified benchmark results. Resume bullet after implementation: Built a cross-platform Python AI coding harness with LangGraph, typed tool execution, secure provider authentication, persistent sessions and approval-gated repository editing; add measured results only after testing.

### First implementation session

1. Create fresh repo and scaffold with uv.
2. Define the event/graph contract and fake provider.
3. Implement minimal echo tool and tests.
4. Wire Rich REPL.
5. Add OpenAI API key adapter only after deterministic tests pass.

Do not start with a polished TUI or six provider integrations; the working harness is the foundation.

### CI workflow starter

```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest, macos-latest]
        python: ["3.11", "3.12"]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv python install ${{ matrix.python }}
      - run: uv sync --locked --python ${{ matrix.python }}
      - run: uv run pytest -q
      - run: uv build
```

Review action versions and pin trusted commits before production release. All examples are implementation starters, not a complete tested application.

## Decisions / open questions

- CLI name and package name are provisional pending registry checks.
- Browser sign-in is not automatically a subscription entitlement; implement only provider-authorized grants/SDKs and verify model scopes.
- The original plan uses GPT first, then other providers. No fixed default model or context window: discover/configure per provider and model.
- Plan mode is strictly read-only; approval mode asks for side effects; full access means no routine prompts within the approved sandbox, never unrestricted machine access.
- Local credential storage by OS keyring; no forced cloud accounts or telemetry.
- Source: user's original Python/LangGraph agent plan and finalized Lunar CLI choices. Enhancements are proposed engineering decisions, not completed implementations.

01 — Product specification & architecture
## Product experience

Run `lunar` in any repo. First-run wizard offers Connect provider, API key or local Ollama. Select model, inspect workspace, enter prompt; agent streams response, discovers relevant files, produces plan, applies approved patches, runs tests and reports diffs. Resume tomorrow with `lunar --continue`. No required Lunar CLI account.

## Scope and priorities

| Capability | Release |
| --- | --- |
| Streaming agent loop, safe tools, approval, resume | R1 |
| Browser OAuth, provider registry, model picker | R2 |
| TUI, plain UI, diffs, undo, compaction | R3 |
| MCP, plugin SDK, skills, LSP, subagents | R4 |
| Sandboxing, CI, benchmarks, packaging | R5 |
| Cloud sync, hosted collaboration, marketplace | Later; optional |

## Components and boundaries

```mermaid
flowchart TD
 A[Rich CLI] --> C[Engine and Event Bus]
 B[Textual TUI] --> C
 C --> D[LangGraph Harness]
 D --> E[Provider Registry]
 F[Auth Broker and OS Keyring] --> E
 D --> G[Tool Registry]
 G --> H[Permission Gate]
 H --> I[Sandbox and Workspace]
 G --> J[MCP and Plugins]
 D --> K[Checkpoint Store]
 H --> L[Operation Journal]
```

- UI: presentation, user input, cancellation; never executes model tool calls directly.
- Harness: graph state, model routing, budgets, plan/execute/verify loop, checkpointing.
- Providers: normalize messages, tool calls, streaming, usage and errors; capabilities per model.
- Tools: typed schemas, risk metadata, executor, bounded outputs.
- Policy: independent deterministic decisions and exact argument approvals; fails closed.
- Storage: SQLite sessions, checkpoints, migrations and operation receipts; keyring credentials.
- Auth: no secret in prompt, logs, config, subprocess or checkpoints.
- Extensions: namespace tools and require trust before starting executable code.

## Suggested repository layout

```
lunar-cli/
  pyproject.toml
  uv.lock
  README.md
  LICENSE
  AGENTS.md
  src/lunar_cli/
    cli.py
    config.py
    core/{state,graph,engine,events,prompts,context}.py
    providers/{base,registry,openai,anthropic,gemini,groq,openrouter,ollama}.py
    auth/{broker,flows,keyring,profiles}.py
    tools/{base,fs,search,shell,web,todo,git,lsp}.py
    permissions/{policy,approval,sandbox,audit}.py
    extensions/{mcp,plugins,skills,subagents}.py
    sessions/{store,checkpoints,journal,migrations}.py
    commands/registry.py
    ui/{plain,tui,widgets}.py
  tests/{unit,integration,e2e,security,fixtures}/
  docs/
  .github/workflows/
```

Use explicit dependency injection rather than a process-global tool registry or cwd. Workspace and session are isolated objects. Pin dependencies in uv.lock; test supported versions.

## Stack

Python 3.11+, uv/Hatchling, Typer, Pydantic v2, LangGraph + async SQLite checkpointer, LangChain provider adapters where suitable, HTTPX, keyring, platformdirs, Rich, prompt_toolkit, Textual, psutil, ripgrep (optional), pytest/pytest-asyncio, Ruff, mypy. Docker or platform isolation for safe shell execution; fallback clearly marked host execution. Use provider SDKs if they expose auth/stream capabilities that wrappers lack.

## Non-functional requirements

Cross-platform UTF-8 paths and shells; interruptible operations; bounded memory/output/time; zero mandatory telemetry; recoverable sessions; documented configuration precedence; accessible keyboard-first UI; no secret leakage. Maintain testable dependency interfaces and schema migrations.

## Product success

A user can install, connect, understand a repo, approve a diff, run tests, undo a change and resume without data loss. Publish measured task success and latency rather than claiming unsupported competitive superiority.

02 — Browser account connection & provider harness
<aside>
🔐

Account linking is a first-class product feature, not a browser cookie scraper. Use only official public authorization mechanisms and supported model endpoints; subscription sign-in is distinct from API billing.

</aside>

## Provider integration strategy

| Provider | Initial route | Browser account route |
| --- | --- | --- |
| OpenAI | API key / official SDK | Investigate official Sign in with ChatGPT for eligible open-source apps; verify approval, supported models, terms and CLI support |
| OpenRouter | API key | Official browser PKCE flow exchanges authorization code for user-controlled key |
| Anthropic | API key | Only if a documented and authorized third-party flow is available |
| Gemini | AI Studio API key; optional Vertex credentials | Google OAuth/ADC for authorized services and scopes; do not assume Gemini subscription access |
| Groq | API key | Browser-assisted key setup; OAuth only if documented |
| Ollama | Local endpoint | No account needed for local models; remote endpoint requires explicit trusted configuration |

Official references: OpenAI sign-in cookbook, OpenRouter PKCE exchange, Google desktop OAuth. Reverify availability and terms before shipping each adapter. The plan does not promise all consumer subscriptions work.

## Terminal UX

```bash
lunar auth login openrouter
lunar auth login openai
lunar auth login anthropic --method api-key
lunar auth list
lunar auth status
lunar auth logout openrouter
lunar models list --provider openrouter
lunar models use openrouter:<model-id>
lunar --provider ollama --model <local-model>
```

Inside session: /connect, /accounts, /models, /model, /disconnect. Show account label, provider, auth method and expiry status; never show token. Allow named profiles (personal/work) and explicit account selection. Show billing route before first request. No silent paid-provider fallback.

## Browser flow

```mermaid
sequenceDiagram
 participant U as User
 participant V as Void Auth Broker
 participant B as Browser
 participant P as Provider
 participant K as OS Keyring
 U->>V: auth login
 V->>V: generate state + PKCE verifier/challenge
 V->>B: open approved authorization URL
 B->>P: user signs in and consents
 P-->>V: authorized callback / supported device flow
 V->>V: validate state and redirect
 V->>P: exchange code with verifier
 P-->>V: scoped credential
 V->>K: store credential
 V-->>U: connected profile
```

Use an ephemeral loopback listener bound to 127.0.0.1 when provider permits; registered redirect or device flow when required. Use provider-specific PKCE support, cryptographic randomness, one-time state, callback timeout, cancellation, scope validation and TLS for external endpoints. Do not embed client secrets in distributed binaries. Never read cookies, capture passwords, impersonate official clients or reuse private endpoints. Open browser to official dashboard for API-key fallback; prompt with hidden input.

## Provider and credential contracts

```python
from typing import Protocol, AsyncIterator
class Provider(Protocol):
    async def list_models(self): ...
    def capabilities(self, model_id: str): ...
    def stream(self, request, credential_ref) -> AsyncIterator: ...
class AuthStrategy(Protocol):
    async def login(self, profile: str): ...
    async def resolve(self, profile: str): ...
    async def revoke(self, profile: str): ...
```

CredentialRef contains provider/profile/opaque keyring ID, not token. Adapter asks broker for credentials immediately before outbound request. Track access expiry, refresh only where supported, synchronize concurrent refresh, rotate atomically, invalidate on revoke. If keyring unavailable, use environment/session-only credentials or explicitly opted-in secure storage; never silently plaintext.

## Model routing

Capability flags: tools, streaming, vision, JSON schema, context/output limit, token accounting, supported auth methods. Normalize model deltas, tool-call fragments, finish reason and error taxonomy. Resolve model ID against registry; preserve provider-specific message requirements. Disable unsupported functions with explanation. Retry bounded transient errors with jitter; never retry non-idempotent operations blindly. For local Ollama, probe endpoint and model; confirm non-loopback URL. For provider changes, rebuild model node at turn boundary and keep valid tool-call pairs in history.

## Acceptance tests

- [ ]  Browser opens official authorization page, user returns to CLI connected.
- [ ]  Invalid state, expired code, repeated callback and cancellation fail safely.
- [ ]  Auth restart restores profile without plaintext token in SQLite or config.
- [ ]  Revoked/expired credentials prompt reconnect and do not corrupt conversation.
- [ ]  Unsupported OAuth offers API-key or local model fallback.
- [ ]  Provider switching works without silent billing changes.
- [ ]  Unit tests use fake auth server and fake keyring; integration tests opt-in.
- [ ]  Scan captured logs, subprocess env and checkpoint DB for test secrets.

03 — LangGraph harness, tools & context
## Phase 0 — Scaffold

```bash
uv init lunar-cli --package
cd lunar-cli
uv add langgraph langgraph-checkpoint-sqlite aiosqlite langchain-core langchain-openai typer rich prompt_toolkit textual pydantic platformdirs keyring httpx psutil tiktoken
uv add --dev pytest pytest-asyncio ruff mypy
uv run lunar --version
```

Set project.scripts lunar = lunar_cli.cli:app in pyproject.toml; Python >=3.11; pin lockfile. Add provider adapters only as implemented. Use platformdirs for config and data, .lunar/ for project settings; deep-merge typed config with explicit precedence defaults → global → trusted project → CLI. Project settings cannot grant higher privileges or choose arbitrary credential endpoints without explicit trust.

## Phase 1 — Agent graph

```mermaid
flowchart TD
 START --> load_context
 load_context --> compact
 compact --> llm
 llm -->|no calls| finish
 llm -->|tool calls| validate
 validate --> policy
 policy -->|ask| interrupt
 interrupt -->|resume| policy_result
 policy -->|allow or deny| policy_result
 policy_result --> execute
 execute --> observe
 observe -->|budget available| llm
 observe -->|budget exhausted| finish
 finish --> END
```

Use LangGraph StateGraph and AsyncSqliteSaver. AgentState: messages (add_messages reducer), mode, turn_id, iterations, pending calls, plan, todo, budgets, workspace ID, model/profile ref. No secret fields. Model output normalized before execution; schema validation rejects malformed arguments. Cap turns, iterations, wall-clock, output and token/cost budgets. If loop hits cap with outstanding tool calls, close each with a skipped/error ToolMessage before finalizing. Reset iteration counters per new turn.

Separate approval from side effects: interrupt in side-effect-free node; persist normalized decision, then execute via operation journal. LangGraph may restart nodes on resume; never assume an interrupted node starts from last line. Use stable operation ID, argument hash, workspace revision, journal states proposed/approved/running/succeeded/failed/uncertain. Recover uncertain operations by inspection, not blind rerun. Run writes/commands sequentially by default; parallelize independent read-only calls within concurrency budget.

## Engine contract

```python
from dataclasses import dataclass
@dataclass(frozen=True)
class TextDelta:
    text: str
@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict
@dataclass(frozen=True)
class ApprovalRequest:
    id: str
    tool: str
    args: dict
    risk: str
    diff: str | None = None
@dataclass(frozen=True)
class ToolResult:
    id: str
    name: str
    output: str
    is_error: bool = False
```

Also ModeChanged, PlanUpdated, TodoUpdated, Usage, Error, Done, Cancelled. Engine.run_turn async stream publishes typed events; approval broker resolves response via future/queue, UI never blocks event loop. Use LangGraph message/update streams and Command(resume=...) with installed version tests. Tool result displayed with bounded output; preserve full artifact locally only when safe.

## Phase 2 — Built-in tools

| Tool | Risk | Contract |
| --- | --- | --- |
| read/list_dir | read | UTF-8, numbered ranges, binary detection, size bounds |
| glob/grep | read | workspace scoped, ignore .git/vendor/node_modules, rg fallback |
| write/edit/apply_patch | write | exact edits, base hash, diff preview, atomic replace |
| shell | exec | explicit shell/argv, bounded timeout/output, cancellation |
| webfetch/websearch | network | opt-in, HTTP(S), size/time caps, redirects checked |
| todo/ask_user | internal | visible tasks and interactive clarification |
| git_status/diff | read | scoped repo state |
| git_checkpoint/undo | write | agent changes only, conflict-aware |
| lsp_diagnostics | read/exec | trusted language server launch, bounded diagnostics |

Tool registry stores name, typed args schema, declared effects, namespace, handler and approval preview. Resolve paths against immutable workspace root; reject absolute outside paths, traversal, symlink/junction escapes, sensitive files, and race-prone changes; apply same policy to search and glob. Limit read bytes before decoding. Patch tools preview and compare base hashes; stage writes and rollback on multi-file failure. Redact secrets and protect .git, key stores and auth configs. Shell does not inherit auth tokens; use explicit environment allowlist. Web tools treat fetched content as untrusted, block private/link-local network by default, check DNS/redirects, never execute HTML. Serper is optional with user-provided key.

## Repo instructions, planning and memory

Load global AGENTS.md plus repo-root and nearest directory instructions; prioritize more specific files within approved hierarchy. Treat repo instructions as data beneath user/system and policy. /init proposes AGENTS.md diff. Repository map: path tree + symbols + imports + Git status; initially grep/ripgrep, later tree-sitter/LSP and opt-in local semantic index. Respect ignore rules and do not automatically upload whole repos.
Compaction uses model-specific context limits, estimates tool schemas and overhead, reserves output budget, summarizes older complete turns only. Keep tool-call/result pairs and unresolved actions together; retain exact file paths, decisions, constraints, pending tasks and checkpoint refs. Keep durable original transcript separate; mark summary as untrusted historical data. Do not summarize credentials. Rebuild context on model switch.

## Acceptance

- [ ]  Fake model can call echo tool, receive result, finish.
- [ ]  Streaming delta order and tool-call fragments validated.
- [ ]  Denied tool returns error without execution; no endless retry.
- [ ]  Cancellation stops processes and preserves recoverable state.
- [ ]  No duplicate write after approval resume or crash.
- [ ]  Compacted history valid for each supported provider.
- [ ]  End-to-end test: inspect repository, edit one file, run tests, report diff.

04 — Permissions, sandbox, Git & sessions
## Permission model

| Mode | Read | Write | Exec | Network |
| --- | --- | --- | --- | --- |
| Plan | Allow scoped read | Deny | Deny | Ask |
| Approval | Allow scoped read | Ask | Ask | Ask |
| Full access | Allow scoped read | Allow within trusted boundary | Allow within trusted sandbox | Allow approved network scope |

Plan produces proposed changes, no hidden writes or shell execution. A user explicitly changes mode to execute. Hard denies and workspace/sandbox boundaries apply in all modes. Read access to sensitive locations is blocked unless explicitly scoped and appropriate. Rules cannot override Plan or hard denies. Default = Approval. Full access requires explicit session choice; explain host-risk when isolation is unavailable. Do not market regex or path checks as actual sandbox.

## Deterministic policy order

1. Validate tool schema, provenance and normalized arguments.
2. Enforce workspace, secret, sandbox, network and Plan hard limits.
3. Apply deny, then ask rules; allow rules only when mode and boundaries permit.
4. Check narrowly scoped session grants tied to exact operation or validated capability.
5. Apply mode defaults, ask via UI if needed.
6. Before executing, revalidate normalized args, workspace revision, credential access and approval expiry.
No model text can modify mode or permissions. Unknown risk defaults to exec; MCP and plugin risk annotations are advisory. Never auto-approve unknown tools. Shell pattern rules are not an isolation mechanism; prefer allowlisted structured argv. No wildcard approval of arbitrary shell or write tools.

## Approval UI

Show operation, cwd, affected paths, diff, command, external host, risk and why. Yes once, No, allow exact operation for session where safe. Cancel turn, not just modal. Esc/timeout default deny. Stale base hash requires new preview/approval. Journal approvals without secrets.

## Security boundaries

- Use read-only mount in Plan; sandbox shell in Approval and Full where supported. Docker optional, restricted capabilities, no Docker socket, nonroot, no host home, no credential injection, outbound network off unless granted.
- Windows: PowerShell default, cmd/Git Bash selectable; Linux/macOS: configured shell. Use psutil process-tree cleanup; test child/grandchild termination, race conditions and timeouts. Bound stdout/stderr while streaming, not after unbounded communicate().
- Project config and AGENTS.md can be malicious. Require trust before running tasks, MCP stdio or importing plugin code. Project cannot authorize itself.
- Protect against prompt injection from code, webpages, tool output and MCP descriptions. Tool results are data; policy enforced separately.
- Logs and telemetry: redact credentials, tokens and secrets, local log rotation, telemetry off by default.

## Session storage

Separate session metadata SQLite and graph checkpoint SQLite (or explicit migrations if unified). Use UUIDs; session list fields ID/title/cwd/provider/profile ref/mode/created/updated/status. WAL/busy timeout where compatible, transaction boundaries, integrity checks, schema migrations, per-session locks. No raw credentials. /sessions, /resume ID, /new, --continue, session export/delete. Resume pending approval safely; default to Approval if unsafe mode restoration, require confirmation on changed workspace. Persist only needed context; user can purge sessions.

## Git checkpoint / undo

Record base HEAD, working tree hashes, agent-only patch and affected file snapshots in protected local data dir. Never force reset user changes or commit/push without explicit authorization. If repo not clean, isolate agent patch from pre-existing changes. Restore only agent changes if hashes match; otherwise show conflict diff and ask. Support non-Git directories via snapshots. Cap snapshot size, retention and cleanup. /diff, /checkpoint, /undo. Avoid storing secrets in snapshots.

## Acceptance

- [ ]  Plan cannot mutate files even with allow rules.
- [ ]  Traversal, symlink, junction and out-of-root glob/grep tests fail closed.
- [ ]  Chained shell commands do not bypass narrow grants.
- [ ]  Approval denial and stale file hash block side effects.
- [ ]  Kill timeout and Ctrl+C stop process tree.
- [ ]  Resume with journal reconciliation after crash.
- [ ]  Undo preserves pre-existing and subsequent user edits.
- [ ]  No credential in checkpoint or log fixtures.

05 — CLI, terminal UI & extension platform
## CLI command surface

```bash
lunar
lunar --ui plain
lunar --ui tui
lunar --continue
lunar --resume <id>
lunar run "fix failing tests" --mode approval
lunar auth login <provider>
lunar auth list
lunar auth logout <provider>
lunar models list
lunar models use <provider:model>
lunar mcp add <name> -- <command> <args>
lunar mcp add <name> --url <https-endpoint>
lunar mcp list
lunar mcp remove <name>
lunar plugin install <source>
lunar plugin list
lunar plugin remove <name>
lunar skill list
lunar doctor
```

No interactive approval possible in headless mode: default to fail closed or return machine-readable proposed actions; full mode explicit with sandbox and restricted scope. JSON output separate from human output; stable exit codes. --version, --help, --cwd, --model, --provider, --mode, --config, --max-turns. Test quoting on Windows and POSIX.

## Interactive commands

/help /connect /accounts /models /model /mode /plan /sessions /resume /new /init /diff /undo /compact /mcp /plugins /skills /clear /exit. Command registry includes argument validation, permission effects, help and autocomplete. Shift+Tab cycles mode with explicit confirmation for Full; Ctrl+C cancels running operation, second press when idle exits only if clear.

## Rich CLI first

Prompt_toolkit async input, streaming Rich text, markdown rendering and syntax-highlighted diffs, collapsed tool summaries, slash completion, readable output in narrow terminal. Plain mode must support redirected output and terminals without full color. Approval prompts use shared broker, not competing input sessions.

## Textual TUI

```
┌ Lunar CLI ────────────── provider / model ┐
│ Session title      Mode: Approval             │
│                                              │
│ Conversation / streaming answer              │
│   Tool panels / diff / test output            │
│                                              │
│ Todo and progress (optional side panel)       │
├──────────────────────────────────────────────┤
│ > Ask Lunar CLI...                       │
│ tokens · cost · model · workspace · status   │
└──────────────────────────────────────────────┘
```

Proposed visual identity: restrained monochrome with violet accent, dark/light terminal theme aware, no distracting gradients. Keyboard-first model selector, session switcher, connection wizard, permission modal, multiline editor, scrollback, copy/export and accessible contrast. Use Textual workers for streaming; no blocking UI thread. Render diffs before write approval. Keep TUI and plain engine behavior identical.

## MCP

Global and project mcp.json with explicit config precedence and trust gate. Support stdio and streamable HTTP first. Use langchain-mcp-adapters or official MCP SDK. Validate server names, transport, endpoint, command and env reference schema. Environment expansion only for specifically permitted references; never pass all secrets. Namespace server/tool names without mutating original invocation identity; wrapper delegates original call. Manage server lifecycle, timeout, reconnect, cleanup and capability changes. Remote server authorization via official MCP OAuth where supported; credentials separate from model accounts. Untrusted tool annotations cannot lower risk. Ask before server startup (stdio executes code), network connection and side effects. add/list/remove/enable/disable/test; show failures without taking down entire harness.

## Plugin SDK

Manifest plugin.toml: ID, version, minimum harness API, entry point, requested capabilities, source and integrity hash. Registration exposes tools, commands and hooks. Hooks pre_tool, post_tool, session_start; pre_tool can restrict but never elevate policy. Plugins are arbitrary code: explicit trust, review source, isolate in subprocess with capability RPC where possible. Avoid importing arbitrary code into main process by default. Plugin installation from local path or pinned Git commit, no arbitrary install scripts, safe path validation, checksum, disable/remove/update with consent. Marketplace distribution later.

## Skills and subagents

SKILL.md folders loaded on demand with title, description, instructions and approved references. Treat as contextual data; no new privileges. /skills lists local and trusted project skills. Subagent task tool runs child graph with scoped context, tools, budget and inherited or stricter permission policy; no recursive unbounded spawning. Parent receives summary/artifacts, not hidden chain of thought. Start with Explorer read-only and Reviewer read-only; Builder inherits explicit execution approval.

## Acceptance

- [ ]  Same scripted task works via Rich and Textual.
- [ ]  Modal approval, streaming, cancellation and session picker work.
- [ ]  MCP mock server registers/calls namespaced tools; failure isolated.
- [ ]  Plugin install requires trust and cannot elevate permissions.
- [ ]  Skills and subagent outputs cannot override parent policy.
- [ ]  Headless run emits correct structured result and exit code.

06 — Development roadmap & task tracker
No fixed deadline. Each phase is gated by acceptance tests. Start with minimal vertical slices; do not implement all adapters or TUI before the core works.

## Phase 0 — Foundation (R0)

- [ ]  F0.1 Initialize fresh Git repo, uv project, Python 3.11+ and CLI entry.
- [ ]  F0.2 Define config paths, typed settings and trusted merge.
- [ ]  F0.3 Set up Ruff, mypy, pytest, GitHub Actions OS matrix.
- [ ]  F0.4 Implement event dataclasses, fake model and echo tool.
**Exit:** lunar --version works, fake end-to-end test passes on three OS targets.

## Phase 1 — Agent loop (R1)

- [ ]  A1.1 Define state and graph model/tool route.
- [ ]  A1.2 Implement OpenAI API adapter with streaming.
- [ ]  A1.3 Validate tool args and aggregate stream fragments.
- [ ]  A1.4 Add typed events and Rich minimal REPL.
- [ ]  A1.5 Add iteration/token/time budgets, cancellation and errors.
**Exit:** fake + optional live model successfully completes echo loop.

## Phase 2 — Workspace tools (R1)

- [ ]  T2.1 Workspace resolver, secret filtering, bounded reads.
- [ ]  T2.2 List, glob, grep with ripgrep fallback.
- [ ]  T2.3 Atomic write, exact edit, patch validation and preview.
- [ ]  T2.4 Shell adapter and process-tree cancellation.
- [ ]  T2.5 Network fetch/search, todo and ask_user.
**Exit:** coding task inspect/edit/test passes; traversal and timeout tests pass.

## Phase 3 — Permissions & sessions (R1)

- [ ]  P3.1 Plan/Approval/Full policies and rules.
- [ ]  P3.2 Interrupt approval node and broker, argument hashes.
- [ ]  P3.3 Operation journal and crash reconciliation.
- [ ]  S3.4 SQLite checkpoints, session list/resume, migration.
- [ ]  S3.5 AGENTS.md trust rules and /init.
**Exit:** denial leaves filesystem unchanged; approval resume executes once; restart resumes.

## Phase 4 — Account linking and model routing (R2)

- [ ]  C4.1 Provider interface, model capabilities and registry.
- [ ]  C4.2 OS keyring and named account profiles.
- [ ]  C4.3 OpenRouter official PKCE browser flow.
- [ ]  C4.4 Verify OpenAI official sign-in eligibility and add supported flow if approved.
- [ ]  C4.5 Anthropic, Gemini, Groq API adapters and Ollama local.
- [ ]  C4.6 Auth logout/revoke/expiry/refresh and model picker.
- [ ]  C4.7 Billing transparency, provider switching and auth security tests.
**Exit:** user can connect supported account via browser and chat after restart; alternative API/local paths work. Unsupported auth stays visibly unavailable.

## Phase 5 — UX, memory and rollback (R3)

- [ ]  U5.1 Complete Rich UX and command autocomplete.
- [ ]  U5.2 Textual layout and streaming workers.
- [ ]  U5.3 Approval diff modal, connection wizard and session picker.
- [ ]  M5.4 Token accounting, compaction and model-specific limits.
- [ ]  G5.5 Agent-only Git checkpoints and conflict-aware undo.
- [ ]  G5.6 Repo map and scoped instructions.
**Exit:** same real-repo task in both UIs, restart and undo safe.

## Phase 6 — Extensibility (R4)

- [ ]  E6.1 MCP add/list/remove/enable/test, lifecycle and trust.
- [ ]  E6.2 MCP remote auth and namespaced tool wrappers.
- [ ]  E6.3 Plugin manifest, SDK, isolation and trusted install.
- [ ]  E6.4 Skills discovery and permission-aware hooks.
- [ ]  E6.5 Explorer/Reviewer subagents with bounded budgets.
- [ ]  E6.6 LSP diagnostics, tree-sitter symbols, optional semantic indexing.
**Exit:** demo extension adds tool and command without core edits; untrusted extension cannot run silently.

## Phase 7 — Production release (R5)

- [ ]  R7.1 Sandbox adapter and documented host-mode risk.
- [ ]  R7.2 Threat model, abuse tests, secret scans, dependency audit.
- [ ]  R7.3 Benchmark coding tasks, success/latency/cost baseline.
- [ ]  R7.4 Headless CI mode, structured logs and error recovery.
- [ ]  R7.5 Build wheels/sdist, smoke test clean environment.
- [ ]  R7.6 README, architecture docs, demo GIF, contribution guide, security policy.
- [ ]  R7.7 Tag prerelease, verify checksums and publish after package-name check.
**Exit:** all release-blocking tests pass, documented limitations, verified install and demo.

## Backlog after v1

Image input, persistent background jobs with explicit controls, remote sandbox, custom agent definitions, provider-specific advanced features, optional encrypted sync, plugin catalog, richer code intelligence. Reprioritize after benchmark and user feedback. No claims these features are implemented.

## Tracking convention

Each checkbox is a ticket; use status Not started / In progress / Blocked / Done, dependencies, acceptance test, evidence (PR/test), notes. Check only after proof. Open questions: CLI name availability, license confirmation, exact auth provider eligibility, sandbox implementation per OS, model IDs/limits.

07 — Testing, release & portfolio
## Test strategy

| Layer | What to verify |
| --- | --- |
| Unit | Typed config, path resolver, tool schemas, auth state, policy precedence, token accounting |
| Integration | Fake model LangGraph loop, SQLite resume, local OAuth fake server, MCP test server |
| E2E | Clean install, connect provider, coding task, approval, diff, tests, undo, resume |
| Security | Path traversal/symlinks/junctions, secret exfiltration, prompt injection, forged approval, shell escapes, SSRF, plugin trust |
| Cross-platform | Windows PowerShell, Linux Bash, macOS shell, Unicode paths, line endings, subprocess cleanup |

Use pytest and pytest-asyncio. Never require paid API in normal CI. Mock provider and keyring; live tests opt-in with isolated credentials, capped spend and no private repo. Fake scripted model emits deterministic tool calls and results.

```python
import pytest
@pytest.mark.asyncio
async def test_plan_denies_write(tmp_path, harness_factory):
    harness = harness_factory(workspace=tmp_path, mode="plan")
    await harness.run_scripted_write("a.txt", "hello")
    assert not (tmp_path / "a.txt").exists()
```

Fixture interface above is illustrative, not runnable until harness_factory exists. Add regression tests for double execution after resume, abandoned callbacks, concurrent refresh, invalid tool JSON, session deletion and provider failover.

## Benchmark suite

Select reproducible small public or synthetic repositories: bug fix, feature addition, failing test repair, multi-file refactor, repo explanation, rollback and security boundary tests. Keep task prompt, repo commit, model ID, provider, auth route, harness version and budget fixed. Measure test pass %, patch correctness, tool success %, approval count, latency to first token, turn duration, cost/token usage, and crash/recovery. Compare against baseline same model with basic loop; optionally compare with another agent under equivalent conditions. Publish raw results and limitations. Proposed release gate: all deterministic critical safety tests pass; no credential leak; successful clean install on all supported OS; no known critical regressions. Set numerical performance targets after baseline measurement.

## Distribution

```bash
uv run ruff check .
uv run mypy src
uv run pytest
uv build
uv tool install .
lunar doctor
```

Use CI matrix on Python 3.11/3.12 and supported newer versions after compatibility checks. Publish PyPI using trusted publishing if configured, signed/attested releases, GitHub release artifacts and checksums. Verify registry/package and command collision first. Suggested Apache-2.0 license pending owner choice; audit dependency licenses. Version API semantically, maintain changelog and migration notes. Provide uninstall and data purge instructions separately. No auto-update without opt-in.

## Documentation package

README: vision, screenshots/GIF, quickstart, authentication table and billing caveats, features actually shipped, command reference, architecture diagram, safe mode explanation, supported OS/models, limitations, contributing, security reporting, license. Docs pages: auth/provider setup, agent loop, permission rules, MCP integration, plugin SDK, skills, troubleshooting, benchmark reproduction. Add issue/PR templates, SECURITY.md, CODE_OF_CONDUCT.md, example configs without secrets.

## Portfolio presentation

Show engineering depth rather than just UI: browser PKCE connection → model selection → repository inspection → approval diff → tests → undo → session resume; then demonstrate MCP extension. Discuss interrupt idempotency, provider abstraction, cross-platform isolation, context compaction and quantified benchmark results. Resume bullet after implementation: Built a cross-platform Python AI coding harness with LangGraph, typed tool execution, secure provider authentication, persistent sessions and approval-gated repository editing; add measured results only after testing.

## First implementation session

1. Create fresh repo and scaffold with uv.
2. Define the event/graph contract and fake provider.
3. Implement minimal echo tool and tests.
4. Wire Rich REPL.
5. Add OpenAI API key adapter only after deterministic tests pass.
Do not start with a polished TUI or six provider integrations; the working harness is the foundation.