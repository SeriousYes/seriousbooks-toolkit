"""Pick up API keys saved as Windows user environment variables.

If the toolkit was started by a program that was already running before the key
was saved (or by a remote/admin session), its environment can be missing the key
even though it is set for the user. On Windows we read it straight from
HKEY_CURRENT_USER\\Environment so a stale environment never hides the key.
"""
from __future__ import annotations

import os
import sys

KEYS = ("XAI_API_KEY", "XAI_TIMEOUT")


def load_user_env(names=KEYS) -> list[str]:
    """Copy missing names from the Windows user environment. Returns names loaded."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except ImportError:
        return []
    loaded = []
    missing = [n for n in names if not os.environ.get(n, "").strip()]
    if not missing:
        return loaded
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            for name in missing:
                try:
                    val, _ = winreg.QueryValueEx(k, name)
                except OSError:
                    continue
                if isinstance(val, str) and val.strip():
                    os.environ[name] = val.strip()
                    loaded.append(name)
    except OSError:
        return loaded
    return loaded
