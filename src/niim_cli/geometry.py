"""Print geometry, +90° clockwise rotation, and 1-bit MSB-first packing.

NIIMBOT B1 Pro hardware (300 dpi), 50 × 30 mm roll:
- Fixed thermal printhead (physical X axis): 50 mm = 576 px
- Paper feed direction (physical Y axis):    30 mm = 354 px
- Landscape label (`T50x30`): 576×354 px, 0° rotation
- Portrait label (`T30x50v`): 354×576 px, +90° clockwise → 576×354 px
  Exact pixel transform:
      +90° clockwise: (x, y) → (H - 1 - y, x), output size H × W
  In Pillow, `Image.Transpose.ROTATE_270` performs this exact lossless +90° clockwise rotation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from PIL import Image

PHYSICAL_W_PX = 576
PHYSICAL_H_PX = 354
VERTICAL_W_PX = 354
VERTICAL_H_PX = 576

SIZES: dict[str, dict] = {
    "T50x30": {
        "id": "T50x30",
        "label": "50 × 30 mm (landscape)",
        "w_mm": 50,
        "h_mm": 30,
        "w_px": PHYSICAL_W_PX,
        "h_px": PHYSICAL_H_PX,
        "print_w_px": PHYSICAL_W_PX,
        "print_h_px": PHYSICAL_H_PX,
        "rotate": 0,
        "margin": 10,
        "dpi": 300,
    },
    "T30x50v": {
        "id": "T30x50v",
        "label": "30 × 50 mm (portrait)",
        "w_mm": 30,
        "h_mm": 50,
        "w_px": VERTICAL_W_PX,
        "h_px": VERTICAL_H_PX,
        "print_w_px": PHYSICAL_W_PX,
        "print_h_px": PHYSICAL_H_PX,
        "rotate": 90,
        "margin": 10,
        "dpi": 300,
    },
}


@dataclass(frozen=True)
class PreparedPrintImage:
    image: Image.Image  # mode "1", physical dimensions (e.g., 576×354)
    source_size: tuple[int, int]
    physical_size: tuple[int, int]
    rotated_deg: int
    packed_buf: bytes
    stride: int
    black_pixels: int


def resolve_size(size_id: str | None = None, orientation: str | None = None) -> dict:
    """Resolve logical/physical size descriptor for T50x30 or T30x50v."""
    if size_id:
        key = size_id.strip()
        if key in SIZES:
            return dict(SIZES[key])
        low = key.lower()
        if low in ("vertical", "portrait", "v", "30x50", "t30x50", "t30x50v"):
            return dict(SIZES["T30x50v"])
        if low in ("horizontal", "landscape", "h", "50x30", "t50x30"):
            return dict(SIZES["T50x30"])
    if orientation:
        low = orientation.strip().lower()
        if low in ("vertical", "portrait", "v"):
            return dict(SIZES["T30x50v"])
        if low in ("horizontal", "landscape", "h"):
            return dict(SIZES["T50x30"])
    return dict(SIZES["T30x50v"])


def rotate_clockwise_90(img: Image.Image) -> Image.Image:
    """Rotate exactly +90° clockwise with no interpolation: (x, y) → (H - 1 - y, x)."""
    return img.transpose(Image.Transpose.ROTATE_270)


def to_strict_1bit(img: Image.Image, threshold: int = 128) -> Image.Image:
    """Convert any image (RGBA/RGB/L/1) to strict 1-bit (#000 / #fff).

    Composites transparency over white and thresholds ITU-R BT.601 luminance (< threshold → black).
    """
    if img.mode == "1":
        return img.copy()
    rgba = img.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    composed = Image.alpha_composite(bg, rgba).convert("L")
    return composed.point(lambda p: 0 if p < threshold else 255, mode="1")


def pack_image_1bit(img_1bit: Image.Image) -> tuple[bytes, int, int]:
    """Pack a Pillow mode '1' image into MSB-first bit rows (bit=1 is black)."""
    if img_1bit.mode != "1":
        img_1bit = to_strict_1bit(img_1bit)
    w, h = img_1bit.size
    stride = (w + 7) >> 3
    buf = bytearray(stride * h)
    px = img_1bit.load()
    black = 0
    for y in range(h):
        row_off = y * stride
        for x in range(w):
            if px[x, y] == 0:
                buf[row_off + (x >> 3)] |= 0x80 >> (x & 7)
                black += 1
    return bytes(buf), stride, black


def prepare_image_for_print(
    image_or_path: Image.Image | str | Path,
    *,
    auto_rotate: bool = True,
    threshold: int = 128,
) -> PreparedPrintImage:
    """Validate, convert to 1-bit, and auto-rotate +90° clockwise if portrait (354×576 → 576×354)."""
    if isinstance(image_or_path, (str, Path)):
        src = Image.open(image_or_path)
        src.load()
    else:
        src = image_or_path

    src_w, src_h = src.size
    img_1bit = to_strict_1bit(src, threshold=threshold)

    rotated_deg = 0
    if auto_rotate and (src_w, src_h) == (VERTICAL_W_PX, VERTICAL_H_PX):
        img_1bit = rotate_clockwise_90(img_1bit)
        rotated_deg = 90
    elif auto_rotate and src_h > src_w and src_h <= PHYSICAL_W_PX and src_w <= PHYSICAL_H_PX:
        img_1bit = rotate_clockwise_90(img_1bit)
        rotated_deg = 90

    phys_w, phys_h = img_1bit.size
    if phys_w > PHYSICAL_W_PX:
        raise ValueError(
            f"Physical width ({phys_w} px) exceeds the NIIMBOT B1 Pro printhead ({PHYSICAL_W_PX} px). "
            f"Use 354×576 (portrait) or 576×354 (landscape)."
        )

    packed_buf, stride, black = pack_image_1bit(img_1bit)
    return PreparedPrintImage(
        image=img_1bit,
        source_size=(src_w, src_h),
        physical_size=(phys_w, phys_h),
        rotated_deg=rotated_deg,
        packed_buf=packed_buf,
        stride=stride,
        black_pixels=black,
    )
