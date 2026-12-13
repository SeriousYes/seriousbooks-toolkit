"""About page and README: contact links to the author, including the approved email address."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINKS = ["https://x.com/Seriousyes", "https://www.instagram.com/yes.serious/", "https://github.com/SeriousYes",
         "https://github.com/SeriousYes/seriousbooks-toolkit/issues"]


def test_about_page_has_contact_links_opening_in_a_new_tab():
    js = (ROOT / "src" / "seriousbooks_toolkit" / "gui.js").read_text(encoding="utf-8")
    about = js[js.index("  async about(m) {"):]
    about = about[:about.index("\n  },")]
    assert "Contact the author" in about
    for u in LINKS:
        m = re.search(r'<a href="' + re.escape(u) + r'"([^>]*)>', about)
        assert m, u
        assert 'target="_blank"' in m.group(1) and "noopener" in m.group(1)
    assert '<a href="mailto:seriousyes@mail.grokbot.com">' in about


def test_readme_has_contact_section():
    r = (ROOT / "README.md").read_text(encoding="utf-8")
    sec = r[r.index("## Contact"):r.index("## License")]
    for u in LINKS:
        assert u in sec
    assert "mailto:seriousyes@mail.grokbot.com" in sec


DISCUSSIONS = "https://github.com/SeriousYes/seriousbooks-toolkit/discussions"


def test_say_hi_links_to_discussions():
    html = (ROOT / "src" / "seriousbooks_toolkit" / "gui.html").read_text(encoding="utf-8")
    side = html[html.index('id="help-wiki"'):]
    m = re.search(r'<a class="btn ghost help-link" id="say-hi" href="' + re.escape(DISCUSSIONS) + r'"([^>]*)>Say hi</a>', side)
    assert m and 'target="_blank"' in m.group(1) and "noopener" in m.group(1)
    js = (ROOT / "src" / "seriousbooks_toolkit" / "gui.js").read_text(encoding="utf-8")
    about = js[js.index("  async about(m) {"):]
    about = about[:about.index("\n  },")]
    assert "<h3>Say hi</h3>" in about and DISCUSSIONS in about
    for f in ["README.md", "docs/USER-GUIDE.md"]:
        assert DISCUSSIONS in (ROOT / f).read_text(encoding="utf-8"), f


DISCORD = "https://discord.gg/JqnUaGYPZG"


def test_discord_links():
    html = (ROOT / "src" / "seriousbooks_toolkit" / "gui.html").read_text(encoding="utf-8")
    side = html[html.index('id="say-hi"'):]
    m = re.search(r'<a class="btn ghost help-link" id="discord-link" href="' + re.escape(DISCORD) + r'"([^>]*)>Discord</a>', side)
    assert m and 'target="_blank"' in m.group(1) and "noopener" in m.group(1)
    js = (ROOT / "src" / "seriousbooks_toolkit" / "gui.js").read_text(encoding="utf-8")
    about = js[js.index("  async about(m) {"):]
    about = about[:about.index("\n  },")]
    assert "<h3>Discord</h3>" in about and DISCORD in about
    for f in ["README.md", "docs/USER-GUIDE.md", "pyproject.toml", ".github/ISSUE_TEMPLATE/config.yml"]:
        assert DISCORD in (ROOT / f).read_text(encoding="utf-8"), f
