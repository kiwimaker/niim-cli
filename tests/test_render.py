"""Tests for 1-bit rendering (portrait & landscape), bundled fonts, layouts, borders, icons, valign, and framed previews."""

from __future__ import annotations

from pathlib import Path

from niim_cli.borders import BORDERS
from niim_cli.fonts import FONT_FAMILY_IDS, resolve_font_path
from niim_cli.render import render_label_image
from niim_cli.templates import resolve_template


def _black_y_bounds(img) -> tuple[int, int]:
    w, h = img.size
    px = img.load()
    ys = [y for y in range(h) for x in range(w) if px[x, y] == 0]
    assert ys, "Rendered image has no black pixels"
    return min(ys), max(ys)


def test_bundled_fonts_resolve_to_decompressed_ttf():
    for family in FONT_FAMILY_IDS:
        for bold in (False, True):
            path = resolve_font_path(family, bold)
            assert path is not None
            p = Path(path)
            assert p.is_file()
            assert p.suffix == ".ttf"


def test_render_vertical_recipe_strict_1bit_354x576():
    tpl = resolve_template("preset-receta-banda-chef")
    assert tpl is not None
    spec = {
        "mode": "recipe",
        "title": "HOMEMADE LENTILS",
        "recipe": "300 g lentils · 1 carrot\n1 onion · 2 garlic · paprika\n---\n1 Sauté vegetables 8 min.\n2 Add lentils and cover with water.\n3 Simmer 40 min on low heat.",
    }
    img, meta = render_label_image(spec, template=tpl, framed=False)
    assert img.size == (354, 576)
    assert img.mode == "1"
    assert meta["sizeId"] == "T30x50v"
    assert meta["layout"] == "band-header"
    assert meta["border"] == "thin"
    assert set(img.convert("L").tobytes()).issubset({0, 255})
    assert _black_y_bounds(img)[1] > 100


def test_render_horizontal_tupper_strict_1bit_576x354():
    tpl = resolve_template("preset-tupper-ficha-congelador")
    assert tpl is not None
    spec = {
        "mode": "tupper",
        "dish": "CHICKEN BROTH",
        "madeDate": "2026-12-13",
        "expDate": "2027-01-13",
        "notes": "2 servings · thaw in fridge",
    }
    img, meta = render_label_image(spec, template=tpl, framed=False)
    assert img.size == (576, 354)
    assert img.mode == "1"
    assert meta["sizeId"] == "T50x30"
    assert meta["layout"] == "kitchen-grid"
    assert set(img.convert("L").tobytes()).issubset({0, 255})


def test_render_valign_shifts_content_downward():
    base = {
        "mode": "free",
        "sizeId": "T50x30",
        "layout": "classic",
        "border": "none",
        "fontSizePx": 36,
        "text": "HELLO NIIMBOT",
    }
    img_top, m_top = render_label_image({**base, "valign": "top"})
    img_mid, m_mid = render_label_image({**base, "valign": "middle"})
    img_bot, m_bot = render_label_image({**base, "valign": "bottom"})

    y_top, _ = _black_y_bounds(img_top)
    y_mid, _ = _black_y_bounds(img_mid)
    y_bot, _ = _black_y_bounds(img_bot)
    assert y_top < y_mid < y_bot
    assert m_top["offsetY"] == 0
    assert m_mid["offsetY"] > 0
    assert m_bot["offsetY"] > m_mid["offsetY"]


def test_render_all_layouts_and_borders_without_error():
    for layout in ("classic", "band-header", "split-icon", "kitchen-grid", "hero-pill"):
        img, meta = render_label_image({
            "mode": "home",
            "sizeId": "T50x30",
            "layout": layout,
            "border": "rounded",
            "icon": "box",
            "title": "USB-C CABLES",
            "subtitle": "65 W chargers & HDMI adapters",
            "code": "ELEC-02",
        })
        assert img.size == (576, 354)
        assert img.mode == "1"
        assert meta["layout"] == layout

    for border in BORDERS:
        img, _ = render_label_image({
            "mode": "free",
            "sizeId": "T30x50v",
            "border": border,
            "text": "BORDER TEST",
        })
        assert img.size == (354, 576)
        assert img.mode == "1"


def test_render_framed_preview_adds_margin_and_rgb():
    img, meta = render_label_image(
        {"mode": "free", "sizeId": "T50x30", "text": "PREVIEW"},
        framed=True,
    )
    assert meta["framed"] is True
    assert img.mode == "RGB"
    assert img.size[0] > 576 and img.size[1] > 354
