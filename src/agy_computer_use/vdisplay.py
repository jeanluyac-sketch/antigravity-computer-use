"""Virtual Display Driver management and monitor window routing."""

from __future__ import annotations

import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .win32_core import (
    SW_MAXIMIZE,
    SW_RESTORE,
    SWP_NOACTIVATE,
    SWP_NOZORDER,
    SWP_SHOWWINDOW,
    MonitorInfo,
    WindowInfo,
    enumerate_monitors,
    get_window_info,
    list_windows,
    user32,
)

VDD_CONFIG_CANDIDATES = [
    Path(r"C:\VirtualDisplayDriver\vdd_settings.xml"),
    Path(r"C:\IddSampleDriver\option.txt"),
]

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"


def get_display_status() -> dict[str, Any]:
    """Return full status of all monitors and Virtual Display Driver installation."""
    monitors = enumerate_monitors()
    virtual_monitors = [m for m in monitors if m.is_virtual]
    secondary_monitors = [m for m in monitors if not m.is_primary]

    config_path = next((str(p) for p in VDD_CONFIG_CANDIDATES if p.exists()), None)

    # Check PnP device for MttVDD / Virtual Display Driver (fast PowerShell-free check via registry or fallback)
    pnp_vdd = _query_vdd_pnp_devices()

    recommended_agent_monitor: int | None = None
    recommended_reason = ""
    if virtual_monitors:
        recommended_agent_monitor = virtual_monitors[0].index
        recommended_reason = "Dedicated Virtual Display Driver monitor detected."
    elif secondary_monitors:
        recommended_agent_monitor = secondary_monitors[0].index
        recommended_reason = (
            "No virtual display driver active yet; secondary physical monitor available for isolated agent work."
        )
    elif monitors:
        recommended_agent_monitor = monitors[0].index
        recommended_reason = (
            "Single monitor detected. Use PrintWindow + UIA background mode, or run install-vdd-admin.cmd to add a virtual display."
        )

    return {
        "monitor_count": len(monitors),
        "virtual_monitor_count": len(virtual_monitors),
        "vdd_installed": bool(pnp_vdd or virtual_monitors or config_path),
        "vdd_config_path": config_path,
        "vdd_pnp_devices": pnp_vdd,
        "recommended_agent_monitor": recommended_agent_monitor,
        "recommended_reason": recommended_reason,
        "install_script": str(SCRIPTS_DIR / "install-vdd.ps1"),
        "install_admin_launcher": str(SCRIPTS_DIR / "install-vdd-admin.cmd"),
        "manage_script": str(SCRIPTS_DIR / "manage-vdd.ps1"),
        "monitors": [m.to_dict() for m in monitors],
    }


def _query_vdd_pnp_devices() -> list[dict[str, str]]:
    """Check if any virtual display driver PnP device is installed."""
    try:
        cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            (
                "Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | "
                "Where-Object { $_.FriendlyName -match 'Virtual|MttVDD|Idd|Parsec|spacedesk' -or $_.InstanceId -match 'MttVDD|IDD' } | "
                "ForEach-Object { \"$($_.FriendlyName)|$($_.Status)|$($_.InstanceId)\" }"
            ),
        ]
        out = subprocess.check_output(cmd, text=True, timeout=6, stderr=subprocess.DEVNULL)
        devices = []
        for line in out.splitlines():
            parts = line.strip().split("|")
            if len(parts) == 3:
                devices.append({"name": parts[0], "status": parts[1], "instance_id": parts[2]})
        return devices
    except Exception:
        return []


def pick_agent_monitor(preferred_index: int | None = None) -> MonitorInfo:
    monitors = enumerate_monitors()
    if not monitors:
        raise RuntimeError("No display monitors detected.")
    if preferred_index is not None:
        for m in monitors:
            if m.index == preferred_index:
                return m
        raise ValueError(f"Monitor index {preferred_index} not found (available: 0..{len(monitors)-1}).")
    for m in monitors:
        if m.is_virtual:
            return m
    for m in monitors:
        if not m.is_primary:
            return m
    return monitors[0]


def move_window_to_monitor(
    hwnd: int,
    monitor_index: int | None = None,
    x_offset: int | None = None,
    y_offset: int | None = None,
    width: int | None = None,
    height: int | None = None,
    maximize: bool = False,
    activate: bool = False,
) -> dict[str, Any]:
    """Move (and optionally resize/maximize) a window onto the virtual or target monitor."""
    info = get_window_info(hwnd)
    if info is None:
        raise ValueError(f"Invalid window handle: {hwnd}")

    mon = pick_agent_monitor(monitor_index)

    # Restore if minimized or maximized before moving
    if info.is_minimized or info.is_maximized:
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.05)
        info = get_window_info(hwnd) or info

    work = mon.work_rect
    target_w = width if width is not None else min(info.window_rect.width or 1200, work.width)
    target_h = height if height is not None else min(info.window_rect.height or 800, work.height)

    if x_offset is None:
        target_x = work.left + max(0, (work.width - target_w) // 2)
    else:
        target_x = work.left + x_offset

    if y_offset is None:
        target_y = work.top + max(0, (work.height - target_h) // 2)
    else:
        target_y = work.top + y_offset

    flags = SWP_NOZORDER | SWP_SHOWWINDOW
    if not activate:
        flags |= SWP_NOACTIVATE

    user32.SetWindowPos(hwnd, 0, target_x, target_y, target_w, target_h, flags)

    if maximize:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)

    time.sleep(0.05)
    updated = get_window_info(hwnd)
    return {
        "moved": True,
        "target_monitor": mon.to_dict(),
        "window": updated.to_dict() if updated else None,
    }


def launch_app_on_display(
    command: str,
    args: list[str] | None = None,
    monitor_index: int | None = None,
    wait_title_contains: str | None = None,
    timeout_seconds: float = 10.0,
    width: int | None = None,
    height: int | None = None,
    maximize: bool = False,
) -> dict[str, Any]:
    """Launch an application and automatically move its window onto the virtual/target monitor."""
    before_hwnds = {w.hwnd for w in list_windows(visible_only=True, include_cloaked=True)}
    cmd = [command, *(args or [])]
    proc = subprocess.Popen(cmd, shell=False)

    deadline = time.monotonic() + timeout_seconds
    found: WindowInfo | None = None

    while time.monotonic() < deadline:
        windows = list_windows(visible_only=True, include_cloaked=True)
        # First prefer exact PID match
        pid_matches = [w for w in windows if w.pid == proc.pid and w.window_rect.width > 50 and w.window_rect.height > 50]
        if pid_matches:
            found = pid_matches[0]
            break
        # Second: newly created window matching wait_title_contains (for multi-process apps like Chrome/Edge/Electron)
        new_wins = [w for w in windows if w.hwnd not in before_hwnds and w.window_rect.width > 50]
        if wait_title_contains:
            title_matches = [w for w in new_wins if wait_title_contains.lower() in w.title.lower()]
            if title_matches:
                found = title_matches[0]
                break
        elif new_wins and proc.poll() is not None:
            # Launcher exited and spawned a child process window
            found = new_wins[0]
            break
        time.sleep(0.2)

    if found is None:
        return {
            "launched": True,
            "pid": proc.pid,
            "window_found": False,
            "message": f"Process started (pid={proc.pid}) but no visible window appeared within {timeout_seconds}s.",
        }

    move_res = move_window_to_monitor(
        found.hwnd,
        monitor_index=monitor_index,
        width=width,
        height=height,
        maximize=maximize,
        activate=False,
    )
    return {
        "launched": True,
        "pid": proc.pid,
        "window_found": True,
        **move_res,
    }


def write_vdd_settings_xml(
    monitor_count: int = 1,
    resolutions: list[tuple[int, int, int]] | None = None,
    target_path: str = r"C:\VirtualDisplayDriver\vdd_settings.xml",
) -> str:
    """Generate a vdd_settings.xml file for VirtualDrivers/Virtual-Display-Driver."""
    res_list = resolutions or [(1920, 1080, 60), (1280, 720, 60), (1600, 900, 60)]
    root = ET.Element("vdd_settings")
    monitors_el = ET.SubElement(root, "monitors")
    count_el = ET.SubElement(monitors_el, "count")
    count_el.text = str(max(1, min(monitor_count, 4)))

    res_parent = ET.SubElement(root, "resolutions")
    for w, h, hz in res_list:
        r = ET.SubElement(res_parent, "resolution")
        ET.SubElement(r, "width").text = str(w)
        ET.SubElement(r, "height").text = str(h)
        ET.SubElement(r, "refresh_rate").text = str(hz)

    opts = ET.SubElement(root, "options")
    ET.SubElement(opts, "CustomEdid").text = "false"
    ET.SubElement(opts, "PreventSpoof").text = "true"
    ET.SubElement(opts, "SDR10bit").text = "false"
    ET.SubElement(opts, "HDRPlus").text = "false"
    ET.SubElement(opts, "logging").text = "false"

    ET.indent(root, space="  ")
    xml_bytes = b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="utf-8")

    p = Path(target_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(xml_bytes)
    return str(p)
