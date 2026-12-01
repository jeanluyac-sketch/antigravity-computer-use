"""Command-line entry point. Imports the Windows-only server lazily so --version/--help work anywhere."""

from __future__ import annotations

import argparse
import sys

INTROSPECTION_NOTICE = (
    "windows-computer-use-mcp: not running on Windows, starting in introspection mode. "
    "initialize and tools/list work; every tool call returns an error because the server only works on Windows 10/11."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="windows-computer-use-mcp",
        description="Zero-disturbance Windows computer-use MCP server (stdio). Run without arguments to serve.",
    )
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument("--doctor", action="store_true", help="check the installation and print a Claude Desktop config")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.version:
        from . import __version__

        print(__version__)
        return 0
    if args.doctor:
        from .doctor import main_doctor

        return main_doctor()
    if sys.platform != "win32":
        from ._introspection import install_stubs

        print(INTROSPECTION_NOTICE, file=sys.stderr)
        install_stubs()
    from .server import serve

    serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
