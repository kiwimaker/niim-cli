"""Tests for print geometry, +90° clockwise rotation, and 1-bit MSB-first packing."""

from __future__ import annotations

import pytest
from PIL import Image

from niim_cli.geometry import (
    PHYSICAL_H_PX,
    PHYSICAL_W_PX,
    VERTICAL_H_PX,
    VERTICAL_W_PX,
    pack_image_1bit,
    prepare_image_for_print,
    rotate_clockwise_90,
    to_strict_1bit,
)


def test_rotate_clockwise_90_exact_corners():
    # Portrait 354×576 image with black pixels at known coordinates.
    # After +90° clockwise: (x, y) -> (H - 1 - y, x) in output size H × W = 576 × 354:
    #   (0, 0)     -> (575, 0)
    #   (353, 0)   -> (575, 353)
    #   (10, 20)   -> (555, 10)
    img = Image.new("1", (VERTICAL_W_PX, VERTICAL_H_PX), 1)  # 1 = white in mode '1'
    px = img.load()
    px[0, 0] = 0
    px[VERTICAL_W_PX - 1, 0] = 0
    px[10, 20] = 0

    rot = rotate_clockwise_90(img)
    assert rot.size == (PHYSICAL_W_PX, PHYSICAL_H_PX)
    rpx = rot.load()
    assert rpx[VERTICAL_H_PX - 1 - 0, 0] == 0
    assert rpx[VERTICAL_H_PX - 1 - 0, VERTICAL_W_PX - 1] == 0
    assert rpx[VERTICAL_H_PX - 1 - 20, 10] == 0
    # Unset corner remains white
    assert rpx[0, 0] != 0


def test_prepare_vertical_auto_rotates_to_physical_576x354():
    img = Image.new("RGB", (VERTICAL_W_PX, VERTICAL_H_PX), (255, 255, 255))
    img.putpixel((5, 10), (0, 0, 0))
    prep = prepare_image_for_print(img)
    assert prep.source_size == (354, 576)
    assert prep.physical_size == (576, 354)
    assert prep.rotated_deg == 90
    assert prep.stride == 72
    assert prep.black_pixels == 1
    assert prep.image.load()[576 - 1 - 10, 5] == 0


def test_prepare_horizontal_does_not_rotate():
    img = Image.new("RGB", (PHYSICAL_W_PX, PHYSICAL_H_PX), (255, 255, 255))
    img.putpixel((0, 0), (0, 0, 0))
    prep = prepare_image_for_print(img)
    assert prep.source_size == (576, 354)
    assert prep.physical_size == (576, 354)
    assert prep.rotated_deg == 0
    assert prep.black_pixels == 1
    assert prep.packed_buf[0] == 0x80


def test_prepare_rejects_wider_than_printhead():
    too_wide = Image.new("1", (700, 354), 1)
    with pytest.raises(ValueError, match="exceeds the NIIMBOT B1 Pro printhead"):
        prepare_image_for_print(too_wide)


def test_pack_image_1bit_msb_first():
    img = Image.new("1", (16, 2), 1)
    img.putpixel((0, 0), 0)   # bit 7 -> 0x80
    img.putpixel((7, 0), 0)   # bit 0 -> 0x01
    img.putpixel((8, 1), 0)   # second byte, bit 7 -> 0x80
    buf, stride, black = pack_image_1bit(img)
    assert stride == 2
    assert black == 3
    assert buf == bytes([0x81, 0x00, 0x00, 0x80])


def test_to_strict_1bit_composes_alpha_over_white():
    img = Image.new("RGBA", (4, 4), (0, 0, 0, 0))  # transparent -> white
    img.putpixel((1, 1), (10, 10, 10, 255))        # opaque dark -> black
    out = to_strict_1bit(img)
    assert out.mode == "1"
    assert out.getpixel((0, 0)) == 255
    assert out.getpixel((1, 1)) == 0
