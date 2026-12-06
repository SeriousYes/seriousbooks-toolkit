"""Update notice: compare this version with the newest one on GitHub (master's pyproject.toml).

Short timeout, cached for a day, fails silently (offline is fine). Turn it off in the GUI (About) or with
SERIOUSBOOKS_NO_UPDATE_CHECK=1. Nothing is downloaded or installed here; it only says an update exists.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request

from . import __version__
from .profile import config_dir

URL = "https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/pyproject.toml"
TIMEOUT = 3
CACHE_SECONDS = 24 * 3600


def _app_file():
    return config_dir() / "app.json"


def _app() -> dict:
    try:
        return json.loads(_app_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_app(data: dict) -> None:
    f = _app_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2), encoding="utf-8")


def enabled() -> bool:
    if os.environ.get("SERIOUSBOOKS_NO_UPDATE_CHECK", "").strip() not in ("", "0", "false"):
        return False
    return _app().get("update_check", True) is not False


def set_enabled(on: bool) -> None:
    d = _app()
    d["update_check"] = bool(on)
    _save_app(d)


def parse(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def how_to_update() -> str:
    if sys.platform.startswith("win"):
        return "Open the Start menu and choose Update SeriousBooks Toolkit."
    if sys.platform == "darwin":
        return "Open Update SeriousBooks Toolkit in the Applications folder in your home folder."
    return "Run the SeriousBooks installer again to update (see the README)."


def latest(fetch=None) -> str:
    """Newest version on GitHub, or '' when it can't be read. Cached for a day."""
    d = _app()
    c = d.get("update_cache") or {}
    if c.get("version") and time.time() - float(c.get("at", 0)) < CACHE_SECONDS:
        return str(c["version"])
    try:
        if fetch:
            text = fetch(URL, TIMEOUT)
        else:
            req = urllib.request.Request(URL, headers={"User-Agent": f"seriousbooks-toolkit/{__version__}"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310
                text = r.read(20000).decode("utf-8", "replace")
        m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
        ver = m.group(1) if m else ""
    except Exception:  # noqa: BLE001  (offline, blocked, slow: say nothing)
        return ""
    if ver:
        d["update_cache"] = {"version": ver, "at": time.time()}
        try:
            _save_app(d)
        except OSError:
            pass
    return ver


def status(fetch=None) -> dict:
    out = {"current": __version__, "enabled": enabled(), "latest": "", "available": False, "how": how_to_update()}
    if not out["enabled"]:
        return out
    out["latest"] = latest(fetch)
    out["available"] = bool(out["latest"]) and parse(out["latest"]) > parse(__version__)
    return out
