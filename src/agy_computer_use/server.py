"""MCP stdio server exposing Zero-Disturbance Windows Computer Use tools."""

from __future__ import annotations

import functools
import json
import sys
from typing import Any

from mcp import types

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - fallback for mcp < 2.0
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef]

try:
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # pragma: no cover - fallback for mcp < 2.0
    from mcp.server.fastmcp.exceptions import ToolError  # type: ignore[no-redef]

from . import capture, input_ctrl, isolated_desktop, uia_forms, vdisplay, win32_core
from ._introspection import NOT_WINDOWS_ERROR
from .input_config import DEFAULT_USER_IDLE_MS

mcp = MCPServer("computer-use")


def windows_tool():
    """Register an MCP tool that fails with a clear error off Windows (introspection mode lists it anyway).

    A ``ValueError`` raised by a tool is a deliberate, user-facing failure (for example "No matching
    window found"). It is re-raised as ``ToolError`` so MCP 2.x clients see its message instead of the
    generic "Error executing tool ..." text it substitutes for unexpected exceptions.
    """

    def decorator(fn):
        @functools.wraps(fn)
        def guarded(*args, **kwargs):
            if sys.platform != "win32":
                raise ToolError(NOT_WINDOWS_ERROR)
            try:
                return fn(*args, **kwargs)
            except ValueError as exc:
                raise ToolError(str(exc)) from exc

        return mcp.tool()(guarded)

    return decorator


def _json_text(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _resolve_hwnd(
    hwnd: int | None = None,
    title_contains: str | None = None,
    process_contains: str | None = None,
) -> int:
    win = win32_core.resolve_window(
        hwnd=hwnd,
        title_contains=title_contains,
        process_contains=process_contains,
    )
    return win.hwnd


@windows_tool()
def display_status() -> str:
    """List all physical and virtual monitors, Virtual Display Driver status, and recommended agent monitor."""
    return _json_text(vdisplay.get_display_status())


@windows_tool()
def user_idle_status() -> str:
    """Check how many milliseconds the user has been idle and which window currently has foreground focus."""
    return _json_text(
        {
            "user_idle_ms": win32_core.get_user_idle_ms(),
            "foreground_window": win32_core.get_foreground_window_info(),
        }
    )


@windows_tool()
def list_windows(
    title_contains: str | None = None,
    process_contains: str | None = None,
    monitor_index: int | None = None,
    visible_only: bool = True,
) -> str:
    """List open Windows desktop windows with HWND, title, process, monitor index, and bounding rects."""
    wins = win32_core.list_windows(
        title_contains=title_contains,
        process_contains=process_contains,
        monitor_index=monitor_index,
        visible_only=visible_only,
    )
    return _json_text({"count": len(wins), "windows": [w.to_dict() for w in wins]})


@windows_tool()
def move_window_to_display(
    hwnd: int | None = None,
    title_contains: str | None = None,
    process_contains: str | None = None,
    monitor_index: int | None = None,
    width: int | None = None,
    height: int | None = None,
    maximize: bool = False,
    activate: bool = False,
) -> str:
    """Move (and optionally resize/maximize) a window onto the virtual or designated agent monitor."""
    target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains, process_contains=process_contains)
    res = vdisplay.move_window_to_monitor(
        target,
        monitor_index=monitor_index,
        width=width,
        height=height,
        maximize=maximize,
        activate=activate,
    )
    return _json_text(res)


@windows_tool()
def launch_app_on_display(
    command: str,
    args: list[str] | None = None,
    monitor_index: int | None = None,
    wait_title_contains: str | None = None,
    timeout_seconds: float = 10.0,
    width: int | None = None,
    height: int | None = None,
    maximize: bool = False,
) -> str:
    """Launch an application and automatically move its window onto the virtual or target display."""
    res = vdisplay.launch_app_on_display(
        command=command,
        args=args,
        monitor_index=monitor_index,
        wait_title_contains=wait_title_contains,
        timeout_seconds=timeout_seconds,
        width=width,
        height=height,
        maximize=maximize,
    )
    return _json_text(res)


@windows_tool()
def launch_on_isolated_desktop(
    command: str,
    args: list[str] | None = None,
    desktop_name: str = "AntigravityDesktop",
    cwd: str | None = None,
) -> str:
    """Launch an app on a completely hidden Win32 desktop (WinSta0\\AntigravityDesktop).

    Apps running on an isolated desktop have their own independent window stack and focus, so they
    physically cannot steal focus or interfere with the user's desktop, mouse, or browser.
    """
    res = isolated_desktop.launch_on_isolated_desktop(
        command=command,
        args=args,
        desktop_name=desktop_name,
        cwd=cwd,
    )
    return _json_text(res)


@windows_tool()
def list_isolated_windows(
    desktop_name: str = "AntigravityDesktop",
    title_contains: str | None = None,
    process_contains: str | None = None,
) -> str:
    """List visible windows running on the isolated hidden Windows desktop."""
    wins = isolated_desktop.list_isolated_windows(
        desktop_name=desktop_name,
        title_contains=title_contains,
        process_contains=process_contains,
    )
    return _json_text({"desktop": f"WinSta0\\{desktop_name}", "count": len(wins), "windows": wins})


@windows_tool()
def capture_window(
    hwnd: int | None = None,
    title_contains: str | None = None,
    process_contains: str | None = None,
    client_only: bool = False,
    include_grid: bool = False,
    annotate_elements: bool = False,
    max_width: int = 1600,
    max_height: int = 0,
    save_path: str | None = None,
) -> list[types.ImageContent | types.TextContent]:
    """Capture a specific window via PrintWindow (works even when occluded or on a virtual display)."""
    target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains, process_contains=process_contains)
    annotations = None
    uia_summary: dict[str, Any] | None = None
    if annotate_elements:
        uia_summary = uia_forms.inspect_ui(target, interactive_only=True)
        annotations = uia_summary["elements"]

    res = capture.capture_window(
        target,
        client_only=client_only,
        include_grid=include_grid,
        annotations=annotations,
        max_width=max_width,
        max_height=max_height,
        save_path=save_path,
    )
    b64 = res.pop("image_base64")
    if uia_summary is not None:
        res["elements"] = uia_summary["elements"]

    return [
        types.ImageContent(type="image", data=b64, mimeType="image/png"),
        types.TextContent(type="text", text=_json_text(res)),
    ]


@windows_tool()
def capture_monitor(
    monitor_index: int | None = None,
    include_grid: bool = False,
    max_width: int = 1600,
    max_height: int = 0,
    save_path: str | None = None,
) -> list[types.ImageContent | types.TextContent]:
    """Capture an entire monitor (defaults to virtual display if active, else secondary/primary)."""
    res = capture.capture_monitor(
        monitor_index=monitor_index,
        include_grid=include_grid,
        max_width=max_width,
        max_height=max_height,
        save_path=save_path,
    )
    b64 = res.pop("image_base64")
    return [
        types.ImageContent(type="image", data=b64, mimeType="image/png"),
        types.TextContent(type="text", text=_json_text(res)),
    ]


@windows_tool()
def inspect_ui(
    hwnd: int | None = None,
    title_contains: str | None = None,
    process_contains: str | None = None,
    interactive_only: bool = True,
    max_depth: int = 10,
    max_elements: int = 150,
    with_screenshot: bool = False,
) -> list[types.ImageContent | types.TextContent] | str:
    """Inspect Windows UI Automation controls of a target window and assign cached element IDs (e1, e2, ...)."""
    target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains, process_contains=process_contains)
    uia_res = uia_forms.inspect_ui(
        target,
        interactive_only=interactive_only,
        max_depth=max_depth,
        max_elements=max_elements,
    )
    if not with_screenshot:
        return _json_text(uia_res)

    cap = capture.capture_window(target, annotations=uia_res["elements"], max_width=1600)
    b64 = cap.pop("image_base64")
    return [
        types.ImageContent(type="image", data=b64, mimeType="image/png"),
        types.TextContent(type="text", text=_json_text({"capture": cap, "ui": uia_res})),
    ]


@windows_tool()
def click(
    x: int,
    y: int,
    hwnd: int | None = None,
    title_contains: str | None = None,
    client_coords: bool = False,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    button: str = "left",
    clicks: int = 1,
    mode: str = "message",
    restore_cursor: bool = True,
    restore_focus: bool = True,
    focus: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
    require_target_focus: bool = True,
) -> str:
    """Click at coordinates. Defaults to silent background mode='message' (zero focus steal).

    If mode='sendinput' is needed, User-Activity Guard + Strict Focus Lock + Focus/Cursor Restore
    protect the user's active window from interference.
    """
    target = None
    if hwnd is not None or title_contains is not None:
        target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains)
    res = input_ctrl.click(
        x=x,
        y=y,
        hwnd=target,
        client_coords=client_coords,
        scale_x=scale_x,
        scale_y=scale_y,
        button=button,
        clicks=clicks,
        mode=mode,
        restore_cursor=restore_cursor,
        restore_focus=restore_focus,
        focus=focus,
        respect_user_input=respect_user_input,
        user_idle_ms=user_idle_ms,
        wait_for_idle_seconds=wait_for_idle_seconds,
        require_target_focus=require_target_focus,
    )
    return _json_text(res)


@windows_tool()
def click_element(
    hwnd: int | None = None,
    title_contains: str | None = None,
    element_id: str | None = None,
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    fallback_to_sendinput: bool = True,
    restore_cursor: bool = True,
) -> str:
    """Click/invoke a UI element by cached element_id (from inspect_ui), name, or automation_id.

    Uses background UI Automation patterns first (zero cursor/focus hijack) with guarded SendInput fallback.
    """
    target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains)
    res = uia_forms.click_element(
        target,
        element_id=element_id,
        name=name,
        automation_id=automation_id,
        control_type=control_type,
        fallback_to_sendinput=fallback_to_sendinput,
        restore_cursor=restore_cursor,
    )
    return _json_text(res)


@windows_tool()
def drag(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    hwnd: int | None = None,
    title_contains: str | None = None,
    client_coords: bool = False,
    button: str = "left",
    duration: float = 0.25,
    restore_cursor: bool = True,
    restore_focus: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
) -> str:
    """Drag mouse from (x1, y1) to (x2, y2) with User-Activity Guard and cursor/focus restore."""
    target = None
    if hwnd is not None or title_contains is not None:
        target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains)
    res = input_ctrl.drag(
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        hwnd=target,
        client_coords=client_coords,
        button=button,
        duration=duration,
        restore_cursor=restore_cursor,
        restore_focus=restore_focus,
        respect_user_input=respect_user_input,
        user_idle_ms=user_idle_ms,
        wait_for_idle_seconds=wait_for_idle_seconds,
    )
    return _json_text(res)


@windows_tool()
def scroll(
    delta: int,
    x: int | None = None,
    y: int | None = None,
    hwnd: int | None = None,
    title_contains: str | None = None,
    client_coords: bool = False,
    mode: str = "message",
    restore_cursor: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
) -> str:
    """Scroll vertically (defaults to background mode='message' when hwnd/title_contains is given)."""
    target = None
    if hwnd is not None or title_contains is not None:
        target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains)
    res = input_ctrl.scroll(
        delta=delta,
        x=x,
        y=y,
        hwnd=target,
        client_coords=client_coords,
        mode=mode,
        restore_cursor=restore_cursor,
        respect_user_input=respect_user_input,
        user_idle_ms=user_idle_ms,
        wait_for_idle_seconds=wait_for_idle_seconds,
    )
    return _json_text(res)


@windows_tool()
def type_text(
    text: str,
    hwnd: int | None = None,
    title_contains: str | None = None,
    mode: str = "background",
    clear_first: bool = False,
    press_enter: bool = False,
    focus: bool = True,
    restore_focus: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
    require_target_focus: bool = True,
    allow_global: bool = False,
) -> str:
    """Type Unicode text safely. Requires hwnd/title_contains unless allow_global=True.

    - mode='background' (default): posts WM_CHAR directly to the target window without stealing focus.
    - mode='paste': clipboard paste guarded by User-Activity Guard + Strict Focus Lock + Focus Restore.
    - mode='sendinput': Unicode typing in 16-char chunks with focus verification before EVERY chunk.
    """
    target = None
    if hwnd is not None or title_contains is not None:
        target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains)
    res = input_ctrl.type_text(
        text=text,
        hwnd=target,
        mode=mode,
        clear_first=clear_first,
        press_enter=press_enter,
        focus=focus,
        restore_focus=restore_focus,
        respect_user_input=respect_user_input,
        user_idle_ms=user_idle_ms,
        wait_for_idle_seconds=wait_for_idle_seconds,
        require_target_focus=require_target_focus,
        allow_global=allow_global,
    )
    return _json_text(res)


@windows_tool()
def press_keys(
    keys: str,
    hwnd: int | None = None,
    title_contains: str | None = None,
    mode: str = "background",
    focus: bool = True,
    restore_focus: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
    require_target_focus: bool = True,
    allow_global: bool = False,
) -> str:
    """Press a key or chord. Requires hwnd/title_contains unless allow_global=True.

    Single keys default to background WM_KEYDOWN/WM_KEYUP; chords use guarded SendInput with focus restore.
    """
    target = None
    if hwnd is not None or title_contains is not None:
        target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains)
    res = input_ctrl.press_keys(
        keys=keys,
        hwnd=target,
        mode=mode,
        focus=focus,
        restore_focus=restore_focus,
        respect_user_input=respect_user_input,
        user_idle_ms=user_idle_ms,
        wait_for_idle_seconds=wait_for_idle_seconds,
        require_target_focus=require_target_focus,
        allow_global=allow_global,
    )
    return _json_text(res)


@windows_tool()
def fill_form(
    fields: list[dict[str, Any]],
    hwnd: int | None = None,
    title_contains: str | None = None,
    process_contains: str | None = None,
    submit_button: str | None = None,
    submit_element_id: str | None = None,
    submit_automation_id: str | None = None,
    restore_cursor: bool = True,
) -> str:
    """Batch-fill multiple form fields (Edit, CheckBox, RadioButton, ComboBox) via UIA and optionally submit."""
    target = _resolve_hwnd(hwnd=hwnd, title_contains=title_contains, process_contains=process_contains)
    res = uia_forms.fill_form(
        hwnd=target,
        fields=fields,
        submit_button=submit_button,
        submit_element_id=submit_element_id,
        submit_automation_id=submit_automation_id,
        restore_cursor=restore_cursor,
    )
    return _json_text(res)


def serve() -> None:
    mcp.run(transport="stdio")


def main(argv: list[str] | None = None) -> None:
    """Kept for backwards compatibility with the old console-script target."""
    from .launcher import main as launcher_main

    code = launcher_main(argv)
    if code:
        raise SystemExit(code)


if __name__ == "__main__":
    main()
