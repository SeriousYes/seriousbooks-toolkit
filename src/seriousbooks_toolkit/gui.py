"""Local browser GUI (standard library only). Binds 127.0.0.1; every POST needs the per-run token.

The GUI calls the same code as the CLI: actions run `cli.main([...])` in-process and show its output.

The page sends a heartbeat every few seconds. If no tab has pinged for a short
while, the server stops (after a startup grace period, and never while a job is
still running). A Quit button stops it on purpose. Starting the app again while
it is already running opens the existing window instead of a second copy.
"""
from __future__ import annotations

import re
import contextlib
import io
import json
import mimetypes
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from . import profile as pr
from .aidisclosure import CONTRIBUTIONS, LEVELS, USES
from .browse import list_browse, native_pick, native_picker_available
from .build import DEFAULT_ORDER, section_presence
from .cli import main as cli_main
from .config import ConfigError, load_config
from .status import project_status

_DIR = Path(__file__).resolve().parent

LOCK = threading.Lock()
ACTIONS = {  # action -> (argv builder, writes?)
    "build": lambda p, o: ["build", p] + (["--print"] if o.get("print") else []) + (["--edition", "author"] if o.get("author") else [])
    + (["--arc"] if o.get("arc") else []) + (["--reviewer", str(o["reviewer"])] if o.get("arc") and o.get("reviewer") else [])
    + (["--watermark"] if o.get("arc") and o.get("watermark") else []),
    "check": lambda p, o: ["check", p, "--epubcheck"],
    "review": lambda p, o: ["review", p] + (["--grok"] if o.get("grok") else []) + (["--fresh"] if o.get("fresh") else []),
    "cover": lambda p, o: ["cover", p, "--kind", o.get("kind", "ebook"), "--theme", o.get("theme", "midnight")],
    "social": lambda p, o: ["social", p],
    "grok": lambda p, o: ["grok", p, "--task", o.get("task", "listing"),
                          "-o", str(Path(p) / "output" / f"grok-{o.get('task', 'listing')}.md")],
    "serial-schedule": lambda p, o: ["serial", "schedule", p],
    "serial-export": lambda p, o: ["serial", "export", p] + (["--platform", str(o["platform"])] if o.get("platform") else []),
    "backup": lambda p, o: ["backup", p],
    "snapshot": lambda p, o: ["snapshot", p, "-m", o.get("message") or "Manual snapshot (GUI)"],
    "history": lambda p, o: ["history", p],
    "diff": lambda p, o: ["diff", p, o.get("a", "prev"), o.get("b", "working")],
    "restore": lambda p, o: ["restore", p, o["rev"]] + (["--file", o["file"]] if o.get("file") else []),
}


def section_save_mode(choice: str, existing: str) -> str:
    """How a Book settings On/Off toggle is saved.

    On (choice ``on``) means ``auto``, so the section is included when it has content.
    An existing explicit ``on`` is left as ``on`` if the toggle is still On.
    Off means ``off``.
    """
    if choice == "off":
        return "off"
    if existing == "on":
        return "on"
    return "auto"


def library_file() -> Path:
    return pr.config_dir() / "library.json"


def saved_library_root() -> str:
    f = library_file()
    return (json.loads(f.read_text()).get("root") or "") if f.is_file() else ""


def library_view(root: str) -> dict:
    """The library for the GUI. Root defaults to the saved one; also-by comes from the master folder."""
    from . import library as lib, master as mst
    root = root or saved_library_root()
    if not root:
        return {"root": "", "books": [], "series": [], "totals": None}
    r = Path(root).expanduser().resolve()
    also = mst.load_also_by(mst.find_master(r)) or None
    return lib.scan(r, also)


MASTER_FILES = ("author.yaml", "copyright.yaml", "copyright.md", "also-by.yaml", "ai-usage.yaml", "typography.yaml", "defaults.yaml")



_MAP_FILES = {"author.yaml", "copyright.yaml", "ai-usage.yaml", "typography.yaml", "defaults.yaml", "also-by.yaml"}


def _save_master_map(d: Path, name: str, data) -> None:
    if name not in _MAP_FILES:
        raise ConfigError(f"not a master file: {name}")
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError(f"{name} is not valid YAML: {e}") from e
    (d / name).write_text("# Edited in the SeriousBooks Toolkit GUI.\n" + text, encoding="utf-8")


def master_dir_for(q_dir: str = "") -> Path | None:
    from . import master as mst
    if q_dir:
        return Path(q_dir).expanduser().resolve()
    prof = pr.load_profile()
    existing = prof.get("master")
    if existing and Path(str(existing)).expanduser().is_dir():
        return Path(str(existing)).expanduser().resolve()
    dest, _made = mst.ensure_default_master()
    return dest


def master_view(d: Path | None) -> dict:
    from . import master as mst
    if not d or not d.is_dir():
        return {"dir": str(d) if d else "", "exists": False, "files": {}, "pages": {}, "known": list(MASTER_FILES),
                "author": {}, "copyright": {}, "ai_usage": {}, "typography": {}, "can_import": False}
    mst.fill_author_from_profile(d)  # migrate empty author.yaml from the setup profile; never overwrites
    files = {n: (d / n).read_text(encoding="utf-8") for n in MASTER_FILES if (d / n).is_file()}
    pages = {n: mst.find_page(d, n).read_text(encoding="utf-8") for n in mst.list_pages(d)}
    def _map(name):
        try:
            return mst._read_mapping(d / name) if (d / name).is_file() else {}
        except Exception:
            return {}
    author = _map("author.yaml")
    prof = pr.load_profile()
    return {"dir": str(d), "exists": True, "files": files, "pages": pages, "known": list(MASTER_FILES),
            "author": author, "copyright": _map("copyright.yaml"), "ai_usage": _map("ai-usage.yaml"),
            "typography": _map("typography.yaml"),
            "can_import": mst.profile_has_author(prof) and mst.author_data_empty(author)}


def master_save(d: Path, body: dict) -> None:
    import re
    name, text = str(body.get("name") or ""), str(body.get("text") or "")
    if body.get("page"):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", name):
            raise ConfigError("page names use letters, numbers, dash and underscore only")
        target = d / "pages" / f"{name}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        if name not in MASTER_FILES:
            raise ConfigError(f"not a master file: {name}")
        if name.endswith(".yaml"):
            try:
                yaml.safe_load(text)
            except yaml.YAMLError as e:
                raise ConfigError(f"{name} is not valid YAML: {e}") from e
        target = d / name
    target.write_text(text, encoding="utf-8")


def projects_file() -> Path:
    return pr.config_dir() / "projects.json"


def known_projects() -> list[dict]:
    f = projects_file()
    paths = json.loads(f.read_text()) if f.is_file() else []
    out = []
    for p in paths:
        try:
            b = load_config(Path(p))
            out.append({"path": p, "title": b.title, "author": b.author})
        except Exception:  # noqa: BLE001
            out.append({"path": p, "title": Path(p).name, "author": "(config problem)"})
    return out


def remember(path: str) -> None:
    f = projects_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    paths = json.loads(f.read_text()) if f.is_file() else []
    if path not in paths:
        f.write_text(json.dumps(paths + [path], indent=1))


def project_dir(path: str) -> Path:
    from .config import find_config
    p = Path(path).expanduser().resolve()
    if not find_config(p):
        raise ConfigError(f"no book config (book.yaml) in {p}")
    return p



class JobLog(io.TextIOBase):
    """Thread-safe log buffer. write() is immediate, so the GUI can poll live output."""

    def __init__(self):
        self._chunks: list[str] = []
        self._lock = threading.Lock()

    def write(self, s):  # noqa: A003
        if not s:
            return 0
        if not isinstance(s, str):
            s = s.decode("utf-8", "replace") if isinstance(s, (bytes, bytearray)) else str(s)
        with self._lock:
            self._chunks.append(s)
        try:
            from . import diaglog
            text = s.strip()
            if text:
                # One progress line at a time; titles and paths are OK. Jobs never print manuscript text.
                for line in text.splitlines():
                    if line.strip():
                        diaglog.job_progress(line.strip())
        except Exception:
            pass
        return len(s)

    def flush(self):
        return None

    def getvalue(self) -> str:
        with self._lock:
            return "".join(self._chunks)

    @property
    def encoding(self):
        return "utf-8"

    def isatty(self):
        return False

    def readable(self):
        return False

    def writable(self):
        return True

    def seekable(self):
        return False


_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()
_MAX_JOBS = 10


def _ensure_stdio() -> None:
    from .gui_launch import _ensure_stdio as _fix
    _fix()


def _exit_code(code) -> int:
    if code is None:
        return 0
    try:
        return int(code)
    except (TypeError, ValueError):
        return 1


def _list_job_files(root: Path | None) -> list[str]:
    if not root:
        return []
    from .status import list_output_files
    return [f["rel"] for f in list_output_files(root)][:60]


def run_cli(argv: list[str], log: JobLog | None = None) -> dict:
    """Run a CLI command in-process, capturing stdout/stderr. Safe when sys.stdout is None (pythonw)."""
    _ensure_stdio()
    buf = log or JobLog()
    t0 = time.monotonic()
    from . import diaglog
    from .grok import explain_error
    diaglog.job_start(" ".join(argv[:1]) or "cli", argv, book=diaglog.argv_book(argv))
    code = 1
    try:
        with LOCK, contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                code = _exit_code(cli_main(argv))
            except SystemExit as e:
                code = _exit_code(e.code)
            except Exception as e:  # noqa: BLE001
                try:
                    buf.write(explain_error(e) + "\n")
                except Exception:
                    pass
                diaglog.exception("job failed", exc=e)
                code = 1
    except Exception as e:  # noqa: BLE001  (redirect/stdio failure must not hang the GUI)
        try:
            buf.write(explain_error(e) + "\n")
        except Exception:
            pass
        diaglog.exception("job failed before start", exc=e)
        code = 1
    diaglog.job_end(code, time.monotonic() - t0)
    return {"code": code, "log": buf.getvalue()}



_JOB_PHASE = {
    "build": "Building the EPUB",
    "review": "Draft review",
    "grok": "Writing with Grok",
    "cover": "Working on the cover",
    "cover generate": "Working on the cover",
    "check": "Checking the book",
    "kdp": "Checking for KDP",
}


def _job_phase(name: str, argv: list[str] | None = None) -> tuple[str, list[dict]]:
    label = _JOB_PHASE.get(name or "")
    if not label:
        label = (name or "Working").replace("-", " ")
        label = label[:1].upper() + label[1:] if label else "Working"
    item = {"id": "job", "label": label, "kind": "step", "state": "running"}
    return label, [item]


def start_job(fn, *, name: str, argv: list[str] | None = None, book: str = "",
              files_root: Path | str | None = None) -> str:
    """Run fn() in a background thread with stdout captured. fn() -> (code, result|None).

    Returns a job id. Raises ConfigError if another job is still running.
    """
    _ensure_stdio()
    log = JobLog()
    with _JOBS_LOCK:
        busy = next((j for j in _JOBS.values() if not j["done"]), None)
        if busy:
            label = (busy.get("name") or "a task").replace("-", " ")
            raise ConfigError(f"Another task is still running ({label}). Try again when it finishes.")
        job_id = secrets.token_urlsafe(12)
        from .progress import JobProgress
        prog = JobProgress()
        job = {"id": job_id, "log": log, "code": None, "done": False, "result": None,
               "files_root": Path(files_root) if files_root else None, "error": None, "name": name,
               "files_before": {}, "progress": prog}
        if job["files_root"]:
            try:
                from .status import list_output_files
                job["files_before"] = {f["rel"]: f["modified"] for f in list_output_files(job["files_root"])}
            except Exception:
                job["files_before"] = {}
        _JOBS[job_id] = job
        done_ids = [k for k, v in _JOBS.items() if v["done"]]
        for k in done_ids[:-_MAX_JOBS]:
            _JOBS.pop(k, None)

    from . import progress as jobprog
    jobprog.bind(prog)
    jobprog.set_phase(*_job_phase(name, argv))

    def work():
        from . import diaglog
        from .grok import explain_error
        from . import progress as jobprog
        jobprog.bind(prog)
        _ensure_stdio()
        t0 = time.monotonic()
        diaglog.job_start(name, argv, book=book or (diaglog.argv_book(argv) if argv else ""))
        try:
            with LOCK, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                try:
                    code, result = fn()
                    job["code"] = _exit_code(code)
                    job["result"] = result
                except SystemExit as e:
                    job["code"] = _exit_code(e.code)
                except Exception as e:  # noqa: BLE001
                    try:
                        log.write(explain_error(e) + "\n")
                    except Exception:
                        pass
                    diaglog.exception("job failed: %s" % name, exc=e)
                    job["code"] = 1
                    job["error"] = explain_error(e)
        except Exception as e:  # noqa: BLE001
            try:
                log.write(explain_error(e) + "\n")
            except Exception:
                pass
            diaglog.exception("job failed before start: %s" % name, exc=e)
            job["code"] = 1
            job["error"] = explain_error(e)
        finally:
            try:
                leftover = "done" if job.get("code") == 0 else "failed"
                prog.finish_remaining(leftover)
            except Exception:
                pass
            jobprog.unbind(prog)
            job["done"] = True
            diaglog.job_end(job.get("code"), time.monotonic() - t0, err=job.get("error") or "")
            _on_job_finished()

    threading.Thread(target=work, daemon=True, name="sb-job-" + name[:40]).start()
    return job_id


def start_cli_job(argv: list[str], files_root: Path | str | None = None) -> str:
    def fn():
        try:
            return _exit_code(cli_main(argv)), None
        except SystemExit as e:
            return _exit_code(e.code), None
    book = ""
    try:
        from . import diaglog
        book = diaglog.argv_book(argv)
    except Exception:
        pass
    return start_job(fn, name=argv[0] if argv else "cli", argv=argv, book=book, files_root=files_root)


def job_snapshot(job_id: str) -> dict | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return None
        log = job["log"].getvalue()
        out = {"job": job_id, "running": not job["done"], "done": job["done"],
               "code": job["code"], "log": log, "error": job.get("error"),
               "name": job.get("name") or ""}
        prog = job.get("progress")
        if prog is not None:
            try:
                out["progress"] = prog.snapshot()
            except Exception:
                out["progress"] = None
        if job["done"]:
            out["files"] = _list_job_files(job.get("files_root"))
            root = job.get("files_root")
            if root:
                try:
                    from .status import list_output_files, normalize_output_rel
                    now = list_output_files(root)
                    before = {}
                    for k, v in (job.get("files_before") or {}).items():
                        key = normalize_output_rel(k)
                        if key:
                            before[key] = v
                    out["output_files"] = now
                    out["new_files"] = [
                        f["rel"] for f in now
                        if (rel := normalize_output_rel(f["rel"]))
                        and (rel not in before or f["modified"] > before[rel])
                    ]
                except Exception:
                    out["new_files"] = []
            if job.get("result") is not None:
                out["result"] = job["result"]
                if isinstance(job["result"], dict):
                    for k, v in job["result"].items():
                        out.setdefault(k, v)
        return out


def current_job_snapshot() -> dict | None:
    """The running job, or the most recent finished one."""
    with _JOBS_LOCK:
        running = [j for j in _JOBS.values() if not j["done"]]
        if running:
            jid = running[-1]["id"]
        elif _JOBS:
            jid = list(_JOBS.values())[-1]["id"]
        else:
            return None
    return job_snapshot(jid)


def wait_job(job_id: str, timeout: float = 60.0) -> dict:
    """For tests: poll until the job finishes."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        snap = job_snapshot(job_id)
        if not snap:
            raise KeyError(job_id)
        if snap["done"]:
            return snap
        time.sleep(0.05)
    raise TimeoutError(f"job {job_id} did not finish in {timeout}s")


def schema() -> dict:
    from . import cover as cv
    from .grok import DEFAULT_MODEL, GROK_TEXT_MODELS
    from .typography import BUNDLED, THEMES
    import os
    return {"sections": DEFAULT_ORDER, "licenses": {k: v[0] for k, v in pr.LICENSES.items()}, "levels": {k: v[0] for k, v in LEVELS.items()},
            "uses": USES, "contributions": CONTRIBUTIONS, "platforms": {k: v[0] for k, v in pr.PLATFORMS.items()},
            "typography_themes": list(THEMES), "box_styles": __import__("seriousbooks_toolkit.statbox", fromlist=["STYLES"]).STYLES, "typography_fonts": {k: v["name"] for k, v in BUNDLED.items()},
            "cover_presets": {k: v["label"] for k, v in cv.PRESETS.items()}, "cover_palettes": list(cv.PALETTES),
            "cover_fonts": {k: v["name"] for k, v in BUNDLED.items()},
            "stores": {k: v["label"] for k, v in __import__("seriousbooks_toolkit.stores", fromlist=["STORES"]).STORES.items()},
            "has_xai_key": cv.has_xai_key(), "xai_image_model": cv.IMAGE_MODEL, "xai_image_docs": cv.IMAGE_DOCS,
            "grok_default_model": DEFAULT_MODEL, "grok_text_models": list(GROK_TEXT_MODELS),
            "home": str(pr.toolkit_home()), "sep": os.sep, "default_master": str(pr.toolkit_home() / "_master")}


def _yaml_config(p: Path) -> Path:
    from .config import find_config
    cfg = find_config(p)
    if not cfg or cfg.suffix == ".toml":
        raise ConfigError("the GUI edits YAML configs (book.yaml); edit TOML configs by hand")
    return cfg


def read_settings(p: Path) -> dict:
    return yaml.safe_load(_yaml_config(p).read_text(encoding="utf-8")) or {}


def write_settings(p: Path, data: dict) -> None:
    cfg = _yaml_config(p)
    load_config_check = p / (cfg.name + ".tmp")
    load_config_check.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    try:
        load_config(load_config_check, use_profile=False)          # refuse to save something that will not load
    except Exception:
        load_config_check.unlink(missing_ok=True)
        raise
    bak = p / (cfg.name + ".bak")
    bak.write_bytes(cfg.read_bytes())                           # comments are lost on save; keep the original
    load_config_check.replace(cfg)



def _preview_urls(project: Path, token: str, theme: str = "white", size: int = 18):
    import urllib.parse
    q_path = urllib.parse.quote(str(project), safe="")
    def asset_url(href: str) -> str:
        return f"/preview/asset?path={q_path}&href={urllib.parse.quote(href, safe='')}&t={token}"
    def doc_hash_url(href: str) -> str:
        return f"#preview={urllib.parse.quote(href, safe='')}"
    return asset_url, doc_hash_url


def serve_preview(method: str, path: str, q: dict, token: str, S):
    """Token-protected EPUB document or asset from the project's latest build."""
    from . import preview as pv
    import posixpath
    pth = project_dir(q.get("path") or "")
    book = load_config(pth)
    epub = pv.latest_epub(book)
    if not epub or pth not in epub.resolve().parents:
        return S(404, {"error": "no EPUB in this book yet. Click Build now."})
    href = q.get("href") or ""
    theme = q.get("theme") or "white"
    try:
        size = int(q.get("size") or 18)
    except (TypeError, ValueError):
        size = 18
    z, members = pv.open_epub(epub)
    with z:
        name, data = pv.safe_read(z, members, href)
        if path == "/preview/asset":
            ctype = pv.guess_type(name)
            if name.lower().endswith(".css"):
                asset_url, _ = _preview_urls(pth, token)
                data = pv.rewrite_css(data.decode("utf-8", "replace"), posixpath.dirname(name), members, asset_url).encode("utf-8")
            return S(200, data, ctype.split(";")[0], {"X-Content-Type-Options": "nosniff"})
        if path == "/preview/doc":
            asset_url, doc_hash_url = _preview_urls(pth, token, theme, size)
            html = pv.rewrite_document(data.decode("utf-8", "replace"), name, members,
                                       asset_url=asset_url, doc_hash_url=doc_hash_url,
                                       theme=theme, size=size)
            csp = ("default-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                   "font-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
            return S(200, html, "text/html; charset=utf-8", {"Content-Security-Policy": csp})
    return S(404, {"error": "not found"})



# Auto-shutdown and single-instance. Times are seconds.
IDLE_SECONDS = 30.0
STARTUP_GRACE_SECONDS = 45.0
WATCH_SECONDS = 1.0
INSTANCE_NAME = "gui-instance.json"
_QUERY_TOKEN_PATHS = {"/file", "/preview/doc", "/preview/asset", "/api/heartbeat", "/api/quit"}
_CURRENT_HTTPD: ThreadingHTTPServer | None = None


def job_is_running() -> bool:
    with _JOBS_LOCK:
        return any(not j["done"] for j in _JOBS.values())


class GuiLife:
    """Heartbeat + idle/quit policy for one GUI server.

    A page pings every few seconds. After a startup grace period, the server
    stops when no page has pinged for ``idle`` seconds. A job (build, Grok
    review, ...) blocks shutdown until it finishes. Quit is explicit but also
    waits for a running job so the work is not cut off.
    """

    def __init__(self, idle: float = IDLE_SECONDS, grace: float = STARTUP_GRACE_SECONDS,
                 watch: float = WATCH_SECONDS, now=time.monotonic):
        self.idle = float(idle)
        self.grace = float(grace)
        self.watch = float(watch)
        self._now = now
        self.started = now()
        self.last_ping: float | None = None
        self.tabs: dict[str, float] = {}
        self.quit_requested = False
        self.shutdown_reason: str | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._stopping = False
        self._logged_idle_wait = False

    def close(self) -> None:
        self._stop.set()

    @property
    def closed(self) -> bool:
        return self._stop.is_set()

    def ping(self, tab: str = "", leaving: bool = False) -> dict:
        """Record a heartbeat (or a pagehide leave hint). Returns a small status dict."""
        tab = str(tab or "").strip() or "anon"
        now = self._now()
        new_tab = False
        with self._lock:
            if leaving:
                existed = tab in self.tabs
                self.tabs.pop(tab, None)
            else:
                new_tab = tab not in self.tabs
                self.tabs[tab] = now
                self.last_ping = now
            n = len(self.tabs)
        try:
            from . import diaglog
            if leaving:
                diaglog.info("gui tab left id=%s tabs=%s (pagehide hint)", tab[:24], n)
            elif new_tab:
                diaglog.info("gui tab opened id=%s tabs=%s", tab[:24], n)
        except Exception:
            pass
        return {"ok": True, "tabs": n, "job": job_is_running(), "quit": self.quit_requested}

    def request_quit(self) -> None:
        with self._lock:
            first = not self.quit_requested
            self.quit_requested = True
        if first:
            try:
                from . import diaglog
                if job_is_running():
                    diaglog.info("gui quit requested; waiting for a running job to finish")
                else:
                    diaglog.info("gui quit requested")
            except Exception:
                pass

    def mark_stopping(self, reason: str) -> bool:
        """Return True if shutdown was already started (caller should not start another)."""
        with self._lock:
            if self._stopping:
                return True
            self._stopping = True
            self.shutdown_reason = reason
            return False

    def should_shutdown(self, job_running: bool | None = None) -> str | None:
        """Reason to stop now, or None. Does not stop on its own."""
        if job_running is None:
            job_running = job_is_running()
        now = self._now()
        with self._lock:
            if self._stopping:
                return None
            quit = self.quit_requested
            last = self.last_ping
            started = self.started
        if quit:
            if job_running:
                return None
            return "quit"
        # Grace only applies until the first real ping (browser still opening).
        if last is None and (now - started) < self.grace:
            return None
        age_from = last if last is not None else started
        if (now - age_from) < self.idle:
            return None
        if job_running:
            if not self._logged_idle_wait:
                self._logged_idle_wait = True
                try:
                    from . import diaglog
                    diaglog.info("gui idle; a job is still running, will quit when it finishes")
                except Exception:
                    pass
            return None
        return "idle"


def instance_path() -> Path:
    return pr.config_dir() / INSTANCE_NAME


def read_instance() -> dict | None:
    path = instance_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def write_instance(port: int, token: str, pid: int | None = None, url: str = "") -> Path:
    path = instance_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    pid = os.getpid() if pid is None else int(pid)
    url = url or f"http://127.0.0.1:{int(port)}/"
    data = {"pid": pid, "port": int(port), "token": token, "url": url, "started": int(time.time())}
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def clear_instance(pid: int | None = None) -> None:
    """Remove the instance file, but only if it belongs to this process (or pid is omitted as a force)."""
    path = instance_path()
    data = read_instance()
    if not data:
        return
    if pid is not None and int(data.get("pid") or 0) != int(pid):
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def pid_is_running(pid: int) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x100000
        STILL_ACTIVE = 259
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
        if not handle:
            return False
        exit_code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
        kernel32.CloseHandle(handle)
        return bool(ok) and exit_code.value == STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def probe_instance(port: int, token: str, timeout: float = 0.6) -> bool:
    """True if a SeriousBooks GUI is accepting requests on this localhost port with this token."""
    try:
        port = int(port)
    except (TypeError, ValueError):
        return False
    if port <= 0 or not token:
        return False
    url = f"http://127.0.0.1:{port}/api/schema"
    req = urllib.request.Request(url, headers={"X-Token": token, "Host": "127.0.0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200:
                return False
            data = json.loads(r.read().decode("utf-8", "replace") or "{}")
            return isinstance(data, dict)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return False


def find_running_instance() -> dict | None:
    """Return the live instance record, or None if the file is missing or stale."""
    data = read_instance()
    if not data:
        return None
    port, token = data.get("port"), data.get("token") or ""
    pid = data.get("pid")
    # A dead pid means the file is stale; do not treat a reused port as our app.
    if pid is not None and not pid_is_running(pid):
        return None
    if probe_instance(port, token):
        data["url"] = data.get("url") or f"http://127.0.0.1:{int(port)}/"
        return data
    return None


@contextlib.contextmanager
def _instance_lock():
    """Best-effort exclusive lock around instance-file check-and-write."""
    path = pr.config_dir() / "gui.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+b")
    locked = False
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            if not f.read(1):
                f.write(b"*")
                f.flush()
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                locked = True
            except OSError:
                pass
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            locked = True
        yield f
    finally:
        if locked:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        f.close()


def adopt_existing(open_browser: bool = True) -> dict | None:
    """If a GUI is already running, open it and return its record; otherwise None."""
    existing = find_running_instance()
    if not existing:
        return None
    url = existing.get("url") or f"http://127.0.0.1:{existing['port']}/"
    try:
        from . import diaglog
        diaglog.info("gui already running pid=%s port=%s; opening the existing window",
                     existing.get("pid"), existing.get("port"))
    except Exception:
        pass
    print(f"SeriousBooks Toolkit is already running at {url}")
    if open_browser:
        webbrowser.open(url)
    return existing


def shutdown_server(httpd: ThreadingHTTPServer, reason: str) -> None:
    life = getattr(httpd, "life", None)
    if life is not None and life.mark_stopping(reason):
        return
    try:
        from . import diaglog
        diaglog.info("gui shutdown: %s", reason)
    except Exception:
        pass
    if life is not None:
        life.close()

    def _stop():
        try:
            httpd.shutdown()
        except Exception:
            pass

    threading.Thread(target=_stop, daemon=True, name="sb-gui-shutdown").start()


def start_watchdog(httpd: ThreadingHTTPServer) -> threading.Thread:
    life: GuiLife = httpd.life
    if getattr(httpd, "_watchdog", None) and httpd._watchdog.is_alive():
        return httpd._watchdog

    def _watch():
        while not life.closed:
            if life._stop.wait(life.watch):
                break
            reason = life.should_shutdown()
            if reason:
                shutdown_server(httpd, reason)
                break

    t = threading.Thread(target=_watch, daemon=True, name="sb-gui-watch")
    httpd._watchdog = t
    t.start()
    return t


def _on_job_finished() -> None:
    httpd = _CURRENT_HTTPD
    if httpd is None:
        return
    life = getattr(httpd, "life", None)
    if life is None or life.closed:
        return
    reason = life.should_shutdown()
    if reason:
        shutdown_server(httpd, reason)


def _bind_current(httpd: ThreadingHTTPServer) -> None:
    global _CURRENT_HTTPD
    _CURRENT_HTTPD = httpd


def new_handler(token: str, port_getter, life: GuiLife, httpd: ThreadingHTTPServer):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json", extra=None):
            data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, default=str)).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or "json" in ctype else ""))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _host_ok(self):
            return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")   # blocks DNS rebinding

        def _handle(self, method):
            if not self._host_ok():
                return self._send(403, {"error": "bad host"})
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            try:
                if method == "GET" and u.path == "/":
                    return self._send(200, page_html(token), "text/html")
                qtoken_ok = u.path in _QUERY_TOKEN_PATHS and q.get("t") == token
                if self.headers.get("X-Token") != token and not qtoken_ok:
                    return self._send(403, {"error": "missing or wrong token"})
                body = {}
                if method == "POST":
                    n = int(self.headers.get("Content-Length") or 0)
                    raw = self.rfile.read(n) if n else b""
                    if raw.strip():
                        try:
                            parsed = json.loads(raw)
                            body = parsed if isinstance(parsed, dict) else {}
                        except json.JSONDecodeError:
                            if u.path not in ("/api/heartbeat", "/api/quit"):
                                raise
                            body = {}
                try:
                    from . import diaglog
                    act = (body or {}).get("action") or q.get("action") or ""
                    book = (body or {}).get("path") or q.get("path") or ""
                    if u.path not in ("/api/job", "/api/heartbeat", "/preview/doc", "/preview/asset", "/file", "/"):
                        diaglog.gui_request(method, u.path, action=str(act or ""), book=str(book or ""))
                except Exception:
                    pass
                return self._route(method, u.path, q, body)
            except ConfigError as e:
                return self._send(400, {"error": str(e)})
            except FileExistsError as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def _route(self, method, path, q, body):
            S = self._send
            if path == "/api/heartbeat":
                tab = (body or {}).get("tab") or q.get("tab") or ""
                leave = bool((body or {}).get("leave") or q.get("leave") in ("1", "true", "yes"))
                return S(200, life.ping(tab, leaving=leave))
            if path == "/api/quit" and method == "POST":
                life.request_quit()
                waiting = job_is_running()
                if not waiting:
                    shutdown_server(httpd, "quit")
                return S(200, {"ok": True, "waiting": waiting})
            if path == "/api/job":
                jid = q.get("id") or (body or {}).get("id") or (body or {}).get("job") or ""
                if jid:
                    snap = job_snapshot(jid)
                    if not snap:
                        return S(404, {"error": "no job with that id"})
                    return S(200, snap)
                snap = current_job_snapshot()
                return S(200, snap or {"job": None, "running": False, "done": True, "log": "", "new_files": []})
            if path == "/api/log":
                from . import diaglog
                if method == "POST" and (body or {}).get("action") == "open":
                    return S(200, diaglog.open_log())
                n = 200
                try:
                    n = int(q.get("tail") or (body or {}).get("tail") or 200)
                except (TypeError, ValueError):
                    n = 200
                return S(200, {"path": str(diaglog.log_path()), "text": diaglog.read_tail(n), "tail": n})
            if path == "/api/schema":
                return S(200, schema())
            if path == "/api/projects":
                return S(200, known_projects())
            if path == "/api/projects/add" and method == "POST":
                p = project_dir(body["path"])
                remember(str(p))
                return S(200, {"path": str(p)})
            if path == "/api/projects/new" and method == "POST":
                from .init import init_project
                root = init_project(Path(body["path"]).expanduser(), body.get("title") or "My Book", body.get("author") or "Author Name")
                remember(str(root.resolve()))
                return S(200, {"path": str(root.resolve())})
            if path == "/api/library":
                if method == "POST":
                    r = Path(str(body.get("root") or "")).expanduser()
                    if not r.is_dir():
                        raise ConfigError(f"folder not found: {r}")
                    library_file().parent.mkdir(parents=True, exist_ok=True)
                    library_file().write_text(json.dumps({"root": str(r.resolve())}))
                return S(200, library_view(q.get("root") or (body or {}).get("root") or ""))
            if path == "/api/master":
                from . import master as mst
                if method == "POST":
                    act = body.get("action")
                    if act == "init":
                        d = Path(str(body.get("dir") or "")).expanduser()
                        if not str(body.get("dir") or "").strip():
                            raise ConfigError("choose a folder for the master first")
                        mst.init_master(d, pr.load_profile())
                        return S(200, master_view(d.resolve()))
                    d = master_dir_for(str(body.get("dir") or ""))
                    if not d or not d.is_dir():
                        raise ConfigError("no master folder yet: create one first")
                    if act == "save":
                        master_save(d, body)
                    elif act == "save_map":
                        _save_master_map(d, str(body.get("name") or ""), body.get("data"))
                    elif act == "import_profile":
                        if not mst.fill_author_from_profile(d, pr.load_profile()):
                            # still "success" if there was nothing to copy
                            pass
                    elif act == "use":
                        if not d.is_dir():
                            mst.init_master(d, pr.load_profile())
                        prof = pr.load_profile()
                        prof["master"] = str(d)
                        pr.save_profile(prof)
                    else:
                        raise ConfigError(f"unknown master action {act}")
                    return S(200, master_view(d))
                return S(200, master_view(master_dir_for(q.get("dir", ""))))
            if path == "/api/update":
                from . import updates
                if method == "POST" and "enabled" in (body or {}):
                    updates.set_enabled(bool(body["enabled"]))
                    return S(200, {"enabled": updates.enabled()})
                return S(200, updates.status())
            if path == "/api/profile":
                if method == "POST":
                    pr.save_profile(body)
                return S(200, pr.load_profile())
            if path == "/api/home":
                from . import master as mst
                d = master_dir_for()
                return S(200, {"home": str(pr.toolkit_home()), "master": str(d) if d else "",
                               "sep": __import__("os").sep})
            if path == "/api/sections":
                book = load_config(project_dir(q.get("path") or body.get("path") or ""))
                return S(200, section_presence(book))
            if path == "/api/browse" and method == "POST":
                kind = str(body.get("kind") or "directory")
                if kind not in ("file", "files", "image", "directory"):
                    kind = "directory"
                start = str(body.get("start") or "")
                if not native_picker_available():
                    return S(200, {"fallback": True, "listing": list_browse(start, kind)})
                try:
                    selected = native_pick(kind, start, str(body.get("title") or ""))
                except ConfigError:
                    return S(200, {"fallback": True, "listing": list_browse(start, kind)})
                if isinstance(selected, list) and selected:
                    return S(200, {"path": selected[0], "paths": selected, "fallback": False})
                if selected:
                    return S(200, {"path": selected, "fallback": False})
                return S(200, {"path": "", "cancelled": True, "fallback": False})
            if path == "/api/browse/list":
                kind = str(q.get("kind") or (body or {}).get("kind") or "directory")
                if kind not in ("file", "files", "image", "directory"):
                    kind = "directory"
                start = q.get("path") or (body or {}).get("path") or ""
                return S(200, list_browse(str(start), kind))
            if path == "/api/wizard/defaults":
                from . import wizard as wiz
                return S(200, wiz.defaults())
            if path == "/api/wizard/import" and method == "POST":
                import time
                from . import wizard as wiz
                from .importers import import_manuscript
                stage = pr.toolkit_home() / ".imports" / time.strftime("%Y%m%d-%H%M%S")
                r = import_manuscript(str(body.get("source") or ""), stage)
                rows = wiz.scan_chapters("", [str(f) for f in r["files"]])
                return S(200, {"chapters": rows, "kind": r["kind"], "notes": r["notes"]})
            if path == "/api/wizard/chapters" and method == "POST":
                from . import wizard as wiz
                rows = wiz.scan_chapters(str(body.get("folder") or ""), body.get("files") or [])
                return S(200, {"chapters": rows})
            if path == "/api/wizard/create" and method == "POST":
                from . import wizard as wiz
                r = wiz.create_book(
                    title=str(body.get("title") or ""),
                    author=str(body.get("author") or ""),
                    subtitle=str(body.get("subtitle") or ""),
                    series=str(body.get("series") or ""),
                    number=body.get("number"),
                    chapters=body.get("chapters") or [],
                    sections=body.get("sections") or {},
                    dedication=str(body.get("dedication") or ""),
                    cover=body.get("cover") or None,
                    dest=body.get("dest") or body.get("path") or None,
                    build=body.get("build", True),
                )
                remember(r["path"])
                return S(200, r)
            if path == "/api/cover":
                from . import cover as cv
                from PIL import Image
                pth = project_dir(q.get("path") or (body or {}).get("path") or "")
                book = load_config(pth)
                if method != "POST":
                    return S(200, cv.cover_state(book))
                act = body.get("action") or ""
                if act == "choose":
                    return S(200, {"ok": True, **cv.import_cover(book, body.get("file") or body.get("src") or ""),
                                   "state": cv.cover_state(load_config(pth))})
                if act == "use":
                    rel = str(body.get("rel") or "")
                    src = (pth / rel).resolve()
                    if pth not in src.parents or not src.is_file():
                        raise ConfigError("that cover file was not found in this book folder")
                    mark = bool(body.get("ai") or body.get("mark_ai"))
                    return S(200, {"ok": True, **cv.use_generated_cover(book, src, mark_ai=mark),
                                   "state": cv.cover_state(load_config(pth))})
                if act == "rebuild":
                    pages = body.get("pages")
                    paper = body.get("paper")
                    art = None
                    if src := cv.default_art(book):
                        art = Image.open(src).copy()
                    theme = str(book.data.get("cover_theme") or "midnight")
                    page_count, pages_src = cv.resolve_pages(book, int(pages) if pages else None)
                    paper = paper or (book.data.get("print") or {}).get("paper") or "white"
                    info = cv.make_wrap_cover(book, pth / "cover" / "wrap.png", page_count, None, paper, theme, art)
                    return S(200, {"ok": True, "pages": page_count, "pages_src": pages_src,
                                   "png": info["png"].relative_to(pth).as_posix(),
                                   "pdf": info["pdf"].relative_to(pth).as_posix(),
                                   "guides": info.get("guides"), "state": cv.cover_state(load_config(pth))})
                if act == "open":
                    return S(200, cv.open_cover_folder(book))
                if act == "generate":
                    mode = str(body.get("mode") or "template")
                    if mode == "grok" and not cv.has_xai_key():
                        return S(200, {"ok": False, "need_key": True, "error": cv.NO_KEY_MSG,
                                       "console": "https://console.x.ai"})
                    opts = {
                        "mode": mode,
                        "preset": body.get("template") or body.get("preset") or "classic",
                        "palette": body.get("palette"),
                        "font_id": body.get("font"),
                        "art_path": body.get("art") or body.get("background") or None,
                        "prompt": body.get("prompt"),
                        "count": int(body["count"]) if body.get("count") else (3 if mode == "grok" else 1),
                        "pages": int(body["pages"]) if body.get("pages") else None,
                        "paper": body.get("paper"),
                        "use": bool(body.get("use")),
                    }

                    def fn():
                        from .grok import explain_error, safe_print
                        safe_print("Asking Grok for cover art (this is billed by xAI)..." if mode == "grok"
                                   else "Rendering cover...")
                        try:
                            r = cv.generate_covers(load_config(pth), **opts)
                            result = {"ok": True, **r, "state": cv.cover_state(load_config(pth))}
                            safe_print("Cover generated." if len(r.get("options") or []) != 1
                                       else "Cover ready.")
                            return 0, result
                        except Exception as e:  # noqa: BLE001
                            msg = explain_error(e)
                            safe_print(msg)
                            return 1, {"ok": False, "error": msg, "need_key": "XAI_API_KEY" in str(e)}

                    job_id = start_job(fn, name="cover generate", book=str(pth), files_root=pth)
                    return S(200, {"job": job_id, "running": True})
                if act == "fit-kdp":
                    r = cv.fit_kdp_cover(book, use=False)
                    return S(200, {**r, "state": cv.cover_state(load_config(pth))})
                raise ConfigError(f"unknown cover action {act}")
            if path == "/api/preview":
                from . import preview as pv
                pth = project_dir(q.get("path") or (body or {}).get("path") or "")
                return S(200, pv.preview_state(load_config(pth)))
            if path in ("/preview/doc", "/preview/asset"):
                return serve_preview(method, path, q, token, S)
            if path == "/api/typography/preview":
                from .typography import resolve, preview_document
                book = None
                path_s = (q.get("path") or (body or {}).get("path") or "")
                if path_s:
                    book = load_config(project_dir(path_s))
                raw = (body or {}).get("typography")
                if raw is None and book:
                    raw = book.data.get("typography")
                typo = resolve(book, raw if raw is not None else {"theme": "classic"})
                from .statbox import STYLES as _BS
                bs = str((body or {}).get("box_style") or (book.box_style if book else "box"))
                return S(200, {"html": preview_document(typo, box_style=bs if bs in _BS else "box", styles=book.box_styles if book else None), "warnings": typo.warnings, "theme": typo.theme})
            p = project_dir(q.get("path") or body.get("path", ""))
            if path == "/api/chapter":
                from . import chapter_edit as che
                book = load_config(p)
                rel = q.get("rel") or (body or {}).get("rel") or (body or {}).get("file") or ""
                act = (body or {}).get("action") or q.get("action") or ("save" if method == "POST" and (body or {}).get("text") is not None else "read")
                if method != "POST" or act == "read":
                    return S(200, che.read_chapter(book, rel))
                if act == "open":
                    return S(200, che.open_chapter(book, rel))
                if act == "save" or (body or {}).get("text") is not None:
                    res = che.save_chapter(book, rel, str((body or {}).get("text") or ""))
                    try:
                        from . import goals as gl
                        gl.snapshot(book, "save")
                    except Exception:  # noqa: BLE001
                        pass
                    return S(200, res)
                raise ConfigError("unknown chapter action")
            if path == "/api/view":
                from . import file_view as fv
                book = load_config(p)
                rel = q.get("rel") or (body or {}).get("rel") or (body or {}).get("file") or ""
                act = (body or {}).get("action") or q.get("action") or (
                    "save" if method == "POST" and (body or {}).get("text") is not None else "read"
                )
                if method != "POST" or act == "read":
                    return S(200, fv.read_book_file(book, rel))
                if act == "save" or (body or {}).get("text") is not None:
                    return S(200, fv.save_book_file(book, rel, str((body or {}).get("text") or "")))
                raise ConfigError("unknown file action")
            if path == "/api/rrstats":
                from . import rrstats as rs
                book = load_config(p)
                if method == "POST":
                    b = body or {}
                    act = b.get("action")
                    if act == "add":
                        vals = dict(b.get("values") or {})
                        if b.get("paste"):
                            vals = {**rs.parse_pasted(str(b["paste"])), **{k: v for k, v in vals.items() if str(v).strip() != ""}}
                        rs.add(book, str(b.get("date") or ""), vals, str(b.get("note") or ""))
                    elif act == "parse":
                        return S(200, {"values": rs.parse_pasted(str(b.get("paste") or ""))})
                    elif act == "delete":
                        rs.delete(book, str(b.get("date") or ""))
                    elif act == "import":
                        n = rs.import_csv(book, str(b.get("text") or ""))
                        d = rs.summary(book)
                        d["imported"] = n
                        return S(200, d)
                    elif act == "export":
                        f = rs.export_csv(book)
                        d = rs.summary(book)
                        d["exported"] = str(f.relative_to(book.base)).replace("\\", "/")
                        return S(200, d)
                    else:
                        raise ConfigError("unknown action")
                return S(200, rs.summary(book))
            if path == "/api/tracker":
                from . import tracker as tr
                book = load_config(p)
                if method == "POST":
                    b = body or {}
                    act = b.get("action")
                    if act == "correct":
                        tr.add_correction(book, int(b.get("chapter") or 0), str(b.get("character") or ""), str(b.get("kind") or ""),
                                          str(b.get("name") or ""), b.get("value"), str(b.get("note") or ""))
                    elif act == "remove":
                        tr.remove_entry(book, str(b.get("which") or ""), int(b.get("index")))
                    elif act in ("fine", "unfine"):
                        tr.mark_fine(book, str(b.get("id") or ""), undo=act == "unfine")
                    else:
                        raise ConfigError("unknown action")
                return S(200, tr.analyze(load_config(p)))
            if path == "/api/writing":
                from . import writing as wr
                from . import settings_master as sm
                book = load_config(p)
                if method == "POST":
                    b = body or {}
                    act = b.get("action")
                    if act in ("fine", "unfine"):
                        wr.mark_fine(book, str(b.get("id") or ""), str(b.get("label") or ""), undo=act == "unfine")
                    elif act in ("ignore_word", "unignore_word"):
                        wr.ignore_word(book, str(b.get("kind") or ""), str(b.get("word") or ""), undo=act == "unignore_word")
                    elif act == "save_settings":
                        wr.save_book_settings(book, dict(b.get("values") or {}))
                    elif act in ("save_default", "use_master"):
                        key = "writing_checks." + str(b.get("key") or "")
                        if str(b.get("key")) not in wr.DEFAULTS:
                            raise ConfigError("not a writing-check setting")
                        if act == "use_master":
                            sm.use_master(book, key)
                        else:
                            v = b.get("value")
                            probe = type("P", (), {})()
                            probe.data = {"writing_checks": {b["key"]: v}}
                            wr.settings_for(probe)
                            sm.save_default(book, key, v)
                    else:
                        raise ConfigError("unknown action")
                    book = load_config(p)
                data = wr.check_book(book, include_fine=(q.get("fine") or "") == "1")
                data["master"] = sm.state(book, ["writing_checks." + k for k in wr.DEFAULTS])
                return S(200, data)
            if path == "/api/codex/dramatis":
                from . import codex as cx
                return S(200, cx.dramatis_candidates(load_config(p), q.get("sort") or "first"))
            if path == "/api/codex/entry":
                from . import codex as cx
                return S(200, cx.mentions(load_config(p), q.get("name") or ""))
            if path == "/api/codex":
                from . import codex as cx
                book = load_config(p)
                if method == "POST":
                    act = (body or {}).get("action")
                    b = body or {}
                    if act == "update":
                        al = b.get("aliases")
                        if isinstance(al, str):
                            al = [x.strip() for x in re.split(r"[,\n]", al) if x.strip()]
                        cx.update_entry(book, str(b.get("name") or ""), type=b.get("type"), aliases=al, notes=b.get("notes"),
                                        new_name=b.get("new_name"))
                    elif act == "dramatis_candidates":
                        return S(200, cx.dramatis_candidates(book, str(b.get("sort") or q.get("sort") or "first")))
                    elif act == "dramatis_build":
                        r = cx.dramatis_build(book, [str(x) for x in (b.get("names") or [])], str(b.get("sort") or "first"))
                        return S(200, r)
                    elif act in ("rename_preview", "rename_apply"):
                        cs = bool(b.get("case_sensitive", True))
                        if act == "rename_preview":
                            return S(200, cx.rename_preview(book, str(b.get("name") or ""), str(b.get("new_name") or ""), case_sensitive=cs))
                        rels = b.get("rels")
                        return S(200, cx.rename_apply(book, str(b.get("name") or ""), str(b.get("new_name") or ""),
                                                      rels=[str(x) for x in rels] if isinstance(rels, list) else None, case_sensitive=cs,
                                                      keep_old_alias=bool(b.get("keep_old_alias", True)), confirm=bool(b.get("confirm"))))
                    elif act in ("ignore", "unignore"):
                        cx.ignore_name(book, str(b.get("name") or ""), undo=act == "unignore")
                    elif act == "merge":
                        cx.merge_into(book, str(b.get("name") or ""), str(b.get("into") or ""))
                    elif act == "add_event":
                        ents = b.get("entries") or []
                        if isinstance(ents, str):
                            ents = [x.strip() for x in ents.split(",") if x.strip()]
                        cx.add_event(book, int(b.get("chapter") or 1), str(b.get("title") or ""), str(b.get("note") or ""), ents)
                    elif act == "delete_event":
                        cx.delete_event(book, int(b.get("index")))
                    elif act == "import_bible":
                        return S(200, {"added": cx.import_bible(book)})
                    elif act == "export":
                        return S(200, {"files": [str(f.relative_to(book.base)).replace("\\", "/") for f in cx.write_exports(book)]})
                    else:
                        raise ConfigError("unknown codex action")
                    return S(200, {"ok": True})
                data = cx.scan(book, int(q.get("min") or 2))
                data["bible_available"] = len(cx.bible_candidates(book))
                data["events_raw"] = cx.load_codex(book)["events"]
                return S(200, data)
            if path == "/api/serial/preview":
                from . import serial as sr
                book = load_config(p)
                plat = (q.get("platform") or "royalroad").strip() or "royalroad"
                return S(200, sr.rr_preview(book, int(q.get("index") or 1), plat))
            if path == "/api/serial":
                from . import serial as sr
                book = load_config(p)
                plat = (q.get("platform") or (body or {}).get("platform") or "royalroad").strip() or "royalroad"
                return S(200, sr.paste_pack(book, plat))
            if path == "/api/history":
                from . import revisions as rv
                return S(200, {"rows": rv.history_rows(load_config(p))})
            if path == "/api/diff":
                from . import revisions as rv
                a_ref = (q.get("a") or "prev").strip() or "prev"
                b_ref = (q.get("b") or "working").strip() or "working"
                try:
                    return S(200, rv.diff_data(load_config(p), a_ref, b_ref))
                except Exception as e:  # noqa: BLE001 - shown to the user as text
                    return S(400, {"error": str(e)})
            if path == "/api/status":
                book = load_config(p)
                try:
                    from . import goals as gl
                    gl.snapshot(book, "app")
                except Exception:  # noqa: BLE001
                    pass
                return S(200, project_status(book))
            if path == "/api/goals":
                from . import goals as gl
                from . import settings_master as sm
                book = load_config(p)
                if method == "POST":
                    b = body or {}
                    act = b.get("action")
                    data = read_settings(book.base)
                    cur = data.get("word_goals") if isinstance(data.get("word_goals"), dict) else {}
                    if act == "set":
                        for k in ("daily", "weekly"):
                            if k in b:
                                v = str(b[k]).strip()
                                if v == "":
                                    cur.pop(k, None)
                                else:
                                    try:
                                        n = int(v.replace(",", ""))
                                    except ValueError as e:
                                        raise ConfigError(f"The {k} goal must be a whole number of words.") from e
                                    if n < 0:
                                        raise ConfigError("A goal cannot be negative.")
                                    cur[k] = n
                        if cur:
                            data["word_goals"] = cur
                        else:
                            data.pop("word_goals", None)
                        write_settings(book.base, data)
                    elif act == "use_master":
                        sm.use_master(book, "word_goals." + str(b.get("key") or "daily"))
                    elif act == "save_default":
                        for k in ("daily", "weekly"):
                            if k in b and str(b[k]).strip() != "":
                                sm.save_default(book, "word_goals." + k, int(str(b[k]).replace(",", "")))
                    else:
                        raise ConfigError("unknown action")
                    book = load_config(p)
                out = gl.summary(book)
                out["master"] = sm.state(book, ["word_goals.daily", "word_goals.weekly"])
                return S(200, out)
            if path == "/api/settings":
                if method == "POST":
                    write_settings(p, body["data"])
                return S(200, read_settings(p))
            if path == "/api/run" and method == "POST":
                act = body.get("action")
                if act not in ACTIONS:
                    return S(400, {"error": f"unknown action {act}"})
                argv = ACTIONS[act](str(p), body.get("options") or {})
                job_id = start_cli_job(argv, files_root=p)
                return S(200, {"job": job_id, "running": True})
            if path == "/api/settings/master":
                from . import settings_master as sm
                book = load_config(p)
                if method == "POST":
                    b = body or {}
                    act, key = b.get("action"), str(b.get("key") or "")
                    if act == "save_default":
                        sm.save_default(book, key, b.get("value"))
                    elif act == "use_master":
                        sm.use_master(book, key)
                    else:
                        raise ConfigError("unknown action")
                    book = load_config(p)
                keys = [k for k in (q.get("keys") or ",".join((body or {}).get("keys") or [])).split(",") if k]
                return S(200, sm.state(book, keys))
            if path == "/api/matter":
                from . import matter as mt
                book = load_config(p)
                if method == "POST":
                    b = body or {}
                    sid = str(b.get("sid") or "")
                    if b.get("action") == "create":
                        mt.create_from_default(book, sid)
                    elif b.get("action") == "to_master":
                        mt.save_to_master(book, sid)
                    else:
                        raise ConfigError("unknown action")
                    book = load_config(p)
                return S(200, {"items": mt.describe(book)})
            if path == "/api/blocks":
                from . import png as pg
                return S(200, {"blocks": pg.chapter_blocks(load_config(p), int(q.get("chapter") or 1))})
            if path == "/api/box-png" and method == "POST":
                from . import png as pg
                b = body or {}
                n = b.get("n")
                book = load_config(p)
                files = pg.export(book, int(b.get("chapter") or 1), int(n) if n else None, width=int(b.get("width") or 1080),
                                  background=str(b.get("background") or "dark"))
                return S(200, {"files": [str(f.relative_to(book.base)).replace("\\", "/") for f in files]})
            if path == "/file":
                f = (p / q.get("rel", "")).resolve()
                if p not in f.parents or not f.is_file() or any(x.startswith(".") for x in f.relative_to(p).parts):
                    return S(404, {"error": "not found"})
                mime = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                inline = (q.get("inline") in {"1", "true", "yes"}
                          and (mime or "").startswith("image/"))
                disp = "inline" if inline else "attachment"
                return S(200, f.read_bytes(), mime,
                         {"Content-Disposition": f'{disp}; filename="{f.name}"'})
            return S(404, {"error": "not found"})

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")
    return H


def make_server(port: int = 0, *, life: GuiLife | None = None) -> tuple[ThreadingHTTPServer, str]:
    token = secrets.token_urlsafe(24)
    life = life or GuiLife()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), lambda *a, **k: None)  # replaced below
    httpd.life = life
    httpd.token = token
    httpd.RequestHandlerClass = new_handler(token, lambda: httpd.server_address[1], life, httpd)
    _bind_current(httpd)
    return httpd, token


def serve(port: int = 0, open_browser: bool = True, project: str | None = None,
          life: GuiLife | None = None) -> None:
    from . import master as mst
    mst.ensure_default_master()
    if adopt_existing(open_browser=open_browser):
        return
    httpd = None
    with _instance_lock():
        if adopt_existing(open_browser=open_browser):
            return
        httpd, token = make_server(port, life=life)
        url = f"http://127.0.0.1:{httpd.server_address[1]}/"
        write_instance(httpd.server_address[1], token, url=url)
    if project:
        remember(str(project_dir(project)))
    start_watchdog(httpd)
    print(f"SeriousBooks Toolkit GUI running at {url}  (local only; close the last tab, click Quit, or press Ctrl+C to stop)")
    try:
        from . import diaglog
        diaglog.info("gui start port=%s pid=%s", httpd.server_address[1], os.getpid())
    except Exception:
        pass
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        if getattr(httpd, "life", None):
            httpd.life.close()
        print("stopped")
    finally:
        if getattr(httpd, "life", None):
            httpd.life.close()
        try:
            httpd.server_close()
        except Exception:
            pass
        clear_instance(os.getpid())
        try:
            from . import diaglog
            diaglog.info("gui stopped port=%s", httpd.server_address[1] if httpd else "")
        except Exception:
            pass



def page_html(token: str) -> str:
    html = (_DIR / "gui.html").read_text(encoding="utf-8")
    css = (_DIR / "gui.css").read_text(encoding="utf-8")
    js = (_DIR / "gui.js").read_text(encoding="utf-8")
    return html.replace("/*__CSS__*/", css).replace("/*__JS__*/", js).replace("__TOKEN__", token)
