"""Diagnostic log: a rotating file at <toolkit home>/logs/seriousbooks.log.

Records commands, GUI actions, job progress, durations and errors.
Never stores API keys, Authorization headers, or manuscript / prompt text.
Timestamps are in the machine's local time.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_NAME = "seriousbooks.log"
MAX_BYTES = 1_000_000  # ~1 MB
BACKUP_COUNT = 5
LOGGER_NAME = "seriousbooks"

# Values we will always strip if they appear, plus common "key: secret" shapes.
_PATTERNS = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(bearer\s+)?\S+"), r"\1[redacted]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+"), r"\1[redacted]"),
    (re.compile(r"(?i)((?:xai_)?api[_-]?key\s*[:=]\s*)\S+"), r"\1[redacted]"),
    (re.compile(r"(?i)((?:xai_)?api[_-]?key\s+)(?!=)\S+"), r"\1[redacted]"),
]

_log: logging.Logger | None = None
_handler_path: str | None = None


def log_dir() -> Path:
    from .profile import toolkit_home
    return toolkit_home() / "logs"


def log_path() -> Path:
    return log_dir() / LOG_NAME


def redact(text: str) -> str:
    """Strip API keys and Authorization values from a log line."""
    if not text:
        return text
    for env_name in ("XAI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val and val in text:
            text = text.replace(val, "[redacted]")
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


class _RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup() -> logging.Logger:
    """Return the toolkit logger, (re)binding the file handler if the home folder changed."""
    global _log, _handler_path
    path = log_path()
    target = str(path)
    log = logging.getLogger(LOGGER_NAME)
    log.setLevel(logging.INFO)
    log.propagate = False
    if _log is not None and _handler_path == target:
        return _log
    path.parent.mkdir(parents=True, exist_ok=True)
    for h in list(log.handlers):
        if isinstance(h, RotatingFileHandler):
            log.removeHandler(h)
            h.close()
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8")
    fmt = _RedactingFormatter("%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    # datefmt asctime uses local time by default (logging.Formatter.converter = time.localtime)
    handler.setFormatter(fmt)
    log.addHandler(handler)
    _log = log
    _handler_path = target
    return log


def reset() -> None:
    """Close handlers so tests can point the log at a new home folder."""
    global _log, _handler_path
    log = logging.getLogger(LOGGER_NAME)
    for h in list(log.handlers):
        log.removeHandler(h)
        h.close()
    _log = None
    _handler_path = None


def info(msg: str, *args) -> None:
    setup().info(msg, *args)


def warning(msg: str, *args) -> None:
    setup().warning(msg, *args)


def error(msg: str, *args) -> None:
    setup().error(msg, *args)


def exception(msg: str, *args, exc: BaseException | None = None) -> None:
    """Log a message plus a full traceback."""
    log = setup()
    if exc is not None:
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        log.error("%s\n%s", msg if not args else msg % args, redact(tb))
    else:
        log.exception(msg, *args)


def gui_request(method: str, path: str, action: str = "", book: str = "") -> None:
    """Record a GUI API call (no request body: bodies may hold prompts or chapter text)."""
    parts = [f"gui {method} {path}"]
    if action:
        parts.append(f"action={action}")
    if book:
        parts.append(f"book={book}")
    info(" ".join(parts))


def job_start(name: str, argv: list[str] | None = None, book: str = "") -> None:
    bits = [f"job start: {name}"]
    if argv:
        bits.append("args=" + " ".join(str(a) for a in argv))
    if book:
        bits.append(f"book={book}")
    info(" ".join(bits))


def job_progress(msg: str) -> None:
    line = (msg or "").strip()
    if line:
        info("job progress: %s", line)


def job_end(code: int | None, duration: float, err: str = "") -> None:
    status = "ok" if code == 0 else f"exit {code}"
    msg = f"job finish: {status} duration={duration:.1f}s"
    if err:
        msg += f" error={err}"
    (info if code == 0 else error)(msg)


def grok_call(model: str = "", task: str = "", duration: float = 0.0, http_status: int | None = None,
              finish: str | None = None, chars: int | None = None) -> None:
    """Record a Grok HTTP call: model, task, duration, status, finish reason and reply length only.
    Never the key, prompt or text."""
    status = "-" if http_status is None else str(http_status)
    extra = ""
    if finish:
        extra += " finish=%s" % finish
    if chars is not None:
        extra += " chars=%d" % chars
    info("grok call model=%s task=%s duration=%.1fs http=%s%s", model or "-", task or "-", duration, status, extra)


def read_tail(n: int = 200) -> str:
    """Last n lines of the current log file (empty string if there is no log yet)."""
    path = log_path()
    if not path.is_file():
        return ""
    n = max(1, int(n))
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    return "\n".join(lines[-n:]) + ("\n" if lines else "")


def open_log() -> dict:
    """Open the log file in the system's default app. Creates an empty log if needed."""
    setup()  # ensure the file exists
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    opened = False
    try:
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606
            opened = True
        elif sys.platform == "darwin":
            opened = subprocess.run(["open", str(path)], check=False, timeout=10).returncode == 0
        else:
            opened = subprocess.run(["xdg-open", str(path)], check=False, timeout=10).returncode == 0
    except Exception:  # noqa: BLE001
        opened = False
    return {"path": str(path), "opened": opened}


def argv_book(argv: list[str] | None) -> str:
    """Best-effort book path from a CLI argv (a folder or book.yaml). Titles/paths are OK to log."""
    if not argv:
        return ""
    skip = {"--edition", "--theme", "--task", "--model", "--kind", "--store", "--output", "-o",
            "--template", "--prompt", "--count", "--palette", "--font", "--art", "--pages",
            "--paper", "--platforms", "--remote", "--to", "--what", "--keep", "--reviewer",
            "--file", "--message", "-m", "--platform", "--chapters", "--format", "--level"}
    # never treat a prompt or similar value as a book path; we simply skip known flags
    args = list(argv)
    i = 0
    candidates = []
    while i < len(args):
        a = args[i]
        if a in skip or a.startswith("--") and i + 1 < len(args) and not args[i + 1].startswith("-"):
            i += 2 if a in skip or (a.startswith("--") and "=" not in a) else 1
            if a.startswith("--") and "=" in a:
                pass
            continue
        if a.startswith("-"):
            i += 1
            continue
        candidates.append(a)
        i += 1
    for c in reversed(candidates):
        p = Path(c)
        if p.is_file() or p.is_dir() or p.suffix in {".yaml", ".yml"} or p.name == "book.yaml":
            return str(c)
    return candidates[-1] if candidates else ""
