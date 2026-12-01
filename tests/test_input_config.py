"""Idle-threshold tests that run without a Windows desktop or Win32 imports."""

from __future__ import annotations

import os
import inspect
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agy_computer_use.input_config import default_user_idle_ms


class IdleThresholdTests(unittest.TestCase):
    def test_unset_uses_existing_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(default_user_idle_ms(), 1200)

    def test_positive_integer_milliseconds(self):
        for text, expected in (("1", 1), ("500", 500), ("2000", 2000), (" 2400 ", 2400)):
            with self.subTest(text=text), patch.dict(os.environ, WCU_IDLE_THRESHOLD_MS=text):
                self.assertEqual(default_user_idle_ms(), expected)

    def test_invalid_values_cannot_disable_guard(self):
        for text in ("", " ", "zero", "1.5", "nan", "inf", "0", "-1"):
            with self.subTest(text=text), patch.dict(os.environ, WCU_IDLE_THRESHOLD_MS=text):
                self.assertEqual(default_user_idle_ms(), 1200)

    def test_startup_default_is_read_in_a_fresh_process(self):
        env = dict(os.environ, WCU_IDLE_THRESHOLD_MS="2500",
                   PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
        result = subprocess.run(
            [sys.executable, "-c", "from agy_computer_use.input_config import DEFAULT_USER_IDLE_MS; print(DEFAULT_USER_IDLE_MS)"],
            env=env, capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout.strip(), "2500")


@unittest.skipUnless(sys.platform == "win32", "Win32 imports require Windows")
class WindowsIdleGuardTests(unittest.TestCase):
    def test_mcp_and_python_entrypoints_share_configured_defaults(self):
        env = dict(os.environ, WCU_IDLE_THRESHOLD_MS="2500",
                   PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
        result = subprocess.run(
            [sys.executable, "-c", """
import inspect
from agy_computer_use import input_ctrl, server
for module in (input_ctrl, server):
    for name in ('click', 'drag', 'scroll', 'press_keys', 'type_text'):
        assert inspect.signature(getattr(module, name)).parameters['user_idle_ms'].default == 2500
"""], env=env, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_guard_boundary_and_explicit_overrides(self):
        from agy_computer_use import input_ctrl
        threshold = inspect.signature(input_ctrl.click).parameters["user_idle_ms"].default
        with patch.object(input_ctrl, "get_user_idle_ms", return_value=threshold - 1), \
             patch.object(input_ctrl, "get_foreground_window_info", return_value={}):
            result = input_ctrl._guard_user_activity(True, threshold, 0)
            self.assertEqual(result["reason"], "user_active")
            self.assertEqual(result["required_idle_ms"], threshold)
            self.assertIsNone(input_ctrl._guard_user_activity(True, threshold - 1, 0))
            self.assertIsNone(input_ctrl._guard_user_activity(False, threshold, 0))
            self.assertIsNone(input_ctrl._guard_user_activity(True, 0, 0))


if __name__ == "__main__":
    unittest.main()
