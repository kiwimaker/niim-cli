"""Catalog of 12 crisp 1-bit vector borders and safe inner margins (`inset`)."""

from __future__ import annotations

import math
from PIL import ImageDraw

BORDERS = (
    "none",
    "thin",
    "double",
    "rounded",
    "corner-marks",
    "kitchen-header",
    "dashed",
    "ticket",
    "ribbon",
    "classic-ornate",
    "bold-frame",
    "notched",
)

BORDER_IDS = set(BORDERS)


def _ticket_notch_radius(w: int, h: int) -> int:
    return min(12, max(6, math.floor(min(w, h) * 0.032)))


def _notched_bevel(w: int, h: int) -> int:
    return min(18, max(8, math.floor(min(w, h) * 0.045)))


def _ribbon_band_height(h: int) -> int:
    return max(22, min(34, round(h * 0.07)))


def get_border_inset(border: str | None, w: int, h: int, base_margin: int = 10) -> dict[str, int]:
    """Return `{top, right, bottom, left}` inset margins in px."""
    m = max(4, round(base_margin))
    bid = border if border in BORDER_IDS else "none"
    if bid == "none":
        return {"top": m, "right": m, "bottom": m, "left": m}

    pad = max(4, math.floor(m * 0.5))
    if bid == "thin":
        ins = max(m, pad + 2 + 7)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "double":
        ins = max(m, pad + 2 + 4 + 2 + 7)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "rounded":
        ins = max(m, pad + 2 + 9)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "corner-marks":
        ins = max(m, pad + 3 + 9)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "kitchen-header":
        side = max(m, pad + 2 + 8)
        band_h = max(24, min(38, round(h * 0.075)))
        return {"top": max(side, pad + band_h + 8), "right": side, "bottom": side, "left": side}
    if bid == "dashed":
        ins = max(m, pad + 2 + 8)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "ticket":
        r = _ticket_notch_radius(w, h)
        side = max(m, pad + r + 10)
        tb = max(m, pad + 2 + 8)
        return {"top": tb, "right": side, "bottom": tb, "left": side}
    if bid == "ribbon":
        side = max(m, pad + 2 + 8)
        band_h = _ribbon_band_height(h)
        return {"top": max(side, pad + band_h + 10), "right": side, "bottom": side, "left": side}
    if bid == "classic-ornate":
        ins = max(m, pad + 11 + 7)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "bold-frame":
        ins = max(m, pad + 10 + 8)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    if bid == "notched":
        c = _notched_bevel(w, h)
        ins = max(m, pad + math.ceil(c * 0.65) + 8)
        return {"top": ins, "right": ins, "bottom": ins, "left": ins}
    return {"top": m, "right": m, "bottom": m, "left": m}


def _fill_rect(draw: ImageDraw.ImageDraw, x: int, y: int, rw: int, rh: int, fill: int = 0) -> None:
    if rw <= 0 or rh <= 0:
        return
    draw.rectangle([x, y, x + rw - 1, y + rh - 1], fill=fill)


def _stroke_rect(draw: ImageDraw.ImageDraw, x: int, y: int, rw: int, rh: int, width: int = 2, fill: int = 0) -> None:
    if rw <= 0 or rh <= 0:
        return
    draw.rectangle([x, y, x + rw - 1, y + rh - 1], outline=fill, width=width)


def _quad_pts(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], steps: int = 12) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def _stroke_notched_rect(draw: ImageDraw.ImageDraw, x: int, y: int, rw: int, rh: int, bevel: int, width: int = 2) -> None:
    c = max(2, min(bevel, rw // 4, rh // 4))
    pts = [
        (x + c, y),
        (x + rw - c, y),
        (x + rw, y + c),
        (x + rw, y + rh - c),
        (x + rw - c, y + rh),
        (x + c, y + rh),
        (x, y + rh - c),
        (x, y + c),
        (x + c, y),
    ]
    draw.line(pts, fill=0, width=width, joint="curve")


def draw_border(draw: ImageDraw.ImageDraw, border: str | None, w: int, h: int, margin: int = 10) -> None:
    """Draw the selected border in pure black (0) on an 'L' or '1' image."""
    bid = border if border in BORDER_IDS else "none"
    if bid == "none":
        return

    base_margin = max(4, round(margin))
    pad = max(4, math.floor(base_margin * 0.5))

    if bid == "thin":
        _stroke_rect(draw, pad, pad, w - 2 * pad, h - 2 * pad, width=2)
    elif bid == "double":
        _stroke_rect(draw, pad, pad, w - 2 * pad, h - 2 * pad, width=2)
        inner = pad + 6
        _stroke_rect(draw, inner, inner, w - 2 * inner, h - 2 * inner, width=2)
    elif bid == "rounded":
        radius = min(18, max(8, math.floor(min(w, h) * 0.06)))
        draw.rounded_rectangle([pad, pad, w - pad - 1, h - pad - 1], radius=radius, outline=0, width=2)
    elif bid == "corner-marks":
        arm = min(28, max(14, math.floor(min(w, h) * 0.1)))
        t = 3
        _fill_rect(draw, pad, pad, arm, t)
        _fill_rect(draw, pad, pad, t, arm)
        _fill_rect(draw, w - pad - arm, pad, arm, t)
        _fill_rect(draw, w - pad - t, pad, t, arm)
        _fill_rect(draw, pad, h - pad - t, arm, t)
        _fill_rect(draw, pad, h - pad - arm, t, arm)
        _fill_rect(draw, w - pad - arm, h - pad - t, arm, t)
        _fill_rect(draw, w - pad - t, h - pad - arm, t, arm)
    elif bid == "kitchen-header":
        band_h = max(24, min(38, round(h * 0.075)))
        _stroke_rect(draw, pad, pad, w - 2 * pad, h - 2 * pad, width=2)
        _fill_rect(draw, pad, pad, w - 2 * pad, band_h, fill=0)
        cx = round(w / 2)
        cy = round(pad + band_h / 2)
        d = max(4, math.floor(band_h * 0.22))
        draw.polygon([(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)], fill=255)
        dash_w = min(36, max(14, math.floor(w * 0.1)))
        _fill_rect(draw, cx - d - 8 - dash_w, cy - 1, dash_w, 2, fill=255)
        _fill_rect(draw, cx + d + 8, cy - 1, dash_w, 2, fill=255)
        _fill_rect(draw, pad + 6, pad + band_h + 3, w - 2 * (pad + 6), 1, fill=0)
    elif bid == "dashed":
        dash = max(6, min(12, round(min(w, h) * 0.03)))
        gap = max(4, round(dash * 0.6))
        step = dash + gap
        rw = w - 2 * pad
        rh = h - 2 * pad
        for px in range(pad, pad + rw, step):
            ln = min(dash, pad + rw - px)
            _fill_rect(draw, px, pad, ln, 2)
            _fill_rect(draw, px, pad + rh - 2, ln, 2)
        for py in range(pad, pad + rh, step):
            ln = min(dash, pad + rh - py)
            _fill_rect(draw, pad, py, 2, ln)
            _fill_rect(draw, pad + rw - 2, py, 2, ln)
    elif bid == "ticket":
        r = _ticket_notch_radius(w, h)
        x0 = pad + 1
        y0 = pad + 1
        rw = w - 2 * x0
        rh = h - 2 * y0
        cy = round(h / 2)
        pts: list[tuple[float, float]] = [(x0, y0), (x0 + rw, y0), (x0 + rw, cy - r)]
        pts.extend(_quad_pts((x0 + rw, cy - r), (x0 + rw - r, cy - r), (x0 + rw - r, cy)))
        pts.extend(_quad_pts((x0 + rw - r, cy), (x0 + rw - r, cy + r), (x0 + rw, cy + r)))
        pts.extend([(x0 + rw, y0 + rh), (x0, y0 + rh), (x0, cy + r)])
        pts.extend(_quad_pts((x0, cy + r), (x0 + r, cy + r), (x0 + r, cy)))
        pts.extend(_quad_pts((x0 + r, cy), (x0 + r, cy - r), (x0, cy - r)))
        pts.append((x0, y0))
        draw.line(pts, fill=0, width=2)
        dot_x1 = x0 + r + 4
        dot_x2 = x0 + rw - r - 6
        for py in range(y0 + 10, y0 + rh - 10, 10):
            _fill_rect(draw, dot_x1, py, 2, 4)
            _fill_rect(draw, dot_x2, py, 2, 4)
    elif bid == "ribbon":
        band_h = _ribbon_band_height(h)
        _stroke_rect(draw, pad, pad, w - 2 * pad, h - 2 * pad, width=2)
        _fill_rect(draw, pad, pad, w - 2 * pad, band_h, fill=0)
        line_y = pad + band_h - 5
        _fill_rect(draw, pad + 8, line_y, w - 2 * (pad + 8), 2, fill=255)
        cx = round(w / 2)
        dot_y = round(pad + (band_h - 6) / 2) - 2
        _fill_rect(draw, cx - 14, dot_y, 4, 4, fill=255)
        _fill_rect(draw, cx - 2, dot_y, 4, 4, fill=255)
        _fill_rect(draw, cx + 10, dot_y, 4, 4, fill=255)
        _fill_rect(draw, pad, pad + band_h, 10, 4, fill=0)
        _fill_rect(draw, w - pad - 10, pad + band_h, 10, 4, fill=0)
    elif bid == "classic-ornate":
        _stroke_rect(draw, pad, pad, w - 2 * pad, h - 2 * pad, width=2)
        inner = pad + 5
        _stroke_rect(draw, inner, inner, w - 2 * inner, h - 2 * inner, width=1)
        sz = 9
        for cx, cy in (
            (pad + 2, pad + 2),
            (w - pad - 2 - sz, pad + 2),
            (pad + 2, h - pad - 2 - sz),
            (w - pad - 2 - sz, h - pad - 2 - sz),
        ):
            _fill_rect(draw, cx, cy, sz, sz, fill=0)
            _fill_rect(draw, cx + 3, cy + 3, 3, 3, fill=255)
    elif bid == "bold-frame":
        thick = 6
        _fill_rect(draw, pad, pad, w - 2 * pad, thick)
        _fill_rect(draw, pad, h - pad - thick, w - 2 * pad, thick)
        _fill_rect(draw, pad, pad, thick, h - 2 * pad)
        _fill_rect(draw, w - pad - thick, pad, thick, h - 2 * pad)
        inner = pad + thick + 3
        _stroke_rect(draw, inner, inner, w - 2 * inner, h - 2 * inner, width=2)
    elif bid == "notched":
        c = _notched_bevel(w, h)
        _stroke_notched_rect(draw, pad + 1, pad + 1, w - 2 * (pad + 1), h - 2 * (pad + 1), c, width=3)
        inner = pad + 5
        _stroke_notched_rect(draw, inner, inner, w - 2 * inner, h - 2 * inner, max(4, c - 3), width=1)
