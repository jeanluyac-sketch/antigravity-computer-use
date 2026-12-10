# Safety model: what this server can and cannot do

This page is for anyone deciding whether to connect the server to an AI client. It describes what the code does today. To report a vulnerability, see [SECURITY.md](../SECURITY.md).

## The short version

The server gives the connected AI agent the same reach you have at your keyboard, inside your Windows session: it can see windows, read the text of controls, click, type, and start programs. The built-in guards reduce *accidents* (typing into the wrong window, fighting you for the mouse). They are not a sandbox against a malicious or compromised agent or prompt. Only connect it to clients and prompts you trust.

## What the guards do

| Guard | What it prevents | Where it applies |
|---|---|---|
| Background input by default | Stealing your focus, cursor or keyboard | `type_text`, `press_keys`, `click`, `scroll` post messages or use UI Automation instead of moving the real cursor |
| User-Activity Guard | Colliding with you while you work | Foreground input (`sendinput`, `paste`) aborts with `reason: "user_active"` if you used the mouse or keyboard recently (default 1200 ms, `WCU_IDLE_THRESHOLD_MS`) |
| Strict Focus Lock | Typing into the wrong app if focus moves | During `SendInput`, the target is re-checked every 16 characters and the call aborts with `reason: "focus_lost"` |
| Explicit target | Typing "blindly" into whatever is focused | `type_text` and `press_keys` refuse without `hwnd` or `title_contains` (`reason: "missing_target_hwnd"`), unless `allow_global=True` is passed on purpose |
| Delivery check | Believing text arrived when it did not | `type_text` reports `delivery` as `verified`, `unverified` or `not_delivered` |

## What the server can do (and you should assume an agent can too)

- List every visible window with its title and process, and read UI Automation trees and control text (`list_windows`, `inspect_ui`).
- Take screenshots of any window or monitor, which can include sensitive content on screen (`capture_window`, `capture_monitor`). `save_path` writes the image to a path the agent chooses.
- Click and type into any window your user can reach, including a browser.
- Start programs: `launch_app_on_display` and `launch_on_isolated_desktop` run the command the agent gives them, with your user's rights.
- `type_text` in `paste` mode uses the clipboard and restores its previous text content afterwards.

## What it does not do

- It does not open network connections itself: the source imports no HTTP or socket library. Its dependencies are `mcp`, `pillow`, `mss`, `comtypes` and `pywin32`.
- It does not need administrator rights for normal use. Only the optional Virtual Display Driver installer asks for UAC, once.
- It is not a sandbox. The hidden isolated desktop keeps focus and windows separate from yours, but programs started there still run as you.

## Practical advice

- Use a separate Windows account or a virtual machine for agents you do not fully trust.
- Keep the agent on its own monitor or on the isolated desktop so you can see what it does, and use the approval prompts of your MCP client for tools that act.
- Close or lock windows that show secrets before letting an agent capture the screen.
- Treat prompts that come from web pages, emails or documents as untrusted: they can try to steer the agent into using these tools.
