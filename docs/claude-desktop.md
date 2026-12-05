# Claude Desktop guide

Use Windows apps from Claude Desktop without losing your mouse, keyboard or focus.

## 1. Install (one time)

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) (`winget install astral-sh.uv`).
2. Check the server runs: `uvx windows-computer-use-mcp --doctor`. It prints `[OK]` per check and a config snippet.
3. Open `%APPDATA%\Claude\claude_desktop_config.json` (Claude Desktop → Settings → Developer → Edit Config) and add:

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

4. Fully quit Claude Desktop (tray icon → Quit) and open it again. The tools icon in the chat box should list `windows-computer-use`.

Optional: add `"env": { "WCU_IDLE_THRESHOLD_MS": "2000" }` to wait longer after your last input before any foreground input.

> **Tip: localized window titles.** On a non-English Windows, titles are translated ("Settings" becomes "Configurações" in Portuguese). For system apps, ask the agent to match by process instead: Calculator is `calculatorapp`, Settings is `systemsettings`, File Explorer is `explorer`.

## 2. First prompts to try

Safe, read-only:

- "Use windows-computer-use to list my open windows and tell me which monitor each is on."
- "Capture the Notepad window and describe what you see."
- "Inspect the UI of the Calculator window and list its buttons."

Acting (the agent works in the background and leaves your cursor alone):

- "Open Notepad, put a short shopping list in the text editor with fill_form, then capture the window to confirm. Do not touch my mouse."
- "Fill the form in the open dialog with these values: name = Ana, accept the terms, then press Submit."

If the app ignores background input, the agent falls back to foreground input only after you have been idle for the configured time, and aborts with `user_active` or `focus_lost` if you touch the machine.

## 3. Troubleshooting

| Symptom | Fix |
|---|---|
| No tools icon after restart | Quit from the tray icon, not only the window. Validate the JSON (no trailing commas). |
| `spawn uvx ENOENT` in the MCP log | Claude Desktop cannot see `uvx`. Use the full path in `command`, e.g. `C:\\Users\\YOU\\.local\\bin\\uvx.exe` (run `where uvx`). |
| `--doctor` says `import win32gui` failed | `uvx --reinstall windows-computer-use-mcp`; if it persists open an issue with the output. |
| Actions return `user_active` | You used the mouse/keyboard recently. Wait, or raise/lower `WCU_IDLE_THRESHOLD_MS`. |
| Capture is black | Some GPU-rendered apps return black from `PrintWindow`. Ask the agent to try `client_only=true`, or to capture the monitor with `capture_monitor` instead. |
| Logs | `%APPDATA%\Claude\logs\mcp-server-windows-computer-use.log` |

Still stuck? [Open an issue](https://github.com/jeanluyac-sketch/antigravity-computer-use/issues) with the `--doctor` output.
