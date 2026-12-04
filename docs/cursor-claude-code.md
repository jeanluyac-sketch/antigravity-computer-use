# Cursor and Claude Code setup

Both clients start the server the same way: `uvx windows-computer-use-mcp`. First check it runs on your PC:

```powershell
uvx windows-computer-use-mcp --doctor
```

It prints `[OK]` for each check and a ready-to-paste config snippet. Windows 10 or 11 is required.

## Claude Code

Register the server once from a terminal:

```powershell
claude mcp add windows-computer-use -- uvx windows-computer-use-mcp
```

To change the idle threshold, add an environment variable when registering (see `claude mcp add --help` for the flag in your version), or edit the generated entry and add `"env": { "WCU_IDLE_THRESHOLD_MS": "2000" }`.

Start a new Claude Code session and ask:

> Use windows-computer-use to list my open windows.

A reply with window titles, processes and monitors means the server works.

## Cursor

Add the server to Cursor's MCP configuration (the `mcp.json` file reached from Cursor Settings, MCP section) using the same shape as every other client:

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

Restart Cursor, then check that `windows-computer-use` appears in the MCP list with its tools.

> The server has been tested end to end with Claude Desktop and with a standard MCP stdio client. The Claude Code and Cursor steps follow each client's documented configuration and have not been verified in those apps, so please open an issue if something differs on your version.

## If it does not start

- `spawn uvx ENOENT`: the client cannot see `uvx`. Use the full path from `where uvx` as `command`.
- Anything else: see [troubleshooting.md](troubleshooting.md) and attach the `--doctor` output to an issue.
