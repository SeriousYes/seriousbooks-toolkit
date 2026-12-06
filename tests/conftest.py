import shutil
from pathlib import Path

import pytest

from seriousbooks_toolkit.config import load_config

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sample-book"


@pytest.fixture(autouse=True)
def _isolated_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("SERIOUSBOOKS_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("SERIOUSBOOKS_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("SERIOUSBOOKS_NO_UPDATE_CHECK", "1")  # tests never call GitHub
    try:
        from seriousbooks_toolkit import diaglog, gui
        diaglog.reset()
        with gui._JOBS_LOCK:
            gui._JOBS.clear()
    except Exception:
        pass
    yield
    try:
        from seriousbooks_toolkit import diaglog, gui
        diaglog.reset()
        with gui._JOBS_LOCK:
            gui._JOBS.clear()
    except Exception:
        pass


@pytest.fixture
def proj(tmp_path):
    """A throwaway copy of the sample book project."""
    dst = tmp_path / "book"
    shutil.copytree(EXAMPLE, dst, ignore=shutil.ignore_patterns("output", "backups", ".seriousbooks-state.json"))
    return dst


@pytest.fixture
def book(proj):
    return load_config(proj / "book.yaml")


def rewrite(proj, text_edit):
    p = proj / "book.yaml"
    p.write_text(text_edit(p.read_text()), encoding="utf-8")
    return load_config(p)


def wait_gui_job(call, path, body=None, timeout=60):
    """Start a GUI job (POST path with body, or poll an existing job id) and wait until it finishes."""
    import json
    import time
    import urllib.error
    if isinstance(path, str) and path.startswith("/api/job"):
        job_id = path.split("id=", 1)[-1]
        start = {"job": job_id}
        code, raw = 200, b""
    else:
        code, raw = call(path, body)
        if code != 200:
            return code, raw if isinstance(raw, dict) else json.loads(raw or b"{}")
        start = json.loads(raw)
    if not start.get("job"):
        return code, start
    t0 = time.time()
    last = start
    while time.time() - t0 < timeout:
        c2, raw2 = call("/api/job?id=" + start["job"])
        last = json.loads(raw2)
        if last.get("done"):
            return c2, last
        time.sleep(0.05)
    raise AssertionError(f"job {start.get('job')} did not finish in {timeout}s: {last}")


@pytest.fixture(autouse=True)
def _block_live_xai(monkeypatch):
    """Never make a real xAI HTTP call in tests. Patch call_api or _urlopen in the test to stub one."""
    def blocked(*a, **k):
        raise RuntimeError("live xAI API calls are blocked in tests; mock grok.call_api or grok._urlopen")
    monkeypatch.setattr("seriousbooks_toolkit.grok.open_url", blocked)
    monkeypatch.setattr("seriousbooks_toolkit.grok._urlopen", blocked)
