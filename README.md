# Lunar CLI

A local-first Python coding assistant. A LangGraph loop reads and lists workspace files, proposes edits, and saves conversation history in SQLite. Approval mode shows a diff before writing. Plan mode permits reads. Full mode permits workspace writes without asking.

## Run

From the project directory, start an offline smoke test with Python 3.11 or newer.

~~~sh
uv run lunar run "Check the tool loop" --model fake:offline
uv run lunar models list
uv run lunar auth login openrouter --browser
uv run lunar models use openrouter:openai/gpt-4o-mini
uv run lunar
~~~

Run `uv run lunar` for the full-screen workspace. Choose a provider in the sidebar and select **Connect account**. Enter tasks in the bottom input, follow tool activity in the center pane, and review proposed writes with Apply or Decline. Ctrl+P opens the command palette. Ctrl+L focuses the provider picker. Select Plan to inspect files or Approval to review edits.

ChatGPT calls the installed official Codex CLI and uses its login. OpenRouter opens a browser consent flow. Claude (Anthropic), OpenCode, Kilo, NVIDIA NIM, OpenAI API, Groq and Gemini open their provider portal and accept an API key through a hidden terminal prompt. A dedicated browser page confirms a completed grant or saved key. A saved API key is first exercised during a model request.

For another workspace install once using `uv tool install .` and launch `lunar` there. Use `--ui plain` for the line-oriented interface. The default Ollama route expects a running local server and the configured model already installed. Model availability depends on your provider account. Override the example model using `--model provider:model-id`.

Use `lunar --continue` to reopen the latest session in the current folder or `lunar --resume ID` after checking `lunar sessions`. Use `lunar undo` to revert the latest assistant edit in the latest session. Undo refuses to overwrite intervening manual changes.

API keys come from provider environment variables or your OS keyring. Run `lunar auth list` for environment variable names. Session history includes prompts, tool results and edited file contents in plaintext under `~/.lunar`. Override that directory with `LUNAR_HOME`. Requests to a hosted model include recent conversation and tool results.

## Development

~~~sh
uv run python -m unittest discover -s tests
~~~

The release roadmap is in plan/plan.md. The current file tools support UTF-8 text up to 60,000 bytes per file. The assistant cannot run arbitrary shell commands. The file boundary is intended for a trusted local workspace, not isolation against concurrent hostile processes.
