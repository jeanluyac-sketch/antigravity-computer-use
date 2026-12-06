"""Windows UI Automation (UIA) inspector, element clicking, and structured form filling."""

from __future__ import annotations

import sys
import threading
import time
from contextlib import redirect_stdout
from dataclasses import dataclass
from typing import Any

import comtypes
import comtypes.client

from . import input_ctrl
from .win32_core import focus_window, get_window_info

# Load UIAutomationCore COM type library once
_UIA_MOD = None
_UIA_LOCK = threading.Lock()


def _get_uia_module():
    global _UIA_MOD
    with _UIA_LOCK:
        if _UIA_MOD is None:
            comtypes.CoInitialize()
            with redirect_stdout(sys.stderr):
                _UIA_MOD = comtypes.client.GetModule("UIAutomationCore.dll")
        return _UIA_MOD


def _create_uia():
    comtypes.CoInitialize()
    mod = _get_uia_module()
    with redirect_stdout(sys.stderr):
        uia = comtypes.client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}",  # CUIAutomation CLSID
            interface=mod.IUIAutomation,
        )
    return uia, mod


# ControlType ID -> readable name
CONTROL_TYPE_NAMES: dict[int, str] = {
    50000: "Button",
    50001: "Calendar",
    50002: "CheckBox",
    50003: "ComboBox",
    50004: "Edit",
    50005: "Hyperlink",
    50006: "Image",
    50007: "ListItem",
    50008: "List",
    50009: "Menu",
    50010: "MenuBar",
    50011: "MenuItem",
    50012: "ProgressBar",
    50013: "RadioButton",
    50014: "ScrollBar",
    50015: "Slider",
    50016: "Spinner",
    50017: "StatusBar",
    50018: "Tab",
    50019: "TabItem",
    50020: "Text",
    50021: "ToolBar",
    50022: "ToolTip",
    50023: "Tree",
    50024: "TreeItem",
    50025: "Custom",
    50026: "Group",
    50027: "Thumb",
    50028: "DataGrid",
    50029: "DataItem",
    50030: "Document",
    50031: "SplitButton",
    50032: "Window",
    50033: "Pane",
    50034: "Header",
    50035: "HeaderItem",
    50036: "Table",
    50037: "TitleBar",
    50038: "Separator",
}

INTERACTIVE_CONTROL_TYPES = {
    50000,  # Button
    50002,  # CheckBox
    50003,  # ComboBox
    50004,  # Edit
    50005,  # Hyperlink
    50007,  # ListItem
    50011,  # MenuItem
    50013,  # RadioButton
    50015,  # Slider
    50016,  # Spinner
    50019,  # TabItem
    50024,  # TreeItem
    50030,  # Document
    50031,  # SplitButton
}

# Pattern IDs
UIA_InvokePatternId = 10000
UIA_SelectionPatternId = 10001
UIA_ValuePatternId = 10002
UIA_RangeValuePatternId = 10003
UIA_ExpandCollapsePatternId = 10005
UIA_SelectionItemPatternId = 10010
UIA_TogglePatternId = 10015
UIA_LegacyIAccessiblePatternId = 10018
UIA_ScrollItemPatternId = 10017


@dataclass
class CachedElementRef:
    element_id: str
    hwnd: int
    name: str
    automation_id: str
    control_type: str
    control_type_id: int
    class_name: str
    runtime_id: tuple[int, ...]
    screen_rect: dict[str, int]
    window_rect_rel: dict[str, int]


# Per-hwnd snapshot cache: hwnd -> { "e1": CachedElementRef, ... }
_SNAPSHOT_CACHE: dict[int, dict[str, CachedElementRef]] = {}


def _safe_rect(el) -> dict[str, int] | None:
    try:
        r = el.CurrentBoundingRectangle
        left, top, right, bottom = int(r.left), int(r.top), int(r.right), int(r.bottom)
        if right <= left or bottom <= top:
            return None
        return {
            "left": left,
            "top": top,
            "right": right,
            "bottom": bottom,
            "width": right - left,
            "height": bottom - top,
            "center_x": (left + right) // 2,
            "center_y": (top + bottom) // 2,
        }
    except Exception:
        return None


def _safe_runtime_id(el) -> tuple[int, ...]:
    try:
        rid = el.GetRuntimeId()
        if rid:
            return tuple(int(x) for x in rid)
    except Exception:
        pass
    return ()


def _extract_value_and_state(el, mod) -> tuple[str | None, bool | None, list[str]]:
    patterns: list[str] = []
    value: str | None = None
    is_checked: bool | None = None

    try:
        vp = el.GetCurrentPattern(UIA_ValuePatternId)
        if vp:
            patterns.append("Value")
            v_iface = vp.QueryInterface(mod.IUIAutomationValuePattern)
            value = str(v_iface.CurrentValue or "")
    except Exception:
        pass

    try:
        tp = el.GetCurrentPattern(UIA_TogglePatternId)
        if tp:
            patterns.append("Toggle")
            t_iface = tp.QueryInterface(mod.IUIAutomationTogglePattern)
            state = int(t_iface.CurrentToggleState)
            is_checked = state == 1
    except Exception:
        pass

    try:
        sp = el.GetCurrentPattern(UIA_SelectionItemPatternId)
        if sp:
            patterns.append("SelectionItem")
            s_iface = sp.QueryInterface(mod.IUIAutomationSelectionItemPattern)
            if is_checked is None:
                is_checked = bool(s_iface.CurrentIsSelected)
    except Exception:
        pass

    try:
        if el.GetCurrentPattern(UIA_InvokePatternId):
            patterns.append("Invoke")
    except Exception:
        pass

    try:
        if el.GetCurrentPattern(UIA_ExpandCollapsePatternId):
            patterns.append("ExpandCollapse")
    except Exception:
        pass

    if value is None:
        try:
            lp = el.GetCurrentPattern(UIA_LegacyIAccessiblePatternId)
            if lp:
                patterns.append("LegacyIAccessible")
                l_iface = lp.QueryInterface(mod.IUIAutomationLegacyIAccessiblePattern)
                lv = l_iface.CurrentValue
                if lv:
                    value = str(lv)
        except Exception:
            pass

    return value, is_checked, patterns


def inspect_ui(
    hwnd: int,
    interactive_only: bool = True,
    max_depth: int = 10,
    max_elements: int = 150,
    time_budget: float = 4.0,
) -> dict[str, Any]:
    """Walk the Windows UI Automation tree of a target window and cache element references."""
    info = get_window_info(hwnd)
    if info is None:
        raise ValueError(f"Invalid window handle: {hwnd}")

    uia, mod = _create_uia()
    root = uia.ElementFromHandle(hwnd)
    if not root:
        raise RuntimeError(f"UI Automation could not bind to HWND {hwnd}.")

    walker = uia.ControlViewWalker
    deadline = time.monotonic() + time_budget
    elements: list[dict[str, Any]] = []
    cache: dict[str, CachedElementRef] = {}
    win_left = info.window_rect.left
    win_top = info.window_rect.top

    stack: list[tuple[Any, int]] = [(root, 0)]
    visited = 0

    while stack and len(elements) < max_elements and time.monotonic() < deadline:
        el, depth = stack.pop()
        visited += 1
        try:
            ctype_id = int(el.CurrentControlType)
            is_offscreen = bool(el.CurrentIsOffscreen)
            is_enabled = bool(el.CurrentIsEnabled)
            name = str(el.CurrentName or "")
            auto_id = str(el.CurrentAutomationId or "")
            cls_name = str(el.CurrentClassName or "")
        except Exception:
            continue

        rect = _safe_rect(el)
        is_interactive = ctype_id in INTERACTIVE_CONTROL_TYPES
        include = (
            depth > 0
            and rect is not None
            and not is_offscreen
            and (is_interactive if interactive_only else (is_interactive or bool(name.strip())))
        )

        if include and rect is not None:
            eid = f"e{len(elements) + 1}"
            value, is_checked, patterns = _extract_value_and_state(el, mod)
            rel_rect = {
                "left": rect["left"] - win_left,
                "top": rect["top"] - win_top,
                "right": rect["right"] - win_left,
                "bottom": rect["bottom"] - win_top,
                "center_x": rect["center_x"] - win_left,
                "center_y": rect["center_y"] - win_top,
            }
            ctype_name = CONTROL_TYPE_NAMES.get(ctype_id, f"Control({ctype_id})")
            rid = _safe_runtime_id(el)

            cache[eid] = CachedElementRef(
                element_id=eid,
                hwnd=hwnd,
                name=name,
                automation_id=auto_id,
                control_type=ctype_name,
                control_type_id=ctype_id,
                class_name=cls_name,
                runtime_id=rid,
                screen_rect=rect,
                window_rect_rel=rel_rect,
            )
            elements.append(
                {
                    "id": eid,
                    "control_type": ctype_name,
                    "name": name,
                    "automation_id": auto_id,
                    "class_name": cls_name,
                    "value": value,
                    "is_enabled": is_enabled,
                    "is_checked": is_checked,
                    "patterns": patterns,
                    "window_rect": rel_rect,
                    "screen_rect": rect,
                }
            )

        if depth < max_depth:
            children: list[Any] = []
            try:
                child = walker.GetFirstChildElement(el)
                while child and len(children) < 200 and time.monotonic() < deadline:
                    children.append(child)
                    child = walker.GetNextSiblingElement(child)
            except Exception:
                pass
            for child in reversed(children):
                stack.append((child, depth + 1))

    _SNAPSHOT_CACHE[hwnd] = cache
    return {
        "hwnd": hwnd,
        "title": info.title,
        "process_name": info.process_name,
        "element_count": len(elements),
        "nodes_visited": visited,
        "truncated": len(elements) >= max_elements or time.monotonic() >= deadline,
        "elements": elements,
    }


def _find_text_element(hwnd: int, max_depth: int = 8, time_budget: float = 2.0) -> tuple[Any, Any] | None:
    """Find the editable text control (ValuePattern, Edit/Document), preferring the one with keyboard focus."""
    uia, mod = _create_uia()
    root = uia.ElementFromHandle(hwnd)
    if not root:
        return None
    walker = uia.ControlViewWalker
    deadline = time.monotonic() + time_budget
    stack: list[tuple[Any, int]] = [(root, 0)]
    first = None
    while stack and time.monotonic() < deadline:
        el, depth = stack.pop()
        try:
            if CONTROL_TYPE_NAMES.get(int(el.CurrentControlType), "") in ("Edit", "Document"):
                vp = el.GetCurrentPattern(UIA_ValuePatternId)
                if vp and not vp.QueryInterface(mod.IUIAutomationValuePattern).CurrentIsReadOnly:
                    if el.CurrentHasKeyboardFocus:
                        return el, mod
                    first = first or el
        except Exception:
            pass
        if depth < max_depth:
            kids: list[Any] = []
            try:
                child = walker.GetFirstChildElement(el)
                while child and len(kids) < 200:
                    kids.append(child)
                    child = walker.GetNextSiblingElement(child)
            except Exception:
                pass
            stack.extend((k, depth + 1) for k in reversed(kids))
    return (first, mod) if first is not None else None


def read_text_value(hwnd: int) -> str | None:
    """Current text of the window's editable control through UI Automation, or None if unreadable."""
    try:
        found = _find_text_element(hwnd)
        if not found:
            return None
        el, mod = found
        vp = el.GetCurrentPattern(UIA_ValuePatternId).QueryInterface(mod.IUIAutomationValuePattern)
        return str(vp.CurrentValue or "")
    except Exception:
        return None


def append_text_value(hwnd: int, text: str, replace: bool = False) -> bool:
    """Set (or append to) the editable control's text with ValuePattern. True if it was accepted."""
    try:
        found = _find_text_element(hwnd)
        if not found:
            return False
        el, mod = found
        vp = el.GetCurrentPattern(UIA_ValuePatternId).QueryInterface(mod.IUIAutomationValuePattern)
        current = "" if replace else str(vp.CurrentValue or "")
        vp.SetValue(current + text)
        return True
    except Exception:
        return False


def _find_live_element(
    hwnd: int,
    element_id: str | None = None,
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    max_depth: int = 12,
    time_budget: float = 4.0,
) -> tuple[Any, CachedElementRef | None, Any, Any]:
    """Locate a live IUIAutomationElement by cached element_id, automation_id, or name."""
    uia, mod = _create_uia()
    root = uia.ElementFromHandle(hwnd)
    if not root:
        raise RuntimeError(f"UI Automation could not bind to HWND {hwnd}.")

    cached: CachedElementRef | None = None
    if element_id:
        cached = _SNAPSHOT_CACHE.get(hwnd, {}).get(element_id)
        if cached is None:
            raise ValueError(
                f"Element ID {element_id!r} not in cache for hwnd {hwnd}. Run inspect_ui first."
            )

    target_rid = cached.runtime_id if cached else ()
    target_auto = automation_id or (cached.automation_id if cached and cached.automation_id else None)
    target_name = name if name is not None else (cached.name if cached else None)
    target_ctype = (control_type or (cached.control_type if cached else "")).lower()

    walker = uia.ControlViewWalker
    deadline = time.monotonic() + time_budget
    stack: list[tuple[Any, int]] = [(root, 0)]

    best_match = None
    best_score = -1

    while stack and time.monotonic() < deadline:
        el, depth = stack.pop()
        if depth > 0:
            try:
                rid = _safe_runtime_id(el)
                if target_rid and rid == target_rid:
                    return el, cached, uia, mod

                el_auto = str(el.CurrentAutomationId or "")
                el_name = str(el.CurrentName or "")
                el_ctype = CONTROL_TYPE_NAMES.get(int(el.CurrentControlType), "").lower()

                score = 0
                if target_auto and el_auto == target_auto:
                    score += 100
                elif target_auto and target_auto.lower() in el_auto.lower():
                    score += 40

                if target_name:
                    if el_name.lower() == target_name.lower():
                        score += 80
                    elif target_name.lower() in el_name.lower():
                        score += 35

                if target_ctype and el_ctype == target_ctype:
                    score += 20
                elif target_ctype and score > 0 and el_ctype != target_ctype:
                    score -= 15

                # If cached rect is available, prefer matching spatial location
                if cached and score > 0:
                    r = _safe_rect(el)
                    if r:
                        dx = abs(r["center_x"] - cached.screen_rect["center_x"])
                        dy = abs(r["center_y"] - cached.screen_rect["center_y"])
                        if dx < 15 and dy < 15:
                            score += 50

                if score > best_score and score >= 35:
                    best_score = score
                    best_match = el
                    if score >= 150:
                        return el, cached, uia, mod
            except Exception:
                pass

        if depth < max_depth:
            children: list[Any] = []
            try:
                child = walker.GetFirstChildElement(el)
                while child and len(children) < 200 and time.monotonic() < deadline:
                    children.append(child)
                    child = walker.GetNextSiblingElement(child)
            except Exception:
                pass
            for child in reversed(children):
                stack.append((child, depth + 1))

    if best_match is not None:
        return best_match, cached, uia, mod

    raise LookupError(
        f"UI element not found in hwnd {hwnd} (element_id={element_id!r}, name={name!r}, automation_id={automation_id!r}, control_type={control_type!r})."
    )


def click_element(
    hwnd: int,
    element_id: str | None = None,
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    fallback_to_sendinput: bool = True,
    restore_cursor: bool = True,
) -> dict[str, Any]:
    """Click/invoke a UI element via UIA patterns first (background, no cursor hijack), with SendInput fallback."""
    el, cached, _uia, mod = _find_live_element(
        hwnd,
        element_id=element_id,
        name=name,
        automation_id=automation_id,
        control_type=control_type,
    )
    el_name = str(el.CurrentName or "")
    el_ctype = CONTROL_TYPE_NAMES.get(int(el.CurrentControlType), "Unknown")

    # 1. InvokePattern
    try:
        p = el.GetCurrentPattern(UIA_InvokePatternId)
        if p:
            p.QueryInterface(mod.IUIAutomationInvokePattern).Invoke()
            return {"clicked": True, "method": "uia_invoke", "name": el_name, "control_type": el_ctype}
    except Exception:
        pass

    # 2. TogglePattern
    try:
        p = el.GetCurrentPattern(UIA_TogglePatternId)
        if p:
            p.QueryInterface(mod.IUIAutomationTogglePattern).Toggle()
            return {"clicked": True, "method": "uia_toggle", "name": el_name, "control_type": el_ctype}
    except Exception:
        pass

    # 3. SelectionItemPattern
    try:
        p = el.GetCurrentPattern(UIA_SelectionItemPatternId)
        if p:
            p.QueryInterface(mod.IUIAutomationSelectionItemPattern).Select()
            return {"clicked": True, "method": "uia_select", "name": el_name, "control_type": el_ctype}
    except Exception:
        pass

    # 4. ExpandCollapsePattern
    try:
        p = el.GetCurrentPattern(UIA_ExpandCollapsePatternId)
        if p:
            ec = p.QueryInterface(mod.IUIAutomationExpandCollapsePattern)
            if int(ec.CurrentExpandCollapseState) == 0:
                ec.Expand()
            else:
                ec.Collapse()
            return {"clicked": True, "method": "uia_expand_collapse", "name": el_name, "control_type": el_ctype}
    except Exception:
        pass

    # 5. LegacyIAccessible.DoDefaultAction
    try:
        p = el.GetCurrentPattern(UIA_LegacyIAccessiblePatternId)
        if p:
            leg = p.QueryInterface(mod.IUIAutomationLegacyIAccessiblePattern)
            if leg.CurrentDefaultAction:
                leg.DoDefaultAction()
                return {"clicked": True, "method": "uia_legacy_default", "name": el_name, "control_type": el_ctype}
    except Exception:
        pass

    # 6. Coordinate fallback via SendInput
    if fallback_to_sendinput:
        rect = _safe_rect(el) or (cached.screen_rect if cached else None)
        if rect:
            res = input_ctrl.click(
                rect["center_x"],
                rect["center_y"],
                hwnd=None,
                mode="sendinput",
                restore_cursor=restore_cursor,
                focus=False,
            )
            return {
                "clicked": True,
                "method": "sendinput_bounds_fallback",
                "name": el_name,
                "control_type": el_ctype,
                **res,
            }

    raise RuntimeError(f"Element {el_name!r} ({el_ctype}) does not support UIA invoke and fallback was disabled.")


def fill_field(
    hwnd: int,
    value: Any,
    element_id: str | None = None,
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    clear_first: bool = True,
    restore_cursor: bool = True,
) -> dict[str, Any]:
    """Fill a single form control (Edit, Document, CheckBox, RadioButton, ComboBox) intelligently."""
    el, cached, uia, mod = _find_live_element(
        hwnd,
        element_id=element_id,
        name=name,
        automation_id=automation_id,
        control_type=control_type,
    )
    ctype_id = int(el.CurrentControlType)
    el_ctype = CONTROL_TYPE_NAMES.get(ctype_id, "Unknown")
    el_name = str(el.CurrentName or "")

    # CheckBox
    if ctype_id == 50002:
        desired = bool(value) if isinstance(value, bool) else str(value).strip().lower() in ("1", "true", "yes", "on", "checked")
        try:
            tp = el.GetCurrentPattern(UIA_TogglePatternId)
            if tp:
                t_iface = tp.QueryInterface(mod.IUIAutomationTogglePattern)
                current = int(t_iface.CurrentToggleState) == 1
                if current != desired:
                    t_iface.Toggle()
                return {
                    "filled": True,
                    "method": "uia_toggle",
                    "name": el_name,
                    "control_type": el_ctype,
                    "value": desired,
                }
        except Exception:
            pass
        # Fallback click if state differs
        rect = _safe_rect(el) or (cached.screen_rect if cached else None)
        if rect:
            focus_window(hwnd)
            input_ctrl.click(rect["center_x"], rect["center_y"], mode="sendinput", restore_cursor=restore_cursor, focus=False)
            return {"filled": True, "method": "sendinput_toggle_fallback", "name": el_name, "control_type": el_ctype, "value": desired}

    # RadioButton
    if ctype_id == 50013:
        try:
            sp = el.GetCurrentPattern(UIA_SelectionItemPatternId)
            if sp:
                sp.QueryInterface(mod.IUIAutomationSelectionItemPattern).Select()
                return {"filled": True, "method": "uia_select", "name": el_name, "control_type": el_ctype, "value": True}
        except Exception:
            pass
        return click_element(hwnd, element_id=element_id, name=name, automation_id=automation_id, control_type=control_type, restore_cursor=restore_cursor)

    # ComboBox
    if ctype_id == 50003:
        target_text = str(value)
        # Try expanding and selecting matching ListItem
        try:
            ep = el.GetCurrentPattern(UIA_ExpandCollapsePatternId)
            if ep:
                ec = ep.QueryInterface(mod.IUIAutomationExpandCollapsePattern)
                ec.Expand()
                time.sleep(0.12)
                walker = uia.ControlViewWalker
                # Search descendants of combobox or popup under window
                for root_candidate in (el, uia.ElementFromHandle(hwnd)):
                    stack = [root_candidate]
                    seen = 0
                    while stack and seen < 250:
                        node = stack.pop()
                        seen += 1
                        try:
                            if int(node.CurrentControlType) == 50007:  # ListItem
                                item_name = str(node.CurrentName or "")
                                if item_name.lower() == target_text.lower() or target_text.lower() in item_name.lower():
                                    sp = node.GetCurrentPattern(UIA_SelectionItemPatternId)
                                    if sp:
                                        sp.QueryInterface(mod.IUIAutomationSelectionItemPattern).Select()
                                        try:
                                            ec.Collapse()
                                        except Exception:
                                            pass
                                        return {
                                            "filled": True,
                                            "method": "uia_combobox_select",
                                            "name": el_name,
                                            "control_type": el_ctype,
                                            "value": item_name,
                                        }
                            c = walker.GetFirstChildElement(node)
                            while c:
                                stack.append(c)
                                c = walker.GetNextSiblingElement(c)
                        except Exception:
                            pass
                try:
                    ec.Collapse()
                except Exception:
                    pass
        except Exception:
            pass

        # Fallback: ValuePattern on editable combobox
        try:
            vp = el.GetCurrentPattern(UIA_ValuePatternId)
            if vp:
                v_iface = vp.QueryInterface(mod.IUIAutomationValuePattern)
                if not v_iface.CurrentIsReadOnly:
                    v_iface.SetValue(target_text)
                    return {"filled": True, "method": "uia_value_combobox", "name": el_name, "control_type": el_ctype, "value": target_text}
        except Exception:
            pass

    # Text input (Edit, Document, Spinner, etc.)
    text_val = str(value)

    # 1. Try UIA ValuePattern (instant, background, Unicode-safe)
    try:
        vp = el.GetCurrentPattern(UIA_ValuePatternId)
        if vp:
            v_iface = vp.QueryInterface(mod.IUIAutomationValuePattern)
            if not v_iface.CurrentIsReadOnly:
                v_iface.SetValue(text_val)
                # Verify if value stuck (some custom Electron/Tk widgets ignore SetValue silently)
                new_val = str(v_iface.CurrentValue or "")
                if new_val == text_val:
                    return {
                        "filled": True,
                        "method": "uia_value_pattern",
                        "name": el_name,
                        "control_type": el_ctype,
                        "value": text_val,
                    }
    except Exception:
        pass

    # 2. Focus element (via UIA SetFocus + guarded SendInput with focus/cursor restore)
    rect = _safe_rect(el) or (cached.screen_rect if cached else None)
    if rect:
        click_res = input_ctrl.click(
            rect["center_x"],
            rect["center_y"],
            hwnd=None,
            mode="sendinput",
            restore_cursor=restore_cursor,
            restore_focus=False,
            focus=False,
            respect_user_input=True,
            require_target_focus=False,
        )
        if click_res.get("aborted"):
            return {"filled": False, "name": el_name, "control_type": el_ctype, **click_res}
        time.sleep(0.04)

    try:
        el.SetFocus()
        time.sleep(0.03)
    except Exception:
        pass

    type_res = input_ctrl.type_text(
        text_val,
        hwnd=hwnd,
        mode="sendinput",
        clear_first=clear_first,
        focus=True,
        restore_focus=True,
        respect_user_input=True,
        require_target_focus=True,
    )
    if type_res.get("aborted"):
        return {"filled": False, "name": el_name, "control_type": el_ctype, **type_res}
    return {
        "filled": True,
        "method": "sendinput_unicode",
        "name": el_name,
        "control_type": el_ctype,
        "value": text_val,
    }


def fill_form(
    hwnd: int,
    fields: list[dict[str, Any]],
    submit_button: str | None = None,
    submit_element_id: str | None = None,
    submit_automation_id: str | None = None,
    restore_cursor: bool = True,
) -> dict[str, Any]:
    """Batch-fill multiple form fields in one call and optionally click submit."""
    results: list[dict[str, Any]] = []
    all_ok = True

    for spec in fields:
        try:
            r = fill_field(
                hwnd=hwnd,
                value=spec.get("value", ""),
                element_id=spec.get("element_id"),
                name=spec.get("name"),
                automation_id=spec.get("automation_id"),
                control_type=spec.get("control_type"),
                clear_first=bool(spec.get("clear_first", True)),
                restore_cursor=restore_cursor,
            )
            results.append({"spec": spec, "ok": True, **r})
        except Exception as exc:
            all_ok = False
            results.append({"spec": spec, "ok": False, "error": str(exc)})

    submit_res = None
    if submit_button or submit_element_id or submit_automation_id:
        try:
            submit_res = click_element(
                hwnd=hwnd,
                element_id=submit_element_id,
                name=submit_button,
                automation_id=submit_automation_id,
                control_type="Button" if submit_button and not submit_element_id else None,
                fallback_to_sendinput=True,
                restore_cursor=restore_cursor,
            )
        except Exception as exc:
            all_ok = False
            submit_res = {"clicked": False, "error": str(exc)}

    return {
        "ok": all_ok,
        "hwnd": hwnd,
        "fields_processed": len(results),
        "results": results,
        "submit": submit_res,
    }
