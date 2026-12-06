"""GUI update notice: timeout, silent failure, cache, opt-out. Network is always mocked."""
from __future__ import annotations

import json

from seriousbooks_toolkit import __version__, updates
from tests.test_modules import _gui


def _fetch(ver, calls):
    def f(url, timeout):
        calls.append((url, timeout))
        return f'[project]\nname = "x"\nversion = "{ver}"\n'
    return f


def test_newer_version_is_reported_and_cached(monkeypatch):
    monkeypatch.delenv("SERIOUSBOOKS_NO_UPDATE_CHECK")
    calls = []
    st = updates.status(_fetch("99.0.0", calls))
    assert st["available"] and st["latest"] == "99.0.0" and st["current"] == __version__ and st["how"]
    assert calls == [(updates.URL, updates.TIMEOUT)] and updates.TIMEOUT <= 5
    assert updates.status(_fetch("98.0.0", calls))["latest"] == "99.0.0" and len(calls) == 1   # cached for a day


def test_same_or_older_is_not_an_update(monkeypatch):
    monkeypatch.delenv("SERIOUSBOOKS_NO_UPDATE_CHECK")
    assert not updates.status(_fetch(__version__, []))["available"]
    assert updates.parse("0.10.0") > updates.parse("0.9.9")


def test_fails_silently(monkeypatch):
    monkeypatch.delenv("SERIOUSBOOKS_NO_UPDATE_CHECK")

    def boom(url, timeout):
        raise TimeoutError("slow network")
    st = updates.status(boom)
    assert st["latest"] == "" and st["available"] is False


def test_opt_out(monkeypatch):
    calls = []
    assert updates.status(_fetch("99.0.0", calls))["enabled"] is False and not calls        # env opt-out
    monkeypatch.delenv("SERIOUSBOOKS_NO_UPDATE_CHECK")
    updates.set_enabled(False)
    st = updates.status(_fetch("99.0.0", calls))
    assert st["enabled"] is False and not st["available"] and not calls
    updates.set_enabled(True)
    assert updates.enabled()


def test_gui_endpoint_toggle(tmp_path, monkeypatch):
    httpd, base, token, call = _gui(tmp_path)
    try:
        code, raw = call("/api/update")
        assert code == 200 and json.loads(raw)["enabled"] is False                            # env opt-out in tests
        monkeypatch.delenv("SERIOUSBOOKS_NO_UPDATE_CHECK")
        code, raw = call("/api/update", {"enabled": False})
        assert json.loads(raw) == {"enabled": False} and not updates.enabled()
        html = __import__("urllib.request").request.urlopen(base + "/").read().decode()
        assert 'id="update-banner"' in html
    finally:
        httpd.shutdown()
