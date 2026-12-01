"""Platform-independent defaults for guarded input."""

from __future__ import annotations

import os


def default_user_idle_ms() -> int:
    """Read a positive millisecond threshold; invalid settings keep the guard enabled."""
    try:
        value = int(os.environ.get("WCU_IDLE_THRESHOLD_MS", "1200"))
    except ValueError:
        return 1200
    return value if value > 0 else 1200


# Read once at server startup so MCP schemas and Python defaults agree.
DEFAULT_USER_IDLE_MS = default_user_idle_ms()
