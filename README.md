# Lunar CLI

Lunar is a local terminal coding workspace for ChatGPT, OpenCode Console, and NVIDIA NIM. It stores sessions and edit history in SQLite. The selected provider receives the prompt, recent conversation, and tool results for inference.

## Quick start

Install Python 3.11 or newer and uv. From this checkout:

~~~sh
uv tool install .
~~~

Open a terminal in the repository you want to work on and run `lunar`. For development, use `uv run lunar` from this checkout.

1. Type `/provider` and select a provider with the arrow keys and Enter.
2. Type `/login` and complete setup in the provider's official client.
3. Type `/model` and select a model. Escape cancels the picker. Lunar remembers the selection across restarts.
4. Try “List the top-level files and explain how to run this project.” Review proposed edits with **Apply** or **Decline**.

| Provider | Setup | Model catalog |
| --- | --- | --- |
| ChatGPT | Install the official Codex CLI with support for `codex debug models`. Sign in with ChatGPT. | Visible entries reported by Codex. The client can return cached models. |
| OpenCode | Install OpenCode v2. Select account sign-in in its Console login flow. | OpenCode Console model IDs reported by the local client. |
| NVIDIA NIM | Supply `NVIDIA_API_KEY` in the environment before launching Lunar. An existing NVIDIA credential saved by an earlier Lunar release also works. | Hosted NVIDIA model catalog. Choose a chat-completion model. |

Hosted NIM requires a developer credential. Its login action checks catalog access. The providers enforce model access, available credit, and rate limits when processing a request. Signing out of ChatGPT or OpenCode affects the account in that official CLI.

## Workspace commands

| Command | Action |
| --- | --- |
| `/help` | Show command help |
| `/provider [name]` | Choose chatgpt, opencode, or nvidia |
| `/login [name]`, `/logout [name]` | Manage the selected provider connection |
| `/model`, `/models` | Browse models for the selected provider |
| `/model ID` | Switch to a listed model |
| `/mode [plan\|approval\|full]` | Choose permissions |
| `/status` | Show workspace, session ID, permissions, and model |
| `/new`, `/sessions`, `/resume ID` | Create, browse, or resume a workspace session |
| `/history` | Display the latest 20 stored messages |
| `/undo` | Restore the last applied edit if the file still matches |
| `/exit`, `/quit` | Exit Lunar |

Use `lunar --ui plain` for numbered terminal pickers. Shell commands include `lunar auth list`, `lunar auth login chatgpt`, `lunar models list opencode`, `lunar models use PROVIDER:MODEL`, `lunar run "your task"`, `lunar sessions`, `lunar --continue`, `lunar --resume ID`, and `lunar undo`.

## Local data and permissions

Sessions under `~/.lunar` contain plaintext prompts, model output, tool results, and edit history. Use `LUNAR_HOME` to select another directory. The official provider clients manage their own account data and may retain request history.

Plan mode supports inspection, Approval mode asks before writing, and Full mode permits writes in the workspace. Lunar's file tools support UTF-8 text up to 60,000 bytes per file.

## Development

~~~sh
uv run python -m unittest discover -s tests
~~~

Licensed under [Apache-2.0](LICENSE).
