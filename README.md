# Windows Computer Use MCP

[![CI](https://github.com/jeanluyac-sketch/antigravity-computer-use/actions/workflows/ci.yml/badge.svg)](https://github.com/jeanluyac-sketch/antigravity-computer-use/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/windows-computer-use-mcp.svg)](https://pypi.org/project/windows-computer-use-mcp/)
[![Python](https://img.shields.io/pypi/pyversions/windows-computer-use-mcp.svg)](https://pypi.org/project/windows-computer-use-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.jeanluyac--sketch%2Fwindows--computer--use--mcp-blue)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.jeanluyac-sketch/windows-computer-use-mcp)

<a href="https://glama.ai/mcp/servers/jeanluyac-sketch/antigravity-computer-use"><img width="380" height="200" src="https://glama.ai/mcp/servers/jeanluyac-sketch/antigravity-computer-use/badge" alt="Windows Computer Use MCP server on Glama" /></a>

**Zero-disturbance computer use for Windows, as an MCP server.** Let an AI agent drive native Windows apps (Win32, WPF, WinUI, Electron, Java, Qt) *without* stealing your mouse, keyboard or focus while you keep working.

Works with any [Model Context Protocol](https://modelcontextprotocol.io) client: Claude Desktop, Claude Code, Google Antigravity, Cursor, VS Code and others.

> Português: veja [docs/README.pt-BR.md](docs/README.pt-BR.md).

<p align="center"><img src="docs/how-it-works.svg" alt="Diagram: MCP client calls the server, which applies safety guards and acts on Windows apps through background input or an isolated display, leaving the user's cursor and focus untouched" width="860"></p>

<!-- mcp-name: io.github.jeanluyac-sketch/windows-computer-use-mcp -->

## Why

Most computer-use tools move the real cursor and type into whatever window has focus. If you touch the mouse at the wrong moment, the agent types into your browser. This server is built around the opposite default:

- **Background first.** Clicks and typing are posted to the target window (`WM_*` messages, UI Automation patterns) without taking OS focus.
- **User-Activity Guard.** Before any foreground input it checks `GetLastInputInfo`; if you moved the mouse or typed recently it aborts with `reason: "user_active"`.
- **Strict focus lock.** During `SendInput` the target is re-verified every 16 characters; if focus moves it aborts with `reason: "focus_lost"` and restores your cursor and window.
- **No blind global typing.** `type_text` and `press_keys` require a target window unless `allow_global=True`.
- **Somewhere else to work.** Apps can run on a virtual monitor (Virtual Display Driver) or on a hidden isolated desktop (`CreateDesktopW`, no admin rights).
- **Occlusion-proof capture.** `PrintWindow` + `PW_RENDERFULLCONTENT` captures a window even when it is covered or off-screen, with optional grid and Set-of-Mark badges for UI elements.

## Demo

Notepad (Windows 11) filled **in the background** through UI Automation while the window was not the one in focus, then captured with `PrintWindow`. Real output of the server's own `fill_field` and `capture_window`:

<p align="center"><img src="docs/demo-notepad.png" alt="Notepad on Windows 11 with the text 'Hello via UIA from windows-computer-use-mcp 0.4.0' typed by the server and captured by capture_window" width="860"></p>

> Windows 11's new Notepad ignores posted `WM_CHAR` messages. Since 0.4.0, `type_text(mode="background")` reads the control back, falls back to UI Automation when needed, and reports `delivery: verified | unverified | not_delivered` instead of claiming success blindly ([#22](https://github.com/jeanluyac-sketch/antigravity-computer-use/issues/22)).

## Tools

| Tool | What it does |
|---|---|
| `display_status` | Physical/virtual monitors, VDD status, recommended agent monitor |
| `user_idle_status` | Milliseconds since last user input and the foreground window |
| `list_windows` | Windows with HWND, title, process, monitor and rects |
| `move_window_to_display`, `launch_app_on_display` | Put an app on a given (virtual) monitor |
| `launch_on_isolated_desktop`, `list_isolated_windows` | Run apps on a hidden desktop |
| `capture_window`, `capture_monitor` | Screenshots, with optional grid / element marks and `max_width` / `max_height` downscaling |
| `inspect_ui` | UI Automation tree of a window |
| `click`, `click_element`, `drag`, `scroll` | Pointer actions (background by default) |
| `type_text`, `press_keys` | Keyboard actions with guards |
| `fill_form` | Batch-fill Edit/CheckBox/Radio/ComboBox fields and submit |

## Install

Requires Windows 10/11 and Python 3.11+. The easiest way is [uv](https://docs.astral.sh/uv/).

Run it from PyPI:

```powershell
uvx windows-computer-use-mcp
```

Or straight from GitHub (latest `main`):

```powershell
uvx --from git+https://github.com/jeanluyac-sketch/antigravity-computer-use windows-computer-use-mcp
```

Or clone for development:

```powershell
git clone https://github.com/jeanluyac-sketch/antigravity-computer-use
cd antigravity-computer-use
uv venv
uv pip install -e ".[dev]"
```

### Claude Desktop

Step-by-step guide with first prompts and troubleshooting: [docs/claude-desktop.md](docs/claude-desktop.md). Check your install with `uvx windows-computer-use-mcp --doctor`. Error codes and fixes: [docs/troubleshooting.md](docs/troubleshooting.md).

Add to `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "windows-computer-use": {
      "command": "uvx",
      "args": ["windows-computer-use-mcp"]
    }
  }
}
```

### Claude Code

```powershell
claude mcp add windows-computer-use -- uvx windows-computer-use-mcp
```

### VS Code (Copilot agent mode)

Create `.vscode/mcp.json` in your workspace (or use the "MCP: Add Server" command):

```json
{
  "servers": {
    "windows-computer-use": {
      "type": "stdio",
      "command": "uvx",
      "args": ["windows-computer-use-mcp"]
    }
  }
}
```

VS Code uses a top-level `servers` key here, not `mcpServers`. Start the server from the CodeLens above the entry, then pick its tools in Copilot Chat in agent mode. This follows VS Code's documented format and has not been verified in VS Code by the maintainer yet; please open an issue if something differs.

### Google Antigravity

Copy `plugin-template\` to `%USERPROFILE%\.gemini\config\plugins\computer-use\` and set the paths in `mcp_config.json` to your clone. The plugin also ships a skill (`skills/computer-use/SKILL.md`) that teaches the agent the safe workflow.

### Cursor / other clients

Use the same `command` + `args` as the Claude Desktop example in your client's MCP config.

Step-by-step for Claude Code and Cursor: [docs/cursor-claude-code.md](docs/cursor-claude-code.md).

A worked example with Notepad: [examples/notepad.md](examples/notepad.md).

### Localized window titles

Window titles change with the Windows display language ("Settings" is "Configurações" on Portuguese Windows, and Explorer windows end with "Explorador de Arquivos"). For system apps, prefer `process_contains` over `title_contains`, because process names do not change:

| App | `process_contains` |
|---|---|
| Calculator | `calculatorapp` |
| Settings | `systemsettings` |
| File Explorer | `explorer` |

Run `list_windows` first if unsure; it shows the title and process of every window.

### User-Activity Guard threshold

Set `WCU_IDLE_THRESHOLD_MS` in the server process environment to change the default
idle time required before foreground input. For example, add this next to `command`
and `args` in the MCP client configuration:

```json
"env": { "WCU_IDLE_THRESHOLD_MS": "2000" }
```

The value is a positive integer in milliseconds, read when the server starts.
Restart the server after changing it. Unset, empty, noninteger, zero or negative
values fall back to **1200 ms**. An explicit `user_idle_ms` tool argument takes
precedence. Existing focus locks and background-input behavior still apply.

## Docker and directory checks (not a Linux server)

**This server only works on Windows 10/11**: it drives Win32 and UI Automation. The repository still ships a `Dockerfile` and `glama.json` because MCP directories run automated checks in Linux containers. In that image the server starts in *introspection mode*: `initialize` and `tools/list` return the real tool names and schemas, and **every tool call returns an error** saying it only works on Windows. `--version`, `--help` and `--doctor` work anywhere. For real use, run `uvx windows-computer-use-mcp` on Windows.

## Compatibility

Which apps work in the background is tracked in [docs/compatibility.md](docs/compatibility.md). Please add the apps you try.

Common questions (macOS/Linux, multiple monitors, admin rights, black screenshots) are answered in the [FAQ](docs/faq.md).

## Known limitations

This is an early (0.4.x) project. What is known so far, from real runs listed in [docs/compatibility.md](docs/compatibility.md):

- **Windows 10/11 only.** On other systems the server only lists its tools.
- **Some apps ignore background typing.** The new Notepad ignores posted `WM_CHAR`; the server falls back to UI Automation there. Always read the `delivery` field of `type_text`: only `verified` proves the text arrived. For apps that are custom-drawn or that ignore background messages (typically Electron or canvas UIs), `delivery` may be `unverified` or `not_delivered`; use `mode="paste"` or `mode="sendinput"`, which are guarded and need you to stay idle.
- **Some captures are black.** GPU-rendered apps can return black from `PrintWindow`; try `client_only=true` or `capture_monitor`.
- **Browser pages expose few UI Automation elements.** Edge showed 25 elements on a blank page. For web pages, prefer a browser-specific tool.
- **Untested so far:** VS Code, Google Chrome, games, and apps running as administrator. Windows normally blocks input sent from a non-elevated process to an elevated one, so expect problems there. Results for any of these are welcome in the [compatibility discussion](https://github.com/jeanluyac-sketch/antigravity-computer-use/discussions/26).
- **Not a sandbox.** See the [safety model](docs/safety-model.md).

## Optional extras

- **Virtual Display Driver:** `scripts\install-vdd-admin.cmd` (asks for UAC) installs a virtual monitor; `scripts\manage-vdd.ps1` manages it. The agent then works on a screen you are not looking at.
- **Browser automation without focus:** `scripts\start-brave-cdp.cmd` opens Brave on a dedicated profile with `--remote-debugging-port=9222`, for use with `chrome-devtools-mcp`.

## Recommended agent workflow

1. `display_status` and `list_windows` (or `user_idle_status` before any foreground input).
2. Isolate the app: `launch_app_on_display`, `move_window_to_display` or `launch_on_isolated_desktop`.
3. Observe: `inspect_ui(hwnd=..., with_screenshot=true)` or `capture_window(hwnd=..., include_grid=true)`.
4. Act: `fill_form`, `click_element`, `type_text(..., mode="background")`, `click(..., mode="message")`.
5. Only if an app ignores background messages, use `mode="paste"` / `mode="sendinput"` with `wait_for_idle_seconds` and `restore_focus=True`.

## Tests

The end-to-end suite opens a real WinForms dialog, captures it, fills it and checks the guards. Run it on a Windows machine with an interactive desktop:

```powershell
python tests\test_computer_use.py
```

Platform-independent unit tests run anywhere: `python -m pytest tests/test_meta.py tests/test_input_config.py tests/test_delivery.py tests/test_hosted.py`.

CI runs lint, unit tests, a build and an import/tool-registration smoke test on `windows-latest` (plus the unit tests on Ubuntu).

## Security

This server can click and type on your computer. Only connect it to clients and prompts you trust, and read [SECURITY.md](SECURITY.md) to report a vulnerability privately. What the guards do and do not protect against is in the [safety model](docs/safety-model.md).

## Contributing

Contributions are welcome, including docs and translations, and you do not need Windows for docs work.

1. Pick an issue labelled [`good first issue`](https://github.com/jeanluyac-sketch/antigravity-computer-use/labels/good%20first%20issue) and comment that you will take it.
2. Follow [CONTRIBUTING.md](CONTRIBUTING.md) (English) or [docs/CONTRIBUTING.pt-BR.md](docs/CONTRIBUTING.pt-BR.md) (Português).
3. Open a small, focused pull request.

Questions or ideas? Open an issue or a discussion, in English or Portuguese.

## License

[MIT](LICENSE)
