# FAQ

Answers here come from what the project does today and from the [compatibility table](compatibility.md). Where something is untested, it says so.

## Does it work on macOS or Linux?

No. The server drives Win32 and UI Automation, so it needs Windows 10 or 11. On other systems it starts in *introspection mode* (tool list and schemas only, every tool call returns an error), which exists so MCP directories can inspect it.

## Will it take over my mouse and keyboard?

Not by default. Clicks and typing are posted to the target window in the background. Foreground input (`SendInput`) first checks that you have not touched the mouse or keyboard recently, and aborts with `reason: "user_active"` if you have. During typing it re-checks focus every 16 characters and aborts with `reason: "focus_lost"` if it moved.

## Does it work with multiple monitors?

Yes. `display_status` lists the physical and virtual monitors, `list_windows` reports the monitor of each window, and `move_window_to_display` or `launch_app_on_display` puts an app on the monitor you choose.

## Do I need administrator rights?

Not for normal use. The hidden isolated desktop (`launch_on_isolated_desktop`) needs no admin rights. Only installing the optional Virtual Display Driver asks for UAC, once, through `scripts\install-vdd-admin.cmd`.

## How do I know if typing actually reached the app?

`type_text` reports a `delivery` field: `verified` (the text was read back from the control), `unverified` (sent, but the control cannot be read) or `not_delivered`. Treat only `verified` as proof.

## The screenshot is black. What now?

Some GPU-rendered apps return black from `PrintWindow`. Ask the agent to try `client_only=true`, or to use `capture_monitor` instead.

## Does it work with games, or with apps running as administrator?

Untested. The compatibility table lists what has been checked so far; if you try one, please open an issue with the result so it can be added.

## My window titles are in another language.

Window titles and process names are localized by Windows, so a title like "Notepad" may differ on your system. Use `list_windows` first and copy the exact title or HWND from it.
