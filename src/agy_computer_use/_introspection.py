"""Off-Windows introspection mode: import the server only so it can list its tools.

The server drives Win32 and UI Automation and cannot do anything useful on other platforms.
Directories and CI (for example a Linux container) still need ``initialize`` and ``tools/list`` to
describe the real tools and schemas. ``install_stubs()`` makes the Windows-only modules importable;
every tool then fails with a clear "Windows 10/11 only" error (see ``server.windows_tool``).
"""

from __future__ import annotations

import ctypes
import sys
import types

NOT_WINDOWS_ERROR = "windows-computer-use-mcp only works on Windows 10/11; tool calls are not available on this platform."


class _Stub:
    """Absorbs attribute access and calls so Windows-only module-level setup does not crash."""

    def __init__(self, *args, **kwargs) -> None:
        pass

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub()

    def __setattr__(self, name: str, value) -> None:
        pass

    def __call__(self, *args, **kwargs):
        return 0


def install_stubs() -> None:
    if sys.platform == "win32":
        return
    ctypes.WinDLL = lambda *a, **k: _Stub()  # type: ignore[attr-defined]
    ctypes.windll = _Stub()  # type: ignore[attr-defined]
    ctypes.oledll = _Stub()  # type: ignore[attr-defined]
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE  # type: ignore[attr-defined]
    ctypes.WinError = lambda *a, **k: OSError(NOT_WINDOWS_ERROR)  # type: ignore[attr-defined]
    ctypes.GetLastError = lambda: 0  # type: ignore[attr-defined]
    for name in ("comtypes", "comtypes.client"):
        if name not in sys.modules:
            module = types.ModuleType(name)
            module.__getattr__ = lambda attr: _Stub()  # type: ignore[attr-defined]
            sys.modules[name] = module
