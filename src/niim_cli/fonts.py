"""Load bundled `.woff2` fonts for Pillow with cached TTF decompression.

Supported font families:
- `sans`:  Barlow Condensed (400 / 700)
- `serif`: Playfair Display (400 / 700)
- `mono`:  JetBrains Mono (400 / 700)
- `hand`:  Patrick Hand (400)
"""

from __future__ import annotations

import hashlib
import io
import os
from functools import lru_cache
from importlib import resources
from pathlib import Path
from PIL import ImageFont

FONT_FAMILY_IDS = {"sans", "serif", "mono", "hand"}

_WOFF2_MAP: dict[tuple[str, bool], str] = {
    ("sans", False): "barlow-condensed-400-latin.woff2",
    ("sans", True): "barlow-condensed-700-latin.woff2",
    ("serif", False): "playfair-display-400-latin.woff2",
    ("serif", True): "playfair-display-700-latin.woff2",
    ("mono", False): "jetbrains-mono-400-latin.woff2",
    ("mono", True): "jetbrains-mono-700-latin.woff2",
    ("hand", False): "patrick-hand-400-latin.woff2",
    ("hand", True): "patrick-hand-400-latin.woff2",
}

_SYSTEM_FALLBACKS: dict[tuple[str, bool], tuple[str, ...]] = {
    ("sans", False): (
        "/System/Library/Fonts/Supplemental/Arial Narrow.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
    ("sans", True): (
        "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ),
    ("serif", False): (
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    ),
    ("serif", True): (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
    ),
    ("mono", False): (
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
    ),
    ("mono", True): (
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
    ),
    ("hand", False): (
        "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf",
        "/System/Library/Fonts/Supplemental/Comic Sans MS.ttf",
    ),
    ("hand", True): (
        "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf",
        "/System/Library/Fonts/Supplemental/Comic Sans MS Bold.ttf",
    ),
}


def normalize_font_family(family: str | None) -> str:
    if isinstance(family, str) and family in FONT_FAMILY_IDS:
        return family
    return "sans"


def _font_cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "niim-cli" / "fonts"


def _decompress_bundled_woff2(woff2_name: str) -> Path | None:
    asset = resources.files("niim_cli").joinpath("assets", "fonts", woff2_name)
    if not asset.is_file():
        return None
    raw = asset.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()[:10]
    stem = Path(woff2_name).stem
    cache_dir = _font_cache_dir()
    ttf_path = cache_dir / f"{stem}-{digest}.ttf"
    if ttf_path.is_file():
        return ttf_path
    try:
        from fontTools.ttLib import TTFont

        cache_dir.mkdir(parents=True, exist_ok=True)
        font = TTFont(io.BytesIO(raw))
        font.flavor = None
        tmp_path = cache_dir / f"{stem}-{digest}.{os.getpid()}.ttf.tmp"
        font.save(str(tmp_path))
        tmp_path.replace(ttf_path)
        return ttf_path
    except Exception:
        return None


@lru_cache(maxsize=32)
def resolve_font_path(family: str, bold: bool) -> str | None:
    fam = normalize_font_family(family)
    woff2_name = _WOFF2_MAP.get((fam, bold))
    if woff2_name:
        ttf_path = _decompress_bundled_woff2(woff2_name)
        if ttf_path is not None:
            return str(ttf_path)
    for candidate in _SYSTEM_FALLBACKS.get((fam, bold), ()):
        if Path(candidate).is_file():
            return candidate
    return None


@lru_cache(maxsize=256)
def load_font(family: str, px: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = max(8, int(round(px)))
    path = resolve_font_path(family, bold)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    return ImageFont.load_default()
