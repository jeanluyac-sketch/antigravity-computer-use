"""Docs stay in sync with the code: every MCP tool is listed in the README tools table.

CONTRIBUTING.md asks for a README line for each new tool; this makes CI enforce it.
Pure source parsing, so it runs on any platform.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def registered_tool_names() -> list[str]:
    source = (ROOT / "src" / "agy_computer_use" / "server.py").read_text(encoding="utf-8")
    return re.findall(r"@windows_tool\(\)\s*\ndef (\w+)\(", source)


class ReadmeToolsTests(unittest.TestCase):
    def test_tools_were_found(self):
        self.assertGreaterEqual(len(registered_tool_names()), 17)

    def test_every_tool_is_in_the_readme_table(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        table = readme[readme.index("## Tools") : readme.index("## Install")]
        missing = [name for name in registered_tool_names() if f"`{name}`" not in table]
        self.assertEqual(missing, [], f"Add these tools to the README tools table: {missing}")


if __name__ == "__main__":
    unittest.main()
