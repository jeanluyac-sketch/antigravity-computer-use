# Troubleshooting

Start with `uvx windows-computer-use-mcp --doctor`: it checks the Python environment, the Windows imports and your MCP client setup, and works from any shell. If it reports a failure, include its output when you open an issue.

## Results you may see from a tool call

| You see | Meaning | What to do |
|---|---|---|
| `aborted: true`, `reason: "user_active"` | A foreground action found recent mouse or keyboard activity from you and refused to run. | Stop touching the mouse for a moment and retry, or change `WCU_IDLE_THRESHOLD_MS` (default 1200). |
| `aborted: true`, `reason: "focus_lost"` | While typing with `SendInput`, focus moved away from the target window. The cursor and window are restored. | Retry without switching windows, or let the agent use background typing. |
| `aborted: true`, `reason: "missing_target_hwnd"` | `type_text` or `press_keys` was called without a target, so nothing was typed blindly. | Pass `hwnd` or `title_contains` (copy them from `list_windows`). |
| `delivery: "unverified"` | The text was sent but the control cannot be read back, so there is no proof it arrived. | Check the window with `capture_window`; do not treat it as confirmed. |
| `delivery: "not_delivered"` | The control was read back and the text is not there. | Retry, or target a different control with `inspect_ui`. |
| `Window handle ... is not valid.` or `No matching window found ...` | The `hwnd` is stale or the title matched nothing. | Call `list_windows` again and use a fresh handle or the exact title. |
| An error saying the server only works on Windows 10/11 | The server is running in introspection mode on another OS. | Run it on Windows; see the [FAQ](faq.md). |

## Setup problems

| Symptom | Fix |
|---|---|
| No tools icon in Claude Desktop | Quit from the tray icon, not only the window, and validate the JSON of the config. See [claude-desktop.md](claude-desktop.md). |
| `spawn uvx ENOENT` | The client cannot see `uvx`. Use the full path from `where uvx` as the `command`. |
| `--doctor` says `import win32gui` failed | Run `uvx --reinstall windows-computer-use-mcp`. |

## Capture problems

| Symptom | Fix |
|---|---|
| Black screenshot | Some GPU-rendered apps return black from `PrintWindow`. Try `client_only=true` or `capture_monitor`. |
| Wrong window found by title | Titles are localized by Windows. Use `list_windows` and copy the exact title or the HWND. |

Still stuck? [Open an issue](https://github.com/jeanluyac-sketch/antigravity-computer-use/issues) with the `--doctor` output.
