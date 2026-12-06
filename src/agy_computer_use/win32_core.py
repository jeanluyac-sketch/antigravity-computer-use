"""Low-level Windows API (Win32) helpers: DPI awareness, monitors, windows, coordinates."""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
shcore = ctypes.WinDLL("shcore", use_last_error=True)

# ---------------------------------------------------------------------------
# DPI Awareness (must be called early so all coordinates are physical pixels)
# ---------------------------------------------------------------------------
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
_dpi_initialized = False


def ensure_dpi_awareness() -> None:
    global _dpi_initialized
    if _dpi_initialized:
        return
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if not user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
            user32.SetProcessDPIAware()
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass
    _dpi_initialized = True


ensure_dpi_awareness()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_MAXIMIZE = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

MONITORINFOF_PRIMARY = 0x00000001
MONITOR_DEFAULTTONEAREST = 0x00000002

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004
DISPLAY_DEVICE_MIRRORING_DRIVER = 0x00000008

VIRTUAL_DISPLAY_KEYWORDS = (
    "virtual display",
    "mttvdd",
    "iddsample",
    "parsec",
    "spacedesk",
    "usbmmidd",
    "amyuni",
    "luminon",
    "indirect display",
    "vdd",
)


# ---------------------------------------------------------------------------
# Win32 Structures
# ---------------------------------------------------------------------------
class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


# Signatures
user32.EnumDisplayMonitors.argtypes = [
    wintypes.HDC,
    ctypes.POINTER(wintypes.RECT),
    ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM),
    wintypes.LPARAM,
]
user32.EnumDisplayMonitors.restype = wintypes.BOOL

user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFOEXW)]
user32.GetMonitorInfoW.restype = wintypes.BOOL

user32.EnumDisplayDevicesW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.POINTER(DISPLAY_DEVICEW),
    wintypes.DWORD,
]
user32.EnumDisplayDevicesW.restype = wintypes.BOOL

user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.restype = wintypes.BOOL

user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = wintypes.BOOL

user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL

user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL

user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsZoomed.restype = wintypes.BOOL

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL

user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL

user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
user32.GetLastInputInfo.restype = wintypes.BOOL

user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.GetGUIThreadInfo.restype = wintypes.BOOL

kernel32.GetTickCount64.argtypes = []
kernel32.GetTickCount64.restype = ctypes.c_uint64

dwmapi.DwmGetWindowAttribute.argtypes = [
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

shcore.GetDpiForMonitor.argtypes = [
    wintypes.HMONITOR,
    ctypes.c_int,
    ctypes.POINTER(wintypes.UINT),
    ctypes.POINTER(wintypes.UINT),
]
shcore.GetDpiForMonitor.restype = ctypes.c_long

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------
@dataclass
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    def to_dict(self) -> dict[str, int]:
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
            "width": self.width,
            "height": self.height,
        }


@dataclass
class MonitorInfo:
    index: int
    hmonitor: int
    device_name: str
    adapter_name: str
    monitor_name: str
    is_primary: bool
    is_virtual: bool
    dpi_x: int
    dpi_y: int
    scale: float
    rect: Rect
    work_rect: Rect

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "hmonitor": self.hmonitor,
            "device_name": self.device_name,
            "adapter_name": self.adapter_name,
            "monitor_name": self.monitor_name,
            "is_primary": self.is_primary,
            "is_virtual": self.is_virtual,
            "dpi_x": self.dpi_x,
            "dpi_y": self.dpi_y,
            "scale": self.scale,
            "rect": self.rect.to_dict(),
            "work_rect": self.work_rect.to_dict(),
        }


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    pid: int
    process_name: str
    window_rect: Rect
    client_rect: Rect
    monitor_index: int
    is_visible: bool
    is_minimized: bool
    is_maximized: bool
    is_foreground: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "hwnd": self.hwnd,
            "title": self.title,
            "class_name": self.class_name,
            "pid": self.pid,
            "process_name": self.process_name,
            "window_rect": self.window_rect.to_dict(),
            "client_rect": self.client_rect.to_dict(),
            "monitor_index": self.monitor_index,
            "is_visible": self.is_visible,
            "is_minimized": self.is_minimized,
            "is_maximized": self.is_maximized,
            "is_foreground": self.is_foreground,
        }


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
def get_virtual_screen_rect() -> Rect:
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return Rect(x, y, x + w, y + h)


def _get_display_adapter_map() -> dict[str, tuple[str, str]]:
    """Map \\.\\DISPLAYn -> (adapter_string, monitor_string)."""
    result: dict[str, tuple[str, str]] = {}
    i = 0
    while True:
        dev = DISPLAY_DEVICEW()
        dev.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
            break
        i += 1
        if not (dev.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP):
            continue
        mon = DISPLAY_DEVICEW()
        mon.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        mon_name = ""
        if user32.EnumDisplayDevicesW(dev.DeviceName, 0, ctypes.byref(mon), 0):
            mon_name = mon.DeviceString
        result[dev.DeviceName] = (dev.DeviceString, mon_name)
    return result


def _get_monitor_dpi(hmonitor: int) -> tuple[int, int]:
    dpi_x = wintypes.UINT(96)
    dpi_y = wintypes.UINT(96)
    try:
        # MDT_EFFECTIVE_DPI = 0
        hr = shcore.GetDpiForMonitor(
            wintypes.HMONITOR(hmonitor),
            0,
            ctypes.byref(dpi_x),
            ctypes.byref(dpi_y),
        )
        if hr == 0:
            return int(dpi_x.value), int(dpi_y.value)
    except Exception:
        pass
    return 96, 96


def enumerate_monitors() -> list[MonitorInfo]:
    adapter_map = _get_display_adapter_map()
    monitors: list[MonitorInfo] = []

    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )

    def _cb(hmon: int, _hdc: int, _lprect: Any, _lparam: int) -> bool:
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            dev_name = mi.szDevice
            adapter_name, mon_name = adapter_map.get(dev_name, ("", ""))
            combined = f"{adapter_name} {mon_name}".lower()
            is_virtual = any(kw in combined for kw in VIRTUAL_DISPLAY_KEYWORDS)
            dpi_x, dpi_y = _get_monitor_dpi(hmon)
            monitors.append(
                MonitorInfo(
                    index=len(monitors),
                    hmonitor=int(hmon),
                    device_name=dev_name,
                    adapter_name=adapter_name,
                    monitor_name=mon_name,
                    is_primary=bool(mi.dwFlags & MONITORINFOF_PRIMARY),
                    is_virtual=is_virtual,
                    dpi_x=dpi_x,
                    dpi_y=dpi_y,
                    scale=round(dpi_x / 96.0, 2),
                    rect=Rect(mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom),
                    work_rect=Rect(mi.rcWork.left, mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom),
                )
            )
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(_cb), 0)
    return monitors


def get_process_name(pid: int) -> str:
    if pid <= 0:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not hproc:
        return ""
    try:
        buf_size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(buf_size)):
            return os.path.basename(buf.value)
    finally:
        kernel32.CloseHandle(hproc)
    return ""


def _resolve_process_name(hwnd: int, name: str) -> str:
    """Report the hosted app (e.g. CalculatorApp.exe) for UWP frame windows instead of ApplicationFrameHost.exe."""
    from .hosted import FRAME_HOST, pick_hosted_process

    if name.lower() != FRAME_HOST:
        return name
    child_names: list[str] = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(child: int, _lparam: int) -> bool:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(child, ctypes.byref(pid))
        child_names.append(get_process_name(int(pid.value)))
        return True

    user32.EnumChildWindows(hwnd, enum_proc(_cb), 0)
    return pick_hosted_process(name, child_names)


def get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def is_window_cloaked(hwnd: int) -> bool:
    cloaked = wintypes.DWORD(0)
    try:
        hr = dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_CLOAKED,
            ctypes.byref(cloaked),
            ctypes.sizeof(cloaked),
        )
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def get_window_rects(hwnd: int) -> tuple[Rect, Rect]:
    wr = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(wr))
    win_rect = Rect(wr.left, wr.top, wr.right, wr.bottom)

    cr = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(cr))
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    client_rect = Rect(pt.x, pt.y, pt.x + cr.right, pt.y + cr.bottom)
    return win_rect, client_rect


def get_window_info(hwnd: int, monitors: list[MonitorInfo] | None = None) -> WindowInfo | None:
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    if monitors is None:
        monitors = enumerate_monitors()
    mon_map = {m.hmonitor: m.index for m in monitors}
    hmon = int(user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST))
    mon_idx = mon_map.get(hmon, 0)

    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    win_rect, client_rect = get_window_rects(hwnd)
    fg = int(user32.GetForegroundWindow() or 0)

    return WindowInfo(
        hwnd=int(hwnd),
        title=get_window_title(hwnd),
        class_name=get_window_class(hwnd),
        pid=int(pid.value),
        process_name=_resolve_process_name(hwnd, get_process_name(int(pid.value))),
        window_rect=win_rect,
        client_rect=client_rect,
        monitor_index=mon_idx,
        is_visible=bool(user32.IsWindowVisible(hwnd)),
        is_minimized=bool(user32.IsIconic(hwnd)),
        is_maximized=bool(user32.IsZoomed(hwnd)),
        is_foreground=(int(hwnd) == fg),
    )


def list_windows(
    title_contains: str | None = None,
    process_contains: str | None = None,
    monitor_index: int | None = None,
    visible_only: bool = True,
    include_cloaked: bool = False,
    include_untitled: bool = False,
) -> list[WindowInfo]:
    monitors = enumerate_monitors()
    results: list[WindowInfo] = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd: int, _lparam: int) -> bool:
        if visible_only and not user32.IsWindowVisible(hwnd):
            return True
        if not include_cloaked and is_window_cloaked(hwnd):
            return True
        title = get_window_title(hwnd)
        if not include_untitled and not title.strip():
            return True
        info = get_window_info(hwnd, monitors=monitors)
        if info is None:
            return True
        if info.window_rect.width <= 0 or info.window_rect.height <= 0:
            if not info.is_minimized:
                return True
        if title_contains and title_contains.lower() not in info.title.lower():
            return True
        if process_contains and process_contains.lower() not in info.process_name.lower():
            return True
        if monitor_index is not None and info.monitor_index != monitor_index:
            return True
        results.append(info)
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return results


def resolve_window(
    hwnd: int | None = None,
    title_contains: str | None = None,
    process_contains: str | None = None,
) -> WindowInfo:
    if hwnd is not None:
        info = get_window_info(int(hwnd))
        if info is None:
            raise ValueError(f"Window handle {hwnd} is not valid.")
        return info
    matches = list_windows(
        title_contains=title_contains,
        process_contains=process_contains,
        visible_only=True,
        include_cloaked=True,
    )
    if not matches:
        raise ValueError(
            f"No matching window found (title_contains={title_contains!r}, process_contains={process_contains!r})."
        )
    # Prefer foreground or largest visible window
    matches.sort(key=lambda w: (w.is_foreground, not w.is_minimized, w.window_rect.width * w.window_rect.height), reverse=True)
    return matches[0]


def focus_window(hwnd: int, restore_if_minimized: bool = True) -> bool:
    if not user32.IsWindow(hwnd):
        return False
    if restore_if_minimized and user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.08)

    fg = user32.GetForegroundWindow()
    if fg == hwnd:
        return True

    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)

    attached_fg = False
    attached_tgt = False
    try:
        if fg_tid and fg_tid != cur_tid:
            attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if tgt_tid and tgt_tid != cur_tid and tgt_tid != fg_tid:
            attached_tgt = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached_tgt:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)

    return user32.GetForegroundWindow() == hwnd


def get_user_idle_ms() -> int:
    """Return milliseconds elapsed since the last physical mouse or keyboard input."""
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0
    # GetLastInputInfo dwTime is a 32-bit tick count (wraps every ~49.7 days)
    now_32 = int(kernel32.GetTickCount64() & 0xFFFFFFFF)
    diff = (now_32 - int(lii.dwTime)) & 0xFFFFFFFF
    return int(diff)


def get_foreground_window_info() -> dict[str, Any]:
    """Return lightweight metadata about the current foreground window."""
    fg = int(user32.GetForegroundWindow() or 0)
    if not fg:
        return {"hwnd": 0, "title": "", "process_name": "", "pid": 0}
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
    return {
        "hwnd": fg,
        "title": get_window_title(fg),
        "process_name": get_process_name(int(pid.value)),
        "pid": int(pid.value),
    }


def is_window_or_process_foreground(hwnd: int) -> bool:
    """True if hwnd itself (or a popup/child belonging to the same PID) is the foreground window."""
    fg = int(user32.GetForegroundWindow() or 0)
    if not fg or not hwnd:
        return False
    if fg == int(hwnd):
        return True
    fg_pid = wintypes.DWORD(0)
    tgt_pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(fg, ctypes.byref(fg_pid))
    user32.GetWindowThreadProcessId(int(hwnd), ctypes.byref(tgt_pid))
    return bool(fg_pid.value and fg_pid.value == tgt_pid.value)


def get_window_focused_child(hwnd: int) -> int:
    """Return the focused child control HWND inside hwnd's UI thread, or hwnd itself."""
    if not hwnd or not user32.IsWindow(hwnd):
        return hwnd
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    if not tid:
        return hwnd
    gti = GUITHREADINFO()
    gti.cbSize = ctypes.sizeof(GUITHREADINFO)
    if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)):
        if gti.hwndFocus and user32.IsWindow(gti.hwndFocus):
            return int(gti.hwndFocus)
        if gti.hwndActive and user32.IsWindow(gti.hwndActive):
            return int(gti.hwndActive)
    return int(hwnd)


def restore_foreground_window(prev_hwnd: int) -> bool:
    """Restore a previously saved user foreground window without disturbing minimized state."""
    if not prev_hwnd or not user32.IsWindow(prev_hwnd) or not user32.IsWindowVisible(prev_hwnd):
        return False
    if user32.IsIconic(prev_hwnd):
        return False
    return focus_window(prev_hwnd, restore_if_minimized=False)
