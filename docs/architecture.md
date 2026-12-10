# Architecture

Lunar runs as a Python process in the workspace selected at launch. The terminal UI, agent loop, and storage share that process. Model inference goes through the selected provider.

| Component | Responsibility |
| --- | --- |
| [CLI](../lunar_cli/cli.py) and [TUI](../lunar_cli/tui.py) | Select a workspace and model, submit a task, display progress, and collect approvals. |
| [Agent engine](../lunar_cli/engine.py) | Build the conversation context, interpret model actions, run file tools, and record messages and edit receipts in SQLite. |
| [Provider adapters](../lunar_cli/providers.py) | Invoke Codex or OpenCode locally, or send requests to NVIDIA NIM. |
| [MCP client](../lunar_cli/mcp_client.py) | Start a user-configured stdio server, discover its tools, and execute an explicitly requested call. |

## Follow a file edit

1. A prompt enters the engine through the same task runner in the TUI or shell.
2. The model returns a structured action. Lunar resolves the target within the selected workspace and checks the active permission mode.
3. Approval mode displays the proposed diff. Lunar checks the file again after approval and records the applied change.
4. Undo compares the current contents with the recorded result before restoring the previous version. This protects subsequent manual edits.

The [workspace tests](../tests/test_workspace.py) exercise these decisions on temporary files. The [terminal workflow tests](../tests/test_tui_workflow.py) exercise the interaction through Textual.
