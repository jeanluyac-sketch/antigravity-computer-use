"""Command-line interface for Antigravity Computer Use."""

from __future__ import annotations

import argparse
import json
import sys

from . import capture, uia_forms, vdisplay, win32_core


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agy-computer-use", description="Windows Computer Use CLI for Antigravity")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("display-status", help="Show monitors and Virtual Display Driver status")

    p_win = sub.add_parser("windows", help="List visible windows")
    p_win.add_argument("--title", default=None)
    p_win.add_argument("--process", default=None)
    p_win.add_argument("--monitor", type=int, default=None)

    p_cap = sub.add_parser("capture", help="Capture a window to PNG")
    p_cap.add_argument("--hwnd", type=int, default=None)
    p_cap.add_argument("--title", default=None)
    p_cap.add_argument("--out", required=True)
    p_cap.add_argument("--client-only", action="store_true")
    p_cap.add_argument("--grid", action="store_true")
    p_cap.add_argument("--annotate", action="store_true")

    p_uia = sub.add_parser("inspect", help="Inspect UI Automation tree of a window")
    p_uia.add_argument("--hwnd", type=int, default=None)
    p_uia.add_argument("--title", default=None)
    p_uia.add_argument("--all", action="store_true", help="Include non-interactive named elements")

    p_mv = sub.add_parser("move", help="Move a window to the virtual or target monitor")
    p_mv.add_argument("--hwnd", type=int, default=None)
    p_mv.add_argument("--title", default=None)
    p_mv.add_argument("--monitor", type=int, default=None)
    p_mv.add_argument("--maximize", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "display-status":
        print(json.dumps(vdisplay.get_display_status(), indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "windows":
        wins = win32_core.list_windows(
            title_contains=args.title,
            process_contains=args.process,
            monitor_index=args.monitor,
        )
        print(json.dumps([w.to_dict() for w in wins], indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "capture":
        w = win32_core.resolve_window(hwnd=args.hwnd, title_contains=args.title)
        annotations = None
        if args.annotate:
            uia_res = uia_forms.inspect_ui(w.hwnd)
            annotations = uia_res["elements"]
        res = capture.capture_window(
            w.hwnd,
            client_only=args.client_only,
            include_grid=args.grid,
            annotations=annotations,
            save_path=args.out,
        )
        res.pop("image_base64", None)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "inspect":
        w = win32_core.resolve_window(hwnd=args.hwnd, title_contains=args.title)
        res = uia_forms.inspect_ui(w.hwnd, interactive_only=not args.all)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "move":
        w = win32_core.resolve_window(hwnd=args.hwnd, title_contains=args.title)
        res = vdisplay.move_window_to_monitor(w.hwnd, monitor_index=args.monitor, maximize=args.maximize)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
