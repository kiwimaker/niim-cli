"""Pack of 34 crisp 1-bit vector icons on a 24×24 grid."""

from __future__ import annotations

import math
from typing import Callable
from PIL import Image, ImageDraw

ICON_IDS = {
    # Cocina (14)
    "pot", "utensils", "snowflake", "fridge", "microwave", "flame", "clock",
    "leaf", "fish", "meat", "bread", "coffee", "jar", "bottle",
    # Casa (14)
    "box", "wrench", "plug", "bulb", "folder", "book", "shirt",
    "first-aid", "spray", "plant", "key", "battery", "wifi", "usb",
    # Generales (6)
    "star", "heart", "warning", "check", "recycle", "gift",
}

ICON_POSITION_IDS = {"auto", "title-left", "header-center", "top-left", "top-right"}


class _IconCanvas:
    """Mini Canvas2D-like drawing API over Pillow (24×24 grid with supersampling)."""

    def __init__(self, size: int, fg: int = 0, bg: int = 255) -> None:
        self.ss = 3
        self.size = size
        self.dim = size * self.ss
        self.scale = self.dim / 24.0
        self.fg = fg
        self.bg = bg
        self.img = Image.new("L", (self.dim, self.dim), bg)
        self.draw = ImageDraw.Draw(self.img)
        self.stroke_w = max(2, int(round(2.1 * self.scale)))
        self._path: list[tuple[float, float]] = []

    def _p(self, x: float, y: float) -> tuple[float, float]:
        return (x * self.scale, y * self.scale)

    def line(self, x1: float, y1: float, x2: float, y2: float, color: int | None = None) -> None:
        c = self.fg if color is None else color
        p1, p2 = self._p(x1, y1), self._p(x2, y2)
        self.draw.line([p1, p2], fill=c, width=self.stroke_w)
        r = self.stroke_w / 2.0
        self.draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=c)
        self.draw.ellipse([p2[0] - r, p2[1] - r, p2[0] + r, p2[1] + r], fill=c)

    def circle(self, cx: float, cy: float, r: float, fill: bool = False, color: int | None = None) -> None:
        c = self.fg if color is None else color
        px, py = self._p(cx, cy)
        rr = r * self.scale
        bbox = [px - rr, py - rr, px + rr, py + rr]
        if fill:
            self.draw.ellipse(bbox, fill=c)
        else:
            self.draw.ellipse(bbox, outline=c, width=self.stroke_w)

    def stroke_rect(self, x: float, y: float, w: float, h: float, color: int | None = None) -> None:
        c = self.fg if color is None else color
        x1, y1 = self._p(x, y)
        x2, y2 = self._p(x + w, y + h)
        self.draw.rectangle([x1, y1, x2, y2], outline=c, width=self.stroke_w)

    def fill_rect(self, x: float, y: float, w: float, h: float, color: int | None = None) -> None:
        c = self.fg if color is None else color
        x1, y1 = self._p(x, y)
        x2, y2 = self._p(x + w, y + h)
        self.draw.rectangle([x1, y1, x2, y2], fill=c)

    def round_rect(self, x: float, y: float, w: float, h: float, r: float, fill: bool = False, color: int | None = None) -> None:
        c = self.fg if color is None else color
        x1, y1 = self._p(x, y)
        x2, y2 = self._p(x + w, y + h)
        rad = min(r, w / 2, h / 2) * self.scale
        if fill:
            self.draw.rounded_rectangle([x1, y1, x2, y2], radius=rad, fill=c)
        else:
            self.draw.rounded_rectangle([x1, y1, x2, y2], radius=rad, outline=c, width=self.stroke_w)

    def begin(self) -> None:
        self._path = []

    def move_to(self, x: float, y: float) -> None:
        self._path = [self._p(x, y)]

    def line_to(self, x: float, y: float) -> None:
        self._path.append(self._p(x, y))

    def quad_to(self, cx: float, cy: float, x: float, y: float, steps: int = 12) -> None:
        if not self._path:
            self.move_to(x, y)
            return
        p0 = self._path[-1]
        p1 = self._p(cx, cy)
        p2 = self._p(x, y)
        for i in range(1, steps + 1):
            t = i / steps
            mt = 1.0 - t
            self._path.append((
                mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1],
            ))

    def arc(self, cx: float, cy: float, r: float, a0: float, a1: float, steps: int = 24) -> None:
        if a1 < a0:
            a1 += 2 * math.pi
        for i in range(steps + 1):
            ang = a0 + (a1 - a0) * (i / steps)
            pt = self._p(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
            self._path.append(pt)

    def close(self) -> None:
        if len(self._path) >= 2:
            self._path.append(self._path[0])

    def stroke(self, color: int | None = None) -> None:
        c = self.fg if color is None else color
        if len(self._path) >= 2:
            self.draw.line(self._path, fill=c, width=self.stroke_w, joint="curve")

    def fill(self, color: int | None = None) -> None:
        c = self.fg if color is None else color
        if len(self._path) >= 3:
            self.draw.polygon(self._path, fill=c)

    def finalize(self) -> Image.Image:
        small = self.img.resize((self.size, self.size), Image.Resampling.LANCZOS)
        return small.point(lambda p: 0 if p < 128 else 255, mode="L")


def _draw_pot(c: _IconCanvas) -> None:
    c.line(4, 8, 20, 8)
    c.line(10, 5, 14, 5)
    c.line(12, 5, 12, 8)
    c.round_rect(5, 10, 14, 10, 2.5)
    c.line(2, 12, 5, 12)
    c.line(19, 12, 22, 12)


def _draw_utensils(c: _IconCanvas) -> None:
    c.line(6, 3, 6, 9)
    c.line(8.5, 3, 8.5, 9)
    c.line(11, 3, 11, 9)
    c.line(6, 9, 11, 9)
    c.line(8.5, 9, 8.5, 21)
    c.begin()
    c.move_to(16.5, 21)
    c.line_to(16.5, 3)
    c.quad_to(20.5, 5, 20.5, 11)
    c.line_to(16.5, 13)
    c.stroke()


def _draw_snowflake(c: _IconCanvas) -> None:
    c.line(12, 2.5, 12, 21.5)
    c.line(3.8, 7.2, 20.2, 16.8)
    c.line(20.2, 7.2, 3.8, 16.8)
    c.line(9.5, 5, 12, 7.2)
    c.line(14.5, 5, 12, 7.2)
    c.line(9.5, 19, 12, 16.8)
    c.line(14.5, 19, 12, 16.8)
    c.line(5.5, 10.5, 7.8, 9.5)
    c.line(18.5, 13.5, 16.2, 14.5)
    c.circle(12, 12, 2, fill=True)


def _draw_fridge(c: _IconCanvas) -> None:
    c.round_rect(5, 2.5, 14, 19, 2)
    c.line(5, 9.5, 19, 9.5)
    c.line(8.5, 5.5, 8.5, 7.5)
    c.line(8.5, 12, 8.5, 16)


def _draw_microwave(c: _IconCanvas) -> None:
    c.round_rect(2.5, 5, 19, 14, 2)
    c.round_rect(5, 7.5, 10, 9, 1)
    c.line(7.5, 10.5, 12.5, 10.5)
    c.line(7.5, 13.5, 12.5, 13.5)
    c.circle(18.2, 9.5, 1.1, fill=True)
    c.circle(18.2, 13, 1.1, fill=True)
    c.line(17.2, 16, 19.2, 16)


def _draw_flame(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(12, 2.5)
    c.quad_to(19, 8.5, 19, 14.5)
    c.quad_to(19, 21, 12, 21)
    c.quad_to(5, 21, 5, 14.5)
    c.quad_to(5, 10, 9.5, 6.5)
    c.quad_to(9.5, 10, 12, 10)
    c.quad_to(10.5, 6, 12, 2.5)
    c.close()
    c.fill(c.fg)
    c.begin()
    c.move_to(12, 12.5)
    c.quad_to(15, 15, 14.5, 17.5)
    c.quad_to(13.5, 19, 12, 19)
    c.quad_to(10.5, 19, 9.5, 17.5)
    c.quad_to(9, 15, 12, 12.5)
    c.close()
    c.fill(c.bg)


def _draw_clock(c: _IconCanvas) -> None:
    c.circle(12, 12, 9, fill=False)
    c.line(12, 12, 12, 6.5)
    c.line(12, 12, 16.5, 14)
    c.circle(12, 12, 1.2, fill=True)


def _draw_leaf(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(5, 19)
    c.quad_to(4, 6, 19, 4)
    c.quad_to(18, 19, 5, 19)
    c.close()
    c.stroke()
    c.line(4, 20, 16, 8)
    c.line(10, 14, 10, 10.5)
    c.line(13, 11, 16.5, 11)


def _draw_fish(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(21, 12)
    c.quad_to(16, 5.5, 8.5, 12)
    c.quad_to(16, 18.5, 21, 12)
    c.close()
    c.stroke()
    c.begin()
    c.move_to(8.5, 12)
    c.line_to(3.5, 7.5)
    c.line_to(3.5, 16.5)
    c.close()
    c.fill()
    c.circle(16.5, 11, 1.2, fill=True)


def _draw_meat(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(8, 16)
    c.quad_to(4, 10, 10, 5.5)
    c.quad_to(16, 2.5, 19.5, 7.5)
    c.quad_to(21.5, 13, 15.5, 16.5)
    c.quad_to(11, 19, 8, 16)
    c.close()
    c.stroke()
    c.line(8, 16, 4.5, 19.5)
    c.circle(4, 20, 1.6, fill=True)
    c.circle(14, 10, 2, fill=False)


def _draw_bread(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(4, 18)
    c.line_to(4, 13)
    c.quad_to(4, 6, 12, 6)
    c.quad_to(20, 6, 20, 13)
    c.line_to(20, 18)
    c.close()
    c.stroke()
    c.line(8.5, 8.5, 10, 12)
    c.line(12, 8, 13.5, 12)
    c.line(15.5, 9, 16.8, 12)


def _draw_coffee(c: _IconCanvas) -> None:
    c.round_rect(4, 9, 12, 10, 2.5)
    c.begin()
    c.move_to(16, 11)
    c.quad_to(21, 11, 21, 14)
    c.quad_to(21, 17, 16, 17)
    c.stroke()
    c.line(8, 3.5, 8, 6.5)
    c.line(12, 3.5, 12, 6.5)
    c.line(3, 21, 17, 21)


def _draw_jar(c: _IconCanvas) -> None:
    c.round_rect(7, 3, 10, 3.5, 1, fill=True)
    c.round_rect(5.5, 7, 13, 14, 3)
    c.fill_rect(8.5, 11.5, 7, 5)


def _draw_bottle(c: _IconCanvas) -> None:
    c.fill_rect(9.5, 2.5, 5, 2.5)
    c.begin()
    c.move_to(10, 5)
    c.line_to(10, 9)
    c.line_to(6.5, 12.5)
    c.line_to(6.5, 21)
    c.line_to(17.5, 21)
    c.line_to(17.5, 12.5)
    c.line_to(14, 9)
    c.line_to(14, 5)
    c.close()
    c.stroke()
    c.line(6.5, 15.5, 17.5, 15.5)


def _draw_box(c: _IconCanvas) -> None:
    c.stroke_rect(3.5, 8, 17, 12.5)
    c.stroke_rect(2.5, 4, 19, 4)
    c.line(9.5, 12.5, 14.5, 12.5)


def _draw_wrench(c: _IconCanvas) -> None:
    c.line(5.5, 18.5, 14.5, 9.5)
    c.begin()
    c.arc(16.5, 7.5, 4, math.pi * 0.2, math.pi * 1.65)
    c.stroke()
    c.circle(5.5, 18.5, 2, fill=True)


def _draw_plug(c: _IconCanvas) -> None:
    c.line(9, 3, 9, 8)
    c.line(15, 3, 15, 8)
    c.begin()
    c.move_to(6, 8)
    c.line_to(18, 8)
    c.line_to(18, 12)
    c.quad_to(18, 16.5, 12, 16.5)
    c.quad_to(6, 16.5, 6, 12)
    c.close()
    c.fill()
    c.line(12, 16.5, 12, 21.5)


def _draw_bulb(c: _IconCanvas) -> None:
    c.begin()
    c.arc(12, 9.5, 6, math.pi * 0.72, math.pi * 0.28)
    c.line_to(15, 16)
    c.line_to(9, 16)
    c.close()
    c.stroke()
    c.line(9.5, 18.5, 14.5, 18.5)
    c.line(10.5, 21, 13.5, 21)


def _draw_folder(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(3, 6)
    c.line_to(9.5, 6)
    c.line_to(11.5, 8.5)
    c.line_to(21, 8.5)
    c.line_to(21, 19.5)
    c.line_to(3, 19.5)
    c.close()
    c.stroke()


def _draw_book(c: _IconCanvas) -> None:
    c.round_rect(4.5, 3, 15, 18, 1.5)
    c.line(8, 3, 8, 21)
    c.line(11, 8, 16.5, 8)
    c.line(11, 12, 16.5, 12)


def _draw_shirt(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(8, 4)
    c.quad_to(12, 7.5, 16, 4)
    c.line_to(21, 7.5)
    c.line_to(19, 12)
    c.line_to(16.5, 10.5)
    c.line_to(16.5, 20.5)
    c.line_to(7.5, 20.5)
    c.line_to(7.5, 10.5)
    c.line_to(5, 12)
    c.line_to(3, 7.5)
    c.close()
    c.stroke()


def _draw_first_aid(c: _IconCanvas) -> None:
    c.round_rect(3, 6.5, 18, 14, 2)
    c.round_rect(8.5, 3.5, 7, 3, 1)
    c.fill_rect(10.5, 9.5, 3, 8)
    c.fill_rect(8, 12, 8, 3)


def _draw_spray(c: _IconCanvas) -> None:
    c.line(9, 4, 15.5, 4)
    c.line(11, 4, 11, 8)
    c.line(15.5, 4, 17, 7)
    c.circle(19.5, 4, 1, fill=True)
    c.circle(21, 6.5, 1, fill=True)
    c.begin()
    c.move_to(8.5, 8)
    c.line_to(13.5, 8)
    c.line_to(15.5, 12.5)
    c.line_to(15.5, 21)
    c.line_to(6.5, 21)
    c.line_to(6.5, 12.5)
    c.close()
    c.stroke()


def _draw_plant(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(6.5, 14)
    c.line_to(17.5, 14)
    c.line_to(15.5, 21)
    c.line_to(8.5, 21)
    c.close()
    c.fill()
    c.line(12, 14, 12, 6)
    c.begin()
    c.move_to(12, 11)
    c.quad_to(5, 10, 5.5, 5.5)
    c.quad_to(10.5, 5.5, 12, 11)
    c.stroke()
    c.begin()
    c.move_to(12, 9)
    c.quad_to(19, 8, 18.5, 3.5)
    c.quad_to(13.5, 3.5, 12, 9)
    c.stroke()


def _draw_key(c: _IconCanvas) -> None:
    c.circle(8, 12, 4.5, fill=False)
    c.line(12.5, 12, 21, 12)
    c.line(17, 12, 17, 15.5)
    c.line(20, 12, 20, 15.5)


def _draw_battery(c: _IconCanvas) -> None:
    c.round_rect(3, 7, 16, 10, 1.5)
    c.fill_rect(19.5, 9.5, 2.5, 5)
    c.fill_rect(6, 9.5, 3, 5)
    c.fill_rect(10.5, 9.5, 3, 5)
    c.fill_rect(15, 9.5, 1.8, 5)


def _draw_wifi(c: _IconCanvas) -> None:
    for r in (12, 8, 4.2):
        c.begin()
        c.arc(12, 18.5, r, math.pi * 1.22, math.pi * 1.78)
        c.stroke()
    c.circle(12, 19, 1.8, fill=True)


def _draw_usb(c: _IconCanvas) -> None:
    c.stroke_rect(8, 3, 8, 6)
    c.fill_rect(10, 5, 1.4, 2)
    c.fill_rect(12.6, 5, 1.4, 2)
    c.round_rect(6.5, 9, 11, 8.5, 2, fill=True)
    c.line(12, 17.5, 12, 21.5)


def _draw_star(c: _IconCanvas) -> None:
    c.begin()
    for i in range(10):
        ang = -math.pi / 2 + (i * math.pi) / 5
        r = 9.5 if i % 2 == 0 else 4.2
        px = 12 + math.cos(ang) * r
        py = 12.5 + math.sin(ang) * r
        if i == 0:
            c.move_to(px, py)
        else:
            c.line_to(px, py)
    c.close()
    c.fill()


def _draw_heart(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(12, 20.5)
    c.quad_to(3, 14.5, 3.5, 8.5)
    c.quad_to(4, 3.5, 8.5, 4)
    c.quad_to(11, 4.3, 12, 7)
    c.quad_to(13, 4.3, 15.5, 4)
    c.quad_to(20, 3.5, 20.5, 8.5)
    c.quad_to(21, 14.5, 12, 20.5)
    c.close()
    c.fill()


def _draw_warning(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(12, 3)
    c.line_to(21.5, 20)
    c.line_to(2.5, 20)
    c.close()
    c.stroke()
    c.line(12, 9, 12, 14.5)
    c.circle(12, 17.3, 1.2, fill=True)


def _draw_check(c: _IconCanvas) -> None:
    c.circle(12, 12, 9.2, fill=False)
    c.begin()
    c.move_to(7.5, 12.2)
    c.line_to(10.8, 15.5)
    c.line_to(16.8, 8.8)
    c.stroke()


def _draw_recycle(c: _IconCanvas) -> None:
    c.begin()
    c.move_to(12, 3.5)
    c.line_to(20, 18.5)
    c.line_to(4, 18.5)
    c.close()
    c.stroke()
    c.line(10, 6.5, 12, 3.5)
    c.line(14.5, 6, 12, 3.5)
    c.line(17, 15.5, 20, 18.5)
    c.line(16.5, 19.5, 20, 18.5)
    c.line(6.5, 15, 4, 18.5)
    c.line(7.5, 19.5, 4, 18.5)


def _draw_gift(c: _IconCanvas) -> None:
    c.stroke_rect(4, 9.5, 16, 11.5)
    c.stroke_rect(3, 6.5, 18, 3)
    c.line(12, 6.5, 12, 21)
    c.circle(9.5, 4.8, 2, fill=False)
    c.circle(14.5, 4.8, 2, fill=False)


_DRAWERS: dict[str, Callable[[_IconCanvas], None]] = {
    "pot": _draw_pot,
    "utensils": _draw_utensils,
    "snowflake": _draw_snowflake,
    "fridge": _draw_fridge,
    "microwave": _draw_microwave,
    "flame": _draw_flame,
    "clock": _draw_clock,
    "leaf": _draw_leaf,
    "fish": _draw_fish,
    "meat": _draw_meat,
    "bread": _draw_bread,
    "coffee": _draw_coffee,
    "jar": _draw_jar,
    "bottle": _draw_bottle,
    "box": _draw_box,
    "wrench": _draw_wrench,
    "plug": _draw_plug,
    "bulb": _draw_bulb,
    "folder": _draw_folder,
    "book": _draw_book,
    "shirt": _draw_shirt,
    "first-aid": _draw_first_aid,
    "spray": _draw_spray,
    "plant": _draw_plant,
    "key": _draw_key,
    "battery": _draw_battery,
    "wifi": _draw_wifi,
    "usb": _draw_usb,
    "star": _draw_star,
    "heart": _draw_heart,
    "warning": _draw_warning,
    "check": _draw_check,
    "recycle": _draw_recycle,
    "gift": _draw_gift,
}


def draw_icon(
    canvas_img: Image.Image,
    icon_id: str | None,
    x: int,
    y: int,
    size: int,
    *,
    inverted: bool = False,
) -> bool:
    """Draw a 1-bit icon onto `canvas_img` (mode 'L') at `(x, y, size, size)`."""
    if not icon_id or icon_id not in _DRAWERS:
        return False
    s = max(8, int(round(size)))
    fg = 255 if inverted else 0
    bg = 0 if inverted else 255
    ic = _IconCanvas(s, fg=fg, bg=bg)
    _DRAWERS[icon_id](ic)
    rendered = ic.finalize()
    canvas_img.paste(rendered, (int(round(x)), int(round(y))))
    return True
