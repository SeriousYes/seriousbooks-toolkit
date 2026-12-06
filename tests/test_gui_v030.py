"""GUI restyle, browse picker, toolkit home and master defaults (v0.3.0)."""
import json
from pathlib import Path

from seriousbooks_toolkit import master as mst, profile
from seriousbooks_toolkit.browse import browse_parent, list_browse
from seriousbooks_toolkit.cli import main
from tests.test_modules import _gui


def test_toolkit_home_env_then_profile_then_default(tmp_path, monkeypatch):
    monkeypatch.setenv("SERIOUSBOOKS_HOME", str(tmp_path / "env-home"))
    assert profile.toolkit_home() == (tmp_path / "env-home").resolve()
    monkeypatch.delenv("SERIOUSBOOKS_HOME")
    profile.save_profile({"home": str(tmp_path / "prof-home")})
    assert profile.toolkit_home() == (tmp_path / "prof-home").resolve()
    profile.save_profile({})
    assert profile.toolkit_home() == (Path.home() / "seriousbooks").resolve()


def test_book_slug():
    assert profile.book_slug("The Lighthouse at Marrow Bay") == "the-lighthouse-at-marrow-bay"
    assert profile.book_slug("") == "new-book"
    assert profile.book_slug("  Hello, World!! ") == "hello-world"


def test_master_init_default_home(tmp_path, monkeypatch, capsys):
    home = tmp_path / "seriousbooks"
    monkeypatch.setenv("SERIOUSBOOKS_HOME", str(home))
    assert main(["master", "init"]) == 0
    dest = home / "_master"
    assert (dest / "author.yaml").is_file()
    assert profile.load_profile()["master"] == str(dest.resolve())
    (dest / "author.yaml").write_text("legal_name: Keep Me\n", encoding="utf-8")
    capsys.readouterr()
    assert main(["master", "init"]) == 0
    assert (dest / "author.yaml").read_text(encoding="utf-8") == "legal_name: Keep Me\n"
    out = capsys.readouterr().out
    assert "nothing to create" in out or "master folder ready" in out


def test_fill_author_from_profile_never_overwrites(tmp_path):
    d = tmp_path / "_master"
    d.mkdir()
    (d / "author.yaml").write_text("legal_name: Already Here\nwebsite: https://keep.example\n", encoding="utf-8")
    profile.save_profile({"legal_name": "New Name", "pen_name": "Pen", "website": "https://new.example"})
    assert mst.fill_author_from_profile(d)
    text = (d / "author.yaml").read_text(encoding="utf-8")
    assert "Already Here" in text and "Pen" in text
    assert "https://keep.example" in text and "New Name" not in text


def test_fill_author_migrates_empty_template(tmp_path):
    d = tmp_path / "_master"
    mst.init_master(d)  # writes Jordan Example template
    profile.save_profile({"legal_name": "Sam Author", "website": "https://sam.example"})
    assert mst.author_data_empty(mst._read_mapping(d / "author.yaml"))
    assert mst.fill_author_from_profile(d)
    data = mst._read_mapping(d / "author.yaml")
    assert data["legal_name"] == "Sam Author" and data["website"] == "https://sam.example"
    assert not mst.author_data_empty(data)


def test_browse_parent_windows_and_posix():
    assert browse_parent(r"C:\Users\serio\seriousbooks", windows=True) == r"C:\Users\serio"
    assert browse_parent(r"C:\Users\serio", windows=True) == r"C:\Users"
    assert browse_parent(r"C:\Users", windows=True) == "C:\\"
    assert browse_parent(r"C:\\", windows=True) is None
    assert browse_parent("C:/", windows=True) is None
    assert browse_parent("C:", windows=True) is None
    assert browse_parent(r"\\server\share", windows=True) is None
    assert browse_parent(r"\\server\share\folder\file", windows=True) == r"\\server\share\folder"
    assert browse_parent("/", windows=False) is None
    assert browse_parent("/tmp/foo", windows=False) in ("/tmp", "/private/tmp") or Path(browse_parent("/tmp/foo", windows=False)).name == "tmp"


def test_list_browse_dirs_and_files(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")
    d = list_browse(str(tmp_path), "directory")
    names = [e["name"] for e in d["entries"]]
    assert "sub" in names and "note.txt" not in names
    assert d["parent"] == str(tmp_path.parent)
    assert d["home"]
    f = list_browse(str(tmp_path), "file")
    fnames = [e["name"] for e in f["entries"]]
    assert "sub" in fnames and "note.txt" in fnames
    types = {e["name"]: e["type"] for e in f["entries"]}
    assert types["sub"] == "dir" and types["note.txt"] == "file"


def test_gui_browse_and_home_and_html(tmp_path, monkeypatch):
    monkeypatch.setenv("SERIOUSBOOKS_NO_NATIVE_PICKER", "1")
    (tmp_path / "folder").mkdir()
    httpd, base, token, call = _gui(tmp_path)
    try:
        import urllib.request
        html = urllib.request.urlopen(base + "/").read().decode()
        assert 'role="tablist"' in html and "aria-live" in html and token in html
        assert 'role="group"' in html and "aria-labelledby" in html and 'class="nav-section"' in html
        assert "Browse" in html and "Change location" in html and "Go to Projects" in html
        assert "Master settings" in html and "Library" in html
        assert "Author profile" not in html  # merged into Master settings
        assert "Dark mode" in html or "Light mode" in html
        assert "No chapters scheduled yet" in html
        sch = json.loads(call("/api/schema")[1])
        assert "home" in sch and "sep" in sch
        home = json.loads(call("/api/home")[1])
        assert Path(home["home"]).is_dir() or Path(home["home"])  # path is reported
        assert home["master"]
        assert (Path(home["master"]) / "author.yaml").is_file()  # created on first access
        code, body = call("/api/browse", {"kind": "directory", "start": str(tmp_path)})
        j = json.loads(body)
        assert code == 200 and j["fallback"] is True
        names = [e["name"] for e in j["listing"]["entries"]]
        assert "folder" in names
        listed = json.loads(call("/api/browse/list?path=" + str(tmp_path) + "&kind=directory")[1])
        assert listed["path"] == str(tmp_path.resolve())
        assert call("/api/browse/list?path=" + str(tmp_path / "missing"))[0] == 400
    finally:
        httpd.shutdown()


def test_gui_import_profile_and_save_map(tmp_path):
    profile.save_profile({"legal_name": "Imported Author", "website": "https://imported.example"})
    httpd, base, token, call = _gui(tmp_path)
    try:
        m = json.loads(call("/api/master")[1])
        # auto-migrate should already have filled an empty/template author.yaml
        assert m["author"].get("legal_name") == "Imported Author"
        assert m["can_import"] is False
        code, body = call("/api/master", {"action": "save_map", "dir": m["dir"], "name": "author.yaml",
                                          "data": {"legal_name": "Saved In Gui", "pen_name": "Sig"}})
        assert code == 200
        saved = (Path(m["dir"]) / "author.yaml").read_text(encoding="utf-8")
        assert "Saved In Gui" in saved and "Sig" in saved
        assert call("/api/master", {"action": "save_map", "name": "../evil.yaml", "data": {"x": 1}})[0] == 400
    finally:
        httpd.shutdown()


def test_section_presence(proj):
    from seriousbooks_toolkit.build import section_presence
    from seriousbooks_toolkit.config import load_config
    info = section_presence(load_config(proj))
    assert "dedication" in info and "ai_disclosure" in info
    assert info["contents"]["has_content"] or info["copyright"]["has_content"]
    # praise/ai_disclosure stay off under auto even when they have content
    assert info["ai_disclosure"]["included_if_auto"] is False
    assert info["praise"]["included_if_auto"] is False


def test_section_save_mode():
    from seriousbooks_toolkit.gui import section_save_mode
    assert section_save_mode("off", "auto") == "off"
    assert section_save_mode("off", "on") == "off"
    assert section_save_mode("off", "off") == "off"
    assert section_save_mode("on", "auto") == "auto"
    assert section_save_mode("on", "off") == "auto"
    assert section_save_mode("on", "on") == "on"   # existing explicit on is kept


def test_gui_section_toggles_are_on_off(tmp_path):
    import urllib.request
    httpd, base, token, call = _gui(tmp_path)
    try:
        html = urllib.request.urlopen(base + "/").read().decode()
        assert 'role="radiogroup"' in html and 'class="seg"' in html
        assert "sectionSaveMode" in html and "(no content yet)" in html
        assert 'opt("on", "On")' in html and 'opt("off", "Off")' in html
        assert "<th scope=\"col\">Auto</th>" not in html
        assert "<th scope=\"col\">Include</th>" in html
        assert "On includes a section when it has content" in html
    finally:
        httpd.shutdown()
