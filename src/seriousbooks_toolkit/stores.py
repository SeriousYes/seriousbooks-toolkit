"""Store presets: which shop the EPUB is for. `store: kdp` (default), apple, kobo, google, d2d or generic.

A preset changes the check rules (which links count as "another store", cover size advice, KDP-only limits),
adds store-specific metadata (Apple's ibooks:specified-fonts when fonts are embedded) and, for anything other
than KDP, adds the store to the output file name so builds for different stores sit side by side.
Numbers come from each store's public help pages (links in the README); they are advice, not a guarantee.
"""
from __future__ import annotations

from .config import ConfigError

STORES = {
    "kdp": {"label": "Amazon KDP", "own": ("amazon.", "amzn.to", "amzn.com", "a.co/"),
            "cover_min_short": 625, "cover_ideal": (1600, 2560), "desc_max": 4000, "max_mb": 650},
    "apple": {"label": "Apple Books", "own": ("books.apple.com", "itunes.apple.com", "apple.co/"),
              "cover_min_short": 1400, "cover_ideal": (1600, 2400), "desc_max": 4000, "max_mb": 2048},
    "kobo": {"label": "Kobo Writing Life", "own": ("kobo.com",),
             "cover_min_short": 1000, "cover_ideal": (1600, 2400), "desc_max": 0, "max_mb": 0},
    "google": {"label": "Google Play Books", "own": ("play.google.com", "books.google."),
               "cover_min_short": 640, "cover_ideal": (1600, 2560), "desc_max": 0, "max_mb": 0},
    "d2d": {"label": "Draft2Digital (many stores)", "own": (),
            "cover_min_short": 1400, "cover_ideal": (1600, 2400), "desc_max": 0, "max_mb": 0},
    "generic": {"label": "Any store (generic EPUB)", "own": (),
                "cover_min_short": 1000, "cover_ideal": (1600, 2400), "desc_max": 0, "max_mb": 0},
}
ALIASES = {"amazon": "kdp", "kindle": "kdp", "draft2digital": "d2d", "ibooks": "apple", "play": "google"}
STORE_DOMAINS = ("amazon.", "amzn.to", "amzn.com", "a.co/", "books.apple.com", "itunes.apple.com", "apple.co/",
                 "kobo.com", "play.google.com/store/books", "books.google.", "barnesandnoble.com", "smashwords.com",
                 "draft2digital.com", "scribd.com")


def normalize(store) -> str:
    s = str(store or "kdp").strip().lower()
    s = ALIASES.get(s, s)
    if s not in STORES:
        raise ConfigError(f"store must be one of {', '.join(STORES)} (got {store!r})")
    return s


def label(store: str) -> str:
    return STORES[normalize(store)]["label"]


def link_store(url: str) -> str | None:
    """The store domain a URL points to, if any."""
    u = url.lower()
    return next((d for d in STORE_DOMAINS if d in u), None)


def is_own(store: str, url: str) -> bool:
    u = url.lower()
    return any(d in u for d in STORES[normalize(store)]["own"])
