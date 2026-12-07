"""Command line interface. Run `seriousbooks --help`."""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config


def _book(a):
    return load_config(a.config, use_profile=not getattr(a, "no_profile", False))


def _master_notice(book) -> None:
    """Non-fatal stderr note when a master folder was inherited without an explicit master: key."""
    from .master import inherited_notice
    msg = inherited_notice(book)
    if msg:
        print(f"note: {msg}", file=sys.stderr)


def cmd_build_arc(a, book) -> int:
    from . import arc as arcmod, kdp
    from .build import build_epub
    reviewers = [n.strip() for item in (a.reviewer or []) for n in item.split(",") if n.strip()] or [""]
    if a.output and len(reviewers) > 1:
        raise ConfigError("-o works with one reviewer at a time; leave it out to name files per reviewer")
    for name in reviewers:
        cfg = arcmod.settings(book, name, True if a.watermark else None)
        r = build_epub(book, a.output, a.edition, arc=cfg)
        print(f"wrote {r.path}  (Advance Reader Copy{' for ' + name if name else ''}"
              f"{', watermarked' if cfg['watermark'] else ''}; not a versioned build)")
        for w in r.warnings:
            print(f"warning: {w}")
        if not a.no_check:
            f = kdp.check_epub(str(r.path), book.store)
            print(kdp.report([x for x in f if x.level != "info"] or f, book.store))
    return 0


def cmd_build(a) -> int:
    from . import kdp, versioning as v
    from .build import build_epub, default_output
    from .wordcount import book_words
    book = _book(a)
    try:
        from . import goals as gl
        gl.snapshot(book, "build")
    except Exception:  # noqa: BLE001
        pass
    if getattr(a, "store", None):
        from .stores import normalize
        book.store = normalize(a.store)
    _master_notice(book)
    if a.arc or a.reviewer:
        return cmd_build_arc(a, book)
    ver = v.book_version(book)
    build_no = v.next_build(book) if ver and not a.no_version else 0
    label = f"{ver}_b{build_no}" if build_no else ""
    out = a.output or (default_output(book, a.edition, label) if label else None)
    r = build_epub(book, out, a.edition, label)
    print(f"wrote {r.path}")
    for w in r.warnings:
        print(f"warning: {w}")
    if not a.no_check:
        f = kdp.check_epub(str(r.path), book.store)
        print(kdp.report([x for x in f if x.level != "info"] or f, book.store))
    words, chs = book_words(book)  # the shared counter (see README: How words are counted)
    notes = [f"warning: {w}" for w in r.warnings]
    pdf = None
    if a.print or (book.data.get("kdp") or {}).get("print"):
        from .print import build_print_pdf
        pdf_out = r.path.with_name(r.path.stem + "_print.pdf") if label else None
        pdf = build_print_pdf(book, pdf_out, a.edition)
        v.set_state(book, print_pages=pdf["pages"])
        print(f"wrote {pdf['path']}  ({pdf['pages']} pages, gutter {pdf['gutter_in']} in, fonts embedded)")
        notes.append(f"print PDF: {pdf['pages']} pages")
    if label:
        print(f"changelog: {v.changelog_entry(book, build_no, a.edition, r.path, len(chs), words, notes)}")
    if not a.no_snapshot and (label or (book.data.get("revisions") or {}).get("auto")):
        from . import revisions as rev
        s = rev.snapshot(book, f"Build {label or 'unversioned'} ({a.edition})", ver, build_no)
        print(f"revision r{s['id']} recorded ({s['total_words']:,} words{', git ' + s['git'] if s['git'] else ''})")
        if a.git_tag and label:
            print(rev.git_tag(book, f"v{ver}-b{build_no}" + ("-author" if a.edition == "author" else "")))
    return 0


def cmd_history(a) -> int:
    from . import revisions as rev
    print(rev.history_report(_book(a)))
    return 0


def cmd_snapshot(a) -> int:
    from . import revisions as rev, versioning as v
    book = _book(a)
    s = rev.snapshot(book, a.message or "Manual snapshot", v.book_version(book), 0)
    print(f"revision r{s['id']} recorded: {len(s['files'])} files, {s['total_words']:,} words" + (f", git {s['git']}" if s["git"] else ", built-in store only (git unavailable)"))
    return 0


def cmd_diff(a) -> int:
    from . import revisions as rev
    book = _book(a)
    fmt = "html" if a.html or (a.output or "").endswith(".html") else "md"
    text = rev.diff_report(book, a.a, a.b, fmt, a.file)
    if a.output:
        Path(a.output).write_text(text, encoding="utf-8")
        print(f"wrote {a.output}")
    else:
        print(text)
    return 0


def cmd_restore(a) -> int:
    from . import revisions as rev
    book = _book(a)
    target, safety = rev.restore(book, a.rev, a.file)
    print(f"restored {a.file or 'whole project'} to r{target['id']}; safety snapshot r{safety['id']} (restore it to undo)")
    return 0


def cmd_check(a) -> int:
    from . import kdp
    target = Path(a.target)
    is_epub = target.suffix.lower() == ".epub"
    warnings: list[str] = []
    if is_epub:
        path = str(target)
    else:
        from .build import build_epub
        book = load_config(target, use_profile=not a.no_profile)  # target may be a project folder
        if a.store:
            from .stores import normalize
            book.store = normalize(a.store)
        tmp = tempfile.mkdtemp()
        r = build_epub(book, Path(tmp) / "check.epub", a.edition)
        path, warnings = str(r.path), r.warnings
    store = a.store or (None if is_epub else book.store)
    f = [kdp.Finding("warn", w) for w in warnings] + kdp.check_epub(path, store)
    if not is_epub:
        from .aidisclosure import kdp_guidance
        guidance = kdp_guidance(book.data.get("ai_disclosure") or {})
    else:
        guidance = []
    if a.epubcheck:
        f += kdp.run_epubcheck(path, required=True)
    if is_epub and not store:
        import zipfile
        store = kdp.epub_store(kdp._opf(zipfile.ZipFile(path))[1])
    print(kdp.report(f, store or "kdp"))
    if guidance and (store or "kdp") == "kdp":
        print("\nKDP AI disclosure guidance:\n" + "\n".join(f"  - {g}" for g in guidance))
    if any(x.level == "error" for x in f):
        return 1
    return 1 if a.strict and any(x.level == "warn" for x in f) else 0


def cmd_init(a) -> int:
    from .init import init_project
    root = init_project(a.folder, a.title, a.author)
    print(f"created book project in {root}")
    if not a.yes and not a.no_setup and sys.stdin.isatty():
        _setup_interactive(None)
    print(f"next: edit {root / 'book.yaml'}, add chapters to {root / 'chapters'}, then `seriousbooks build {root / 'book.yaml'}`")
    return 0


def _setup_interactive(a) -> int:
    from . import profile as pr
    data = pr.run_wizard(existing=pr.load_profile())
    print(f"saved {pr.save_profile(data)}")
    return 0


def cmd_setup(a) -> int:
    from . import profile as pr
    flags = {"legal_name": a.legal_name, "pen_name": a.pen_name, "license": a.license, "website": a.website, "newsletter": a.newsletter,
             "master": str(Path(a.master).expanduser().resolve()) if a.master else None}
    if a.yes or any(flags.values()) or a.social:
        p = pr.load_profile()
        p.update({k: v for k, v in flags.items() if v})
        if p.get("license") and p["license"] not in list(pr.LICENSES) + ["custom"]:
            raise ConfigError(f"license must be one of {', '.join(pr.LICENSES)} or custom")
        soc = dict(p.get("social") or {})
        for item in a.social or []:
            k, _, val = item.partition("=")
            if k not in pr.PLATFORMS or not val:
                raise ConfigError(f"--social needs platform=handle-or-url; platforms: {', '.join(pr.PLATFORMS)}")
            soc[k] = val
        if soc:
            p["social"] = soc
        p.setdefault("license", "all-rights-reserved")
        print(f"saved {pr.save_profile(p)}")
        return 0
    return _setup_interactive(a)


def cmd_cover_generate(a) -> int:
    from . import cover as cv
    book = _book(a)
    mode = "grok" if a.grok else "template"
    if mode == "grok" and not cv.has_xai_key():
        print(cv.NO_KEY_MSG)
        return 3
    count = a.count if a.count is not None else (3 if mode == "grok" else 1)
    r = cv.generate_covers(
        book, mode=mode, preset=a.template or "classic", palette=a.palette, font_id=a.font,
        art_path=a.art, prompt=a.prompt, count=count, pages=a.pages, paper=a.paper,
        use=getattr(a, "use_cover", False),
    )
    if r["pages_src"].startswith("estimate"):
        print(f"note: spine uses {r['pages']} pages ({r['pages_src']})")
    for i, opt in enumerate(r["options"], 1):
        print(f"option {i}: {opt['ebook']['path']}")
        print(f"          {opt['wrap']['path']}")
        print(f"          {opt['audiobook']['path']}")
    if r.get("used"):
        print(f"now using {r['used']['rel']} as the book cover (previous cover file kept)")
        if r.get("ai_disclosure"):
            print("note: ai_disclosure now includes cover_art. KDP asks you to disclose AI-generated cover art when you publish.")
    return 0


def cmd_cover(a) -> int:
    if getattr(a, "target", None) == "generate" or getattr(a, "cover_cmd", None) == "generate":
        if not getattr(a, "config", None):
            from .config import ConfigError
            raise ConfigError("cover generate needs a project folder or path to book.yaml")
        return cmd_cover_generate(a)
    if getattr(a, "target", None) and not getattr(a, "config", None):
        a.config = a.target
    if getattr(a, "fit_kdp", False):
        from . import cover as cv
        book = _book(a)
        r = cv.fit_kdp_cover(book, use=getattr(a, "use_cover", False))
        print(f"wrote {r['rel']} ({r['width']} x {r['height']} px)")
        if r.get("used"):
            print(f"now using {r['rel']} as the book cover (previous cover file kept)")
        else:
            print("The original cover was not changed. Pass --use to set this as the book cover, or pick it on the Cover page.")
        return 0
    from . import cover as cv, versioning as v
    from PIL import Image
    book = _book(a)
    art = Image.open(a.art) if a.art else None
    wrap_art, wrap_art_note = art, ""
    if art is None and not a.no_art and a.kind in ("wrap", "both") and (src := cv.default_art(book)):
        wrap_art = Image.open(src).copy()  # read before an ebook cover can overwrite the file
        wrap_art_note = f"wrap cover uses your front cover art ({src.name}); pass --no-art for a typographic wrap, or --art FILE for other art"
    if a.grok_art:
        print("Generating cover art with xAI (this is billed by xAI)...")
        art = cv.generate_art(book)
    theme = a.theme or str((book.data.get("cover_theme")) or "midnight")
    if a.kind in ("ebook", "both"):
        out = cv.with_extension(Path(a.output), ".jpg") if a.output and a.kind != "wrap" else book.base / "cover" / "cover.jpg"
        print(f"wrote {cv.make_ebook_cover(book, out, theme, art)}")
    if a.kind in ("wrap", "both"):
        pr = book.data.get("print") or {}
        pages = a.pages or pr.get("pages") or v.get_state(book).get("print_pages")
        if not pages:
            raise ConfigError("wrap cover needs a page count: build the print PDF first (`build --print`), or pass --pages N")
        wrap_png = cv.with_extension(Path(a.output), ".png") if a.output and a.kind == "wrap" else book.base / "cover" / "wrap.png"
        if wrap_art_note:
            print(wrap_art_note)
        info = cv.make_wrap_cover(book, wrap_png, int(pages), None, a.paper or pr.get("paper") or "white", theme, wrap_art)
        print(f"wrote {info['png']} and {info['pdf']}  (spine {info['spine_in']:.4f} in, "
              f"{info['width_in']:.3f} x {info['height_in']:.3f} in, spine text: {'yes' if info['spine_text'] else 'no (under 79 pages)'})")
    return 0


def cmd_backup(a) -> int:
    from .backup import make_backup
    print(f"wrote {make_backup(_book(a), a.keep)}")
    return 0


def cmd_export(a) -> int:
    from .backup import export, make_backup
    book = _book(a)
    files = []
    if a.what in ("backup", "both"):
        files.append(make_backup(book, a.keep))
    if a.what in ("epub", "both"):
        found = sorted((book.base / "output").glob("*.epub"), key=lambda p: p.stat().st_mtime)
        if not found:
            raise ConfigError("no EPUB in output/; run build first")
        files.append(found[-1])
    for line in export(book, a.to, files, a.remote or ""):
        print("uploaded", line)
    return 0


def cmd_review(a) -> int:
    from . import review as rv
    book = _book(a)
    cfgc = (book.data.get("review") or {}).get("checks") or {}
    if a.only:
        checks = set(a.only.split(","))
    else:
        checks = {c for c in rv.LOCAL if cfgc.get(c, True)} | ({c for c in rv.GROK if cfgc.get(c, False)} if not a.grok else set(rv.GROK))
    if a.skip:
        checks -= set(a.skip.split(","))
    bad = checks - set(rv.ALL)
    if bad:
        raise ConfigError(f"unknown check(s): {', '.join(sorted(bad))}. Valid: {', '.join(rv.ALL)}")
    text, notes = rv.run_review(book, checks, model=a.model, fresh=getattr(a, 'fresh', False))
    out = Path(a.output or book.base / "output" / "review-report.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    for n in notes:
        print("note:", n.splitlines()[0])
    return 0


def cmd_import(a) -> int:
    from .config import find_config
    from .importers import import_manuscript
    target = Path(a.project).expanduser()
    if target.is_file():
        target = target.parent
    cfg = find_config(target) if target.is_dir() else None
    dest = Path(a.chapters_dir) if a.chapters_dir else (load_config(cfg, use_profile=False).chapters_dir if cfg else target / "chapters")
    r = import_manuscript(a.source, dest, split=not a.no_split)
    print(f"imported {len(r['files'])} chapter(s), {r['words']:,} words, from {r['kind']} into {dest}")
    for f in r["files"]:
        print(f"  {f.name}")
    for n in r["notes"]:
        print(f"note: {n}")
    if not cfg:
        print(f"tip: run `seriousbooks init {target}` (or the GUI New book wizard) to add a book.yaml")
    return 0


def cmd_box_png(a) -> int:
    from . import png as pg
    book = _book(a)
    if a.list:
        for b in pg.chapter_blocks(book, a.chapter):
            print(f"  {b['n']}. {b['label']}" + (f": {b['title']}" if b["title"] else "") + f"  ({b['group']})")
        return 0
    files = pg.export(book, a.chapter, a.box, Path(a.output) if a.output else None, a.width, a.background)
    for f in files:
        print(f"wrote {f}")
    return 0


def cmd_codex(a) -> int:
    from . import codex as cx
    book = _book(a)
    if a.ignore:
        cx.ignore_name(book, a.ignore)
        print(f"ignoring {a.ignore!r} (saved in {cx.CODEX_FILE})")
    if a.merge:
        cx.merge_into(book, a.merge[0], a.merge[1])
        print(f"{a.merge[0]!r} is now counted with {a.merge[1]!r}")
    if a.event:
        ch, _, title = a.event.partition(":")
        if not ch.strip().isdigit() or not title.strip():
            raise ConfigError("--event wants CHAPTER:Title, for example --event \"3:The lamp goes out\"")
        cx.add_event(book, int(ch), title.strip())
        print(f"added an event to chapter {int(ch)}")
    if a.import_bible:
        n = cx.import_bible(book)
        print(f"imported {n} new character/place entr{'y' if n == 1 else 'ies'} from the series bible and dramatis personae")
    data = cx.scan(book, a.min)
    if a.export:
        for f in cx.write_exports(book, data=data):
            print(f"wrote {f}")
    rows = cx.search(data, a.query or "", a.type or "")
    if a.query and len(rows) == 1:
        m = cx.mentions(book, rows[0]["name"])
        e = m["entry"]
        print(f"{e['name']} ({e['type']})" + (f", also {', '.join(e['aliases'])}" if e["aliases"] else "") + f": {e['count']} mentions in {e['spread']} chapter(s)")
        if e["notes"]:
            print(f"  {e['notes']}")
        for c in m["mentions"]:
            print(f"  chapter {c['index']}, {c['title']} ({c['count']}x)")
            for sn in c["snippets"]:
                print(f"      {sn}")
        return 0
    if not rows:
        print("No names found." if not a.query else f"Nothing in the codex matches {a.query!r}.")
        return 0
    print(f"{'Name':28} {'Type':10} {'Mentions':>8} {'Chapters':>8}  First-Last")
    for e in rows:
        print(f"{e['name'][:28]:28} {e['type']:10} {e['count']:>8} {e['spread']:>8}  {e['first']}-{e['last']}")
    print(f"\n{len(rows)} of {len(data['entries'])} entries. Fix mistakes in {cx.CODEX_FILE} (see the README).")
    return 0


def cmd_writing(a) -> int:
    from . import writing as wr
    book = _book(a)
    if a.fine:
        wr.mark_fine(book, a.fine)
        print(f"marked as fine (saved in {wr.IGNORE_FILE})")
    if a.ignore_word:
        kind, _, word = a.ignore_word.partition(":")
        wr.ignore_word(book, kind, word)
        print(f"ignoring {kind} {word!r} everywhere (saved in {wr.IGNORE_FILE})")
    data = wr.check_book(book)
    kinds = [k for k in (a.kind or "").split(",") if k] or list(wr.KINDS)
    bad = [k for k in kinds if k not in wr.KINDS]
    if bad:
        raise ConfigError(f"unknown kind {bad[0]!r}; choose from {', '.join(wr.KINDS)}")
    shown = 0
    for ch in data["chapters"]:
        if a.chapter and ch["index"] != a.chapter:
            continue
        rows = [i for i in ch["issues"] if i["kind"] in kinds]
        if not rows:
            continue
        print(f"\nChapter {ch['index']}: {ch['title']}  ({ch['words']:,} words)")
        for i in rows:
            shown += 1
            print(f"  [{i['kind']}] {i['label']}" + (f"\n        {i['detail']}" if i["detail"] else ""))
            if not a.summary:
                for ex in i["examples"][:2 if a.all else 1]:
                    print(f"        {ex['snippet']}")
                print(f"        (to ignore: --fine '{i['id']}')")
    print("\nTotals: " + ", ".join(f"{wr.KINDS[k].lower()} {n}" for k, n in data["totals"].items())
          + (f"; {data['hidden']} marked as fine" if data["hidden"] else ""))
    if not shown:
        print("Nothing to flag with the current limits.")
    return 0


def cmd_tracker(a) -> int:
    from . import tracker as tr
    book = _book(a)
    if a.fine:
        tr.mark_fine(book, a.fine)
        print(f"marked as fine (saved in {tr.TRACKER_FILE})")
    data = tr.analyze(book)
    if not data["characters"]:
        print("No LitRPG stat, skill or item boxes found. Write them as ```stats Name ... ``` blocks (see the README).")
        return 0
    chs = [c["index"] for c in data["chapters"]]
    for ch in data["characters"]:
        if a.character and a.character.lower() not in ch["name"].lower():
            continue
        print(f"\n{ch['name']}")
        if not a.warnings:
            if ch["stats"]:
                print("  " + f"{'':16}" + "".join(f"{('ch ' + str(i)):>9}" for i in chs))
            for s in ch["stats"]:
                row, last = [], None
                for i in chs:
                    cell = s["cells"].get(str(i))
                    if cell and cell["value"] is not None:
                        last = cell["value"]
                        d = f" ({cell['delta']:+g})" if cell.get("delta") else ""
                        row.append(f"{last:g}{d}".rjust(9) + ("!" if cell.get("warn") else ""))
                    elif cell and cell.get("delta"):
                        row.append(f"{cell['delta']:+g} (?)".rjust(9))
                    else:
                        row.append((f"{last:g}" if last is not None else "").rjust(9))
                print("  " + f"{s['stat'][:15]:16}" + "".join(r.ljust(9) if r.endswith("!") else r for r in row))
            if ch["skills"]:
                print("  Skills: " + ", ".join(f"{s['name']} (ch {s['gained']})" for s in ch["skills"]))
            if ch["items"]:
                print("  Items: " + ", ".join(f"{s['name']} x{s['qty']}" for s in ch["items"]))
    live = [w for w in data["warnings"] if not w["fine"]]
    print(f"\n{len(live)} warning(s)" + (f", {len(data['warnings']) - len(live)} marked as fine" if len(live) != len(data["warnings"]) else "")
          + f"; {data['boxes']} box(es) read" + (f", {data['skipped']} skipped (track=off)" if data["skipped"] else ""))
    for w in live:
        if a.character and a.character.lower() not in w["character"].lower():
            continue
        print(f"  chapter {w['chapter']} [{w['character']}] {w['text']}\n      id: {w['id']}   box line: {w['find']}")
    return 0


def cmd_rrstats(a) -> int:
    from . import rrstats as rs
    book = _book(a)
    if a.import_csv:
        n = rs.import_csv(book, Path(a.import_csv).read_text(encoding="utf-8-sig"))
        print(f"imported {n} row(s) into {rs.STATS_FILE}")
    if a.export:
        print(f"wrote {rs.export_csv(book)}")
    vals = {k: getattr(a, k) for k in rs.FIELDS if getattr(a, k) is not None}
    if a.paste_file:
        vals = {**rs.parse_pasted(Path(a.paste_file).read_text(encoding="utf-8")), **vals}
    if vals:
        r = rs.add(book, a.date or rs.datetime.date.today().isoformat(), vals, a.note or "")
        print(f"saved {r['date']}: " + ", ".join(f"{k.replace('_', ' ')} {r[k]}" for k in rs.FIELDS if r[k] is not None))
    s = rs.summary(book)
    if not s["rows"]:
        print("No numbers yet. Add some with, for example: seriousbooks rrstats book.yaml --views 1234 --followers 56")
        return 0
    last = s["latest"]
    print(f"\nLatest entry {last['date']} ({len(s['rows'])} entries in {rs.STATS_FILE})")
    for k, (label, _t) in rs.FIELDS.items():
        if last[k] is None:
            continue
        ch = s["changes"][k]
        extra = ""
        if ch:
            extra = f"   {ch['delta']:+g} since {ch['since']}" + (f" ({ch['percent']:+.1f}%)" if ch["percent"] is not None else "")
        print(f"  {label:15} {last[k]:>10,}{extra}")
    return 0


def cmd_goals(a) -> int:
    from . import goals as gl
    book = _book(a)
    if a.daily is not None or a.weekly is not None:
        from .gui import read_settings, write_settings
        data = read_settings(book.base)
        cur = data.get("word_goals") if isinstance(data.get("word_goals"), dict) else {}
        for k, v in (("daily", a.daily), ("weekly", a.weekly)):
            if v is not None:
                if v < 0:
                    raise ConfigError("A goal cannot be negative.")
                if v == 0:
                    cur.pop(k, None)
                else:
                    cur[k] = v
        if cur:
            data["word_goals"] = cur
        else:
            data.pop("word_goals", None)
        write_settings(book.base, data)
        book = _book(a)
    gl.snapshot(book, "cli")
    s = gl.summary(book)
    g = s["goals"]
    print(f"Today ({s['today']}): {s['today_words']:,} new words" + (f" of a {g['daily']:,} goal" if g["daily"] else " (no daily goal set)"))
    print(f"This week (from Monday {s['week_start']}): {s['week_words']:,} new words" + (f" of a {g['weekly']:,} goal" if g["weekly"] else ""))
    if g["daily"]:
        print(f"Streak: {s['streak']} day(s)  (best {s['best_streak']})")
    print(f"Book total: {s['total_words']:,} words. Tracking since {s['tracking_since'] or 'now'}.")
    return 0


def cmd_grok(a) -> int:
    from .grok import run_task
    print(f"wrote {run_task(_book(a), a.task, a.output, a.model)}  (review it, nothing was applied)")
    return 0


def cmd_social(a) -> int:
    from .social import make_social
    book = _book(a)
    r = make_social(book, Path(a.output) if a.output else book.base / "output" / "social", a.theme or "midnight",
                    a.platforms.split(",") if a.platforms else None, not a.no_grok, model=a.model)
    if r["note"]:
        print("note:", r["note"])
    print(f"wrote {r['posts']} and {len(r['images'])} images ({r['source']}). Nothing was posted.")
    return 0


def cmd_serial(a) -> int:
    from . import serial as sr
    book = _book(a)
    out = Path(a.output) if a.output else book.base / "output" / "serial"
    if a.action == "export":
        plats = a.platform.split(",") if a.platform else list((sr.cfg(book).get("platforms") or {})) or list(sr.PLATFORMS)
        for p in plats:
            files = sr.export_platform(book, p, out, a.chapters, a.format)
            print(f"{p}: {len(files)} file(s) in {out / p}  [{sr.PLATFORMS[p]['scheduler']}]")
    elif a.action == "schedule":
        r = sr.write_schedule(book, out)
        print(f"wrote {r['md']} and {r['ics']}")
        for w in r["plan"]["warnings"]:
            print("WARNING:", w)
    else:
        for k, s in sr.PLATFORMS.items():
            print(f"{k:12} {s['name']:14} format={s['fmt']:5} {s['scheduler']}")
    return 0


def cmd_print(a) -> int:
    from .print import build_print_pdf
    from . import versioning as v
    book = _book(a)
    r = build_print_pdf(book, Path(a.output) if a.output else None, a.edition)
    v.set_state(book, print_pages=r["pages"])
    print(f"wrote {r['path']} ({r['pages']} pages, gutter {r['gutter_in']} in)")
    for w in r["warnings"]:
        print("warning:", w)
    return 0


def cmd_status(a) -> int:
    import json
    from .status import project_status
    book = _book(a)
    _master_notice(book)
    s = project_status(book, a.epubcheck)
    if a.json:
        print(json.dumps(s, indent=2))
    else:
        lb = s["last_build"]
        print(f"{s['title']} by {s['author']}: v{s['version'] or '-'} build {s['build']}, {s['word_count']:,} words, {len(s['chapters'])} chapters")
        print("last build:", f"{lb['file']} KDP {lb['kdp']['status']}" if lb else "none")
        print("last backup:", s["last_backup"]["time"] if s["last_backup"] else "none", "| revisions:", s["revisions"]["count"])
    return 0


def cmd_library(a) -> int:
    import json
    from . import library as lib, master as mst
    root = Path(a.root).expanduser()
    also = None
    if a.also_by:
        also = lib.load_also_by_file(Path(a.also_by))
    else:
        also = mst.load_also_by(mst.find_master(root.resolve())) or None  # defaults to the master also-by.yaml
    result = lib.scan(root, also, epubcheck=a.epubcheck, exclude=getattr(a, "exclude", None) or [])
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        print(lib.render_text(result))
    return 0


def cmd_master(a) -> int:
    from . import master as mst, profile as pr
    if a.action == "init":
        if a.path:
            dest = Path(a.path).expanduser()
            made = mst.init_master(dest, pr.load_profile())
        else:
            dest, made = mst.ensure_default_master()
        print(f"master folder ready: {dest}")
        for m in made:
            try:
                print("  created", m.relative_to(dest))
            except ValueError:
                print("  created", m)
        if not made:
            print("  nothing to create; every starter file already exists")
        if a.path:
            print("next: edit the files, then point a book at it: `seriousbooks master link <book> " + str(dest) + "`")
        else:
            print("this folder is the default master in your setup profile; every book inherits it unless it sets master: or master: false")
        return 0
    if a.action == "link":
        if not a.path or not a.master_path:
            raise ConfigError("usage: seriousbooks master link <book folder or book.yaml> <master folder>")
        print(f"added master to {mst.link_book(a.path, a.master_path)}")
        return 0
    book = load_config(a.path or ".")
    if a.action == "show":
        if a.json:
            import json
            print(json.dumps(mst.effective_report(book), indent=2, default=str))
        else:
            print(mst.show_text(book))
        return 0
    raise ConfigError(f"unknown master action {a.action}")


def cmd_gui(a) -> int:
    from .gui import serve
    serve(a.port, not a.no_browser, a.project)
    return 0


def cmd_log(a) -> int:
    """Show or open the diagnostic log at <toolkit home>/logs/seriousbooks.log."""
    from . import diaglog
    from .grok import safe_print
    if a.open_log:
        r = diaglog.open_log()
        safe_print(("opened " if r["opened"] else "log file: ") + r["path"])
    text = diaglog.read_tail(a.tail)
    if not text:
        if not a.open_log:
            safe_print(f"No log yet. It will be created at {diaglog.log_path()}")
        return 0
    # Always print the tail unless the user only asked to open the file and left --tail at default?
    # `log` and `log --tail N` print; `log --open` also prints the tail so they can see it.
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def cmd_bump(a) -> int:
    from .versioning import bump
    print(f"version is now {bump(a.config, a.level)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    from .winenv import load_user_env
    load_user_env()
    ap = argparse.ArgumentParser(prog="seriousbooks", description="Build KDP-ready EPUB3 (and print PDF, covers, launch kit) from a folder of chapters.")
    ap.add_argument("--version", action="version", version=f"SeriousBooks Toolkit {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help, config=True):
        p = sub.add_parser(name, help=help)
        if config:
            p.add_argument("config", help="project folder or path to book.yaml")
            p.add_argument("--no-profile", action="store_true", help="ignore the saved author profile")
        p.set_defaults(fn=fn)
        return p
    p = add("build", cmd_build, "build the EPUB (and print PDF with --print)")
    p.add_argument("-o", "--output")
    p.add_argument("--edition", choices=["reader", "author"], default="reader", help="author edition includes reference/ sections")
    p.add_argument("--print", action="store_true", help="also build the paperback interior PDF")
    p.add_argument("--no-check", action="store_true", help="skip the KDP report")
    p.add_argument("--no-version", action="store_true", help="do not bump the build number or version the filename")
    p.add_argument("--git-tag", action="store_true", help="tag the revision in the book's local git repo")
    p.add_argument("--no-snapshot", action="store_true", help="do not record a revision for this build")
    p.add_argument("--store", help="store preset for this build: kdp (default), apple, kobo, google, d2d, generic")
    p.add_argument("--arc", action="store_true", help="Advance Reader Copy: 'not for sale' notice page, own file name, no version bump")
    p.add_argument("--reviewer", action="append", metavar="NAME", help="ARC: reviewer name for the notice and file name (repeat or comma-separate for one copy each)")
    p.add_argument("--watermark", action="store_true", help="ARC: add an 'Advance Reader Copy for NAME, not for sale' line to every chapter")
    p = sub.add_parser("check", help="KDP compliance report for an .epub or a config"); p.set_defaults(fn=cmd_check)
    p.add_argument("target", help="project folder, book.yaml or .epub")
    p.add_argument("--epubcheck", action="store_true", help="also run epubcheck; exits 1 if epubcheck is not installed")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too, not only errors")
    p.add_argument("--store", help="check against this store preset (default: book.yaml store:, or what the EPUB records)")
    p.add_argument("--edition", default="reader"); p.add_argument("--no-profile", action="store_true")
    p = sub.add_parser("init", help="scaffold a book project"); p.set_defaults(fn=cmd_init)
    p.add_argument("folder"); p.add_argument("--title", default="My Book"); p.add_argument("--author", default="Author Name")
    p.add_argument("--yes", action="store_true", help="no questions"); p.add_argument("--no-setup", action="store_true")
    p = sub.add_parser("setup", help="author profile wizard (name, license, links)"); p.set_defaults(fn=cmd_setup)
    p.add_argument("--yes", action="store_true", help="no questions; apply flags and defaults")
    for f in ("legal-name", "pen-name", "license", "website", "newsletter", "master"):
        p.add_argument(f"--{f}")
    p.add_argument("--social", action="append", metavar="PLATFORM=HANDLE")
    p = add("cover", cmd_cover, "generate eBook cover and/or paperback wrap, or typographic / Grok covers", config=False)
    p.add_argument("target", help="project folder or book.yaml, or 'generate' followed by the project")
    p.add_argument("config", nargs="?", help="project folder or book.yaml (when the first argument is generate)")
    p.add_argument("--no-profile", action="store_true", help="ignore the saved author profile")
    p.add_argument("--kind", choices=["ebook", "wrap", "both"], default="ebook")
    p.add_argument("--theme"); p.add_argument("--art", help="image file to use as cover art (or a background for generate)")
    p.add_argument("-o", "--output", help="output path (.jpg added for the eBook cover, .png for the wrap, if you give no extension)")
    p.add_argument("--no-art", action="store_true", help="wrap: do not reuse the book's front cover file as art")
    p.add_argument("--grok-art", action="store_true", help="generate art with the xAI images API (paid, needs XAI_API_KEY)")
    p.add_argument("--pages", type=int); p.add_argument("--paper", choices=["white", "cream", "color", "standard_color"])
    p.add_argument("--template", help="generate: typographic preset (minimal, bold, classic, sci-fi)")
    p.add_argument("--grok", action="store_true", help="generate: ask Grok for cover art (paid, needs XAI_API_KEY)")
    p.add_argument("--prompt", help="generate: image prompt (default is built from the book's description and genre)")
    p.add_argument("--count", type=int, help="generate: how many options (Grok default 3, template default 1)")
    p.add_argument("--palette", help="generate: colour palette (midnight, ember, forest, paper, noir, scifi, ivory, slate)")
    p.add_argument("--font", help="generate: bundled font id (eb-garamond, libre-baskerville, merriweather, source-sans-3, crimson-pro)")
    p.add_argument("--use", action="store_true", dest="use_cover", help="generate or --fit-kdp: set the new file as the book cover (keeps the old file)")
    p.add_argument("--fit-kdp", action="store_true", help="make a taller 1.6-ratio JPEG from the current cover (original file is kept)")
    p = add("backup", cmd_backup, "timestamped zip of the project in backups/"); p.add_argument("--keep", type=int)
    p = add("export", cmd_export, "upload a backup/EPUB to dropbox, gdrive or rclone")
    p.add_argument("--to", required=True, choices=["dropbox", "gdrive", "rclone"]); p.add_argument("--what", default="backup", choices=["backup", "epub", "both"])
    p.add_argument("--remote"); p.add_argument("--keep", type=int)
    p = add("review", cmd_review, "draft-check report (repeats, phrases, AI-isms; Grok: timeline, plot)")
    p.add_argument("--only"); p.add_argument("--skip"); p.add_argument("--grok", action="store_true", help="include the Grok checks")
    p.add_argument("--fresh", action="store_true", help="ignore saved chapter summaries and ask Grok again")
    p.add_argument("--model"); p.add_argument("-o", "--output")
    p = sub.add_parser("import", help="import chapters from a Google Docs export (.docx/.html/.zip/.md/.txt/.rtf) or a Scrivener .scriv project")
    p.set_defaults(fn=cmd_import)
    p.add_argument("source", help="the exported file, or the .scriv project folder")
    p.add_argument("project", help="book folder (chapters go into its chapters folder)")
    p.add_argument("--chapters-dir", help="write chapter files here instead")
    p.add_argument("--no-split", action="store_true", help="keep everything in one chapter (do not split at Heading 1 / Chapter lines)")
    p = add("grok", cmd_grok, "Grok drafts: listing copy, blurb, chapter summaries/synopsis, series bible (xAI API)")
    p.add_argument("--task", default="listing", choices=["listing", "blurb", "synopsis", "bible"],
                   help="listing (default: description, keywords, tagline, characters), blurb (back cover), "
                        "synopsis (chapter summaries + synopses), bible (characters, places, terms, timeline)")
    p.add_argument("-o", "--output", help="default: grok-suggestions.md for listing, output/grok-TASK.md otherwise")
    p.add_argument("--model")
    p = add("codex", cmd_codex, "searchable list of characters, places and names in your chapters (offline, no AI)")
    p.add_argument("query", nargs="?", help="a name to look up; one match shows every chapter it appears in")
    p.add_argument("--type", choices=["character", "place", "thing", "other"]); p.add_argument("--min", type=int, default=2, help="fewest mentions to list (default 2)")
    p.add_argument("--export", action="store_true", help="write output/codex.md and output/codex.csv")
    p.add_argument("--import-bible", action="store_true", help="add characters and places from the Grok series bible and dramatis_personae")
    p.add_argument("--ignore", metavar="NAME", help="stop listing a word that is not a name"); p.add_argument("--merge", nargs=2, metavar=("SPELLING", "NAME"), help="count one spelling with another entry")
    p.add_argument("--event", metavar="CHAPTER:TITLE", help="add a timeline event")
    p = add("writing", cmd_writing, "offline writing checks: repeated words, -ly adverbs, filler words, long sentences, repeated openers, dialogue tags")
    p.add_argument("--chapter", type=int, help="only this chapter number")
    p.add_argument("--kind", help="comma list of: repeat, ly, filler, long, opener, tags")
    p.add_argument("--summary", action="store_true", help="no snippets, just the headlines")
    p.add_argument("--all", action="store_true", help="show two snippets per item instead of one")
    p.add_argument("--fine", metavar="ID", help="mark one item as fine (its id is printed under it)")
    p.add_argument("--ignore-word", metavar="KIND:WORD", help="never flag a word, e.g. filler:suddenly or repeat:lamp")
    p = add("goals", cmd_goals, "word-count goals and streak: new words today and this week")
    p.add_argument("--daily", type=int, help="set the daily goal (0 removes it)")
    p.add_argument("--weekly", type=int, help="set the weekly goal (0 removes it)")
    p = add("rrstats", cmd_rrstats, "log your Royal Road numbers (typed or pasted by you; nothing is fetched) and see the change since last time")
    p.add_argument("--date", help="year-month-day (default today)")
    for name, label in (("views", "total views"), ("average-views", "average views"), ("followers", "followers"), ("favorites", "favorites"),
                        ("ratings", "number of ratings"), ("pages", "pages"), ("score", "overall score out of 5")):
        p.add_argument("--" + name, dest=name.replace("-", "_"), metavar="N", help=label)
    p.add_argument("--note", help="a note for this entry")
    p.add_argument("--paste-file", metavar="FILE", help="a text file with the statistics panel copied from Royal Road")
    p.add_argument("--import-csv", metavar="FILE", help="merge a CSV with Date and number columns")
    p.add_argument("--export", action="store_true", help="write output/royalroad-stats.csv")
    p = add("tracker", cmd_tracker, "follow LitRPG stats, levels, skills and inventory chapter by chapter and flag what does not add up")
    p.add_argument("--character", help="only this character (part of the name is enough)")
    p.add_argument("--warnings", action="store_true", help="only the warnings, not the tables")
    p.add_argument("--fine", metavar="ID", help="mark one warning as fine (its id is printed under it)")
    p = add("box-png", cmd_box_png, "save a LitRPG box or story block from a chapter as a picture (PNG) for social posts")
    p.add_argument("--chapter", type=int, default=1, help="chapter number (default 1)")
    p.add_argument("--box", type=int, help="which box in the chapter (1, 2, ...); default all. Use --list to see them")
    p.add_argument("--list", action="store_true", help="list the boxes in the chapter and stop")
    p.add_argument("--width", type=int, default=1080, help="picture width in pixels (default 1080)")
    p.add_argument("--background", choices=["dark", "light", "transparent"], default="dark")
    p.add_argument("-o", "--output", help="folder for the pictures (default output/pictures)")
    p = add("social", cmd_social, "launch post copy, graphics and script ideas (never posts)")
    p.add_argument("--theme"); p.add_argument("--platforms"); p.add_argument("--no-grok", action="store_true"); p.add_argument("--model"); p.add_argument("-o", "--output")
    p = sub.add_parser("serial", help="web-serial exports, release schedule, .ics"); p.set_defaults(fn=cmd_serial)
    p.add_argument("action", choices=["export", "schedule", "platforms"]); p.add_argument("config", help="project folder or path to book.yaml"); p.add_argument("--no-profile", action="store_true")
    p.add_argument("--platform"); p.add_argument("--chapters"); p.add_argument("--format", choices=["html", "txt", "md"]); p.add_argument("-o", "--output")
    p = add("print", cmd_print, "build only the paperback interior PDF"); p.add_argument("-o", "--output"); p.add_argument("--edition", default="reader")
    p = add("history", cmd_history, "revision history with word counts")
    p = add("snapshot", cmd_snapshot, "record a revision now"); p.add_argument("-m", "--message")
    p = add("diff", cmd_diff, "chapter/word/line diff between revisions (r3, prev, head, working)")
    p.add_argument("a", nargs="?", default="prev"); p.add_argument("b", nargs="?", default="working"); p.add_argument("--file"); p.add_argument("--html", action="store_true"); p.add_argument("-o", "--output")
    p = add("restore", cmd_restore, "restore a file or the whole project (safety snapshot first)")
    p.add_argument("rev"); p.add_argument("--file", help="only this file (path or unique part of it)")
    p = add("status", cmd_status, "project summary (use --json for dashboards)"); p.add_argument("--json", action="store_true"); p.add_argument("--epubcheck", action="store_true")
    p = sub.add_parser("library", help="every toolkit project under a folder: status, words, builds, checks (use --json)"); p.set_defaults(fn=cmd_library)
    p.add_argument("root"); p.add_argument("--json", action="store_true")
    p.add_argument("--also-by", metavar="FILE", help="YAML/JSON list of titles (with series) to list even if not a project yet; default: the master also-by.yaml")
    p.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                   help="skip folders matching this glob (repeatable; e.g. --exclude toolkit-test). A .seriousbooks-ignore file in a folder also skips it")
    p.add_argument("--epubcheck", action="store_true", help="also run epubcheck on each last build (slow: one Java start per book)")
    p = sub.add_parser("master", help="shared master folder: init, link a book, show the merged values"); p.set_defaults(fn=cmd_master)
    p.add_argument("action", choices=["init", "show", "link"])
    p.add_argument("path", nargs="?", help="init: new master folder (default: <home>/_master); show/link: the book folder or book.yaml")
    p.add_argument("master_path", nargs="?", help="link: the master folder")
    p.add_argument("--json", action="store_true"); p.add_argument("--no-profile", action="store_true")
    p = sub.add_parser("gui", help="local browser GUI on 127.0.0.1"); p.set_defaults(fn=cmd_gui)
    p.add_argument("project", nargs="?"); p.add_argument("--port", type=int, default=0, help="0 = pick a free port"); p.add_argument("--no-browser", action="store_true")
    p = sub.add_parser("log", help="show or open the diagnostic log")
    p.set_defaults(fn=cmd_log)
    p.add_argument("--tail", type=int, default=40, metavar="N", help="print the last N lines (default 40)")
    p.add_argument("--open", action="store_true", dest="open_log", help="open the log file in your default app")
    p = sub.add_parser("bump", help="bump version in book.yaml"); p.set_defaults(fn=cmd_bump)
    p.add_argument("level", choices=["major", "minor", "patch"]); p.add_argument("config", help="project folder or path to book.yaml")
    a = ap.parse_args(argv)
    from . import diaglog
    cmd_argv = list(argv if argv is not None else sys.argv[1:])
    try:
        diaglog.info("cli: %s", " ".join(cmd_argv))
    except Exception:
        pass
    t0 = time.monotonic()
    try:
        code = a.fn(a)
        try:
            diaglog.info("cli finish: exit %s duration=%.1fs", code, time.monotonic() - t0)
        except Exception:
            pass
        return code
    except (ConfigError, FileNotFoundError, FileExistsError) as e:
        print(f"error: {e}", file=sys.stderr)
        try:
            diaglog.exception("cli error", exc=e)
        except Exception:
            pass
        return 2
    except Exception as e:  # GrokError and network errors print cleanly
        from .grok import GrokError, explain_error, safe_print
        try:
            diaglog.exception("cli error", exc=e)
        except Exception:
            pass
        if isinstance(e, GrokError):
            safe_print(f"grok: {explain_error(e)}", file=sys.stderr)
            return 3
        raise
