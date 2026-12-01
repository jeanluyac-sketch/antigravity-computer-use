"""The CLI must work on any platform (needed for the Docker image used by directories)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agy_computer_use import __version__
from agy_computer_use.launcher import main


def run_cli(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "agy_computer_use.launcher", *args],
                          capture_output=True, text=True, env=env, timeout=60)


class LauncherTests(unittest.TestCase):
    def test_version_works_without_importing_the_server(self):
        result = run_cli("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), __version__)

    def test_help_works(self):
        result = run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--doctor", result.stdout)

    def test_main_returns_zero_for_version(self):
        self.assertEqual(main(["--version"]), 0)


@unittest.skipIf(sys.platform == "win32", "introspection mode is for non-Windows platforms")
class IntrospectionTests(unittest.TestCase):
    """initialize + tools/list + a failing tool call over real stdio, as a directory's checker would do."""

    def _session(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        proc = subprocess.Popen([sys.executable, "-m", "agy_computer_use.launcher"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)

        def call(msg, expect_reply=True):
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline()) if expect_reply else None

        return proc, call

    def test_lists_the_real_tools_and_refuses_calls(self):
        proc, call = self._session()
        try:
            init = call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}})
            self.assertIn("result", init)
            call({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_reply=False)
            tools = call({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
            names = {t["name"] for t in tools}
            self.assertTrue({"click", "type_text", "fill_form", "capture_window", "list_windows"} <= names)
            self.assertEqual(len(tools), 17)
            click = next(t for t in tools if t["name"] == "click")
            self.assertIn("x", click["inputSchema"]["properties"])
            reply = call({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                          "params": {"name": "display_status", "arguments": {}}})
            result = reply["result"]
            self.assertTrue(result.get("isError"))
            self.assertIn("Windows 10/11", json.dumps(result))
        finally:
            proc.kill()


class FilesTests(unittest.TestCase):
    def test_directory_files_exist(self):
        for name in ("Dockerfile", "glama.json", "SECURITY.md", "CODE_OF_CONDUCT.md", "LICENSE"):
            self.assertTrue((ROOT / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
