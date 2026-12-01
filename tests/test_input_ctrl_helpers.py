
import pytest

from agy_computer_use import input_ctrl


def test_make_lparam_zero():
    assert input_ctrl._make_lparam(0, 0) == 0


def test_make_lparam_coordinates():
    assert input_ctrl._make_lparam(10, 20) == (20 << 16) | 10


def test_make_lparam_masks_coordinates():
    assert input_ctrl._make_lparam(0x10001, 0x10002) == (
        (2 << 16) | 1
    )


def test_resolve_vk_letter(monkeypatch):
    monkeypatch.setattr(
        input_ctrl.user32,
        "VkKeyScanW",
        lambda char: 0x41,
    )

    assert input_ctrl._resolve_vk("a") == 0x41


def test_resolve_vk_letter_fallback(monkeypatch):
    monkeypatch.setattr(
        input_ctrl.user32,
        "VkKeyScanW",
        lambda char: -1,
    )

    assert input_ctrl._resolve_vk("a") == ord("A")


def test_resolve_vk_digit(monkeypatch):
    monkeypatch.setattr(
        input_ctrl.user32,
        "VkKeyScanW",
        lambda char: -1,
    )

    assert input_ctrl._resolve_vk("5") == ord("5")


def test_resolve_vk_named_key():
    assert input_ctrl._resolve_vk("enter") == 0x0D
    assert input_ctrl._resolve_vk("escape") == 0x1B
    assert input_ctrl._resolve_vk("ctrl") == 0x11


def test_resolve_vk_case_insensitive():
    assert input_ctrl._resolve_vk("ENTER") == 0x0D


def test_resolve_vk_unknown_key():
    with pytest.raises(ValueError, match="Unknown key name"):
        input_ctrl._resolve_vk("unknown_key")
