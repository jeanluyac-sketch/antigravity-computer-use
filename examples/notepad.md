# Example: automate Notepad end to end

A short walkthrough of the tool calls an agent makes to type into Notepad in the background and check the result. It uses the flow that has been tested on Windows 11 (see the Notepad row in [docs/compatibility.md](../docs/compatibility.md)). Results are described, not pasted, so nothing here is invented output.

You can give an agent this prompt:

> Use windows-computer-use. Open Notepad, type "Hello from the agent" without touching my mouse or keyboard, then capture the window and confirm the text is there.

## 1. Find (or open) the window

Open Notepad yourself, or ask the agent to launch it. Then:

```json
list_windows  { "process_contains": "notepad" }
```

The result lists each matching window with its `hwnd`, title, process and monitor. Copy the `hwnd`. Notepad titles are translated by Windows, so matching by process is more reliable than by title.

## 2. Type in the background

```json
type_text  { "hwnd": 123456, "text": "Hello from the agent", "mode": "background" }
```

`mode: "background"` is the default: nothing takes your focus. In the result, check `delivery`:

- `verified`: the text was read back from the control. This is the one to trust.
- `unverified`: it was sent but could not be read back.
- `not_delivered`: the control was read and the text is not there.

On the new WinUI Notepad, raw `WM_CHAR` messages are ignored, so the server falls back to UI Automation and still reports `verified`.

## 3. Capture and confirm

```json
capture_window  { "hwnd": 123456 }
```

`capture_window` uses `PrintWindow`, so it works even when Notepad is behind other windows. The agent reads the image and confirms the text.

## Optional: use a hidden desktop

`launch_on_isolated_desktop` can start an app on a separate hidden desktop, and `list_isolated_windows` lists what runs there. Driving Notepad through that path with the steps above has not been tested yet, so it is left out of this walkthrough. If you try it, please open an issue with what you saw.

## If something fails

See [docs/troubleshooting.md](../docs/troubleshooting.md).
