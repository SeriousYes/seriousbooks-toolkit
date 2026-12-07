"""A log of your Royal Road numbers over time (typed in or pasted by you; nothing is fetched from the site).

Open your fiction's page on Royal Road, copy the statistics panel (or just type the numbers), and add them here with a
date. The toolkit keeps them in ``royalroad-stats.csv`` next to ``book.yaml`` (one row per date; you can open it in a
spreadsheet), draws charts over time and shows what changed since the previous entry. It never signs in to Royal Road and
never contacts it.
"""
from __future__ import annotations

import csv
import datetime
import io
import re
from pathlib import Path

from .config import Book, ConfigError

STATS_FILE = "royalroad-stats.csv"
# column -> (label shown, kind). Whole numbers except score, which is a rating out of 5.
FIELDS = {
    "views": ("Total views", int),
    "average_views": ("Average views", int),
    "followers": ("Followers", int),
    "favorites": ("Favorites", int),
    "ratings": ("Ratings", int),
    "pages": ("Pages", int),
    "score": ("Overall score", float),
}
# words people use for each column when they paste or import
LABELS = {
    "views": ["total views", "views"],
    "average_views": ["average views", "avg views", "avg. views", "average"],
    "followers": ["followers", "follows"],
    "favorites": ["favorites", "favourites", "favorite", "favs"],
    "ratings": ["ratings", "number of ratings", "rating count"],
    "pages": ["pages", "page count"],
    "score": ["overall score", "score", "rating", "average rating"],
}
COLUMNS = ["date"] + list(FIELDS) + ["note"]


def parse_date(text: str) -> str:
    t = (text or "").strip()
    if not t:
        raise ConfigError("Add a date, for example 2026-12-07.")
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d %B %Y", "%B %d, %Y", "%b %d, %Y", "%d %b %Y", "%Y%m%d"):
        try:
            return datetime.datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            continue
    raise ConfigError(f"I could not read the date {text!r}. Use year-month-day, like 2026-12-07.")


def _number(v, kind):
    if v is None or str(v).strip() == "":
        return None
    s = str(v).strip().replace(",", "").replace("\u202f", "").replace(" ", "")
    mult = 1
    if s[-1:].lower() == "k":
        mult, s = 1000, s[:-1]
    elif s[-1:].lower() == "m":
        mult, s = 1000000, s[:-1]
    try:
        n = float(s) * mult
    except ValueError as e:
        raise ConfigError(f"{v!r} is not a number.") from e
    if n < 0:
        raise ConfigError("Numbers cannot be negative.")
    if kind is float:
        if n > 5:
            raise ConfigError("The overall score is out of 5, for example 4.6.")
        return round(n, 2)
    return int(round(n))


def _path(book: Book) -> Path:
    return book.base / STATS_FILE


def load(book: Book) -> list[dict]:
    p = _path(book)
    if not p.is_file():
        return []
    rows = []
    for r in csv.DictReader(io.StringIO(p.read_text(encoding="utf-8-sig"))):
        try:
            d = {"date": parse_date(r.get("date", "")), "note": (r.get("note") or "").strip()}
            for k, (_l, kind) in FIELDS.items():
                d[k] = _number(r.get(k), kind)
        except ConfigError:
            continue                      # a hand-edited line that cannot be read is skipped, not fatal
        rows.append(d)
    return sorted(rows, key=lambda r: r["date"])


def _write(book: Book, rows: list[dict]) -> None:
    p = _path(book)
    if p.is_file():
        p.with_name(p.name + ".bak").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    p.write_text(to_csv(rows), encoding="utf-8", newline="")


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in sorted(rows, key=lambda r: r["date"]):
        w.writerow([r["date"]] + ["" if r.get(k) is None else r[k] for k in FIELDS] + [r.get("note", "")])
    return buf.getvalue()


def add(book: Book, date: str, values: dict, note: str = "") -> dict:
    """Add (or replace) the entry for a date. Blank fields keep what that date already had."""
    day = parse_date(date)
    new = {}
    for k, (_l, kind) in FIELDS.items():
        if k in values:
            new[k] = _number(values[k], kind)
    if not any(v is not None for v in new.values()):
        raise ConfigError("Type at least one number (for example the total views).")
    rows = load(book)
    cur = next((r for r in rows if r["date"] == day), None)
    if cur is None:
        cur = {"date": day, "note": "", **{k: None for k in FIELDS}}
        rows.append(cur)
    for k, v in new.items():
        if v is not None:
            cur[k] = v
    if note.strip():
        cur["note"] = note.strip()
    _write(book, rows)
    return cur


def delete(book: Book, date: str) -> None:
    day = parse_date(date)
    rows = load(book)
    keep = [r for r in rows if r["date"] != day]
    if len(keep) == len(rows):
        raise ConfigError(f"There is no entry for {day}.")
    _write(book, keep)


def parse_pasted(text: str) -> dict:
    """Pull the numbers out of text copied from the statistics panel, e.g. 'TOTAL VIEWS 1,234 ... FOLLOWERS 56'."""
    out: dict = {}
    t = re.sub(r"\s+", " ", text or "")
    for k, labels in LABELS.items():
        for lab in sorted(labels, key=len, reverse=True):
            m = re.search(rf"(?<![A-Za-z]){re.escape(lab)}\s*[:=\-]?\s*([0-9][0-9,.\u202f]*\s*[kKmM]?)(?![A-Za-z])", t, re.I)
            if m:
                try:
                    out[k] = _number(m.group(1), FIELDS[k][1])
                except ConfigError:
                    continue
                break
    return {k: v for k, v in out.items() if v is not None}


def import_csv(book: Book, text: str) -> int:
    """Merge a CSV (our own export, or a spreadsheet with headers such as Date, Views, Followers). Returns rows added/updated."""
    text = (text or "").lstrip("\ufeff")
    rd = csv.DictReader(io.StringIO(text))
    if not rd.fieldnames:
        raise ConfigError("That file is empty.")
    col = {}
    for h in rd.fieldnames:
        hl = re.sub(r"[_\s]+", " ", (h or "").strip().lower())
        if hl == "date" or hl == "day":
            col["date"] = h
        elif hl == "note" or hl == "notes":
            col["note"] = h
        else:
            for k, labels in LABELS.items():
                if hl == k.replace("_", " ") or hl in labels:
                    col.setdefault(k, h)
    if "date" not in col:
        raise ConfigError("The CSV needs a Date column.")
    if not any(k in col for k in FIELDS):
        raise ConfigError("The CSV needs at least one number column, such as Views or Followers.")
    n = 0
    rows = {r["date"]: r for r in load(book)}
    for line in rd:
        if not any((v or "").strip() for v in line.values()):
            continue
        day = parse_date(line.get(col["date"], ""))
        r = rows.setdefault(day, {"date": day, "note": "", **{k: None for k in FIELDS}})
        for k, (_l, kind) in FIELDS.items():
            if k in col:
                v = _number(line.get(col[k]), kind)
                if v is not None:
                    r[k] = v
        if "note" in col and (line.get(col["note"]) or "").strip():
            r["note"] = line[col["note"]].strip()
        n += 1
    if n:
        _write(book, list(rows.values()))
    return n


def export_csv(book: Book) -> Path:
    out = book.base / "output"
    out.mkdir(exist_ok=True)
    p = out / "royalroad-stats.csv"
    p.write_text(to_csv(load(book)), encoding="utf-8", newline="")
    return p


def summary(book: Book) -> dict:
    rows = load(book)
    fields = {k: {"label": v[0], "float": v[1] is float} for k, v in FIELDS.items()}
    series = {k: [{"date": r["date"], "value": r[k]} for r in rows if r[k] is not None] for k in FIELDS}
    latest = rows[-1] if rows else None
    changes = {}
    for k in FIELDS:
        pts = series[k]
        if len(pts) < 2:
            changes[k] = None
            continue
        a, b = pts[-2], pts[-1]
        days = (datetime.date.fromisoformat(b["date"]) - datetime.date.fromisoformat(a["date"])).days
        d = round(b["value"] - a["value"], 2)
        changes[k] = {"from": a["value"], "since": a["date"], "days": days, "delta": d,
                      "percent": round(d * 100 / a["value"], 1) if a["value"] else None,
                      "per_day": round(d / days, 2) if days else None}
    return {"rows": rows, "fields": fields, "series": series, "latest": latest, "changes": changes,
            "file": STATS_FILE, "today": datetime.date.today().isoformat()}
