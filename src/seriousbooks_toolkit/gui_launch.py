"""No-console entry point for the local GUI (Desktop and Start menu shortcuts).

Windows ``gui_scripts`` install a ``seriousbooks-gui.exe`` that is launched
with pythonw, so there is no console window. pythonw leaves stdout/stderr as
None, and a bare print() would then crash; we point those streams at os.devnull
before starting the server.
"""
from __future__ import annotations

import os
import sys


def _ensure_stdio() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r")  # noqa: SIM115


def main(argv: list[str] | None = None) -> int:
    _ensure_stdio()
    from .cli import main as cli_main
    args = list(sys.argv[1:] if argv is None else argv)
    return cli_main(["gui", *args])


if __name__ == "__main__":
    raise SystemExit(main())
