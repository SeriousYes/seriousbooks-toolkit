import sys
import types

from seriousbooks_toolkit import winenv


def test_noop_off_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert winenv.load_user_env() == []


def test_loads_missing_key_from_registry(monkeypatch):
    class Key:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER=object(),
        OpenKey=lambda root, path: Key(),
        QueryValueEx=lambda k, name: ("xai-test-123", 1) if name == "XAI_API_KEY" else (_ for _ in ()).throw(OSError()),
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_TIMEOUT", raising=False)
    assert winenv.load_user_env() == ["XAI_API_KEY"]
    import os
    assert os.environ["XAI_API_KEY"] == "xai-test-123"


def test_existing_env_wins(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "winreg", types.SimpleNamespace(
        HKEY_CURRENT_USER=object(), OpenKey=lambda *a: (_ for _ in ()).throw(AssertionError("should not read"))))
    monkeypatch.setenv("XAI_API_KEY", "already")
    monkeypatch.setenv("XAI_TIMEOUT", "5")
    assert winenv.load_user_env() == []
