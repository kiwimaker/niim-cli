"""NIIMBOT V4 / B1 Pro BLE packet protocol.

V4 packet framing:
    [0x55, 0x55, cmd, len, ...data, crc, 0xAA, 0xAA]
    crc = (cmd ^ len ^ data[0] ^ ... ^ data[len-1]) & 0xFF

Hardware-validated constants (NIIMBOT B1 Pro, model_id=4097, task="v4", 300 dpi):
- SVC_UUID  = "e7810a71-73ae-499d-8c15-faa9aef0c3f2"
- CHAR_UUID = "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"
- Initial connect packet: [0x03, 0x55, 0x55, 0xC1, 0x01, 0x01, 0xC1, 0xAA, 0xAA]
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SVC_UUID = "e7810a71-73ae-499d-8c15-faa9aef0c3f2"
CHAR_UUID = "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"

CONNECT_PACKET = bytes([0x03, 0x55, 0x55, 0xC1, 0x01, 0x01, 0xC1, 0xAA, 0xAA])

# Protocol opcodes
CMD_PRINT_START = 0x01
RESP_PRINT_START = 0x02
CMD_PAGE_START = 0x03
RESP_PAGE_START = 0x04
CMD_SET_PAGE_SIZE = 0x13
RESP_SET_PAGE_SIZE = 0x14
CMD_RFID_INFO = 0x1A
RESP_RFID_INFO = 0x1B
CMD_SET_DENSITY = 0x21
RESP_SET_DENSITY = 0x31
CMD_SET_LABEL_TYPE = 0x23
RESP_SET_LABEL_TYPE = 0x33
CMD_PRINTER_INFO = 0x40
RESP_MODEL_ID = 0x48
CMD_ROW_EMPTY = 0x84
CMD_ROW_PIXELS = 0x85
CMD_PRINT_STATUS = 0xA3
RESP_PRINT_STATUS = 0xB3
CMD_PRINTER_STATUS = 0xA5
RESP_PRINTER_STATUS = 0xB5
CMD_HEARTBEAT = 0xDC
RESP_HEARTBEAT_ADV2 = 0xD9
RESP_HEARTBEAT_ADV1 = 0xDD
RESP_ROW_COUNTER = 0xD3
CMD_PAGE_END = 0xE3
RESP_PAGE_END = 0xE4
CMD_PRINT_END = 0xF3
RESP_PRINT_END = 0xF4

# Known NIIMBOT model metadata
MODEL_IDS: dict[int, dict[str, Any]] = {
    4096: {"label": "Niimbot B1", "task": "b1", "dpi": 203, "paced": True, "bundle": True, "battery_scale": "enum"},
    4097: {"label": "Niimbot B1 Pro", "task": "v4", "dpi": 300, "paced": False, "bundle": False, "battery_scale": "percent"},
    4098: {"label": "Niimbot B1 SE", "task": "b1", "dpi": 203, "paced": True, "bundle": False, "battery_scale": "enum"},
    4608: {"label": "Niimbot M2-H", "task": "b1", "dpi": 300, "paced": False, "bundle": True, "battery_scale": "enum"},
    528: {"label": "Niimbot D11_H", "task": "v4", "dpi": 300, "paced": False, "bundle": True, "battery_scale": "enum"},
    2304: {"label": "Niimbot D110", "task": "b1", "dpi": 203, "paced": True, "bundle": False, "pages_per_job": 1, "battery_scale": "enum"},
    2320: {"label": "Niimbot D110_M", "task": "v4", "dpi": 203, "paced": True, "bundle": False, "pages_per_job": 1, "battery_scale": "enum"},
    6912: {"label": "Niimbot B2 Pro", "task": "v4", "dpi": 300, "paced": False, "bundle": False, "battery_scale": "percent"},
    3586: {"label": "Niimbot N1", "task": "b1", "dpi": 203, "paced": True, "bundle": False, "pages_per_job": 1, "battery_scale": "enum"},
}

INVERTED_LID_MODELS = {512, 513, 514, 272, 273, 274, 1792, 2304, 2560, 3584, 3840, 4352, 5120}

B1_PRO_DEFAULTS = {
    "id": 4097,
    "label": "Niimbot B1 Pro",
    "dpi": 300,
    "task": "v4",
    "density": 3,
    "label_type": 1,
    "speed": 1,
    "name_prefixes": ("B1",),
}


@dataclass(frozen=True)
class Packet:
    cmd: int
    data: bytes


def pack(cmd: int, data: bytes | list[int] | tuple[int, ...] = b"") -> bytes:
    """Pack a NIIMBOT V4 frame: [0x55, 0x55, cmd, len, ...data, crc, 0xAA, 0xAA]."""
    payload = bytes(data)
    if len(payload) > 255:
        raise ValueError(f"Payload too large for V4 frame: {len(payload)} bytes (max 255)")
    crc = (cmd & 0xFF) ^ len(payload)
    for b in payload:
        crc ^= b
    return bytes([0x55, 0x55, cmd & 0xFF, len(payload)]) + payload + bytes([crc & 0xFF, 0xAA, 0xAA])


def unpack(frame: bytes | bytearray) -> Packet | None:
    """Unpack a NIIMBOT V4 frame while validating header, length, CRC, and trailer."""
    buf = bytes(frame)
    if len(buf) < 7:
        return None
    if buf[0] != 0x55 or buf[1] != 0x55:
        return None
    cmd = buf[2]
    length = buf[3]
    expected_len = 7 + length
    if len(buf) < expected_len:
        return None
    if buf[5 + length] != 0xAA or buf[6 + length] != 0xAA:
        return None
    payload = buf[4 : 4 + length]
    crc = cmd ^ length
    for b in payload:
        crc ^= b
    if (crc & 0xFF) != buf[4 + length]:
        return None
    return Packet(cmd=cmd, data=payload)


def validate_density(density: int) -> int:
    if not isinstance(density, int) or isinstance(density, bool) or density < 1 or density > 5:
        raise ValueError(f"Density must be an integer between 1 and 5 (got: {density!r})")
    return density


def validate_copies(copies: int) -> int:
    if not isinstance(copies, int) or isinstance(copies, bool) or copies < 1 or copies > 99:
        raise ValueError(f"Copies must be an integer between 1 and 99 (got: {copies!r})")
    return copies


def popcount_bytes(row: bytes) -> int:
    return sum(b.bit_count() for b in row)


def encode_image_rows(buf: bytes, height: int, stride: int) -> list[bytes]:
    """Encode MSB-first packed rows (bit=1 is black) into 0x84 / 0x85 frames with RLE (max 200).

    - 0x84 (empty row): [row_hi, row_lo, run]
    - 0x85 (pixel row): [row_hi, row_lo, 0x00, pop_lo, pop_hi, run, ...row_bytes]
    """
    if len(buf) != height * stride:
        raise ValueError(f"Inconsistent image buffer length: {len(buf)} != {height}*{stride}")
    frames: list[bytes] = []
    r = 0
    while r < height:
        off = r * stride
        row_slice = buf[off : off + stride]
        is_void = not any(row_slice)
        run = 1
        while r + run < height and run < 200:
            off2 = (r + run) * stride
            if buf[off2 : off2 + stride] != row_slice:
                break
            run += 1
        if is_void:
            frames.append(pack(CMD_ROW_EMPTY, [(r >> 8) & 0xFF, r & 0xFF, run]))
        else:
            total = popcount_bytes(row_slice)
            header = bytes([
                (r >> 8) & 0xFF,
                r & 0xFF,
                0x00,
                total & 0xFF,
                (total >> 8) & 0xFF,
                run,
            ])
            frames.append(pack(CMD_ROW_PIXELS, header + row_slice))
        r += run
    return frames


def build_v4_print_packets(
    buf: bytes,
    width: int,
    height: int,
    stride: int,
    *,
    density: int = 3,
    copies: int = 1,
    label_type: int = 1,
    speed: int = 1,
) -> dict[str, Any]:
    """Build all protocol frames for a B1 Pro (task='v4') print job.

    Returns a dictionary with every protocol phase for BLE execution or `--dry-run`.
    """
    density = validate_density(density)
    copies = validate_copies(copies)
    row_frames = encode_image_rows(buf, height, stride)

    set_density = pack(CMD_SET_DENSITY, [density])
    set_label_type = pack(CMD_SET_LABEL_TYPE, [label_type])
    print_start = pack(
        CMD_PRINT_START,
        [(copies >> 8) & 0xFF, copies & 0xFF, 0, 0, 0, 0, 0, speed, 0],
    )
    print_status_probe = pack(CMD_PRINT_STATUS, [0x01])
    set_page_size = pack(
        CMD_SET_PAGE_SIZE,
        [
            (height >> 8) & 0xFF,
            height & 0xFF,
            (width >> 8) & 0xFF,
            width & 0xFF,
            (copies >> 8) & 0xFF,
            copies & 0xFF,
            0, 0, 0, 0, 0, 0, 0,
        ],
    )
    page_end = pack(CMD_PAGE_END, [0x01])
    print_end = pack(CMD_PRINT_END, [0x01])

    empty_rows = sum(1 for f in row_frames if f[2] == CMD_ROW_EMPTY)
    pixel_rows = sum(1 for f in row_frames if f[2] == CMD_ROW_PIXELS)
    all_packets = [
        set_density,
        set_label_type,
        print_start,
        print_status_probe,
        set_page_size,
        *row_frames,
        page_end,
        print_end,
    ]
    return {
        "task": "v4",
        "width_px": width,
        "height_px": height,
        "stride": stride,
        "density": density,
        "copies": copies,
        "label_type": label_type,
        "speed": speed,
        "set_density": set_density,
        "set_label_type": set_label_type,
        "print_start": print_start,
        "print_status_probe": print_status_probe,
        "set_page_size": set_page_size,
        "row_frames": row_frames,
        "page_end": page_end,
        "print_end": print_end,
        "stats": {
            "total_packets": len(all_packets),
            "row_packets": len(row_frames),
            "empty_row_packets": empty_rows,
            "pixel_row_packets": pixel_rows,
            "total_bytes": sum(len(p) for p in all_packets),
        },
    }


def decode_protocol_version(status_data: bytes) -> int | None:
    if len(status_data) < 13:
        return None
    n = status_data[11] * 100 + status_data[12]
    if 204 <= n < 300:
        return 3
    if n >= 302:
        return 5
    if n >= 300:
        return 4
    return 0


def decode_model_id(data: bytes) -> int | None:
    if not data:
        return None
    if len(data) >= 2:
        return (data[0] << 8) | data[1]
    return data[0] << 8


def decode_heartbeat(cmd: int, data: bytes, model_id: int | None = None) -> dict[str, Any] | None:
    n = len(data)
    hb: dict[str, Any] | None = None
    if cmd == RESP_HEARTBEAT_ADV2:
        if n < 9:
            return None
        hb = {
            "layout": f"advanced2/{n}",
            "charge_level": data[2],
            "temp": data[3],
            "lid_closed": data[4] == 0,
            "paper_inserted": data[5] == 0,
            "paper_rfid_success": data[6] != 0,
        }
    elif cmd == RESP_HEARTBEAT_ADV1:
        if n == 10:
            hb = {"layout": "advanced1/10", "lid_closed": data[8] == 0, "charge_level": data[9]}
        elif n == 13:
            hb = {
                "layout": "advanced1/13",
                "lid_closed": data[9] == 0,
                "charge_level": data[10],
                "paper_inserted": data[11] == 0,
                "paper_rfid_success": data[12] != 0,
            }
        elif n == 19:
            hb = {
                "layout": "advanced1/19",
                "lid_closed": data[15] == 0,
                "charge_level": data[16],
                "paper_inserted": data[17] == 0,
                "paper_rfid_success": data[18] != 0,
            }
        elif n == 20:
            hb = {
                "layout": "advanced1/20",
                "paper_inserted": data[18] == 0,
                "paper_rfid_success": data[19] != 0,
            }
        else:
            return None
    else:
        return None

    if "lid_closed" in hb and model_id in INVERTED_LID_MODELS:
        hb["lid_closed"] = not hb["lid_closed"]
    return hb


def decode_battery(charge_level: int | None, model_id: int | None) -> dict[str, Any] | None:
    if charge_level is None:
        return None
    meta = MODEL_IDS.get(model_id) if model_id is not None else None
    scale = meta.get("battery_scale") if meta else None
    if scale == "percent":
        if charge_level > 100:
            return {"raw": charge_level, "scale": "unknown", "percent": None}
        return {"raw": charge_level, "scale": "percent", "percent": charge_level}
    if scale == "enum":
        if charge_level > 4:
            return {"raw": charge_level, "scale": "unknown", "percent": None}
        return {"raw": charge_level, "scale": "enum", "percent": charge_level * 25}
    return {"raw": charge_level, "scale": "unknown", "percent": None}


def decode_rfid(data: bytes) -> dict[str, Any] | None:
    if len(data) == 1:
        return {"tag_present": False}
    o = 0
    n = len(data)

    def left() -> int:
        return n - o

    def i8() -> int:
        nonlocal o
        v = data[o]
        o += 1
        return v

    def i16() -> int:
        nonlocal o
        v = int.from_bytes(data[o : o + 2], "big", signed=True)
        o += 2
        return v

    def read_str(k: int) -> str:
        nonlocal o
        s = data[o : o + k].decode("latin1")
        o += k
        return s

    if left() < 8:
        return None
    uuid_hex = data[:8].hex()
    o = 8
    if left() < 1 or left() < 1 + data[o]:
        return None
    barcode = read_str(i8())
    if left() < 1 or left() < 1 + data[o]:
        return None
    serial = read_str(i8())
    if left() < 5:
        return None
    info: dict[str, Any] = {
        "tag_present": True,
        "uuid": uuid_hex,
        "barcode": barcode,
        "serial_number": serial,
        "print_limit": i16(),
        "used_paper": i16(),
        "consumables_type": i8(),
    }
    if left() == 2:
        info["capacity"] = i16()
    if left() != 0:
        return None
    return info


def decode_print_status(data: bytes) -> dict[str, int] | None:
    if len(data) < 4:
        return None
    return {
        "page": (data[0] << 8) | data[1],
        "print": data[2],
        "feed": data[3],
    }
