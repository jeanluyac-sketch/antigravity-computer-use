"""Targeted window capture (PrintWindow PW_RENDERFULLCONTENT) & monitor capture with overlays."""

from __future__ import annotations

import base64
import ctypes
import io
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

import mss
from PIL import Image, ImageDraw, ImageFont

from .vdisplay import pick_agent_monitor
from .win32_core import Rect, gdi32, get_window_info, user32

PW_CLIENTONLY = 0x00000001
PW_RENDERFULLCONTENT = 0x00000002
BI_RGB = 0
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.GetWindowDC.argtypes = [wintypes.HWND]
user32.GetWindowDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC,
    ctypes.POINTER(BITMAPINFO),
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p),
    wintypes.HANDLE,
    wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.BitBlt.argtypes = [
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
]
gdi32.BitBlt.restype = wintypes.BOOL


def _capture_hwnd_printwindow(hwnd: int, width: int, height: int, client_only: bool) -> Image.Image | None:
    if width <= 0 or height <= 0:
        return None

    hdc_src = user32.GetDC(hwnd) if client_only else user32.GetWindowDC(hwnd)
    if not hdc_src:
        hdc_src = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_src)
    if not hdc_mem:
        user32.ReleaseDC(hwnd, hdc_src)
        return None

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height  # top-down DIB
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB

    bits_ptr = ctypes.c_void_p()
    hbitmap = gdi32.CreateDIBSection(
        hdc_mem,
        ctypes.byref(bmi),
        DIB_RGB_COLORS,
        ctypes.byref(bits_ptr),
        None,
        0,
    )
    if not hbitmap:
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(hwnd, hdc_src)
        return None

    old_obj = gdi32.SelectObject(hdc_mem, hbitmap)
    try:
        flags = PW_RENDERFULLCONTENT | (PW_CLIENTONLY if client_only else 0)
        ok = bool(user32.PrintWindow(hwnd, hdc_mem, flags))
        if not ok:
            # Retry without PW_RENDERFULLCONTENT for older GDI windows
            ok = bool(user32.PrintWindow(hwnd, hdc_mem, PW_CLIENTONLY if client_only else 0))
        if not ok:
            # Final GDI BitBlt attempt
            gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_src, 0, 0, SRCCOPY)

        buf_size = width * height * 4
        raw = ctypes.string_at(bits_ptr.value, buf_size)
        img = Image.frombuffer("RGBA", (width, height), raw, "raw", "BGRA", 0, 1).convert("RGB")
        return img
    finally:
        gdi32.SelectObject(hdc_mem, old_obj)
        gdi32.DeleteObject(hbitmap)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(hwnd, hdc_src)


def _is_effectively_blank(img: Image.Image) -> bool:
    extrema = img.getextrema()
    # extrema is ((minR, maxR), (minG, maxG), (minB, maxB))
    return all(lo == hi for lo, hi in extrema)


def _capture_rect_mss(rect: Rect) -> Image.Image:
    with mss.mss() as sct:
        region = {
            "left": rect.left,
            "top": rect.top,
            "width": max(1, rect.width),
            "height": max(1, rect.height),
        }
        shot = sct.grab(region)
        return Image.frombytes("RGB", shot.size, shot.rgb)


def _draw_grid(img: Image.Image, step: int = 100) -> Image.Image:
    overlay = img.copy()
    draw = ImageDraw.Draw(overlay, "RGBA")
    w, h = overlay.size
    font = ImageFont.load_default()
    line_color = (255, 80, 80, 110)
    text_bg = (0, 0, 0, 170)
    text_fg = (255, 255, 0, 255)

    for x in range(step, w, step):
        draw.line([(x, 0), (x, h)], fill=line_color, width=1)
        label = str(x)
        draw.rectangle([x + 2, 2, x + 28, 15], fill=text_bg)
        draw.text((x + 4, 3), label, fill=text_fg, font=font)

    for y in range(step, h, step):
        draw.line([(0, y), (w, y)], fill=line_color, width=1)
        label = str(y)
        draw.rectangle([2, y + 2, 32, y + 15], fill=text_bg)
        draw.text((4, y + 3), label, fill=text_fg, font=font)

    return overlay


def _draw_annotations(
    img: Image.Image,
    annotations: list[dict[str, Any]],
    origin_x: int,
    origin_y: int,
) -> Image.Image:
    """Draw Set-of-Mark numbered bounding boxes onto the image using screen rects."""
    out = img.copy()
    draw = ImageDraw.Draw(out, "RGBA")
    font = ImageFont.load_default()
    w, h = out.size

    palette = [
        (230, 57, 70),
        (29, 53, 87),
        (42, 157, 143),
        (233, 196, 106),
        (244, 162, 97),
        (131, 56, 236),
    ]

    for idx, item in enumerate(annotations):
        rect = item.get("screen_rect")
        if not rect:
            continue
        x1 = max(0, min(w - 1, int(rect["left"]) - origin_x))
        y1 = max(0, min(h - 1, int(rect["top"]) - origin_y))
        x2 = max(0, min(w - 1, int(rect["right"]) - origin_x))
        y2 = max(0, min(h - 1, int(rect["bottom"]) - origin_y))
        if x2 <= x1 or y2 <= y1:
            continue

        color = palette[idx % len(palette)]
        draw.rectangle([x1, y1, x2, y2], outline=(*color, 235), width=2)

        tag = str(item.get("id", f"e{idx + 1}"))
        tb = draw.textbbox((0, 0), tag, font=font)
        tw = tb[2] - tb[0] + 6
        th = tb[3] - tb[1] + 4
        bx1 = x1
        by1 = max(0, y1 - th)
        draw.rectangle([bx1, by1, bx1 + tw, by1 + th], fill=(*color, 230))
        draw.text((bx1 + 3, by1 + 2), tag, fill=(255, 255, 255, 255), font=font)

    return out


def _fit_size(width: int, height: int, max_width: int, max_height: int) -> tuple[int, int]:
    """Largest size that keeps the aspect ratio and fits both limits (0 or less means no limit)."""
    ratio = 1.0
    if max_width > 0 and width > max_width:
        ratio = min(ratio, max_width / float(width))
    if max_height > 0 and height > max_height:
        ratio = min(ratio, max_height / float(height))
    if ratio >= 1.0:
        return width, height
    return max(1, int(round(width * ratio))), max(1, int(round(height * ratio)))


def _encode_image(
    img: Image.Image,
    max_width: int = 1600,
    save_path: str | None = None,
    max_height: int = 0,
) -> tuple[str, int, int, float, float, str | None]:
    orig_w, orig_h = img.size
    out_img = img
    scale_x = 1.0
    scale_y = 1.0

    new_w, new_h = _fit_size(orig_w, orig_h, max_width, max_height)
    if (new_w, new_h) != (orig_w, orig_h):
        out_img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        scale_x = orig_w / float(new_w)
        scale_y = orig_h / float(new_h)

    saved: str | None = None
    if save_path:
        p = Path(save_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        out_img.save(p, format="PNG")
        saved = str(p)

    buf = io.BytesIO()
    out_img.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return b64, out_img.width, out_img.height, round(scale_x, 4), round(scale_y, 4), saved


def capture_window(
    hwnd: int,
    client_only: bool = False,
    include_grid: bool = False,
    grid_step: int = 100,
    annotations: list[dict[str, Any]] | None = None,
    max_width: int = 1600,
    max_height: int = 0,
    save_path: str | None = None,
) -> dict[str, Any]:
    """Capture a specific window via PrintWindow (works occluded & on virtual displays)."""
    info = get_window_info(hwnd)
    if info is None:
        raise ValueError(f"Invalid window handle: {hwnd}")
    if info.is_minimized:
        raise RuntimeError(
            f"Window {hwnd} ({info.title!r}) is minimized. Move or restore it before capturing."
        )

    target_rect = info.client_rect if client_only else info.window_rect
    method = "printwindow_fullcontent"
    img = _capture_hwnd_printwindow(hwnd, target_rect.width, target_rect.height, client_only=client_only)

    if img is None or _is_effectively_blank(img):
        # Fallback to screen region capture (e.g. DRM/special surface)
        img = _capture_rect_mss(target_rect)
        method = "mss_rect_fallback"

    if annotations:
        img = _draw_annotations(img, annotations, target_rect.left, target_rect.top)
    if include_grid:
        img = _draw_grid(img, step=max(25, grid_step))

    b64, out_w, out_h, scale_x, scale_y, saved = _encode_image(img, max_width=max_width, save_path=save_path, max_height=max_height)

    return {
        "image_base64": b64,
        "mime_type": "image/png",
        "method": method,
        "client_only": client_only,
        "hwnd": info.hwnd,
        "title": info.title,
        "process_name": info.process_name,
        "monitor_index": info.monitor_index,
        "origin_screen_x": target_rect.left,
        "origin_screen_y": target_rect.top,
        "original_width": target_rect.width,
        "original_height": target_rect.height,
        "image_width": out_w,
        "image_height": out_h,
        "scale_x": scale_x,
        "scale_y": scale_y,
        "saved_path": saved,
        "timestamp": time.time(),
    }


def capture_monitor(
    monitor_index: int | None = None,
    include_grid: bool = False,
    grid_step: int = 100,
    max_width: int = 1600,
    max_height: int = 0,
    save_path: str | None = None,
) -> dict[str, Any]:
    """Capture a whole physical or virtual monitor."""
    mon = pick_agent_monitor(monitor_index)
    img = _capture_rect_mss(mon.rect)
    if include_grid:
        img = _draw_grid(img, step=max(50, grid_step))

    b64, out_w, out_h, scale_x, scale_y, saved = _encode_image(img, max_width=max_width, save_path=save_path, max_height=max_height)
    return {
        "image_base64": b64,
        "mime_type": "image/png",
        "method": "mss_monitor",
        "monitor": mon.to_dict(),
        "origin_screen_x": mon.rect.left,
        "origin_screen_y": mon.rect.top,
        "original_width": mon.rect.width,
        "original_height": mon.rect.height,
        "image_width": out_w,
        "image_height": out_h,
        "scale_x": scale_x,
        "scale_y": scale_y,
        "saved_path": saved,
        "timestamp": time.time(),
    }
