"""Mouse & keyboard input automation with Zero-Disturbance protection.

Protections against colliding with the user's active session (e.g., typing into Brave):
1. Background-first Win32 message modes (`mode="background"` / `mode="message"`): send WM_CHAR /
   WM_KEYDOWN / WM_LBUTTONDOWN directly to the target window/control without stealing focus.
2. User-Activity Guard (`respect_user_input=True`): checks Win32 `GetLastInputInfo()` before any
   foreground `SendInput` call and aborts (or waits) if the user is actively moving/typing.
3. Strict Foreground Focus Lock (`require_target_focus=True`): verifies `GetForegroundWindow()`
   belongs to the target `hwnd` BEFORE every `SendInput` chunk — if focus moved to another window
   (like Brave), aborts immediately so zero characters leak.
4. Atomic Focus & Cursor Save/Restore (`restore_focus=True`, `restore_cursor=True`): restores both
   the user's previous foreground window and mouse cursor position after `SendInput`.
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Any

from .input_config import DEFAULT_USER_IDLE_MS
from .win32_core import (
    focus_window,
    get_foreground_window_info,
    get_user_idle_ms,
    get_virtual_screen_rect,
    get_window_focused_child,
    get_window_info,
    is_window_or_process_foreground,
    restore_foreground_window,
    user32,
)

# ---------------------------------------------------------------------------
# SendInput Structures (64-bit safe: sizeof(INPUT) == 40 on x64)
# ---------------------------------------------------------------------------
ULONG_PTR = ctypes.c_size_t

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
INPUT_HARDWARE = 2

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102

MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
MK_MBUTTON = 0x0010

CWP_SKIPINVISIBLE = 0x0001
CWP_SKIPDISABLED = 0x0002
CWP_SKIPTRANSPARENT = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_u", _INPUT_UNION),
    ]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ScreenToClient.restype = wintypes.BOOL
user32.ChildWindowFromPointEx.argtypes = [wintypes.HWND, wintypes.POINT, wintypes.UINT]
user32.ChildWindowFromPointEx.restype = wintypes.HWND
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short


VK_MAP: dict[str, int] = {
    "backspace": 0x08,
    "bs": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "shift": 0x10,
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "menu": 0x12,
    "pause": 0x13,
    "capslock": 0x14,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "printscreen": 0x2C,
    "insert": 0x2D,
    "ins": 0x2D,
    "delete": 0x2E,
    "del": 0x2E,
    "win": 0x5B,
    "lwin": 0x5B,
    "rwin": 0x5C,
    "apps": 0x5D,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}

EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D}


def _send_inputs(items: list[INPUT]) -> int:
    if not items:
        return 0
    arr = (INPUT * len(items))(*items)
    return int(user32.SendInput(len(items), arr, ctypes.sizeof(INPUT)))


def _make_lparam(x: int, y: int) -> int:
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def _get_cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def _to_virtual_desktop_norm(screen_x: int, screen_y: int) -> tuple[int, int]:
    vrect = get_virtual_screen_rect()
    vx, vy = vrect.left, vrect.top
    vw = max(2, vrect.width)
    vh = max(2, vrect.height)
    nx = int(round((screen_x - vx) * 65535.0 / (vw - 1)))
    ny = int(round((screen_y - vy) * 65535.0 / (vh - 1)))
    nx = max(0, min(65535, nx))
    ny = max(0, min(65535, ny))
    return nx, ny


def _guard_user_activity(
    respect_user_input: bool,
    user_idle_ms: int,
    wait_for_idle_seconds: float,
) -> dict[str, Any] | None:
    """Abort or wait if the user is actively moving the mouse or typing."""
    if not respect_user_input or user_idle_ms <= 0:
        return None
    deadline = time.monotonic() + max(0.0, wait_for_idle_seconds)
    while True:
        idle = get_user_idle_ms()
        if idle >= user_idle_ms:
            return None
        if time.monotonic() >= deadline:
            return {
                "ok": False,
                "aborted": True,
                "reason": "user_active",
                "user_idle_ms": idle,
                "required_idle_ms": user_idle_ms,
                "foreground_window": get_foreground_window_info(),
                "hint": (
                    "User is actively using mouse/keyboard. Use mode='background'/'message' or "
                    "UIA fill_form/click_element, or wait_for_idle_seconds to avoid disturbing the user."
                ),
            }
        time.sleep(0.1)


def _guard_target_focus(hwnd: int | None, require_target_focus: bool) -> dict[str, Any] | None:
    """Abort if foreground focus does not belong to the target hwnd/process."""
    if not require_target_focus or hwnd is None:
        return None
    if is_window_or_process_foreground(hwnd):
        return None
    return {
        "ok": False,
        "aborted": True,
        "reason": "focus_lost",
        "target_hwnd": hwnd,
        "foreground_window": get_foreground_window_info(),
        "hint": (
            "Foreground focus belongs to a different window (e.g. user switched apps). "
            "Aborted SendInput to prevent leaking input into the wrong window."
        ),
    }


def resolve_screen_coords(
    x: int,
    y: int,
    hwnd: int | None = None,
    client_coords: bool = False,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> tuple[int, int]:
    px = int(round(x * scale_x))
    py = int(round(y * scale_y))
    if hwnd is None:
        return px, py
    info = get_window_info(hwnd)
    if info is None:
        raise ValueError(f"Invalid window handle: {hwnd}")
    rect = info.client_rect if client_coords else info.window_rect
    return rect.left + px, rect.top + py


def _find_deepest_child_and_client_pt(hwnd: int, screen_x: int, screen_y: int) -> tuple[int, int, int]:
    """Walk down child windows at screen_x, screen_y for accurate background WM_* delivery."""
    current = hwnd
    for _ in range(16):
        pt = wintypes.POINT(screen_x, screen_y)
        user32.ScreenToClient(current, ctypes.byref(pt))
        child = user32.ChildWindowFromPointEx(
            current,
            pt,
            CWP_SKIPINVISIBLE | CWP_SKIPDISABLED | CWP_SKIPTRANSPARENT,
        )
        if not child or child == current:
            return current, int(pt.x), int(pt.y)
        current = int(child)
    pt = wintypes.POINT(screen_x, screen_y)
    user32.ScreenToClient(current, ctypes.byref(pt))
    return current, int(pt.x), int(pt.y)


def click(
    x: int,
    y: int,
    hwnd: int | None = None,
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
) -> dict[str, Any]:
    """Click at coordinates via background Win32 messages (default when hwnd given) or guarded SendInput."""
    sx, sy = resolve_screen_coords(x, y, hwnd=hwnd, client_coords=client_coords, scale_x=scale_x, scale_y=scale_y)
    btn = button.lower().strip()
    if btn not in ("left", "right", "middle"):
        raise ValueError(f"Unsupported mouse button: {button!r}")

    effective_mode = mode.lower().strip()
    if effective_mode == "background":
        effective_mode = "message"

    if effective_mode == "message":
        if hwnd is None:
            raise ValueError("mode='message'/'background' requires a target hwnd.")
        target_hwnd, cx, cy = _find_deepest_child_and_client_pt(hwnd, sx, sy)
        lp = _make_lparam(cx, cy)
        down_msg, up_msg, dbl_msg, mk = {
            "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, MK_LBUTTON),
            "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, WM_RBUTTONDOWN, MK_RBUTTON),
            "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MBUTTONDOWN, MK_MBUTTON),
        }[btn]

        user32.PostMessageW(target_hwnd, WM_MOUSEMOVE, 0, lp)
        for i in range(max(1, clicks)):
            msg = dbl_msg if (i > 0 and btn == "left") else down_msg
            user32.PostMessageW(target_hwnd, msg, mk, lp)
            time.sleep(0.025)
            user32.PostMessageW(target_hwnd, up_msg, 0, lp)
            if i + 1 < clicks:
                time.sleep(0.05)

        return {
            "ok": True,
            "clicked": True,
            "mode": "message",
            "target_hwnd": target_hwnd,
            "screen_x": sx,
            "screen_y": sy,
            "client_x": cx,
            "client_y": cy,
            "button": btn,
            "clicks": clicks,
        }

    # Guarded SendInput
    idle_abort = _guard_user_activity(respect_user_input, user_idle_ms, wait_for_idle_seconds)
    if idle_abort:
        return {"clicked": False, **idle_abort}

    prev_fg = int(user32.GetForegroundWindow() or 0) if restore_focus else 0
    saved_pos = _get_cursor_pos() if restore_cursor else None

    try:
        if hwnd is not None and focus:
            focus_window(hwnd)
            time.sleep(0.04)

        focus_abort = _guard_target_focus(hwnd, require_target_focus)
        if focus_abort:
            return {"clicked": False, **focus_abort}

        nx, ny = _to_virtual_desktop_norm(sx, sy)
        down_flag, up_flag = {
            "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
            "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
            "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
        }[btn]

        move_inp = INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=nx,
                dy=ny,
                mouseData=0,
                dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                time=0,
                dwExtraInfo=0,
            ),
        )
        _send_inputs([move_inp])
        time.sleep(0.015)

        for i in range(max(1, clicks)):
            focus_abort = _guard_target_focus(hwnd, require_target_focus)
            if focus_abort:
                return {"clicked": False, **focus_abort}
            down_inp = INPUT(
                type=INPUT_MOUSE,
                mi=MOUSEINPUT(
                    dx=nx,
                    dy=ny,
                    mouseData=0,
                    dwFlags=down_flag | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                    time=0,
                    dwExtraInfo=0,
                ),
            )
            up_inp = INPUT(
                type=INPUT_MOUSE,
                mi=MOUSEINPUT(
                    dx=nx,
                    dy=ny,
                    mouseData=0,
                    dwFlags=up_flag | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                    time=0,
                    dwExtraInfo=0,
                ),
            )
            _send_inputs([down_inp, up_inp])
            if i + 1 < clicks:
                time.sleep(0.05)

        return {
            "ok": True,
            "clicked": True,
            "mode": "sendinput",
            "screen_x": sx,
            "screen_y": sy,
            "button": btn,
            "clicks": clicks,
            "cursor_restored": saved_pos is not None,
            "focus_restored": bool(prev_fg and prev_fg != hwnd),
        }
    finally:
        if saved_pos is not None:
            time.sleep(0.015)
            user32.SetCursorPos(saved_pos[0], saved_pos[1])
        if prev_fg and prev_fg != hwnd:
            restore_foreground_window(prev_fg)


def drag(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    hwnd: int | None = None,
    client_coords: bool = False,
    button: str = "left",
    duration: float = 0.25,
    steps: int = 12,
    restore_cursor: bool = True,
    restore_focus: bool = True,
    focus: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
    require_target_focus: bool = True,
) -> dict[str, Any]:
    idle_abort = _guard_user_activity(respect_user_input, user_idle_ms, wait_for_idle_seconds)
    if idle_abort:
        return {"dragged": False, **idle_abort}

    sx1, sy1 = resolve_screen_coords(x1, y1, hwnd=hwnd, client_coords=client_coords)
    sx2, sy2 = resolve_screen_coords(x2, y2, hwnd=hwnd, client_coords=client_coords)
    btn = button.lower().strip()
    down_flag, up_flag = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
        "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
    }[btn]

    prev_fg = int(user32.GetForegroundWindow() or 0) if restore_focus else 0
    saved_pos = _get_cursor_pos() if restore_cursor else None

    try:
        if hwnd is not None and focus:
            focus_window(hwnd)
            time.sleep(0.04)

        focus_abort = _guard_target_focus(hwnd, require_target_focus)
        if focus_abort:
            return {"dragged": False, **focus_abort}

        nx1, ny1 = _to_virtual_desktop_norm(sx1, sy1)
        _send_inputs([
            INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=nx1, dy=ny1, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, time=0, dwExtraInfo=0)),
            INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=nx1, dy=ny1, mouseData=0, dwFlags=down_flag | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, time=0, dwExtraInfo=0)),
        ])

        n = max(2, steps)
        delay = max(0.005, duration / n)
        for i in range(1, n + 1):
            t = i / float(n)
            cx = int(round(sx1 + (sx2 - sx1) * t))
            cy = int(round(sy1 + (sy2 - sy1) * t))
            nx, ny = _to_virtual_desktop_norm(cx, cy)
            _send_inputs([
                INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=nx, dy=ny, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, time=0, dwExtraInfo=0))
            ])
            time.sleep(delay)

        nx2, ny2 = _to_virtual_desktop_norm(sx2, sy2)
        _send_inputs([
            INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=nx2, dy=ny2, mouseData=0, dwFlags=up_flag | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, time=0, dwExtraInfo=0))
        ])

        return {
            "ok": True,
            "dragged": True,
            "from": [sx1, sy1],
            "to": [sx2, sy2],
            "button": btn,
            "cursor_restored": saved_pos is not None,
            "focus_restored": bool(prev_fg and prev_fg != hwnd),
        }
    finally:
        if saved_pos is not None:
            time.sleep(0.015)
            user32.SetCursorPos(saved_pos[0], saved_pos[1])
        if prev_fg and prev_fg != hwnd:
            restore_foreground_window(prev_fg)


def scroll(
    delta: int,
    x: int | None = None,
    y: int | None = None,
    hwnd: int | None = None,
    client_coords: bool = False,
    mode: str = "message",
    restore_cursor: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
) -> dict[str, Any]:
    """Scroll vertically (positive=up, negative=down; 120 = 1 notch). Defaults to background message mode when hwnd given."""
    wheel_delta = int(delta)
    if abs(wheel_delta) < 20:
        wheel_delta *= 120

    sx, sy = None, None
    if x is not None and y is not None:
        sx, sy = resolve_screen_coords(x, y, hwnd=hwnd, client_coords=client_coords)
    elif hwnd is not None:
        info = get_window_info(hwnd)
        if info:
            sx = (info.client_rect.left + info.client_rect.right) // 2
            sy = (info.client_rect.top + info.client_rect.bottom) // 2

    effective_mode = mode.lower().strip()
    if effective_mode in ("message", "background") and hwnd is not None:
        target = hwnd
        if sx is not None and sy is not None:
            target, _, _ = _find_deepest_child_and_client_pt(hwnd, sx, sy)
        wp = ((wheel_delta & 0xFFFF) << 16)
        lp = _make_lparam(sx or 0, sy or 0)
        user32.PostMessageW(target, WM_MOUSEWHEEL, wp, lp)
        return {"ok": True, "scrolled": True, "mode": "message", "delta": wheel_delta, "target_hwnd": target}

    idle_abort = _guard_user_activity(respect_user_input, user_idle_ms, wait_for_idle_seconds)
    if idle_abort:
        return {"scrolled": False, **idle_abort}

    saved_pos = _get_cursor_pos() if restore_cursor else None
    try:
        if sx is not None and sy is not None:
            nx, ny = _to_virtual_desktop_norm(sx, sy)
            _send_inputs([
                INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=nx, dy=ny, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, time=0, dwExtraInfo=0))
            ])
            time.sleep(0.015)

        _send_inputs([
            INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=0, dy=0, mouseData=wintypes.DWORD(wheel_delta & 0xFFFFFFFF).value, dwFlags=MOUSEEVENTF_WHEEL, time=0, dwExtraInfo=0))
        ])
        return {"ok": True, "scrolled": True, "mode": "sendinput", "delta": wheel_delta}
    finally:
        if saved_pos is not None:
            time.sleep(0.015)
            user32.SetCursorPos(saved_pos[0], saved_pos[1])


def _resolve_vk(key_name: str) -> int:
    k = key_name.strip().lower()
    if k in VK_MAP:
        return VK_MAP[k]
    if len(k) == 1:
        vk_res = user32.VkKeyScanW(k)
        if vk_res != -1:
            return vk_res & 0xFF
        if "a" <= k <= "z":
            return ord(k.upper())
        if "0" <= k <= "9":
            return ord(k)
    raise ValueError(f"Unknown key name: {key_name!r}")


def press_keys(
    keys: str,
    hwnd: int | None = None,
    mode: str = "background",
    focus: bool = True,
    restore_focus: bool = True,
    respect_user_input: bool = True,
    user_idle_ms: int = DEFAULT_USER_IDLE_MS,
    wait_for_idle_seconds: float = 0.0,
    require_target_focus: bool = True,
    allow_global: bool = False,
) -> dict[str, Any]:
    """Send a key or chord. Requires hwnd unless allow_global=True to prevent leaking keys into user apps."""
    if hwnd is None and not allow_global:
        return {
            "ok": False,
            "pressed": False,
            "aborted": True,
            "reason": "missing_target_hwnd",
            "hint": "Provide hwnd or title_contains to target a specific window (or pass allow_global=True explicitly).",
        }

    parts = [p.strip() for p in keys.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty key sequence.")
    vks = [_resolve_vk(p) for p in parts]

    effective_mode = mode.lower().strip()
    if effective_mode in ("background", "message") and hwnd is not None and len(vks) == 1:
        target = get_window_focused_child(hwnd)
        user32.PostMessageW(target, WM_KEYDOWN, vks[0], 0)
        time.sleep(0.015)
        user32.PostMessageW(target, WM_KEYUP, vks[0], 0)
        return {"ok": True, "pressed": True, "mode": "background", "keys": keys, "target_hwnd": target}

    # Guarded SendInput (needed for multi-key chords like ctrl+a or when mode='sendinput')
    idle_abort = _guard_user_activity(respect_user_input, user_idle_ms, wait_for_idle_seconds)
    if idle_abort:
        return {"pressed": False, **idle_abort}

    prev_fg = int(user32.GetForegroundWindow() or 0) if restore_focus else 0
    try:
        if hwnd is not None and focus:
            focus_window(hwnd)
            time.sleep(0.04)

        focus_abort = _guard_target_focus(hwnd, require_target_focus)
        if focus_abort:
            return {"pressed": False, **focus_abort}

        inputs: list[INPUT] = []
        for vk in vks:
            flags = KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0
            inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)))
        for vk in reversed(vks):
            flags = KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0)
            inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)))

        sent = _send_inputs(inputs)
        return {
            "ok": True,
            "pressed": True,
            "mode": "sendinput",
            "keys": keys,
            "events_sent": sent,
            "focus_restored": bool(prev_fg and prev_fg != hwnd),
        }
    finally:
        if prev_fg and prev_fg != hwnd:
            restore_foreground_window(prev_fg)


def type_text(
    text: str,
    hwnd: int | None = None,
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
) -> dict[str, Any]:
    """Type Unicode text safely.

    - mode='background'/'message' (default): posts WM_CHAR directly to the target window's focused
      child control without stealing OS focus or touching the user's keyboard/mouse.
    - mode='paste': clipboard paste protected by User-Activity Guard + Strict Focus Lock + Focus Restore.
    - mode='sendinput': Unicode KEYEVENTF_UNICODE in 16-char chunks, verifying target window focus
      BEFORE EVERY CHUNK so focus loss (e.g. user opening Brave) aborts immediately.
    """
    if hwnd is None and not allow_global:
        return {
            "ok": False,
            "typed": False,
            "aborted": True,
            "reason": "missing_target_hwnd",
            "hint": "Provide hwnd or title_contains so text is never typed blindly into another app (or pass allow_global=True).",
        }

    effective_mode = mode.lower().strip()
    if effective_mode in ("background", "message"):
        if hwnd is None:
            raise ValueError("mode='background'/'message' requires hwnd.")
        from . import uia_forms
        from .delivery import classify_delivery

        target = get_window_focused_child(hwnd)
        before = uia_forms.read_text_value(hwnd) if not clear_first else ""
        if clear_first:
            # EM_SETSEL(0, -1) + WM_CLEAR works on standard Win32 Edit/RichEdit controls in background
            user32.SendMessageW(target, 0x00B1, 0, -1)
            user32.SendMessageW(target, 0x0303, 0, 0)
            before = uia_forms.read_text_value(hwnd)
        for ch in text:
            if ch == "\n":
                user32.PostMessageW(target, WM_KEYDOWN, 0x0D, 0)
                user32.PostMessageW(target, WM_KEYUP, 0x0D, 0)
            elif ch == "\t":
                user32.PostMessageW(target, WM_KEYDOWN, 0x09, 0)
                user32.PostMessageW(target, WM_KEYUP, 0x09, 0)
            else:
                user32.PostMessageW(target, WM_CHAR, ord(ch), 0)
        if press_enter:
            user32.PostMessageW(target, WM_KEYDOWN, 0x0D, 0)
            user32.PostMessageW(target, WM_KEYUP, 0x0D, 0)
        # Posted messages are fire-and-forget: read the control back instead of assuming delivery.
        time.sleep(0.15 + 0.002 * len(text))
        after = uia_forms.read_text_value(hwnd)
        payload = text + ("\n" if press_enter else "")
        delivery = classify_delivery(before, after, payload)
        method = "wm_char"
        if delivery == "not_delivered":
            # The app ignores posted keystrokes (e.g. WinUI Notepad): fall back to UI Automation.
            if uia_forms.append_text_value(hwnd, payload, replace=bool(clear_first)):
                after = uia_forms.read_text_value(hwnd)
                delivery = classify_delivery(before, after, payload)
                method = "uia_value_pattern"
        result = {
            "ok": delivery != "not_delivered",
            "typed": {"verified": True, "unverified": None, "not_delivered": False}[delivery],
            "delivery": delivery,
            "method": method,
            "mode": "background",
            "target_hwnd": target,
            "length": len(text),
            "press_enter": press_enter,
        }
        if delivery == "unverified":
            result["hint"] = "Messages were posted but the control's text could not be read back; capture_window to confirm."
        if delivery == "not_delivered":
            result["hint"] = "The app ignored background input. Use fill_form (UI Automation) or mode='paste'/'sendinput'."
        return result

    # Guarded foreground modes: paste / sendinput
    idle_abort = _guard_user_activity(respect_user_input, user_idle_ms, wait_for_idle_seconds)
    if idle_abort:
        return {"typed": False, **idle_abort}

    prev_fg = int(user32.GetForegroundWindow() or 0) if restore_focus else 0
    try:
        if hwnd is not None and focus:
            focus_window(hwnd)
            time.sleep(0.04)

        focus_abort = _guard_target_focus(hwnd, require_target_focus)
        if focus_abort:
            return {"typed": False, **focus_abort}

        if clear_first:
            press_keys(
                "ctrl+a",
                hwnd=hwnd,
                mode="sendinput",
                focus=False,
                restore_focus=False,
                respect_user_input=False,
                require_target_focus=require_target_focus,
                allow_global=allow_global,
            )
            time.sleep(0.02)
            press_keys(
                "backspace",
                hwnd=hwnd,
                mode="sendinput",
                focus=False,
                restore_focus=False,
                respect_user_input=False,
                require_target_focus=require_target_focus,
                allow_global=allow_global,
            )
            time.sleep(0.02)

        if effective_mode == "paste":
            import win32clipboard
            import win32con

            focus_abort = _guard_target_focus(hwnd, require_target_focus)
            if focus_abort:
                return {"typed": False, **focus_abort}

            old_clip: str | None = None
            try:
                win32clipboard.OpenClipboard()
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    old_clip = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
            finally:
                win32clipboard.CloseClipboard()

            press_keys(
                "ctrl+v",
                hwnd=hwnd,
                mode="sendinput",
                focus=False,
                restore_focus=False,
                respect_user_input=False,
                require_target_focus=require_target_focus,
                allow_global=allow_global,
            )
            time.sleep(0.06)

            if old_clip is not None:
                try:
                    win32clipboard.OpenClipboard()
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, old_clip)
                finally:
                    win32clipboard.CloseClipboard()
        else:
            # Guarded Unicode SendInput in small 16-char chunks, verifying target focus before EVERY chunk
            utf16 = text.encode("utf-16-le")
            inputs: list[INPUT] = []
            for i in range(0, len(utf16), 2):
                code_unit = int.from_bytes(utf16[i : i + 2], "little")
                if code_unit == 0x000A:
                    inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0x0D, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)))
                    inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0x0D, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)))
                elif code_unit == 0x0009:
                    inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0x09, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)))
                    inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0x09, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)))
                else:
                    inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)))
                    inputs.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)))

            # 32 events = 16 characters per focus-verified chunk
            chunk_events = 32
            chars_sent = 0
            for idx in range(0, len(inputs), chunk_events):
                focus_abort = _guard_target_focus(hwnd, require_target_focus)
                if focus_abort:
                    return {
                        "typed": False,
                        "chars_sent": chars_sent,
                        **focus_abort,
                    }
                chunk = inputs[idx : idx + chunk_events]
                _send_inputs(chunk)
                chars_sent += len(chunk) // 2
                if idx + chunk_events < len(inputs):
                    time.sleep(0.008)

        if press_enter:
            focus_abort = _guard_target_focus(hwnd, require_target_focus)
            if focus_abort:
                return {"typed": False, **focus_abort}
            time.sleep(0.02)
            press_keys(
                "enter",
                hwnd=hwnd,
                mode="sendinput",
                focus=False,
                restore_focus=False,
                respect_user_input=False,
                require_target_focus=require_target_focus,
                allow_global=allow_global,
            )

        return {
            "ok": True,
            "typed": True,
            "mode": effective_mode,
            "length": len(text),
            "press_enter": press_enter,
            "focus_restored": bool(prev_fg and prev_fg != hwnd),
        }
    finally:
        if prev_fg and prev_fg != hwnd:
            restore_foreground_window(prev_fg)
