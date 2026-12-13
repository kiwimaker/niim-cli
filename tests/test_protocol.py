"""Tests for NIIMBOT V4 / B1 Pro protocol (framing, CRC, RLE 0x84/0x85, status/RFID)."""

from __future__ import annotations

import pytest

from niim_cli.protocol import (
    CHAR_UUID,
    CMD_PAGE_END,
    CMD_PRINT_END,
    CMD_PRINT_START,
    CMD_ROW_EMPTY,
    CMD_ROW_PIXELS,
    CMD_SET_DENSITY,
    CMD_SET_LABEL_TYPE,
    CMD_SET_PAGE_SIZE,
    CONNECT_PACKET,
    SVC_UUID,
    build_v4_print_packets,
    decode_battery,
    decode_heartbeat,
    decode_model_id,
    decode_print_status,
    decode_protocol_version,
    decode_rfid,
    encode_image_rows,
    pack,
    unpack,
    validate_copies,
    validate_density,
)


def test_uuids_and_connect_packet_match_b1_pro_spec():
    assert SVC_UUID == "e7810a71-73ae-499d-8c15-faa9aef0c3f2"
    assert CHAR_UUID == "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"
    assert CONNECT_PACKET == bytes([0x03, 0x55, 0x55, 0xC1, 0x01, 0x01, 0xC1, 0xAA, 0xAA])


def test_pack_and_unpack_roundtrip_and_crc():
    pkt = pack(CMD_SET_DENSITY, [3])
    assert pkt == bytes([0x55, 0x55, 0x21, 0x01, 0x03, 0x21 ^ 0x01 ^ 0x03, 0xAA, 0xAA])
    parsed = unpack(pkt)
    assert parsed is not None
    assert parsed.cmd == CMD_SET_DENSITY
    assert parsed.data == bytes([3])

    # Corrupt CRC must be rejected
    bad = bytearray(pkt)
    bad[5] ^= 0xFF
    assert unpack(bad) is None


def test_encode_image_rows_rle_empty_and_pixels():
    # 5 rows of width 16 px (stride = 2):
    # rows 0..1 empty -> 1 packet 0x84 (row=0, run=2)
    # rows 2..3 identical with 3 black bits (0xA0, 0x01) -> 1 packet 0x85 (row=2, pop=3, run=2)
    # row 4 empty -> 1 packet 0x84 (row=4, run=1)
    stride = 2
    buf = bytes([
        0x00, 0x00,
        0x00, 0x00,
        0xA0, 0x01,
        0xA0, 0x01,
        0x00, 0x00,
    ])
    frames = encode_image_rows(buf, height=5, stride=stride)
    assert len(frames) == 3

    p0 = unpack(frames[0])
    assert p0 is not None and p0.cmd == CMD_ROW_EMPTY
    assert p0.data == bytes([0x00, 0x00, 2])

    p1 = unpack(frames[1])
    assert p1 is not None and p1.cmd == CMD_ROW_PIXELS
    assert p1.data == bytes([0x00, 0x02, 0x00, 3, 0x00, 2, 0xA0, 0x01])

    p2 = unpack(frames[2])
    assert p2 is not None and p2.cmd == CMD_ROW_EMPTY
    assert p2.data == bytes([0x00, 0x04, 1])


def test_encode_image_rows_caps_run_at_200():
    stride = 72  # 576 px
    buf = bytes(stride * 354)  # all white
    frames = encode_image_rows(buf, height=354, stride=stride)
    assert len(frames) == 2
    assert unpack(frames[0]).data == bytes([0x00, 0x00, 200])
    assert unpack(frames[1]).data == bytes([0x00, 200, 154])


def test_build_v4_print_packets_b1_pro():
    w, h = 576, 354
    stride = 72
    buf = bytearray(stride * h)
    buf[10 * stride] = 0xFF  # 8 black pixels on row 10
    plan = build_v4_print_packets(bytes(buf), w, h, stride, density=4, copies=2)

    assert plan["task"] == "v4"
    assert unpack(plan["set_density"]).data == bytes([4])
    assert unpack(plan["set_label_type"]).data == bytes([1])
    # PrintStart 9 bytes (v4): [copies_hi, copies_lo, 0, 0, 0, 0, 0, speed=1, 0]
    ps = unpack(plan["print_start"])
    assert ps.cmd == CMD_PRINT_START
    assert ps.data == bytes([0x00, 0x02, 0, 0, 0, 0, 0, 1, 0])
    # SetPageSize 13 bytes (v4): [H_hi, H_lo, W_hi, W_lo, copies_hi, copies_lo, 0*7]
    sps = unpack(plan["set_page_size"])
    assert sps.cmd == CMD_SET_PAGE_SIZE
    assert sps.data == bytes([0x01, 0x62, 0x02, 0x40, 0x00, 0x02, 0, 0, 0, 0, 0, 0, 0])
    assert unpack(plan["page_end"]).cmd == CMD_PAGE_END
    assert unpack(plan["print_end"]).cmd == CMD_PRINT_END
    assert plan["stats"]["pixel_row_packets"] == 1
    assert plan["stats"]["empty_row_packets"] >= 2


def test_validate_density_and_copies():
    assert validate_density(1) == 1
    assert validate_density(5) == 5
    with pytest.raises(ValueError):
        validate_density(0)
    with pytest.raises(ValueError):
        validate_density(6)
    assert validate_copies(1) == 1
    with pytest.raises(ValueError):
        validate_copies(0)


def test_decoders_b1_pro_status_heartbeat_battery_rfid():
    assert decode_model_id(bytes([0x10, 0x01])) == 4097
    status_payload = bytes([0] * 11 + [3, 2])  # 302 -> protocol 5
    assert decode_protocol_version(status_payload) == 5

    hb_raw = bytes([0x00, 0x50, 80, 0x48, 0x00, 0x00, 0x01, 0x00, 0x00, 0, 0, 0, 0])
    hb = decode_heartbeat(0xD9, hb_raw, model_id=4097)
    assert hb is not None
    assert hb["lid_closed"] is True
    assert hb["paper_inserted"] is True
    assert hb["paper_rfid_success"] is True
    bat = decode_battery(hb["charge_level"], model_id=4097)
    assert bat == {"raw": 80, "scale": "percent", "percent": 80}

    assert decode_rfid(bytes([0x00])) == {"tag_present": False}
    rfid_payload = (
        bytes.fromhex("0102030405060708")
        + bytes([6]) + b"T50*30"
        + bytes([4]) + b"SN01"
        + (276).to_bytes(2, "big")
        + (12).to_bytes(2, "big")
        + bytes([1])
        + (230).to_bytes(2, "big")
    )
    rf = decode_rfid(rfid_payload)
    assert rf is not None
    assert rf["tag_present"] is True
    assert rf["barcode"] == "T50*30"
    assert rf["used_paper"] == 12
    assert rf["capacity"] == 230

    st = decode_print_status(bytes([0x00, 0x01, 100, 100]))
    assert st == {"page": 1, "print": 100, "feed": 100}
