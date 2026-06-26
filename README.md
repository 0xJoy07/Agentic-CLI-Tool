<div align="center">
  <a href="https://github.com/Joy-S-07/Agentic-CLI-Tool">
    <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=50&duration=4000&pause=1000&color=9C51FF&center=true&vCenter=true&width=800&height=100&lines=Infinite+Void;Your+AI+Coding+Assistant;Powered+by+NVIDIA+NIM;Fast.+Interactive.+Agentic." alt="Infinite Void Animated Logo" />
  </a>

  <p align="center">
    <strong>A colorful, professional CLI AI coding assistant designed specifically for NVIDIA's free API endpoints.</strong>
  </p>

  <p align="center">
    <a href="https://github.com/Joy-S-07/Agentic-CLI-Tool/stargazers"><img src="https://img.shields.io/github/stars/Joy-S-07/Agentic-CLI-Tool?color=9C51FF&style=for-the-badge" alt="Stars" /></a>
    <a href="https://github.com/Joy-S-07/Agentic-CLI-Tool/network/members"><img src="https://img.shields.io/github/forks/Joy-S-07/Agentic-CLI-Tool?color=5A2D99&style=for-the-badge" alt="Forks" /></a>
    <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge" alt="License" /></a>
    <a href="https://build.nvidia.com"><img src="https://img.shields.io/badge/Powered_by-NVIDIA_NIM-76B900.svg?style=for-the-badge&logo=nvidia&logoColor=white" alt="NVIDIA" /></a>
  </p>
</div>

---

## ✨ Features

- ⚡ **Fast Models First**: Optimized for speed by defaulting to the fastest models available via NVIDIA NIM (e.g., DeepSeek v4 Flash, Mixtral, Qwen).
- 🖱️ **Interactive UI**: Navigate available models using a sleek, arrow-key-driven interactive menu.
- 🤖 **Agent Mode**: AI can create directories, write files, search the web, and run shell commands to complete complex tasks step-by-step.
- 🎨 **Professional Aesthetics**: Features a clean, terminal-friendly UI with box-drawn panels, a braille spinner, and clear color-coded statuses.
- 🔌 **Extensible**: Includes built-in support for custom skills and MCP (Model Context Protocol) servers.

---

## 🚀 Installation

You can easily install `infinite-void` locally using `pip`. It requires **Python 3.8+** and `requests`.

1. **Clone this repository:**
   ```bash
   git clone https://github.com/Joy-S-07/Agentic-CLI-Tool.git
   cd Agentic-CLI-Tool
   ```
2. **Install the package in editable mode:**
   ```bash
   pip install -e .
   ```
   *(This will make the `infinite-void` command available globally in your terminal!)*

---

## 🔑 Configuration

This tool uses NVIDIA's free API endpoints. You will need an API key to unleash the void.

1. Get your free key from: [NVIDIA API Models](https://build.nvidia.com/models?filters=nimType%3Anim_type_preview)
2. Run `infinite-void`. The tool will prompt you for the key on startup, keeping it securely in memory for the session.
3. You can clear the key anytime with the `/clear-key` command.

---

## 💻 Usage

Start the interactive CLI from any directory. Outputs and data will be saved to your current working directory:

```bash
infinite-void
```

**Launch Options:**
- `infinite-void --models` : List all available fast models directly in the terminal.
- `infinite-void --cwd <path>` : Launch the agent in a specific workspace directory.

### 🎮 In-App Commands

| Command | Description |
| :--- | :--- |
| `(text)` | Run an agent task directly from your prompt (default behavior). |
| `/model` | Open the interactive model selector. |
| `/models`| Browse all fast models in a list. |
| `/chat <prompt>` | Send a single conversational message without triggering tools. |
| `/agent <goal>` | Explicitly run an agentic task to build or fix code. |
| `/tools` | View all available agent tools. |
| `/run <cmd>` | Run a shell command in your workspace. |
| `/search <query>` | Perform a DuckDuckGo web search. |
| `/history` | Show recent chat history. |
| `/skills` | Manage custom agent skills (add, import, list, use, off). |
| `/mcp` | Manage MCP server integrations. |
| `/key` | Enter or update your NVIDIA API key. |
| `/exit` or `/quit` | Quit the CLI and clear your API key from memory. |

---

## 🛠️ Development & Contribution

This is an open-source project. Contributions, bug reports, and feature requests are highly welcome!

### Local Development Setup
1. Fork and clone the repository.
2. Run `pip install -e .` to setup the local environment.
3. You can run `infinite-void` directly to test your changes.
4. Outputs are saved in the `outputs/` folder, and conversation history/data in `.infinite_void_data/`. *(Both are safely ignored by Git).*

<div align="center">
  <br>
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=500&size=16&duration=5000&pause=2000&color=5A2D99&center=true&vCenter=true&width=400&height=40&lines=Built+for+the+Open+Source+Community" alt="Footer SVG" />
</div>