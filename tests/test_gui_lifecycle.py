"""GUI heartbeat auto-shutdown, Quit, and single-instance launch (v0.13.3)."""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request

import pytest

from seriousbooks_toolkit import diaglog, gui
from tests.test_modules import _gui


class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def test_life_grace_then_idle_without_ping():
    clock = Clock()
    life = gui.GuiLife(idle=30, grace=45, now=clock)
    assert life.should_shutdown(job_running=False) is None
    clock.t = 44
    assert life.should_shutdown(job_running=False) is None
    clock.t = 45
    assert life.should_shutdown(job_running=False) == "idle"


def test_life_reload_and_multiple_tabs_keep_it_alive():
    clock = Clock(100)
    life = gui.GuiLife(idle=30, grace=45, now=clock)
    life.started = 0
    life.ping("tab-a")
    clock.t = 120  # 20s later, still under 30
    assert life.should_shutdown(job_running=False) is None
    # reload: old tab leaves, new tab pings a moment later
    life.ping("tab-a", leaving=True)
    clock.t = 121
    life.ping("tab-a2")
    clock.t = 150  # 29s after last ping
    assert life.should_shutdown(job_running=False) is None
    # second tab keeps it alive after the first goes quiet
    clock.t = 155
    life.ping("tab-b")
    clock.t = 184  # 29s after tab-b, 63s after tab-a2
    assert life.should_shutdown(job_running=False) is None
    clock.t = 185
    assert life.should_shutdown(job_running=False) == "idle"


def test_life_never_quits_while_job_runs_then_quits_when_done():
    clock = Clock(100)
    life = gui.GuiLife(idle=30, grace=5, now=clock)
    life.started = 0
    life.ping("tab")
    clock.t = 140  # idle expired
    assert life.should_shutdown(job_running=True) is None
    assert life.should_shutdown(job_running=False) == "idle"


def test_life_quit_waits_for_job():
    clock = Clock()
    life = gui.GuiLife(idle=30, grace=45, now=clock)
    life.request_quit()
    assert life.should_shutdown(job_running=True) is None
    assert life.should_shutdown(job_running=False) == "quit"


def test_page_has_quit_and_heartbeat():
    html = gui.page_html("test-token")
    assert 'id="quit-app"' in html
    assert ">Quit</button>" in html
    assert "sendBeacon" in html
    assert "/api/heartbeat" in html
    assert "You can close this tab" in html
    assert "HEARTBEAT_MS = 5000" in html
    assert "pagehide" in html


def test_heartbeat_requires_token(proj, tmp_path):
    httpd, base, token, call = _gui(proj)
    try:
        assert call("/api/heartbeat", {"tab": "t1"}, tok="wrong")[0] == 403
        code, raw = call("/api/heartbeat", {"tab": "t1"})
        assert code == 200
        body = json.loads(raw)
        assert body["ok"] is True and body["tabs"] >= 1
    finally:
        httpd.life.close()
        httpd.shutdown()


def test_heartbeat_accepts_query_token_like_sendbeacon(proj):
    """navigator.sendBeacon cannot set X-Token, so the token is in the query string."""
    httpd, base, token, call = _gui(proj)
    try:
        req = urllib.request.Request(
            base + "/api/heartbeat?t=" + token + "&tab=beacon-tab&leave=1",
            data=b"",
            method="POST",
            headers={"Host": "127.0.0.1", "Content-Type": "text/plain"},
        )
        with urllib.request.urlopen(req) as r:
            body = json.loads(r.read())
        assert r.status == 200 and body["ok"] is True
    finally:
        httpd.life.close()
        httpd.shutdown()


def test_quit_endpoint_stops_server(proj):
    httpd, base, token, call = _gui(proj)
    try:
        code, raw = call("/api/quit", {})
        assert code == 200
        data = json.loads(raw)
        assert data["ok"] is True and data["waiting"] is False
        # give the shutdown thread a moment
        for _ in range(40):
            try:
                urllib.request.urlopen(base + "/", timeout=0.2)
            except (urllib.error.URLError, ConnectionError, OSError):
                break
            time.sleep(0.05)
        else:
            raise AssertionError("server did not stop after /api/quit")
        text = diaglog.read_tail(50)
        assert "gui quit requested" in text
        assert "gui shutdown: quit" in text
    finally:
        httpd.life.close()
        try:
            httpd.shutdown()
        except Exception:
            pass


def _wait_down(base, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            urllib.request.urlopen(base + "/", timeout=0.2)
        except (urllib.error.URLError, ConnectionError, OSError):
            return True
        time.sleep(0.05)
    return False


def _still_up(base):
    try:
        urllib.request.urlopen(base + "/", timeout=0.3)
        return True
    except (urllib.error.URLError, ConnectionError, OSError):
        return False


def test_watchdog_idle_shutdown_after_grace():
    life = gui.GuiLife(idle=0.25, grace=0.15, watch=0.05)
    httpd, token = gui.make_server(0, life=life)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    gui.start_watchdog(httpd)
    try:
        time.sleep(0.08)
        assert _still_up(base)  # still in grace
        assert _wait_down(base, timeout=2.0)
        text = diaglog.read_tail(40)
        assert "gui shutdown: idle" in text
    finally:
        life.close()
        try:
            httpd.shutdown()
        except Exception:
            pass


def test_watchdog_stays_up_while_tabs_ping_and_during_job(proj):
    life = gui.GuiLife(idle=0.3, grace=0.05, watch=0.05)
    httpd, token = gui.make_server(0, life=life)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    gui.start_watchdog(httpd)

    def ping():
        req = urllib.request.Request(
            base + "/api/heartbeat",
            data=json.dumps({"tab": "keep"}).encode(),
            headers={"X-Token": token, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=1) as r:
            return r.status

    try:
        stop_ping = threading.Event()

        def loop():
            while not stop_ping.is_set():
                try:
                    ping()
                except Exception:
                    return
                time.sleep(0.08)

        t = threading.Thread(target=loop, daemon=True)
        t.start()
        time.sleep(0.7)
        assert _still_up(base)
        stop_ping.set()

        # start a job that outlives the idle window, with no more pings
        started = threading.Event()
        finish = threading.Event()

        def work():
            started.set()
            finish.wait(2)
            return 0, None

        gui.start_job(work, name="slow-test")
        assert started.wait(1)
        time.sleep(0.5)
        assert _still_up(base)  # idle expired but job is running
        finish.set()
        assert _wait_down(base, timeout=2.0)
        text = diaglog.read_tail(80)
        assert "gui idle; a job is still running" in text or "gui shutdown: idle" in text
        assert "gui shutdown: idle" in text
    finally:
        finish.set() if "finish" in locals() else None
        life.close()
        try:
            httpd.shutdown()
        except Exception:
            pass


def test_find_running_instance_and_stale_file(proj):
    httpd, base, token, call = _gui(proj)
    port = httpd.server_address[1]
    try:
        gui.write_instance(port, token, pid=os.getpid(), url=base + "/")
        found = gui.find_running_instance()
        assert found is not None and found["port"] == port and found["token"] == token

        # dead pid: stale, even if the port would still answer (we refuse to adopt a reused port blindly)
        gui.write_instance(port, token, pid=2**30, url=base + "/")  # almost certainly not running
        if not gui.pid_is_running(2**30):
            assert gui.find_running_instance() is None

        # live pid but dead/wrong port
        gui.write_instance(1, "not-the-token", pid=os.getpid(), url="http://127.0.0.1:1/")
        assert gui.find_running_instance() is None
    finally:
        gui.clear_instance(os.getpid())
        # the dead-pid write used a different pid; force-clear
        if gui.instance_path().is_file():
            gui.instance_path().unlink()
        httpd.life.close()
        httpd.shutdown()


def test_clear_instance_keeps_other_process_file(tmp_path):
    gui.write_instance(12345, "tok", pid=999001, url="http://127.0.0.1:12345/")
    gui.clear_instance(os.getpid())  # should not delete another pid's file
    assert gui.read_instance()["pid"] == 999001
    gui.clear_instance(999001)
    assert gui.read_instance() is None


def test_serve_opens_existing_instead_of_second_server(proj, monkeypatch):
    httpd, base, token, call = _gui(proj)
    port = httpd.server_address[1]
    opened = []
    monkeypatch.setattr(gui.webbrowser, "open", lambda url, *a, **k: opened.append(url))

    def boom(*a, **k):
        raise AssertionError("should not start a second server")

    monkeypatch.setattr(gui, "make_server", boom)
    try:
        gui.write_instance(port, token, pid=os.getpid(), url=base + "/")
        gui.serve(open_browser=True)
        assert opened == [base + "/"]
        text = diaglog.read_tail(40)
        assert "gui already running" in text
        # original server still up
        assert call("/api/schema")[0] == 200
    finally:
        gui.clear_instance(os.getpid())
        httpd.life.close()
        httpd.shutdown()


def test_lifecycle_events_in_diagnostic_log(proj):
    httpd, base, token, call = _gui(proj)
    try:
        call("/api/heartbeat", {"tab": "log-tab"})
        call("/api/heartbeat", {"tab": "log-tab", "leave": True})
        text = diaglog.read_tail(40)
        assert "gui tab opened id=log-tab" in text
        assert "gui tab left id=log-tab" in text
        assert "pagehide hint" in text
    finally:
        httpd.life.close()
        httpd.shutdown()
