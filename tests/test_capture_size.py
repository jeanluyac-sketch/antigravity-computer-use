"""Pure sizing logic for capture downscaling (max_width / max_height)."""

from __future__ import annotations

import pytest

pytest.importorskip("PIL")

from PIL import Image  # noqa: E402

try:
    from agy_computer_use import capture
except Exception as exc:  # pragma: no cover - depends on the platform
    pytest.skip(f"capture module needs Windows imports: {exc}", allow_module_level=True)


def test_no_limits_keeps_size():
    assert capture._fit_size(2000, 1000, 0, 0) == (2000, 1000)


def test_width_limit_keeps_aspect_ratio():
    assert capture._fit_size(2000, 1000, 1000, 0) == (1000, 500)


def test_height_limit_keeps_aspect_ratio():
    assert capture._fit_size(2000, 1000, 0, 250) == (500, 250)


def test_both_limits_use_the_stricter_one():
    assert capture._fit_size(2000, 1000, 1000, 250) == (500, 250)


def test_smaller_image_is_not_upscaled():
    assert capture._fit_size(400, 300, 1600, 900) == (400, 300)


def test_encode_image_reports_scale_for_height_limit():
    img = Image.new("RGB", (800, 400), "white")
    _b64, w, h, sx, sy, _saved = capture._encode_image(img, max_width=0, max_height=200)
    assert (w, h) == (400, 200)
    assert sx == pytest.approx(2.0)
    assert sy == pytest.approx(2.0)
