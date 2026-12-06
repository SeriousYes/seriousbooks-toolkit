"""Image preparation for KDP: RGB JPEG, sensible size limits (Pillow)."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

DEFAULTS = {"optimize": True, "max_width": 1600, "max_height": 2560, "quality": 85}


def settings(book) -> dict:
    s = dict(DEFAULTS)
    s.update(book.data.get("images") or {})
    return s


def to_jpeg(data: bytes, max_w: int, max_h: int, quality: int = 85) -> bytes:
    """Flatten transparency onto white, convert to RGB, shrink to fit, save as JPEG."""
    im = Image.open(io.BytesIO(data))
    im.load()
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if im.width > max_w or im.height > max_h:
        im.thumbnail((max_w, max_h), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality, optimize=True, progressive=False)
    return out.getvalue()


def prepare_cover(path: Path, enabled: bool = True) -> tuple[bytes, str]:
    """Cover bytes + extension. PNG/CMYK/gray covers become RGB JPEG; a good JPEG is left untouched."""
    data = path.read_bytes()
    if not enabled:
        return data, path.suffix.lower()
    im = Image.open(io.BytesIO(data))
    if path.suffix.lower() in (".jpg", ".jpeg") and im.mode == "RGB" and max(im.size) <= 10000:
        return data, ".jpg"
    return to_jpeg(data, 10000, 10000, 95), ".jpg"
