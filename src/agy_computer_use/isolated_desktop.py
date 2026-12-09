"""True isolated Windows Desktop (WinSta0\\AntigravityDesktop) via CreateDesktopW.

Processes launched onto a separate Win32 desktop have their own independent window stack and
foreground focus, so they can never steal focus from or type into the user's physical desktop.
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Any

from . import capture
from .win32_core import (
    WindowInfo,
    kernel32,
    list_windows,
    user32,
)

GENERIC_ALL = 0x10000000
DESKTOP_ALL_ACCESS = 0x000F01FF
STARTF_USESHOWWINDOW = 0x00000001
SW_SHOWNORMAL = 1


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(wintypes.BYTE)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


user32.CreateDesktopW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
]
user32.CreateDesktopW.restype = wintypes.HANDLE

user32.OpenDesktopW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.BOOL,
    wintypes.DWORD,
]
user32.OpenDesktopW.restype = wintypes.HANDLE

user32.CloseDesktop.argtypes = [wintypes.HANDLE]
user32.CloseDesktop.restype = wintypes.BOOL

user32.SetThreadDesktop.argtypes = [wintypes.HANDLE]
user32.SetThreadDesktop.restype = wintypes.BOOL

kernel32.CreateProcessW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.POINTER(STARTUPINFOW),
    ctypes.POINTER(PROCESS_INFORMATION),
]
kernel32.CreateProcessW.restype = wintypes.BOOL

# Keep created desktop handles alive so Windows does not destroy the desktop while unused
_DESKTOP_HANDLES: dict[str, int] = {}
_LOCK = threading.Lock()


def ensure_isolated_desktop(desktop_name: str = "AntigravityDesktop") -> int:
    """Create or open a hidden Win32 desktop on WinSta0 without requiring Admin rights."""
    with _LOCK:
        if desktop_name in _DESKTOP_HANDLES:
            return _DESKTOP_HANDLES[desktop_name]
        hdesk = user32.OpenDesktopW(desktop_name, 0, False, DESKTOP_ALL_ACCESS)
        if not hdesk:
            hdesk = user32.CreateDesktopW(desktop_name, None, None, 0, GENERIC_ALL, None)
        if not hdesk:
            err = ctypes.get_last_error()
            raise OSError(f"Failed to create/open isolated desktop {desktop_name!r} (Win32 error {err}).")
        _DESKTOP_HANDLES[desktop_name] = int(hdesk)
        return int(hdesk)


def _quote_cmd(command: str, args: list[str] | None) -> str:
    parts = [command, *(args or [])]
    quoted = []
    for p in parts:
        if not p or any(c in p for c in ' \t"'):
            quoted.append('"' + p.replace('"', '\\"') + '"')
        else:
            quoted.append(p)
    return " ".join(quoted)


def launch_on_isolated_desktop(
    command: str,
    args: list[str] | None = None,
    desktop_name: str = "AntigravityDesktop",
    cwd: str | None = None,
) -> dict[str, Any]:
    """Launch an app on an isolated hidden Windows desktop so it cannot disturb the user's screen or focus."""
    ensure_isolated_desktop(desktop_name)
    full_desktop = f"WinSta0\\{desktop_name}"
    cmd_line = _quote_cmd(command, args)
    cmd_buf = ctypes.create_unicode_buffer(cmd_line)

    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(STARTUPINFOW)
    si.lpDesktop = full_desktop
    si.dwFlags = STARTF_USESHOWWINDOW
    si.wShowWindow = SW_SHOWNORMAL

    pi = PROCESS_INFORMATION()
    ok = kernel32.CreateProcessW(
        None,
        cmd_buf,
        None,
        None,
        False,
        0,
        None,
        cwd,
        ctypes.byref(si),
        ctypes.byref(pi),
    )
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(f"CreateProcessW failed on desktop {full_desktop!r} (Win32 error {err}).")

    kernel32.CloseHandle(pi.hThread)
    kernel32.CloseHandle(pi.hProcess)
    return {
        "ok": True,
        "launched": True,
        "pid": int(pi.dwProcessId),
        "desktop": full_desktop,
        "command": cmd_line,
    }


def _run_on_desktop(desktop_name: str, fn):
    """Run a callable on a fresh worker thread attached to the isolated desktop."""
    hdesk = ensure_isolated_desktop(desktop_name)
    result_box: dict[str, Any] = {}

    def _worker() -> None:
        try:
            if not user32.SetThreadDesktop(hdesk):
                err = ctypes.get_last_error()
                raise OSError(f"SetThreadDesktop({desktop_name!r}) failed (Win32 error {err}).")
            result_box["value"] = fn()
        except Exception as exc:
            result_box["error"] = exc

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=15.0)
    if "error" in result_box:
        raise result_box["error"]
    if "value" not in result_box:
        raise TimeoutError(f"Operation on isolated desktop {desktop_name!r} timed out.")
    return result_box["value"]


def list_isolated_windows(
    desktop_name: str = "AntigravityDesktop",
    title_contains: str | None = None,
    process_contains: str | None = None,
) -> list[dict[str, Any]]:
    """List visible windows currently running on the isolated hidden Windows desktop."""
    def _fn() -> list[dict[str, Any]]:
        wins: list[WindowInfo] = list_windows(
            title_contains=title_contains,
            process_contains=process_contains,
            visible_only=True,
            include_cloaked=True,
        )
        return [w.to_dict() for w in wins]

    return _run_on_desktop(desktop_name, _fn)


def capture_isolated_window(
    hwnd: int,
    desktop_name: str = "AntigravityDesktop",
    client_only: bool = False,
    include_grid: bool = False,
    max_width: int = 1600,
    max_height: int = 0,
    save_path: str | None = None,
) -> dict[str, Any]:
    """Capture a window running on the isolated hidden Windows desktop via PrintWindow."""
    def _fn() -> dict[str, Any]:
        return capture.capture_window(
            hwnd=hwnd,
            client_only=client_only,
            include_grid=include_grid,
            max_width=max_width,
            max_height=max_height,
            save_path=save_path,
        )

    return _run_on_desktop(desktop_name, _fn)
