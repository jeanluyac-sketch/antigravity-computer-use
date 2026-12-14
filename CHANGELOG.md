# Changelog

## 0.4.3

- `capture_window` and `capture_monitor` accept an optional `max_height` (default 0, no limit) next to `max_width`; the image is downscaled keeping its aspect ratio to fit both limits, and the returned scale factors stay correct. Closes #7.
- `list_windows` filtering by monitor (`monitor_index`) was already available; closes #8.
- Docs: FAQ, safety model, troubleshooting, Cursor / Claude Code and VS Code setup, localized-titles tip, Notepad example, pt-BR skill.
- `ValueError` messages now reach MCP 2.x clients instead of a generic "Error executing tool".

## 0.4.2

- Introspection mode: off Windows the server starts and answers `initialize` and `tools/list` with the real tools and schemas (for directories and CI). Every tool call there returns a clear error: it only works on Windows 10/11.
- Platform-independent `launcher` entry point: `--version`, `--help` and `--doctor` work anywhere.
- `Dockerfile`, `.dockerignore` and `glama.json` for MCP directory checks; CI builds the image and lists the tools through it.

## 0.4.1

- `list_windows` / `process_contains` now see the real app behind UWP frame windows (`CalculatorApp.exe`, `SystemSettings.exe`) instead of `ApplicationFrameHost.exe`.
- New `docs/compatibility.md` with results from real runs: Calculator, File Explorer, Paint, Settings, Edge, Notepad.

## 0.4.0

- Fix #22: `type_text(mode="background")` no longer reports success it cannot confirm. It reads the control back through UI Automation, falls back to UIA `ValuePattern` when the app ignores `WM_CHAR` (e.g. Windows 11 Notepad), and returns `delivery`: `verified`, `unverified` (`typed: null`) or `not_delivered` (`ok: false`).

- `windows-computer-use-mcp --version` and `--doctor` (installation self-check that prints a ready-to-paste Claude Desktop config).
- `pywin32` and `comtypes` are only required on Windows, so `pip install` and the unit tests also work on Linux and macOS.
- CI now runs the unit tests (Windows and Ubuntu) in addition to lint, the smoke test and the build.
- New guide: `docs/claude-desktop.md` (setup, first prompts, troubleshooting).

- Configure the default User-Activity Guard threshold with `WCU_IDLE_THRESHOLD_MS`
  (positive milliseconds); unset or invalid values retain the 1200 ms default.

## 0.3.0

- First PyPI release: `uvx windows-computer-use-mcp`.
- Listed in the official MCP Registry as `io.github.jeanluyac-sketch/windows-computer-use-mcp`.

- Prepare the project for open source: MIT license, generic MCP client setup (Claude Desktop, Claude Code, Antigravity, Cursor), contributing guide, security policy, issue/PR templates and Windows CI.
- PyPI distribution name `windows-computer-use-mcp` with a `windows-computer-use-mcp` entry point (old `agy-computer-use-mcp` kept).

## 0.2.0

- Virtual Display Driver support, hidden isolated desktop, PrintWindow capture with Set-of-Mark, background input, User-Activity Guard, strict focus lock, UIA form filling, Brave CDP launcher.
