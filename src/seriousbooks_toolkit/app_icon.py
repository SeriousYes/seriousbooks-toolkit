"""Desktop icon: a simple cream book on an ink square, written as a multi-size .ico or PNG."""
from __future__ import annotations

import struct
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

BG = (28, 36, 52, 255)
COVER = (236, 220, 184, 255)
SPINE = (176, 130, 56, 255)
SPINE_BAND = (232, 210, 140, 255)
PAGE = (252, 248, 238, 255)
PAGE_EDGE = (200, 190, 175, 255)
RIBBON = (166, 56, 64, 255)
LINE = (90, 64, 40, 220)
SHADOW = (16, 20, 30, 90)

# Windows shortcuts look best with these standard ICO sizes.
SIZES = (16, 24, 32, 48, 64, 128, 256)


def draw_icon(size: int) -> Image.Image:
    """A square RGBA book glyph at ``size`` pixels."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = max(1, round(size * 0.06))
    rad = max(2, round(size * 0.18))
    d.rounded_rectangle((m, m, size - 1 - m, size - 1 - m), radius=rad, fill=BG)

    bx0, by0 = size * 0.26, size * 0.22
    bx1, by1 = size * 0.76, size * 0.80
    spine_w = max(2, size * 0.08)
    page_w = max(1, size * 0.04)
    off = max(1, size // 32)
    corner = max(1, size // 24)

    d.rounded_rectangle((bx0 + off, by0 + off, bx1 + off, by1 + off), radius=corner, fill=SHADOW)
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=corner, fill=COVER)
    d.rectangle((bx0, by0, bx0 + spine_w, by1), fill=SPINE)
    mid = (by0 + by1) / 2
    band = max(1, size * 0.035)
    d.rectangle((bx0, mid - band, bx0 + spine_w, mid + band), fill=SPINE_BAND)
    d.rectangle((bx1 - page_w, by0 + size * 0.03, bx1, by1 - size * 0.03), fill=PAGE)
    if size >= 24:
        for i in range(2):
            x = bx1 - page_w + i
            d.line((x, by0 + size * 0.04, x, by1 - size * 0.04), fill=PAGE_EDGE)

    if size >= 24:
        rx = bx0 + spine_w + size * 0.12
        rw = max(2, size * 0.08)
        tip = min(size - m - 1, by1 + size * 0.05)
        d.polygon(
            (
                (rx, by0),
                (rx + rw, by0),
                (rx + rw, tip - rw * 0.55),
                (rx + rw / 2, tip),
                (rx, tip - rw * 0.55),
            ),
            fill=RIBBON,
        )

    if size >= 32:
        tx0 = bx0 + spine_w + size * 0.08
        tx1 = bx1 - page_w - size * 0.08
        y = by0 + size * 0.22
        gap = size * 0.08
        lw = max(1, size // 28)
        for i, frac in enumerate((1.0, 0.82, 0.55)):
            yy = y + i * gap
            d.rounded_rectangle((tx0, yy, tx0 + (tx1 - tx0) * frac, yy + lw), radius=max(1, lw // 2), fill=LINE)
    return im


def _png_bytes(im: Image.Image) -> bytes:
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def write_ico(path: str | Path, sizes: tuple[int, ...] = SIZES) -> Path:
    """Write a multi-size ICO (PNG-encoded images, fine on Windows Vista and later)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    images = [draw_icon(s) for s in sizes]
    blobs = [_png_bytes(im) for im in images]
    offset = 6 + 16 * len(blobs)
    out = bytearray(struct.pack("<HHH", 0, 1, len(blobs)))
    entries = []
    for im, data in zip(images, blobs):
        w, h = im.size
        entries.append((0 if w >= 256 else w, 0 if h >= 256 else h, len(data), offset))
        offset += len(data)
    for w, h, size, off in entries:
        out += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, size, off)
    for data in blobs:
        out += data
    path.write_bytes(out)
    return path


def write_png(path: str | Path, size: int = 256) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    draw_icon(size).save(path, format="PNG")
    return path


def write_icon(path: str | Path, png_path: str | Path | None = None) -> Path:
    """Write ``path`` as .ico or .png based on the suffix; optionally also write a PNG."""
    path = Path(path)
    if path.suffix.lower() == ".png":
        write_png(path)
    else:
        write_ico(path)
    if png_path:
        write_png(png_path)
    return path


if __name__ == "__main__":
    import sys
    dest = Path(sys.argv[1] if len(sys.argv) > 1 else "seriousbooks.ico")
    write_icon(dest, sys.argv[2] if len(sys.argv) > 2 else None)
    print(dest)
