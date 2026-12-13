"""Strict 1-bit label renderer for NIIMBOT B1 Pro (300 dpi).

Produces strict 1-bit (#000 / #fff) PNG images at native B1 Pro resolution:
- Portrait (`T30x50v`):   354 × 576 px
- Landscape (`T50x30`):   576 × 354 px

With `framed=True`, returns a presentation preview wrapped in a thermal-paper
card with a soft shadow (for visual inspection; use the unframed 1-bit output
for printing).
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any

import qrcode
from PIL import Image, ImageDraw

from .borders import BORDER_IDS, draw_border, get_border_inset
from .fonts import load_font, normalize_font_family
from .geometry import resolve_size, to_strict_1bit
from .icons import ICON_IDS, ICON_POSITION_IDS, draw_icon

LAYOUT_IDS = {"classic", "band-header", "split-icon", "kitchen-grid", "hero-pill"}
MODE_IDS = {"recipe", "tupper", "home", "free"}
VALID_ALIGNS = {"left", "center", "right"}
VALID_VALIGNS = {"top", "middle", "bottom"}

FONT_SIZE_MIN_PX = 14
FONT_SIZE_MAX_PX = 140
FONT_SIZE_BASE_PX = 28

DIVIDER_RE = re.compile(r"^-{3,}$")
STEP_LINE_RE = re.compile(r"^(\d{1,2})[.)]?\s+(.+)$")


def clamp_font_size_px(px: Any) -> int | None:
    if px is None or px == "":
        return None
    try:
        n = float(px)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(n) or n <= 0:
        return None
    return max(FONT_SIZE_MIN_PX, min(FONT_SIZE_MAX_PX, int(round(n))))


def px_to_font_scale(px: int) -> float:
    return round(max(0.5, min(2.0, px / FONT_SIZE_BASE_PX)), 2)


def normalize_text(s: Any) -> str:
    text = str(s or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip(" \t") for ln in text.split("\n")]
    joined = "\n".join(lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


def format_date_es(val: Any) -> str:
    if isinstance(val, datetime):
        return val.strftime("%d/%m/%Y")
    if isinstance(val, date):
        return val.strftime("%d/%m/%Y")
    s = str(val or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    return s


def normalize_layout(layout: Any) -> str:
    return layout if isinstance(layout, str) and layout in LAYOUT_IDS else "classic"


def normalize_valign(v: Any) -> str:
    return v if isinstance(v, str) and v in VALID_VALIGNS else "top"


def normalize_align(a: Any) -> str:
    return a if isinstance(a, str) and a in VALID_ALIGNS else "left"


def resolve_headline_and_body(title: str, body: str) -> tuple[str, str]:
    clean_t = str(title or "").strip()
    clean_b = str(body or "").strip()
    if clean_t:
        return clean_t, clean_b
    if not clean_b:
        return "", ""
    lines = clean_b.split("\n")
    first_idx = next((i for i, l in enumerate(lines) if l.strip()), -1)
    if first_idx == -1:
        return "", ""
    headline = lines[first_idx].strip()
    rest = "\n".join(lines[first_idx + 1 :]).strip()
    return headline, rest


def parse_kitchen_grid_data(
    *,
    body: str = "",
    meta: dict[str, Any] | None = None,
    mode: str = "tupper",
    badge: str | None = None,
) -> dict[str, Any]:
    cells: list[dict[str, str]] = []
    notes_lines: list[str] = []
    notes_header = "PREPARACIÓN" if mode == "recipe" else "NOTAS"

    if isinstance(meta, dict):
        if meta.get("madeStr"):
            cells.append({"label": "ELAB.", "value": str(meta["madeStr"])})
        if meta.get("expStr"):
            cells.append({"label": "CAD.", "value": str(meta["expStr"])})
        if meta.get("servings"):
            cells.append({"label": "RACIONES", "value": str(meta["servings"])})
        if meta.get("notes"):
            notes_lines = [l for l in str(meta["notes"]).split("\n") if l.strip()]
        if cells:
            return {"cells": cells, "sections": None, "notes": "\n".join(notes_lines), "notes_header": notes_header}

    raw_lines = str(body or "").split("\n")
    sep_idx = next((i for i, l in enumerate(raw_lines) if DIVIDER_RE.match(l.strip())), -1)
    if 0 < sep_idx < len(raw_lines) - 1:
        top_part = "\n".join(raw_lines[:sep_idx]).strip()
        bot_part = "\n".join(raw_lines[sep_idx + 1 :]).strip()
        if top_part and bot_part:
            return {
                "cells": [],
                "sections": [
                    {"label": "INGREDIENTES" if mode == "recipe" else "DETALLE", "text": top_part},
                    {"label": "PREPARACIÓN" if mode == "recipe" else "NOTAS", "text": bot_part},
                ],
                "notes": "",
                "notes_header": notes_header,
            }

    for line in raw_lines:
        trimmed = line.strip()
        if not trimmed:
            continue
        m_elab = re.match(r"^elaborado\s*:\s*(.+)$", trimmed, re.I)
        if m_elab:
            cells.append({"label": "ELAB.", "value": m_elab.group(1).strip()})
            continue
        m_cad = re.match(r"^(?:consumir antes|caducidad|cad\.?)\s*:\s*(.+)$", trimmed, re.I)
        if m_cad:
            cells.append({"label": "CAD.", "value": m_cad.group(1).strip()})
            continue
        m_rac = re.match(r"^(?:raciones|porciones)\s*:\s*(.+)$", trimmed, re.I)
        if m_rac:
            cells.append({"label": "RACIONES", "value": m_rac.group(1).strip()})
            continue
        m_kv = re.match(r"^([A-Za-zÁÉÍÓÚÑáéíóúñ0-9 ._-]{2,14})\s*:\s*(.+)$", trimmed)
        if m_kv and len(cells) < 3:
            cells.append({"label": m_kv.group(1).strip().upper(), "value": m_kv.group(2).strip()})
            continue
        notes_lines.append(trimmed)

    if badge and len(cells) < 3:
        cells.append({"label": "CÓDIGO", "value": str(badge).strip()})

    return {
        "cells": cells,
        "sections": None,
        "notes": "\n".join(notes_lines),
        "notes_header": "DETALLE" if mode == "home" else notes_header,
    }


def _compute_valign_offset(valign: str, avail_h: int, used_h: int) -> int:
    free = max(0, int(avail_h - used_h))
    if valign == "middle":
        return round(free / 2)
    if valign == "bottom":
        return free
    return 0


def _measure_text(draw: ImageDraw.ImageDraw, text: str, family: str, px: int, bold: bool) -> float:
    font = load_font(family, px, bold)
    return float(draw.textlength(text, font=font))


def _wrap_lines(text: str, max_width: float, measure) -> list[str]:
    out: list[str] = []
    for para in str(text).split("\n"):
        if not para.strip():
            out.append("")
            continue
        words = para.split(" ")
        cur = ""
        for word in words:
            if word == "":
                continue
            trial = f"{cur} {word}" if cur else word
            if measure(trial) <= max_width or not cur:
                if not cur and measure(word) > max_width:
                    rest = word
                    while measure(rest) > max_width and len(rest) > 1:
                        cut = len(rest) - 1
                        while cut > 1 and measure(rest[:cut]) > max_width:
                            cut -= 1
                        out.append(rest[:cut])
                        rest = rest[cut:]
                    cur = rest
                else:
                    cur = trial
            else:
                out.append(cur)
                if measure(word) > max_width:
                    rest = word
                    while measure(rest) > max_width and len(rest) > 1:
                        cut = len(rest) - 1
                        while cut > 1 and measure(rest[:cut]) > max_width:
                            cut -= 1
                        out.append(rest[:cut])
                        rest = rest[cut:]
                    cur = rest
                else:
                    cur = word
        out.append(cur)
    return out


def _fit_title_font(draw: ImageDraw.ImageDraw, text: str, max_w: float, max_fs: int, min_fs: int, family: str) -> int:
    fs = max(min_fs, int(round(max_fs)))
    while fs > min_fs and _measure_text(draw, text, family, fs, True) > max_w:
        fs -= 1
    return fs


def _draw_text_aligned(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: float,
    y_top: float,
    family: str,
    px: int,
    bold: bool = False,
    align: str = "left",
    fill: int = 0,
) -> None:
    font = load_font(family, px, bold)
    tw = float(draw.textlength(text, font=font))
    if align == "center":
        tx = round(x - tw / 2)
    elif align == "right":
        tx = round(x - tw)
    else:
        tx = round(x)
    draw.text((tx, round(y_top)), text, font=font, fill=fill)


def _draw_text_centered_in_box(
    draw: ImageDraw.ImageDraw,
    text: str,
    bx: int,
    by: int,
    bw: int,
    bh: int,
    family: str,
    px: int,
    bold: bool = True,
    align: str = "center",
    fill: int = 255,
) -> None:
    font = load_font(family, px, bold)
    bbox = draw.textbbox((0, 0), text, font=font)
    th = bbox[3] - bbox[1]
    tw = bbox[2] - bbox[0]
    if align == "left":
        tx = bx - bbox[0]
    elif align == "right":
        tx = bx + bw - tw - bbox[0]
    else:
        tx = bx + round((bw - tw) / 2) - bbox[0]
    ty = by + round((bh - th) / 2) - bbox[1]
    draw.text((round(tx), round(ty)), text, font=font, fill=fill)


def _draw_ornamental_divider(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int) -> None:
    cy = round(y + h / 2)
    cx = round(x + w / 2)
    d = max(3, min(5, math.floor(h * 0.28)))
    gap = d + 6
    left_w = max(0, cx - gap - x)
    right_x = cx + gap
    right_w = max(0, x + w - right_x)
    if left_w > 4:
        draw.rectangle([round(x), cy - 1, round(x + left_w) - 1, cy], fill=0)
    if right_w > 4:
        draw.rectangle([round(right_x), cy - 1, round(right_x + right_w) - 1, cy], fill=0)
    draw.polygon([(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)], fill=0)
    if w >= 90:
        draw.rectangle([cx - gap - 1, cy - 2, cx - gap, cy + 1], fill=0)
        draw.rectangle([cx + gap - 1, cy - 2, cx + gap, cy + 1], fill=0)


def _draw_badge(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: float,
    y: float,
    font_px: int,
    box_h: int,
    box_w_limit: int,
    align: str,
    inset: dict[str, int],
    w: int,
    family: str,
) -> None:
    text_w = math.ceil(_measure_text(draw, text, family, font_px, True))
    pad_x = max(10, round(font_px * 0.6))
    max_w = max(24, box_w_limit or (w - inset["left"] - inset["right"]))
    box_w = min(max_w, text_w + pad_x * 2)
    if align == "center":
        bx = round(x - box_w / 2)
    elif align == "right":
        bx = round(x - box_w)
    else:
        bx = round(x)
    bx = max(inset["left"], min(w - inset["right"] - box_w, bx))
    by = round(y)
    rad = min(box_h // 2, 10)
    draw.rounded_rectangle([bx, by, bx + box_w - 1, by + box_h - 1], radius=rad, fill=0)
    _draw_text_centered_in_box(draw, text, bx, by, box_w, box_h, family, font_px, bold=True, align="center", fill=255)


def _draw_qr(img: Image.Image, x: int, y: int, side: int, text: str) -> None:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=1,
        border=2,
    )
    qr.add_data(text)
    qr.make(fit=True)
    mat = qr.get_matrix()
    n = len(mat)
    scale = max(1, side // n)
    actual = scale * n
    qr_img = Image.new("L", (actual, actual), 255)
    d = ImageDraw.Draw(qr_img)
    for r in range(n):
        for c in range(n):
            if mat[r][c]:
                d.rectangle([c * scale, r * scale, (c + 1) * scale - 1, (r + 1) * scale - 1], fill=0)
    img.paste(qr_img, (int(x), int(y)))


def _layout_body_block(
    draw: ImageDraw.ImageDraw,
    *,
    body: str,
    x: int,
    y: int,
    w: int,
    h: int,
    align: str,
    family: str,
    font_scale: float,
    font_size_px: int | None,
    max_font: int,
    min_font: int = 11,
    line_h: float = 1.32,
    numbered_steps: bool = False,
) -> dict[str, Any]:
    clean = str(body or "").strip()
    if not clean or w < 16 or h < 12:
        return {"items": [], "body_font": None, "overflow": None, "used_h": 0}

    explicit_px = clamp_font_size_px(font_size_px)
    scale = max(0.65, min(1.5, float(font_scale or 1)))
    start_fs = max(min_font, explicit_px) if explicit_px is not None else max(min_font, round(max_font * scale))
    raw_paras = clean.split("\n")

    def build_for_font(fs: int) -> dict[str, Any]:
        lh = round(fs * line_h)
        items: list[dict[str, Any]] = []
        cur_y = y
        step_box = max(14, round(fs * 1.15))
        step_indent = step_box + 6
        measure = lambda t: _measure_text(draw, t, family, fs, False)
        has_divider = any(DIVIDER_RE.match(p.strip()) for p in raw_paras)
        seen_divider = False

        for para in raw_paras:
            trimmed = para.strip()
            if not trimmed:
                cur_y += round(lh * 0.45)
                continue
            if DIVIDER_RE.match(trimmed):
                div_h = max(10, round(lh * 0.7))
                items.append({"kind": "divider", "x": x, "y": cur_y, "w": w, "h": div_h})
                cur_y += div_h
                seen_divider = True
                continue
            if numbered_steps and (not has_divider or seen_divider):
                m = STEP_LINE_RE.match(trimmed)
                if m:
                    step_num, step_text = m.group(1), m.group(2)
                    text_w = max(20, w - step_indent)
                    lines = _wrap_lines(step_text, text_w, measure)
                    for idx, line in enumerate(lines):
                        items.append({
                            "kind": "step" if idx == 0 else "text",
                            "step_num": step_num if idx == 0 else None,
                            "step_box": step_box,
                            "text": line,
                            "x": x + step_indent,
                            "box_x": x,
                            "y": cur_y,
                            "font": fs,
                            "align": "left",
                            "w": text_w,
                        })
                        cur_y += lh
                    continue
            lines = _wrap_lines(trimmed, w, measure)
            for line in lines:
                lx = x + w / 2 if align == "center" else (x + w if align == "right" else x)
                items.append({
                    "kind": "text",
                    "text": line,
                    "x": lx,
                    "y": cur_y,
                    "font": fs,
                    "align": align,
                    "w": w,
                })
                cur_y += lh
        return {"items": items, "used_h": cur_y - y, "lh": lh, "fs": fs}

    chosen: dict[str, Any] | None = None
    for fs in range(start_fs, min_font - 1, -1):
        attempt = build_for_font(fs)
        chosen = attempt
        if attempt["used_h"] <= h:
            break
    assert chosen is not None

    overflow = None
    final_items = chosen["items"]
    if chosen["used_h"] > h:
        max_y = y + h
        kept = [it for it in final_items if it["y"] + (it.get("h") or chosen["lh"] * 0.9) <= max_y + 2]
        hidden = len(final_items) - len(kept)
        if hidden > 0:
            overflow = {"hidden_lines": hidden}
        final_items = kept

    return {
        "items": final_items,
        "body_font": chosen["fs"],
        "overflow": overflow,
        "used_h": min(h, chosen["used_h"]),
    }


def _draw_body_items(draw: ImageDraw.ImageDraw, items: list[dict[str, Any]], family: str, dy: int = 0) -> None:
    for it in items:
        iy = it["y"] + dy
        if it["kind"] == "divider":
            _draw_ornamental_divider(draw, it["x"], iy, it["w"], it["h"])
            continue
        if it["kind"] == "step":
            sz = it["step_box"]
            bx = round(it["box_x"])
            by = round(iy + 1)
            draw.rounded_rectangle([bx, by, bx + sz - 1, by + sz - 1], radius=4, fill=0)
            _draw_text_centered_in_box(
                draw,
                str(it["step_num"]),
                bx,
                by,
                sz,
                sz,
                family,
                max(10, round(it["font"] * 0.82)),
                bold=True,
                align="center",
                fill=255,
            )
            _draw_text_aligned(draw, it["text"], it["x"], iy, family, it["font"], bold=False, align="left", fill=0)
            continue
        _draw_text_aligned(draw, it["text"], it["x"], iy, family, it["font"], bold=False, align=it["align"], fill=0)


def _compute_pro_boxes(
    layout_id: str,
    *,
    w: int,
    h: int,
    inset: dict[str, int],
    font_scale: float = 1.0,
    font_size_px: int | None = None,
    has_title: bool = True,
    has_body: bool = True,
) -> dict[str, Any]:
    x0, y0 = inset["left"], inset["top"]
    x1, y1 = w - inset["right"], h - inset["bottom"]
    inner_w = max(20, x1 - x0)
    inner_h = max(20, y1 - y0)
    is_vertical = h > w
    explicit_px = clamp_font_size_px(font_size_px)
    scale = max(0.75, min(1.4, float(font_scale or 1)))

    if layout_id == "band-header":
        band_h = 0
        if has_title:
            if explicit_px is not None:
                max_bh = math.floor(inner_h * (0.48 if has_body else 0.78))
                band_h = max(38, min(max_bh, round(explicit_px * 1.45 + 14)))
            else:
                band_h = max(38, min(math.floor(inner_h * 0.26), round((60 if is_vertical else 54) * scale)))
        gap = 10 if band_h > 0 else 0
        return {
            "header_box": {"x": x0, "y": y0, "w": inner_w, "h": band_h} if band_h > 0 else None,
            "content_box": {"x": x0, "y": y0 + band_h + gap, "w": inner_w, "h": max(20, inner_h - band_h - gap)},
        }

    if layout_id == "split-icon":
        col_frac = 0.34 if is_vertical else 0.30
        left_w = max(76, min(116 if is_vertical else 156, round(inner_w * col_frac)))
        divider_x = x0 + left_w + 6
        right_x = divider_x + 10
        right_w = max(40, x1 - right_x)
        icon_size = max(64, min(110, left_w - 10, inner_h - 16))
        return {
            "left_box": {"x": x0, "y": y0, "w": left_w, "h": inner_h},
            "divider": {"x": divider_x, "y0": y0 + 4, "y1": y1 - 4},
            "right_box": {"x": right_x, "y": y0, "w": right_w, "h": inner_h},
            "icon_size": icon_size,
        }

    if layout_id == "kitchen-grid":
        title_h = 0
        if has_title:
            if explicit_px is not None:
                max_th = math.floor(inner_h * (0.36 if has_body else 0.65))
                title_h = max(30, min(max_th, round(explicit_px * 1.25 + 10)))
            else:
                title_h = max(30, min(math.floor(inner_h * 0.2), round((44 if is_vertical else 40) * scale)))
        gap = 8 if title_h > 0 else 0
        return {
            "title_box": {"x": x0, "y": y0, "w": inner_w, "h": title_h} if title_h > 0 else None,
            "grid_box": {"x": x0, "y": y0 + title_h + gap, "w": inner_w, "h": max(20, inner_h - title_h - gap)},
        }

    if layout_id == "hero-pill":
        pill_h = 0
        if has_title:
            if explicit_px is not None:
                max_ph = math.floor(inner_h * (0.5 if has_body else 0.78))
                pill_h = max(42, min(max_ph, round(explicit_px * 1.45 + 18)))
            else:
                pill_h = max(42, min(math.floor(inner_h * 0.32), round((64 if is_vertical else 58) * scale)))
        top_pad = (10 if is_vertical else 6) if has_title else 0
        gap = 12 if pill_h > 0 else 0
        return {
            "pill_box": {"x": x0, "y": y0 + top_pad, "w": inner_w, "h": pill_h} if pill_h > 0 else None,
            "content_box": {
                "x": x0,
                "y": y0 + top_pad + pill_h + gap,
                "w": inner_w,
                "h": max(20, inner_h - top_pad - pill_h - gap),
            },
        }

    return {"content_box": {"x": x0, "y": y0, "w": inner_w, "h": inner_h}}


def build_label_descriptor(spec: dict[str, Any], template: dict[str, Any] | None = None) -> dict[str, Any]:
    """Combine an optional template and input spec into a unified render descriptor."""
    merged: dict[str, Any] = {}
    if template:
        for k in (
            "mode", "sizeId", "layout", "fontFamily", "border", "icon",
            "iconPosition", "align", "valign", "fontScale", "fontSizePx", "options",
        ):
            if k in template and template[k] is not None:
                merged[k] = template[k]
        if isinstance(template.get("sample"), dict):
            merged["_sample"] = dict(template["sample"])

    # Aceptar spec plana o anidada ({fields, design})
    design = dict(spec.get("design") or {}) if isinstance(spec.get("design"), dict) else {}
    fields = dict(spec.get("fields") or {}) if isinstance(spec.get("fields"), dict) else {}
    options = dict(merged.get("options") or {})
    if isinstance(design.get("options"), dict):
        options.update(design["options"])
    if isinstance(spec.get("options"), dict):
        options.update(spec["options"])

    def pick(key: str, default: Any = None) -> Any:
        if key in spec and spec[key] is not None:
            return spec[key]
        if key in design and design[key] is not None:
            return design[key]
        if key in merged and merged[key] is not None:
            return merged[key]
        return default

    def pick_field(key: str, default: Any = "") -> Any:
        if key in fields and fields[key] is not None:
            return fields[key]
        if key in spec and spec[key] is not None:
            return spec[key]
        sample = merged.get("_sample")
        if isinstance(sample, dict) and key in sample and sample[key] is not None:
            return sample[key]
        return default

    mode = str(pick("mode", "recipe")).strip().lower()
    if mode not in MODE_IDS:
        mode = "recipe"

    size_id = pick("sizeId") or pick("size")
    orientation = pick("orientation")
    if not size_id and not orientation:
        size_id = "T30x50v" if mode == "recipe" else "T50x30"
    size = resolve_size(size_id, orientation)

    font_size_px = clamp_font_size_px(pick("fontSizePx") or pick("font_size_px"))
    raw_scale = pick("fontScale") or pick("font_scale")
    if raw_scale is not None:
        font_scale = float(raw_scale)
    elif font_size_px is not None:
        font_scale = px_to_font_scale(font_size_px)
    else:
        font_scale = 1.0

    border = str(pick("border", "none"))
    if border not in BORDER_IDS:
        border = "none"

    icon = pick("icon")
    if icon not in ICON_IDS:
        icon = None
    icon_pos = str(pick("iconPosition", "auto"))
    if icon_pos not in ICON_POSITION_IDS:
        icon_pos = "auto"

    layout = normalize_layout(pick("layout", "classic"))
    font_family = normalize_font_family(pick("fontFamily") or pick("font_family") or "sans")
    align = normalize_align(pick("align", "left"))
    valign = normalize_valign(pick("valign", "top"))
    margin = int(pick("margin", size.get("margin", 10)))

    title = ""
    body = ""
    date_text: str | None = None
    badge: str | None = None
    qr_text: str | None = None
    meta: dict[str, Any] | None = None

    if mode == "recipe":
        title = str(pick_field("title", "")).strip()
        body = normalize_text(pick_field("recipe") or pick_field("body", ""))
        with_date = spec.get("withDate", fields.get("withDate", options.get("withDate", False)))
        if spec.get("dateText"):
            date_text = str(spec["dateText"]).strip()
        elif with_date:
            date_text = format_date_es(date.today())
        qr_enabled = spec.get("qr", fields.get("qr", options.get("qr", False)))
        if spec.get("qrText"):
            qr_text = str(spec["qrText"]).strip()
        elif qr_enabled:
            qr_content = str(spec.get("qrContent", options.get("qrContent", "cuerpo")))
            qr_text = "\n".join(p for p in (title, body) if p) if qr_content == "todo" else (body or None)
    elif mode == "tupper":
        title = str(pick_field("dish") or pick_field("title", "")).strip()
        made_str = format_date_es(pick_field("madeDate") or pick_field("made_date", ""))
        exp_str = format_date_es(pick_field("expDate") or pick_field("exp_date", ""))
        notes = normalize_text(pick_field("notes") or pick_field("body", ""))
        servings = str(pick_field("servings", "")).strip()
        lines: list[str] = []
        if made_str:
            lines.append(f"Elaborado: {made_str}")
        if exp_str:
            lines.append(f"Consumir antes: {exp_str}")
        if servings:
            lines.append(f"Raciones: {servings}")
        if notes:
            if lines:
                lines.append("")
            lines.append(notes)
        body = "\n".join(lines)
        meta = {"madeStr": made_str, "expStr": exp_str, "servings": servings, "notes": notes}
    elif mode == "home":
        title = str(pick_field("title", "")).strip()
        body = normalize_text(pick_field("subtitle") or pick_field("body", ""))
        show_code = options.get("showCode", True)
        code = str(pick_field("code") or pick_field("badge", "")).strip()
        badge = code if (show_code and code) else None
    else:  # free
        title = str(pick_field("title", "")).strip()
        body = normalize_text(pick_field("text") or pick_field("body", ""))
        if pick_field("badge", ""):
            badge = str(pick_field("badge")).strip()

    if spec.get("qrText") and not qr_text:
        qr_text = str(spec["qrText"]).strip()

    numbered_steps = spec.get("numberedSteps")
    if numbered_steps is None:
        numbered_steps = (layout != "classic" and mode == "recipe")

    return {
        "mode": mode,
        "size": size,
        "title": title,
        "body": body,
        "date_text": date_text,
        "badge": badge,
        "qr_text": qr_text,
        "meta": meta,
        "border": border,
        "icon": icon,
        "icon_position": icon_pos,
        "layout": layout,
        "font_family": font_family,
        "align": align,
        "valign": valign,
        "font_scale": font_scale,
        "font_size_px": font_size_px,
        "margin": margin,
        "numbered_steps": bool(numbered_steps),
    }


def frame_preview(label_1bit: Image.Image) -> Image.Image:
    """Wrap the 1-bit label in a thermal-paper preview card with a soft shadow."""
    w, h = label_1bit.size
    pad = 28
    out = Image.new("RGB", (w + pad * 2, h + pad * 2), (236, 238, 241))
    d = ImageDraw.Draw(out)
    # Sombra suave desplazada
    d.rounded_rectangle(
        [pad + 4, pad + 5, pad + w + 4, pad + h + 5],
        radius=14,
        fill=(204, 208, 214),
    )
    # Tarjeta blanca de papel térmico
    d.rounded_rectangle(
        [pad - 2, pad - 2, pad + w + 1, pad + h + 1],
        radius=14,
        fill=(255, 255, 255),
        outline=(180, 185, 192),
        width=2,
    )
    # Máscara con esquinas redondeadas para pegar la etiqueta 1-bit
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, w - 1, h - 1], radius=12, fill=255)
    out.paste(label_1bit.convert("RGB"), (pad, pad), mask)
    return out


def render_label_image(
    spec: dict[str, Any],
    *,
    template: dict[str, Any] | None = None,
    framed: bool = False,
) -> tuple[Image.Image, dict[str, Any]]:
    """Render a label from `spec` (+ optional template) and return `(Image, metadata)`."""
    desc = build_label_descriptor(spec, template=template)
    size = desc["size"]
    w, h = int(size["w_px"]), int(size["h_px"])
    margin = desc["margin"]
    border = desc["border"]
    layout = desc["layout"]
    family = desc["font_family"]
    align = desc["align"]
    valign = desc["valign"]
    font_scale = desc["font_scale"]
    font_size_px = desc["font_size_px"]
    explicit_title_max = min(FONT_SIZE_MAX_PX, round(font_size_px * 1.15)) if font_size_px is not None else None
    numbered_steps = desc["numbered_steps"]
    has_icon = bool(desc["icon"])

    # Lienzo gris 8-bit que binarizamos al final a 1-bit estricto (#000 / #fff)
    canvas = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(canvas)

    inset = get_border_inset(border, w, h, margin)
    draw_border(draw, border, w, h, margin=margin)

    inner_w = max(20, w - inset["left"] - inset["right"])
    inner_h = max(20, h - inset["top"] - inset["bottom"])

    # QR opcional
    qr_side = 0
    if desc["qr_text"]:
        try:
            qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=1, border=2)
            qr.add_data(desc["qr_text"])
            qr.make(fit=True)
            modules = len(qr.get_matrix())
            want = min(math.floor(inner_w * 0.34), math.floor(inner_h * 0.28))
            scale = want // modules
            if scale >= 2:
                qr_side = scale * modules
        except Exception:
            qr_side = 0

    body_font: int | None = None
    overflow = None
    offset_y = 0

    if layout == "classic":
        eff_inset = dict(inset)
        cur_w = max(20, w - eff_inset["left"] - eff_inset["right"])
        cur_h = max(20, h - eff_inset["top"] - eff_inset["bottom"])
        has_title = bool(desc["title"])
        icon_box: dict[str, Any] | None = None
        header_top_pad = 0
        title_left_pad = 0
        title_right_pad = 0
        min_title_h = 0

        if has_icon:
            raw_pos = desc["icon_position"]
            resolved_pos = ("title-left" if has_title else "header-center") if raw_pos == "auto" else (
                "header-center" if raw_pos == "title-left" and not has_title else raw_pos
            )
            sc = min(1.2, max(0.85, font_scale))
            i_sz = max(20, min(48, math.floor(cur_w * 0.28), math.floor(cur_h * 0.28), round(min(cur_w, cur_h) * 0.135 * sc)))
            if resolved_pos == "header-center":
                icon_box = {"x": eff_inset["left"] + round((cur_w - i_sz) / 2), "y": eff_inset["top"], "size": i_sz}
                header_top_pad = i_sz + 8
            elif resolved_pos in ("title-left", "top-left"):
                icon_box = {"x": eff_inset["left"], "y": eff_inset["top"], "size": i_sz}
                if has_title:
                    title_left_pad = i_sz + 10
                    min_title_h = i_sz
                else:
                    header_top_pad = i_sz + 6
            elif resolved_pos == "top-right":
                icon_box = {"x": w - eff_inset["right"] - i_sz, "y": eff_inset["top"], "size": i_sz}
                if has_title:
                    title_right_pad = i_sz + 10
                    min_title_h = i_sz
                else:
                    header_top_pad = i_sz + 6

        usable_top = eff_inset["top"]
        usable_bottom = h - eff_inset["bottom"] - qr_side - (6 if qr_side > 0 else 0)
        cur_y = usable_top + header_top_pad
        content_end_y = usable_top + (icon_box["size"] if icon_box else 0)

        title_row = None
        if has_title:
            tx0 = eff_inset["left"] + title_left_pad
            t_avail_w = max(20, cur_w - title_left_pad - title_right_pad)
            has_body_txt = bool(desc["body"])
            if font_size_px is not None:
                target_t = min(FONT_SIZE_MAX_PX, round(font_size_px * (1.15 if has_body_txt else 1.0)))
                max_th = max(24, math.floor(max(24, usable_bottom - cur_y) * (0.45 if has_body_txt else 0.85)))
                tfs = max(14, target_t)
                while tfs > 14 and (_measure_text(draw, desc["title"], family, tfs, True) > t_avail_w or math.ceil(tfs * 1.25) > max_th):
                    tfs -= 1
            else:
                tfs = min(round(44 * font_scale), max(16, math.floor((t_avail_w / 9) * font_scale)))
                tfs = _fit_title_font(draw, desc["title"], t_avail_w, tfs, 14, family)
            nat_h = math.ceil(tfs * 1.25)
            blk_h = max(nat_h, min_title_h)
            title_row = {"text": desc["title"], "x": tx0 + t_avail_w / 2, "y": cur_y + round((blk_h - nat_h) / 2), "font": tfs}
            cur_y += blk_h
            content_end_y = max(content_end_y, cur_y)

        date_row = None
        if desc["date_text"]:
            date_h = math.ceil(14 * 1.25)
            date_row = {"text": desc["date_text"], "x": w - eff_inset["right"], "y": cur_y}
            cur_y += date_h
            content_end_y = max(content_end_y, cur_y)

        if has_title or desc["date_text"] or header_top_pad > 0 or valign == "top":
            cur_y += 4

        badge_fs = 16
        badge_h = 0
        badge_reserve = 0
        if desc["badge"]:
            bmax = min(48, max(14, round(font_size_px * 0.72))) if font_size_px is not None else min(round(22 * font_scale), max(14, cur_w // 12))
            badge_fs = _fit_title_font(draw, desc["badge"], cur_w - 16, bmax, 12, family)
            badge_h = math.ceil(badge_fs * 1.45)
            badge_reserve = badge_h + 8

        avail_h = max(0, usable_bottom - badge_reserve - cur_y)
        bl = _layout_body_block(
            draw,
            body=desc["body"],
            x=eff_inset["left"],
            y=cur_y,
            w=cur_w,
            h=avail_h,
            align=align,
            family=family,
            font_scale=font_scale,
            font_size_px=font_size_px,
            max_font=max(14, cur_w // 18),
            min_font=12,
            line_h=1.30,
            numbered_steps=numbered_steps,
        )
        body_font = bl["body_font"]
        overflow = bl["overflow"]
        if bl["used_h"] > 0:
            content_end_y = max(content_end_y, cur_y + bl["used_h"])

        badge_y = None
        if desc["badge"]:
            max_by = usable_bottom - badge_h
            badge_y = max(cur_y, max_by) if valign == "top" else min(max_by, (content_end_y + 8) if content_end_y > usable_top else usable_top)
            content_end_y = max(content_end_y, badge_y + badge_h)

        used_total = max(0, content_end_y - usable_top)
        offset_y = _compute_valign_offset(valign, max(0, usable_bottom - usable_top), used_total)

        if icon_box:
            draw_icon(canvas, desc["icon"], icon_box["x"], icon_box["y"] + offset_y, icon_box["size"])
        if title_row:
            _draw_text_aligned(draw, title_row["text"], title_row["x"], title_row["y"] + offset_y, family, title_row["font"], bold=True, align="center", fill=0)
        if date_row:
            _draw_text_aligned(draw, date_row["text"], date_row["x"], date_row["y"] + offset_y, family, 14, bold=False, align="right", fill=0)
        _draw_body_items(draw, bl["items"], family, dy=offset_y)
        if desc["badge"] and badge_y is not None:
            bx = eff_inset["left"] + cur_w / 2 if align == "center" else (w - eff_inset["right"] if align == "right" else eff_inset["left"])
            _draw_badge(draw, desc["badge"], bx, badge_y + offset_y, badge_fs, badge_h, cur_w, align, eff_inset, w, family)

    elif layout == "band-header":
        headline, rest_body = resolve_headline_and_body(desc["title"], desc["body"])
        boxes = _compute_pro_boxes(
            "band-header",
            w=w, h=h, inset=inset, font_scale=font_scale, font_size_px=font_size_px,
            has_title=bool(headline), has_body=bool(rest_body),
        )
        hb = boxes["header_box"]
        if hb and headline:
            draw.rounded_rectangle([hb["x"], hb["y"], hb["x"] + hb["w"] - 1, hb["y"] + hb["h"] - 1], radius=6, fill=0)
            tx = hb["x"] + 12
            tw = hb["w"] - 24
            if has_icon:
                i_sz = max(20, min(38, hb["h"] - 14))
                ix = hb["x"] + 10
                iy = hb["y"] + round((hb["h"] - i_sz) / 2)
                draw_icon(canvas, desc["icon"], ix, iy, i_sz, inverted=True)
                tx = ix + i_sz + 10
                tw = max(20, hb["x"] + hb["w"] - 10 - tx)
            max_tfs = min(round(hb["h"] * 0.72), explicit_title_max) if explicit_title_max else min(round(hb["h"] * 0.56), round(34 * font_scale))
            tfs = _fit_title_font(draw, headline, tw, max_tfs, 13, family)
            _draw_text_centered_in_box(
                draw, headline, tx if has_icon else hb["x"], hb["y"], tw if has_icon else hb["w"], hb["h"],
                family, tfs, bold=True, align="left" if has_icon else "center", fill=255,
            )
            draw.rectangle([hb["x"], hb["y"] + hb["h"] + 3, hb["x"] + hb["w"] - 1, hb["y"] + hb["h"] + 3], fill=0)

        cb = dict(boxes["content_box"])
        if desc["date_text"]:
            _draw_text_aligned(draw, desc["date_text"], cb["x"] + cb["w"], cb["y"], family, 14, bold=False, align="right", fill=0)
            cb["y"] += 20
            cb["h"] = max(12, cb["h"] - 20)

        badge_h = 0
        badge_fs = 16
        if desc["badge"]:
            bmax = min(44, max(14, round(font_size_px * 0.72))) if font_size_px else round(20 * font_scale)
            badge_fs = _fit_title_font(draw, desc["badge"], cb["w"] - 20, bmax, 12, family)
            badge_h = math.ceil(badge_fs * 1.5)

        bottom_res = (qr_side + 6 if qr_side > 0 else 0) + (badge_h + 8 if badge_h > 0 else 0)
        body_avail_h = max(12, cb["h"] - bottom_res)
        bl = _layout_body_block(
            draw,
            body=rest_body, x=cb["x"], y=cb["y"], w=cb["w"], h=body_avail_h,
            align=align, family=family, font_scale=font_scale, font_size_px=font_size_px,
            max_font=max(14, cb["w"] // 17), min_font=11, numbered_steps=numbered_steps,
        )
        body_font = bl["body_font"]
        overflow = bl["overflow"]
        offset_y = _compute_valign_offset(valign, body_avail_h, bl["used_h"])
        _draw_body_items(draw, bl["items"], family, dy=offset_y)
        if desc["badge"]:
            by = cb["y"] + cb["h"] - (qr_side + 6 if qr_side > 0 else 0) - badge_h
            bx = cb["x"] + cb["w"] / 2 if align == "center" else (cb["x"] + cb["w"] if align == "right" else cb["x"])
            _draw_badge(draw, desc["badge"], bx, max(cb["y"], by), badge_fs, badge_h, cb["w"], align, inset, w, family)

    elif layout == "split-icon":
        headline, rest_body = resolve_headline_and_body(desc["title"], desc["body"])
        boxes = _compute_pro_boxes("split-icon", w=w, h=h, inset=inset, font_scale=font_scale, font_size_px=font_size_px)
        lb = boxes["left_box"]
        rb = dict(boxes["right_box"])

        if has_icon:
            sz = boxes["icon_size"]
            ix = lb["x"] + round((lb["w"] - sz) / 2)
            iy = lb["y"] + round((lb["h"] - sz) / 2)
            draw_icon(canvas, desc["icon"], ix, iy, sz)
        else:
            sz = min(72, lb["w"] - 12, lb["h"] - 16)
            ex = lb["x"] + round((lb["w"] - sz) / 2)
            ey = lb["y"] + round((lb["h"] - sz) / 2)
            draw.rounded_rectangle([ex, ey, ex + sz - 1, ey + sz - 1], radius=12, fill=0)
            initial = (headline[:1] or "•").upper()
            _draw_text_centered_in_box(draw, initial, ex, ey, sz, sz, family, round(sz * 0.56), bold=True, align="center", fill=255)

        div = boxes["divider"]
        draw.rectangle([div["x"], div["y0"], div["x"] + 1, div["y1"]], fill=0)

        eff_qr = min(qr_side, rb["w"] * 45 // 100) + 6 if qr_side > 0 else 0
        badge_h = 0
        badge_fs = 15
        if desc["badge"]:
            bmax = min(40, max(13, round(font_size_px * 0.68))) if font_size_px else round(18 * font_scale)
            badge_fs = _fit_title_font(draw, desc["badge"], rb["w"] - 16, bmax, 12, family)
            badge_h = math.ceil(badge_fs * 1.5)

        split_max_tfs = min(explicit_title_max, max(18, math.floor((rb["h"] - eff_qr) * (0.45 if rest_body else 0.78)))) if explicit_title_max else round(32 * font_scale)
        tfs = _fit_title_font(draw, headline, rb["w"], split_max_tfs, 14, family) if headline else 0
        title_used = round(tfs * 1.18 + 8) if headline else 0
        date_used = 18 if desc["date_text"] else 0
        bottom_res = eff_qr + (badge_h + 8 if badge_h > 0 else 0)
        body_avail_h = max(12, rb["h"] - title_used - date_used - bottom_res)

        bl = _layout_body_block(
            draw,
            body=rest_body, x=rb["x"], y=rb["y"] + title_used + date_used, w=rb["w"], h=body_avail_h,
            align=align, family=family, font_scale=font_scale, font_size_px=font_size_px,
            max_font=max(13, rb["w"] // 15), min_font=11, numbered_steps=numbered_steps,
        )
        body_font = bl["body_font"]
        overflow = bl["overflow"]
        total_used_h = title_used + date_used + bl["used_h"] + (badge_h + 8 if badge_h > 0 else 0)
        offset_y = _compute_valign_offset(valign, max(0, rb["h"] - eff_qr), total_used_h)

        cur_y = rb["y"] + offset_y
        if headline:
            tx = rb["x"] + rb["w"] / 2 if align == "center" else (rb["x"] + rb["w"] if align == "right" else rb["x"])
            _draw_text_aligned(draw, headline, tx, cur_y, family, tfs, bold=True, align=align, fill=0)
            rule_y = round(cur_y + tfs * 1.18)
            draw.rectangle([rb["x"], rule_y, rb["x"] + rb["w"] - 1, rule_y + 1], fill=0)
            cur_y += title_used
        if desc["date_text"]:
            _draw_text_aligned(draw, desc["date_text"], rb["x"] + rb["w"], cur_y, family, 13, bold=False, align="right", fill=0)
            cur_y += date_used
        _draw_body_items(draw, bl["items"], family, dy=offset_y)
        if desc["badge"]:
            by = rb["y"] + rb["h"] - eff_qr - badge_h if valign == "top" else min(rb["y"] + rb["h"] - eff_qr - badge_h, cur_y + bl["used_h"] + 8)
            bx = rb["x"] + rb["w"] / 2 if align == "center" else (rb["x"] + rb["w"] if align == "right" else rb["x"])
            _draw_badge(draw, desc["badge"], bx, max(rb["y"], by), badge_fs, badge_h, rb["w"], align, inset, w, family)

    elif layout == "kitchen-grid":
        headline, rest_body = resolve_headline_and_body(desc["title"], desc["body"])
        boxes = _compute_pro_boxes(
            "kitchen-grid",
            w=w, h=h, inset=inset, font_scale=font_scale, font_size_px=font_size_px,
            has_title=bool(headline), has_body=bool(rest_body or desc["meta"]),
        )
        tb = boxes["title_box"]
        if tb and headline:
            tx0 = tb["x"]
            tw = tb["w"]
            if has_icon:
                i_sz = max(20, min(34, tb["h"] - 6))
                draw_icon(canvas, desc["icon"], tb["x"], tb["y"] + round((tb["h"] - i_sz) / 2), i_sz)
                tx0 = tb["x"] + i_sz + 8
                tw = max(20, tb["w"] - i_sz - 8)
            max_tfs = min(round(tb["h"] * 0.76), explicit_title_max) if explicit_title_max else min(round(tb["h"] * 0.72), round(30 * font_scale))
            tfs = _fit_title_font(draw, headline, tw, max_tfs, 13, family)
            _draw_text_centered_in_box(
                draw, headline, tx0 if has_icon else tb["x"], tb["y"], tw if has_icon else tb["w"], tb["h"] - 2,
                family, tfs, bold=True, align="left" if has_icon else "center", fill=0,
            )
            draw.rectangle([tb["x"], tb["y"] + tb["h"] - 2, tb["x"] + tb["w"] - 1, tb["y"] + tb["h"] - 1], fill=0)

        gb = dict(boxes["grid_box"])
        parsed = parse_kitchen_grid_data(body=rest_body, meta=desc["meta"], mode=desc["mode"], badge=desc["badge"])
        usable_h = max(24, gb["h"] - (qr_side + 6 if qr_side > 0 else 0))
        cell_hdr_h = 20

        if parsed["sections"] and len(parsed["sections"]) == 2:
            gap = 8
            top_h = max(44, round((usable_h - gap) * 0.42))
            bot_h = max(44, usable_h - gap - top_h)
            specs = [
                {**parsed["sections"][0], "y": gb["y"], "h": top_h, "steps": False},
                {**parsed["sections"][1], "y": gb["y"] + top_h + gap, "h": bot_h, "steps": numbered_steps},
            ]
            for sec in specs:
                draw.rectangle([gb["x"], sec["y"], gb["x"] + gb["w"] - 1, sec["y"] + sec["h"] - 1], outline=0, width=2)
                draw.rectangle([gb["x"], sec["y"], gb["x"] + gb["w"] - 1, sec["y"] + cell_hdr_h - 1], fill=0)
                _draw_text_centered_in_box(draw, sec["label"], gb["x"] + 8, sec["y"], gb["w"] - 16, cell_hdr_h, family, 12, bold=True, align="left", fill=255)
                sec_body_h = max(14, sec["h"] - cell_hdr_h - 9)
                bl = _layout_body_block(
                    draw, body=sec["text"], x=gb["x"] + 8, y=sec["y"] + cell_hdr_h + 5,
                    w=max(20, gb["w"] - 16), h=sec_body_h, align="left", family=family,
                    font_scale=font_scale, font_size_px=font_size_px, max_font=max(13, gb["w"] // 20),
                    min_font=10, numbered_steps=sec["steps"],
                )
                sec_off = _compute_valign_offset(valign, sec_body_h, bl["used_h"])
                offset_y = max(offset_y, sec_off)
                _draw_body_items(draw, bl["items"], family, dy=sec_off)
                if bl["body_font"] is not None:
                    body_font = bl["body_font"]
                if bl["overflow"]:
                    overflow = bl["overflow"]
        else:
            cur_y = gb["y"]
            rem_h = usable_h
            if parsed["cells"]:
                cols = min(3, len(parsed["cells"]))
                gap_x = 6
                cell_w = (gb["w"] - gap_x * (cols - 1)) // cols
                has_notes = bool(parsed["notes"])
                max_row_h = min(rem_h, max(110, round(font_size_px * 1.55 + cell_hdr_h + 14))) if font_size_px else 110
                row_h = max(54, min(max(82, round(rem_h * 0.5)), round(rem_h * 0.44))) if has_notes else max(58, min(max_row_h, rem_h))
                if not has_notes:
                    offset_y = _compute_valign_offset(valign, rem_h, row_h)
                    cur_y += offset_y
                for i in range(cols):
                    cell = parsed["cells"][i]
                    cx = gb["x"] + i * (cell_w + gap_x)
                    draw.rectangle([cx, cur_y, cx + cell_w - 1, cur_y + row_h - 1], outline=0, width=2)
                    draw.rectangle([cx, cur_y, cx + cell_w - 1, cur_y + cell_hdr_h - 1], fill=0)
                    _draw_text_centered_in_box(draw, cell["label"], cx, cur_y, cell_w, cell_hdr_h, family, 12, bold=True, align="center", fill=255)
                    val_area_h = row_h - cell_hdr_h
                    max_vfs = min(round(val_area_h * 0.72), font_size_px) if font_size_px else min(round(val_area_h * 0.56), round(24 * font_scale))
                    vfs = _fit_title_font(draw, cell["value"], cell_w - 10, max_vfs, 11, family)
                    _draw_text_centered_in_box(draw, cell["value"], cx, cur_y + cell_hdr_h, cell_w, val_area_h, family, vfs, bold=True, align="center", fill=0)
                    if body_font is None:
                        body_font = vfs
                cur_y += row_h + 8
                rem_h = max(0, gb["y"] + usable_h - cur_y)

            if parsed["notes"] and rem_h >= 38:
                draw.rectangle([gb["x"], cur_y, gb["x"] + gb["w"] - 1, cur_y + rem_h - 1], outline=0, width=2)
                draw.rectangle([gb["x"], cur_y, gb["x"] + gb["w"] - 1, cur_y + cell_hdr_h - 1], fill=0)
                _draw_text_centered_in_box(draw, parsed["notes_header"], gb["x"] + 8, cur_y, gb["w"] - 16, cell_hdr_h, family, 12, bold=True, align="left", fill=255)
                notes_avail_h = max(14, rem_h - cell_hdr_h - 10)
                bl = _layout_body_block(
                    draw, body=parsed["notes"], x=gb["x"] + 8, y=cur_y + cell_hdr_h + 6,
                    w=max(20, gb["w"] - 16), h=notes_avail_h, align=align, family=family,
                    font_scale=font_scale, font_size_px=font_size_px, max_font=max(13, gb["w"] // 18),
                    min_font=11, numbered_steps=numbered_steps,
                )
                offset_y = _compute_valign_offset(valign, notes_avail_h, bl["used_h"])
                _draw_body_items(draw, bl["items"], family, dy=offset_y)
                if bl["body_font"] is not None:
                    body_font = bl["body_font"]
                overflow = bl["overflow"]

    else:  # hero-pill
        headline, rest_body = resolve_headline_and_body(desc["title"], desc["body"])
        boxes = _compute_pro_boxes(
            "hero-pill",
            w=w, h=h, inset=inset, font_scale=font_scale, font_size_px=font_size_px,
            has_title=bool(headline), has_body=bool(rest_body),
        )
        cb = dict(boxes["content_box"])
        has_div = bool(headline and rest_body and cb["h"] > 40)
        div_h = 14 if has_div else 0
        date_h = 20 if desc["date_text"] else 0
        badge_h = 0
        badge_fs = 16
        if desc["badge"]:
            bmax = min(44, max(14, round(font_size_px * 0.72))) if font_size_px else round(20 * font_scale)
            badge_fs = _fit_title_font(draw, desc["badge"], cb["w"] - 20, bmax, 12, family)
            badge_h = math.ceil(badge_fs * 1.5)

        qr_res = qr_side + 6 if qr_side > 0 else 0
        bottom_res = qr_res + (badge_h + 8 if badge_h > 0 else 0)
        body_avail_h = max(12, cb["h"] - div_h - date_h - bottom_res)
        bl = _layout_body_block(
            draw, body=rest_body, x=cb["x"], y=cb["y"] + div_h + date_h, w=cb["w"], h=body_avail_h,
            align=align, family=family, font_scale=font_scale, font_size_px=font_size_px,
            max_font=max(14, cb["w"] // 16), min_font=11, numbered_steps=numbered_steps,
        )
        body_font = bl["body_font"]
        overflow = bl["overflow"]

        pb = boxes["pill_box"]
        pill_span = ((pb["y"] - inset["top"]) + pb["h"] + 12) if pb else 0
        stack_used = pill_span + div_h + date_h + bl["used_h"] + (badge_h + 8 if badge_h > 0 else 0)
        offset_y = _compute_valign_offset(valign, max(0, inner_h - qr_res), stack_used)

        if pb and headline:
            py = pb["y"] + offset_y
            i_sz = max(22, min(38, pb["h"] - 16)) if has_icon else 0
            pad_x = 18
            icon_gap = (i_sz + 10) if has_icon else 0
            max_tw = max(24, pb["w"] - pad_x * 2 - icon_gap)
            max_tfs = min(round(pb["h"] * 0.72), explicit_title_max) if explicit_title_max else min(round(pb["h"] * 0.56), round(34 * font_scale))
            tfs = _fit_title_font(draw, headline, max_tw, max_tfs, 14, family)
            measured_w = math.ceil(_measure_text(draw, headline, family, tfs, True))
            pill_w = min(pb["w"], max(round(pb["w"] * 0.62), measured_w + pad_x * 2 + icon_gap))
            pill_x = round(pb["x"] + (pb["w"] - pill_w) / 2)
            rad = min(pb["h"] // 2, 26)
            draw.rounded_rectangle([pill_x, py, pill_x + pill_w - 1, py + pb["h"] - 1], radius=rad, fill=0)
            content_total = measured_w + icon_gap
            start_x = round(pill_x + (pill_w - content_total) / 2)
            if has_icon:
                draw_icon(canvas, desc["icon"], start_x, py + round((pb["h"] - i_sz) / 2), i_sz, inverted=True)
            _draw_text_centered_in_box(draw, headline, start_x + icon_gap, py, measured_w, pb["h"], family, tfs, bold=True, align="left", fill=255)

        flow_y = cb["y"] + offset_y
        if has_div:
            _draw_ornamental_divider(draw, cb["x"] + round(cb["w"] * 0.12), flow_y, round(cb["w"] * 0.76), 10)
            flow_y += div_h
        if desc["date_text"]:
            _draw_text_aligned(draw, desc["date_text"], cb["x"] + cb["w"] / 2, flow_y, family, 14, bold=False, align="center", fill=0)
            flow_y += date_h
        _draw_body_items(draw, bl["items"], family, dy=offset_y)
        if desc["badge"]:
            max_by = h - inset["bottom"] - qr_res - badge_h
            by = max_by if valign == "top" else min(max_by, flow_y + bl["used_h"] + 8)
            bx = cb["x"] + cb["w"] / 2 if align == "center" else (cb["x"] + cb["w"] if align == "right" else cb["x"])
            _draw_badge(draw, desc["badge"], bx, max(inset["top"], by), badge_fs, badge_h, cb["w"], align, inset, w, family)

    if desc["qr_text"] and qr_side > 0:
        _draw_qr(canvas, w - inset["right"] - qr_side, h - inset["bottom"] - qr_side, qr_side, desc["qr_text"])

    img_1bit = to_strict_1bit(canvas, threshold=150)
    out_img = frame_preview(img_1bit) if framed else img_1bit

    meta_out = {
        "mode": desc["mode"],
        "sizeId": size["id"],
        "width_px": w,
        "height_px": h,
        "output_size": list(out_img.size),
        "framed": framed,
        "layout": layout,
        "border": border,
        "icon": desc["icon"],
        "fontFamily": family,
        "align": align,
        "valign": valign,
        "fontSizePx": font_size_px,
        "bodyFont": body_font,
        "offsetY": offset_y,
        "qrSide": qr_side,
        "overflow": overflow,
    }
    return out_img, meta_out
