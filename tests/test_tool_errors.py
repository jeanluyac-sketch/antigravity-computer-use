"""User-facing ValueError failures must reach MCP clients with their own message."""

from __future__ import annotations

import pytest

from agy_computer_use import server
from agy_computer_use.server import ToolError


def _guarded(fn):
    """Build the guarded wrapper that windows_tool() registers, without registering a tool."""
    registered = {}

    def fake_tool():
        def register(guarded):
            registered["fn"] = guarded
            return guarded

        return register

    original = server.mcp.tool
    server.mcp.tool = fake_tool
    try:
        server.windows_tool()(fn)
    finally:
        server.mcp.tool = original
    return registered["fn"]


def test_value_error_becomes_tool_error_with_same_message(monkeypatch):
    monkeypatch.setattr(server.sys, "platform", "win32")

    def tool():
        raise ValueError("Window handle 1 is not valid.")

    with pytest.raises(ToolError, match="Window handle 1 is not valid."):
        _guarded(tool)()


def test_other_exceptions_are_not_swallowed(monkeypatch):
    monkeypatch.setattr(server.sys, "platform", "win32")

    def tool():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        _guarded(tool)()
