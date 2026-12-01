# Changelog

## Unreleased

- Configure the default User-Activity Guard threshold with `WCU_IDLE_THRESHOLD_MS`
  (positive milliseconds); unset or invalid values retain the 1200 ms default.

## 0.3.0

- First PyPI release: `uvx windows-computer-use-mcp`.
- Listed in the official MCP Registry as `io.github.jeanluyac-sketch/windows-computer-use-mcp`.

- Prepare the project for open source: MIT license, generic MCP client setup (Claude Desktop, Claude Code, Antigravity, Cursor), contributing guide, security policy, issue/PR templates and Windows CI.
- PyPI distribution name `windows-computer-use-mcp` with a `windows-computer-use-mcp` entry point (old `agy-computer-use-mcp` kept).

## 0.2.0

- Virtual Display Driver support, hidden isolated desktop, PrintWindow capture with Set-of-Mark, background input, User-Activity Guard, strict focus lock, UIA form filling, Brave CDP launcher.
