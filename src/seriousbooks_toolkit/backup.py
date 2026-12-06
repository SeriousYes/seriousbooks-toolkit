"""Timestamped project backups with retention, and uploads to Dropbox / Google Drive / rclone.

Credentials come from environment variables or your rclone config only. Nothing is stored in the project.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from .config import Book, ConfigError

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "backups", "output", "node_modules", ".pytest_cache"}
SKIP_FILES = {".env"}


def slug(book: Book) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", book.title).strip("-") or "book"


def make_backup(book: Book, keep: int | None = None, dest: Path | None = None) -> Path:
    """Zip the project folder (minus output/, backups/, .git, secrets) into backups/<slug>_<timestamp>.zip."""
    dest = dest or book.base / "backups"
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"{slug(book)}_{datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S')}.zip"
    n = 1
    while out.exists():  # two backups in the same second
        out = out.with_name(out.stem.split("+")[0] + f"+{n}.zip")
        n += 1
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(book.base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info")]
            for f in files:
                if f in SKIP_FILES or f.endswith((".pyc", ".env")):
                    continue
                p = Path(root) / f
                z.write(p, p.relative_to(book.base))
    keep = keep if keep is not None else int((book.data.get("backup") or {}).get("keep", 20))
    if keep > 0:
        old = sorted(dest.glob(f"{slug(book)}_*.zip"))
        for p in old[:-keep]:
            p.unlink()
    return out


# ---- cloud ------------------------------------------------------------------
def _urlopen(req, timeout=120):
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 (patched in tests)


def _json_post(url: str, form: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode())
    with _urlopen(req) as r:
        return json.load(r)


def dropbox_token() -> str:
    env = os.environ
    if env.get("DROPBOX_REFRESH_TOKEN") and env.get("DROPBOX_APP_KEY") and env.get("DROPBOX_APP_SECRET"):
        return _json_post("https://api.dropbox.com/oauth2/token", {
            "grant_type": "refresh_token", "refresh_token": env["DROPBOX_REFRESH_TOKEN"],
            "client_id": env["DROPBOX_APP_KEY"], "client_secret": env["DROPBOX_APP_SECRET"]})["access_token"]
    if env.get("DROPBOX_ACCESS_TOKEN"):
        return env["DROPBOX_ACCESS_TOKEN"]
    raise ConfigError("Dropbox: set DROPBOX_ACCESS_TOKEN, or DROPBOX_REFRESH_TOKEN + DROPBOX_APP_KEY + DROPBOX_APP_SECRET")


def upload_dropbox(path: Path, folder: str) -> str:
    if path.stat().st_size > 140 * 1024 * 1024:
        raise ConfigError("Dropbox simple upload is limited to 150 MB; use rclone for larger files")
    tok = dropbox_token()
    dest = "/" + "/".join(x for x in (folder.strip("/"), path.name) if x)
    arg = json.dumps({"path": dest, "mode": "overwrite", "mute": True})
    req = urllib.request.Request("https://content.dropboxapi.com/2/files/upload", data=path.read_bytes(), headers={
        "Authorization": f"Bearer {tok}", "Content-Type": "application/octet-stream", "Dropbox-API-Arg": arg})
    with _urlopen(req) as r:
        r.read()
    return f"dropbox:{dest}"


def gdrive_token() -> str:
    env = os.environ
    if all(env.get(k) for k in ("GDRIVE_REFRESH_TOKEN", "GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET")):
        return _json_post("https://oauth2.googleapis.com/token", {
            "grant_type": "refresh_token", "refresh_token": env["GDRIVE_REFRESH_TOKEN"],
            "client_id": env["GDRIVE_CLIENT_ID"], "client_secret": env["GDRIVE_CLIENT_SECRET"]})["access_token"]
    if env.get("GDRIVE_ACCESS_TOKEN"):
        return env["GDRIVE_ACCESS_TOKEN"]
    raise ConfigError("Google Drive: set GDRIVE_ACCESS_TOKEN, or GDRIVE_REFRESH_TOKEN + GDRIVE_CLIENT_ID + GDRIVE_CLIENT_SECRET")


def upload_gdrive(path: Path, folder_id: str = "") -> str:
    tok = gdrive_token()
    meta = {"name": path.name}
    folder_id = folder_id or os.environ.get("GDRIVE_FOLDER_ID", "")
    if folder_id:
        meta["parents"] = [folder_id]
    boundary = "seriousbooks-toolkit-boundary-7c1f"
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
            f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + path.read_bytes() + \
        f"\r\n--{boundary}--".encode()
    req = urllib.request.Request("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart", data=body,
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Content-Type": f"multipart/related; boundary={boundary}"})
    with _urlopen(req) as r:
        fid = json.load(r).get("id", "?")
    return f"gdrive:file id {fid}"


def upload_rclone(path: Path, remote: str) -> str:
    exe = shutil.which("rclone")
    if not exe:
        raise ConfigError("rclone is not installed (https://rclone.org); configure a remote with `rclone config`")
    if not remote:
        raise ConfigError("rclone needs a destination, e.g. --remote mydrive:books/my-book (or RCLONE_REMOTE)")
    r = subprocess.run([exe, "copy", str(path), remote], capture_output=True, text=True)
    if r.returncode:
        raise ConfigError(f"rclone failed: {r.stderr.strip()[:300]}")
    return f"rclone:{remote}/{path.name}"


def export(book: Book, to: str, files: list[Path], remote: str = "") -> list[str]:
    out = []
    for f in files:
        if to == "dropbox":
            out.append(upload_dropbox(f, remote or os.environ.get("DROPBOX_FOLDER") or f"/seriousbooks-toolkit/{slug(book)}"))
        elif to == "gdrive":
            out.append(upload_gdrive(f, remote))
        elif to == "rclone":
            out.append(upload_rclone(f, remote or os.environ.get("RCLONE_REMOTE", "")))
        else:
            raise ConfigError("export target must be dropbox, gdrive or rclone")
    return out
