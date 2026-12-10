# Contributing to Lunar CLI

Use Python 3.11 or newer. Clone the repository, then run the following commands from its root.

~~~sh
uv sync --frozen
uv run lunar
uv run python -m unittest discover -s tests
~~~

The tests use temporary workspaces and mock hosted inference. To test a provider account interactively, start Lunar in a disposable project, select a provider with `/model`, and ask it to create a small file in Approval mode. Inspect the diff, apply it, and use `/undo` to verify recovery.

For a bug report, include your OS, Python and provider CLI versions, command, permission mode, expected result, and observed result. Remove credentials and private workspace content from logs. For a pull request, describe the user-visible change and the tests you ran.
