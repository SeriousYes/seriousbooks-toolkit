"""Local folder/file picking for the GUI (native dialog, or a listing the page can browse)."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from .config import ConfigError

# Tests and headless boxes can force the in-app browser.
_ENV_DISABLE = "SERIOUSBOOKS_NO_NATIVE_PICKER"


def browse_parent(path: str, windows: bool | None = None) -> str | None:
    """The parent folder of `path`, or None at a filesystem root (or a Windows drive root).

    `windows` selects path rules; it defaults to the current OS. Used so Windows-style
    paths can be tested on POSIX.
    """
    windows = os.name == "nt" if windows is None else windows
    if not path:
        return None
    if windows:
        s = path.replace("/", "\\")
        if s.startswith("\\\\"):
            parts = [p for p in s.split("\\") if p]
            if len(parts) <= 2:  # \\\\server\\share
                return None
            return "\\\\" + "\\".join(parts[:-1])
        if re.fullmatch(r"[A-Za-z]:\\?", s):
            return None
        s = s.rstrip("\\")
        parent, sep, _rest = s.rpartition("\\")
        if not sep:
            return None
        if re.fullmatch(r"[A-Za-z]:", parent):
            return parent + "\\"
        return parent
    p = Path(path)
    if p.parent == p:
        return None
    return str(p.parent)


def drive_letters() -> list[str]:
    """Windows drive roots such as ``C:\\``. Empty on POSIX."""
    if os.name != "nt":
        return []
    if hasattr(os, "listdrives"):
        return list(os.listdrives())
    import string
    out = []
    for c in string.ascii_uppercase:
        root = f"{c}:\\"
        if Path(f"{c}:/").exists():
            out.append(root)
    return out


def native_picker_available() -> bool:
    if os.environ.get(_ENV_DISABLE):
        return False
    try:
        import tkinter  # noqa: F401
    except Exception:
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _tk_pick(kind: str, start: str, title: str, conn) -> None:
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        try:
            root.wm_attributes("-topmost", True)
        except Exception:
            pass
        root.update_idletasks()
        sp = Path(start).expanduser() if start else None
        if sp and sp.exists():
            initial = str(sp.parent if sp.is_file() else sp)
        else:
            initial = str(Path.home())
        if kind == "files":
            res = filedialog.askopenfilenames(
                parent=root, initialdir=initial, title=title or "Choose chapter files",
                filetypes=[("Chapters", "*.md *.markdown *.txt *.docx"), ("All files", "*.*")],
            )
        elif kind == "image":
            res = filedialog.askopenfilename(
                parent=root, initialdir=initial, title=title or "Choose an image",
                filetypes=[("Images", "*.jpg *.jpeg *.png *.webp *.gif *.tif *.tiff"), ("All files", "*.*")],
            )
        elif kind == "file":
            res = filedialog.askopenfilename(parent=root, initialdir=initial, title=title or "Choose a file")
        else:
            res = filedialog.askdirectory(parent=root, initialdir=initial, mustexist=True,
                                          title=title or "Choose a folder")
        root.destroy()
        if kind == "files":
            conn.send(list(res) if res else [])
        else:
            conn.send(res or "")
    except Exception as e:  # noqa: BLE001
        conn.send(e)


def native_pick(kind: str = "directory", start: str = "", title: str = "") -> str | list[str] | None:
    """Open a topmost native folder or file dialog in a child process. None if cancelled.

    ``kind`` is ``directory``, ``file``, ``image``, or ``files`` (multiple chapter files).
    Multiple-file picks return a list of paths.
    """
    import multiprocessing
    ctx = multiprocessing.get_context("spawn")
    recv, send = ctx.Pipe(False)
    proc = ctx.Process(target=_tk_pick, args=(kind, start, title, send))
    proc.start()
    proc.join()
    if not recv.poll():
        raise ConfigError("the folder picker did not respond")
    result = recv.recv()
    if isinstance(result, Exception):
        raise ConfigError(f"the folder picker could not open: {result}") from result
    if isinstance(result, list):
        return result or None
    return result or None


def list_browse(path: str = "", kind: str = "directory") -> dict:
    """Directory listing for the in-app folder browser (token-protected API)."""
    kind = kind if kind in ("file", "files", "image", "directory") else "directory"
    list_files = kind in ("file", "files", "image")
    image_only = kind == "image"
    IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff"}
    home = str(Path.home())
    drives = drive_letters()
    raw = (path or "").strip()
    if os.name == "nt" and (not raw or raw.lower() in (":", "drives", "computer")):
        return {"path": "", "parent": None, "home": home, "drives": drives, "kind": kind,
                "entries": [{"name": d.rstrip("\\"), "path": d, "type": "dir"} for d in drives]}
    start = Path(raw).expanduser() if raw else Path.home()
    try:
        start = start.resolve()
    except OSError as e:
        raise ConfigError(f"folder not found: {raw or start}") from e
    if start.is_file():
        start = start.parent
    if not start.is_dir():
        raise ConfigError(f"folder not found: {start}")
    entries = []
    try:
        children = sorted(start.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))
    except PermissionError as e:
        raise ConfigError(f"cannot read folder: {start}") from e
    for child in children:
        try:
            is_dir = child.is_dir()
        except OSError:
            continue
        if is_dir:
            entries.append({"name": child.name, "path": str(child), "type": "dir"})
        elif list_files and child.is_file():
            if image_only and child.suffix.lower() not in IMAGE_EXTS:
                continue
            entries.append({"name": child.name, "path": str(child), "type": "file"})
    return {"path": str(start), "parent": browse_parent(str(start)), "home": home,
            "drives": drives, "kind": kind, "entries": entries}
