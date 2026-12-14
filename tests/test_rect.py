"""Rect geometry helpers (pure, no desktop needed)."""

from __future__ import annotations

import pytest

try:
    from agy_computer_use.win32_core import Rect
except Exception as exc:  # pragma: no cover - needs Windows-only imports
    pytest.skip(f"win32_core needs Windows imports: {exc}", allow_module_level=True)


def test_width_and_height():
    r = Rect(left=10, top=20, right=110, bottom=70)
    assert r.width == 100
    assert r.height == 50


def test_negative_virtual_desktop_origin():
    # Monitors left of / above the primary have negative coordinates.
    r = Rect(left=-1920, top=-100, right=0, bottom=980)
    assert r.width == 1920
    assert r.height == 1080


def test_inverted_rect_clamps_to_zero():
    r = Rect(left=50, top=50, right=10, bottom=10)
    assert r.width == 0
    assert r.height == 0


def test_to_dict_contains_size():
    assert Rect(1, 2, 4, 8).to_dict() == {
        "left": 1,
        "top": 2,
        "right": 4,
        "bottom": 8,
        "width": 3,
        "height": 6,
    }
