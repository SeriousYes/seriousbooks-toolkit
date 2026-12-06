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
