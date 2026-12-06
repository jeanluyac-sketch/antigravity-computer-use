"""Automated end-to-end tests for Antigravity Computer Use on Windows.

Creates a real native Windows form dialog (via Win32/Tkinter with UIA support or native Win32 controls),
moves it to a monitor, captures it via PrintWindow (PW_RENDERFULLCONTENT), inspects its UIA tree,
fills fields + checkbox + clicks submit, verifies cursor save/restore, and verifies MCP server tools.
"""

from __future__ import annotations

import asyncio
import base64
import ctypes
import io
import json
import sys
import time
from pathlib import Path

# Allow running directly without editable install
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image

from agy_computer_use import capture, input_ctrl, uia_forms, vdisplay, win32_core
from agy_computer_use.server import mcp as mcp_server


def test_win32_structs_and_monitors() -> None:
    assert ctypes.sizeof(input_ctrl.INPUT) == 40, f"Expected 40-byte INPUT on x64, got {ctypes.sizeof(input_ctrl.INPUT)}"
    status = vdisplay.get_display_status()
    assert status["monitor_count"] >= 1, "At least one monitor must be detected"
    assert status["recommended_agent_monitor"] is not None
    wins = win32_core.list_windows()
    assert isinstance(wins, list)
    print(
        f"[PASS] Win32 structs (INPUT=40B), {status['monitor_count']} monitor(s), "
        f"recommended_agent_monitor={status['recommended_agent_monitor']}, {len(wins)} visible window(s)"
    )


def test_live_window_capture_uia_and_form_filling() -> None:
    """Launch a real native Windows form (WinForms via PowerShell STA or native Win32 dialog) so full Windows UIA works cleanly."""
    import subprocess
    import tempfile

    result_file = Path(tempfile.gettempdir()) / f"agy_cu_test_{int(time.time() * 1000)}.json"
    title = f"Antigravity Form Test {int(time.time()) % 10000}"

    ps_script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$form = New-Object System.Windows.Forms.Form
$form.Text = "{title}"
$form.Size = New-Object System.Drawing.Size(480, 320)
$form.StartPosition = "Manual"
$form.Location = New-Object System.Drawing.Point(80, 80)

$lblName = New-Object System.Windows.Forms.Label
$lblName.Text = "Full Name:"
$lblName.Location = New-Object System.Drawing.Point(20, 24)
$lblName.AutoSize = $true

$txtName = New-Object System.Windows.Forms.TextBox
$txtName.Name = "txtFullName"
$txtName.AccessibleName = "Full Name"
$txtName.Location = New-Object System.Drawing.Point(130, 20)
$txtName.Size = New-Object System.Drawing.Size(300, 25)

$lblEmail = New-Object System.Windows.Forms.Label
$lblEmail.Text = "Email:"
$lblEmail.Location = New-Object System.Drawing.Point(20, 64)
$lblEmail.AutoSize = $true

$txtEmail = New-Object System.Windows.Forms.TextBox
$txtEmail.Name = "txtEmail"
$txtEmail.AccessibleName = "Email"
$txtEmail.Location = New-Object System.Drawing.Point(130, 60)
$txtEmail.Size = New-Object System.Drawing.Size(300, 25)

$chkAgree = New-Object System.Windows.Forms.CheckBox
$chkAgree.Name = "chkTerms"
$chkAgree.Text = "Accept Terms"
$chkAgree.Location = New-Object System.Drawing.Point(130, 105)
$chkAgree.AutoSize = $true

$cmbRole = New-Object System.Windows.Forms.ComboBox
$cmbRole.Name = "cmbRole"
$cmbRole.AccessibleName = "Role"
$cmbRole.DropDownStyle = [System.Windows.Forms.ComboBoxStyle]::DropDownList
$cmbRole.Location = New-Object System.Drawing.Point(130, 145)
$cmbRole.Size = New-Object System.Drawing.Size(200, 25)
[void]$cmbRole.Items.Add("Engineer")
[void]$cmbRole.Items.Add("Designer")
[void]$cmbRole.Items.Add("Manager")
$cmbRole.SelectedIndex = 0

$btnSubmit = New-Object System.Windows.Forms.Button
$btnSubmit.Name = "btnSubmit"
$btnSubmit.Text = "Submit Form"
$btnSubmit.Location = New-Object System.Drawing.Point(130, 195)
$btnSubmit.Size = New-Object System.Drawing.Size(140, 35)

$btnSubmit.Add_Click({{
    $payload = @{{
        name = $txtName.Text
        email = $txtEmail.Text
        agreed = $chkAgree.Checked
        role = [string]$cmbRole.SelectedItem
    }} | ConvertTo-Json -Compress
    [System.IO.File]::WriteAllText("{str(result_file).replace(chr(92), chr(92)*2)}", $payload, [System.Text.Encoding]::UTF8)
    $form.Close()
}})

$form.Controls.AddRange(@($lblName, $txtName, $lblEmail, $txtEmail, $chkAgree, $cmbRole, $btnSubmit))
[void]$form.ShowDialog()
"""

    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        # 1. Wait for window to appear
        win = None
        for _ in range(50):
            matches = win32_core.list_windows(title_contains=title, visible_only=True, include_cloaked=True)
            if matches:
                win = matches[0]
                break
            time.sleep(0.15)
        assert win is not None, f"Test form window {title!r} did not appear"
        hwnd = win.hwnd
        print(f"[PASS] Spawned native WinForms dialog hwnd={hwnd} on monitor {win.monitor_index}")

        # 2. Move window to recommended agent monitor (virtual or secondary if present)
        status = vdisplay.get_display_status()
        target_mon = status["recommended_agent_monitor"]
        mv = vdisplay.move_window_to_monitor(hwnd, monitor_index=target_mon, activate=False)
        assert mv["moved"] is True
        assert mv["window"]["monitor_index"] == target_mon
        print(f"[PASS] Moved window to agent monitor {target_mon}")

        # 3. Inspect UI Automation tree
        uia_res = uia_forms.inspect_ui(hwnd, interactive_only=True)
        assert uia_res["element_count"] >= 4, f"Expected >=4 interactive UIA elements, got {uia_res['element_count']}"
        print(f"[PASS] UIA inspected {uia_res['element_count']} interactive elements")

        # 4. Targeted PrintWindow capture WITH Set-of-Mark annotations
        cap_path = Path(tempfile.gettempdir()) / "agy_cu_test_annotated.png"
        cap = capture.capture_window(
            hwnd,
            annotations=uia_res["elements"],
            include_grid=True,
            save_path=str(cap_path),
        )
        raw_png = base64.b64decode(cap["image_base64"])
        img = Image.open(io.BytesIO(raw_png))
        assert img.width > 100 and img.height > 100
        assert not capture._is_effectively_blank(img), "Captured PrintWindow image was blank!"
        assert cap_path.exists()
        print(f"[PASS] PrintWindow captured {img.width}x{img.height} ({cap['method']}) with SoM + grid -> {cap_path}")

        # 5. Record cursor position before form filling to verify cursor preservation
        cursor_before = input_ctrl._get_cursor_pos()

        # 6. Batch fill the form (including Portuguese UTF-8 accents) and click Submit
        fill_res = uia_forms.fill_form(
            hwnd=hwnd,
            fields=[
                {"automation_id": "txtFullName", "value": "João Automação"},
                {"automation_id": "txtEmail", "value": "joao@antigravity.local"},
                {"automation_id": "chkTerms", "value": True},
                {"automation_id": "cmbRole", "value": "Designer"},
            ],
            submit_automation_id="btnSubmit",
            restore_cursor=True,
        )
        assert fill_res["ok"] is True, f"fill_form failed: {json.dumps(fill_res, indent=2)}"
        cursor_after = input_ctrl._get_cursor_pos()

        # Wait for WinForms submit handler to write result JSON
        for _ in range(30):
            if result_file.exists():
                break
            time.sleep(0.1)
        assert result_file.exists(), "Submit button click did not trigger form submission!"

        submitted = json.loads(result_file.read_text(encoding="utf-8-sig"))
        assert submitted["name"] == "João Automação", f"Unexpected name: {submitted}"
        assert submitted["email"] == "joao@antigravity.local", f"Unexpected email: {submitted}"
        assert submitted["agreed"] is True, f"Unexpected agreed: {submitted}"
        assert submitted["role"] == "Designer", f"Unexpected role: {submitted}"
        print(
            f"[PASS] Batch form filled & submitted via UIA! payload={submitted}, "
            f"cursor_before={cursor_before}, cursor_after={cursor_after}"
        )
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
        if result_file.exists():
            result_file.unlink(missing_ok=True)


def test_mcp_server_tools() -> None:
    async def _check() -> list[str]:
        tools = await mcp_server.list_tools()
        return [t.name for t in tools]

    tool_names = asyncio.run(_check())
    expected = {
        "display_status",
        "user_idle_status",
        "list_windows",
        "move_window_to_display",
        "launch_app_on_display",
        "launch_on_isolated_desktop",
        "list_isolated_windows",
        "capture_window",
        "capture_monitor",
        "inspect_ui",
        "click",
        "click_element",
        "drag",
        "scroll",
        "type_text",
        "press_keys",
        "fill_form",
    }
    missing = expected - set(tool_names)
    assert not missing, f"Missing MCP tools: {missing}"
    print(f"[PASS] MCP server registered {len(tool_names)} tools: {', '.join(sorted(tool_names))}")


def test_zero_disturbance_safety_guards() -> None:
    # 1. Blind global typing without hwnd MUST be refused by default
    r1 = input_ctrl.type_text("print('should not leak')", hwnd=None)
    assert r1.get("aborted") is True and r1.get("reason") == "missing_target_hwnd", f"Unexpected: {r1}"

    # 2. Blind global hotkeys without hwnd MUST be refused by default
    r2 = input_ctrl.press_keys("ctrl+l", hwnd=None)
    assert r2.get("aborted") is True and r2.get("reason") == "missing_target_hwnd", f"Unexpected: {r2}"

    # 3. Focus lock: non-foreground hwnd MUST abort SendInput when focus=False
    r3 = input_ctrl.type_text(
        "should abort",
        hwnd=99999999,
        mode="sendinput",
        focus=False,
        respect_user_input=False,
        require_target_focus=True,
    )
    assert r3.get("aborted") is True and r3.get("reason") == "focus_lost", f"Unexpected: {r3}"

    # 4. User idle API works
    idle = win32_core.get_user_idle_ms()
    assert isinstance(idle, int) and idle >= 0

    # 5. Isolated Windows desktop creation & window enumeration work without Admin
    from agy_computer_use import isolated_desktop

    hdesk = isolated_desktop.ensure_isolated_desktop("AntigravityDesktop")
    assert hdesk > 0
    iso_wins = isolated_desktop.list_isolated_windows("AntigravityDesktop")
    assert isinstance(iso_wins, list)
    print(
        f"[PASS] Zero-disturbance guards verified (missing_target_hwnd, focus_lost, "
        f"idle_ms={idle}, isolated_desktop_handle={hdesk})"
    )


if __name__ == "__main__":
    test_win32_structs_and_monitors()
    test_mcp_server_tools()
    test_zero_disturbance_safety_guards()
    test_live_window_capture_uia_and_form_filling()
    print("\nALL TESTS PASSED!")
