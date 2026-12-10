# Lunar CLI

**A local-first coding assistant for your terminal.** Inspect a repository, ask a model to make an edit, review the diff, and apply or undo the change from the same session.

[Architecture](docs/architecture.md) | [Contributing](CONTRIBUTING.md) | [CI runs](https://github.com/0xJoy07/Agentic-CLI-Tool/actions/workflows/test.yml) | [Apache 2.0](LICENSE)

## What it does

- **Reviewable file edits.** Preview proposed changes before accepting them. Undo checks the current file contents so it can preserve intervening manual edits.
- **Multiple model providers.** Browse models from ChatGPT through Codex, OpenCode, and NVIDIA NIM. Save model favorites for later sessions.
- **Persistent workspace sessions.** Resume a conversation and inspect its edit history, stored locally in SQLite.
- **Terminal and shell interfaces.** Follow individual tool steps in the Textual UI or use a one-shot command from the shell.
- **MCP tool discovery.** Register a local stdio server, inspect tool schemas, and invoke tools explicitly.

## Get started

Requires Python 3.11+ and uv. Choose a model provider from the table below.

~~~sh
git clone https://github.com/0xJoy07/Agentic-CLI-Tool.git
cd Agentic-CLI-Tool
uv tool install .
lunar
~~~

Lunar uses the current directory as its workspace. Open it from a project you want to inspect, or pass `lunar --workspace PATH`.

| Provider | Requirements | Choose a model |
| --- | --- | --- |
| ChatGPT | Install the official Codex CLI with support for `codex debug models`. Sign in with `/login chatgpt`. | `/model chatgpt` |
| OpenCode | Install the official OpenCode CLI v1 or v2. Free model availability and limits depend on OpenCode. | `/model opencode` |
| NVIDIA NIM | Set `NVIDIA_API_KEY` or enter the key through `/login nvidia`. | `/model nvidia` |

An NVIDIA key entered in the TUI is held for the current process. Run `lunar auth login nvidia` from your shell to save a verified key in the OS keyring.

## Try a complete edit

In a disposable workspace, select a model and type `/mode approval`. Ask Lunar to create `src/hello.py` and print `Hello from Lunar`. Switch between **Code** and **Diff** to review the proposal, then select **Apply edit**. Use `/diff` to inspect the applied change and `/undo` to reverse the latest edit in the session.

For a single read-only task from the shell, use your selected model with an existing workspace directory.

~~~sh
lunar run "Explain how this project is organized" --workspace ./my-project --mode plan
~~~

| Mode | File actions |
| --- | --- |
| Plan | Inspect files and propose changes. |
| Approval | Apply a file change after you approve it. |
| Full | Apply file changes without per-edit approval. |

## Terminal controls

| Command or key | Action |
| --- | --- |
| `/`, `Ctrl+P` | Browse or search commands. |
| `/connect`, `/model` | Connect a provider or browse available models. |
| `Ctrl+F` in the model picker | Toggle a model favorite. |
| `/mode`, `Shift+Tab` | Choose the workspace permission mode. |
| `/diff`, `/undo` | Review applied edits or reverse the latest edit. |
| `/new`, `/sessions`, `/resume ID` | Start, browse, or resume sessions. |
| `/history`, `/copy` | Read recent messages or copy the latest assistant reply. |
| `/mcps` | List and manage local MCP registrations. |
| `Ctrl+X`, `Ctrl+Q` | Open the shortcuts view or quit. |

Use `lunar --ui plain` for numbered prompts and `lunar --help` for shell commands.

## Connect a local MCP server

With a stdio MCP server already installed, register its launch command as a JSON array. Replace the path and tool name with those of your server.

~~~text
/mcps add local ["python", "C:/tools/my_server.py"]
/mcps tools local
/mcps call local echo {"text":"hello"}
/mcps remove local
~~~

Discovery and calls launch a short-lived process in the active workspace. The server runs with the permissions of your user account. Configure its credentials through the server's supported environment variables.

## Architecture and data

The CLI and Textual interface share a LangGraph task runner. Provider adapters handle model requests. The engine validates file actions, records applied edits, and checks current contents before undoing an edit.

Lunar stores prompts, model output, tool results, and edit history in plaintext under `~/.lunar`. Set `LUNAR_HOME` to change that location. The selected provider receives the context needed for inference. File tools handle UTF-8 text up to 60,000 bytes per file.

## Development

~~~sh
uv sync --frozen
uv run lunar
uv run python -m unittest discover -s tests
~~~

The test suite covers workspace permissions, edit and undo behavior, terminal interactions, provider selection, and calls to a local MCP test server. GitHub Actions runs it on Linux, macOS, and Windows.
