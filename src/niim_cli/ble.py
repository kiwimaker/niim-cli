"""Native macOS BLE client (CoreBluetooth via bleak) for NIIMBOT B1 Pro.

Implements the hardware-validated V4 BLE sequence:
- Scan by device name prefix ("B1") without filtering on advertisement service UUIDs
  (the B1 Pro does not advertise SVC_UUID until connected).
- Connect + start_notify on CHAR_UUID + CONNECT_PACKET (0x03 ...).
- Read-only status queries (`status`):
  - PrinterStatusData (0xA5[01] → 0xB5)
  - PrinterModelId (0x40[08] → 0x48)
  - Heartbeat Advanced2 (0xDC[04] → 0xD9)
  - Optional RfidInfo (0x1A[01] → 0x1B)
- V4 printing (`print`):
  - On macOS CoreBluetooth, applies 10 ms pacing between writes without response
    (`write_gatt_char(..., response=False)`), without packet bundling on B1 Pro.
  - Always sends PrintEnd (0xF3) on completion or confirmation timeout to eject the label.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from bleak import BleakClient, BleakScanner

from .protocol import (
    B1_PRO_DEFAULTS,
    CHAR_UUID,
    CMD_HEARTBEAT,
    CMD_PAGE_END,
    CMD_PRINT_END,
    CMD_PRINT_START,
    CMD_PRINT_STATUS,
    CMD_PRINTER_INFO,
    CMD_PRINTER_STATUS,
    CMD_RFID_INFO,
    CMD_SET_DENSITY,
    CMD_SET_LABEL_TYPE,
    CMD_SET_PAGE_SIZE,
    CONNECT_PACKET,
    MODEL_IDS,
    RESP_MODEL_ID,
    RESP_PAGE_END,
    RESP_PRINT_END,
    RESP_PRINT_START,
    RESP_PRINT_STATUS,
    RESP_PRINTER_STATUS,
    RESP_RFID_INFO,
    RESP_ROW_COUNTER,
    RESP_SET_DENSITY,
    RESP_SET_LABEL_TYPE,
    RESP_SET_PAGE_SIZE,
    Packet,
    build_v4_print_packets,
    decode_battery,
    decode_heartbeat,
    decode_model_id,
    decode_print_status,
    decode_protocol_version,
    decode_rfid,
    pack,
    unpack,
)

PACE_S = 0.010          # 10 ms between writes on macOS CoreBluetooth
PAGE_ACK_S = 10.0       # max wait for 0xE4 (PageEnd ack)
PAGE_WAIT_S = 25.0      # max wait for page counter 0xB3


def _matches_prefix(name: str | None, prefixes: tuple[str, ...]) -> bool:
    if not name:
        return False
    upper = name.upper()
    return any(upper.startswith(p.upper()) for p in prefixes)


async def scan_printers(
    *,
    timeout: float = 4.0,
    prefixes: tuple[str, ...] = ("B1",),
) -> list[dict[str, Any]]:
    """Scan BLE on macOS and return compatible printers sorted by RSSI."""
    discovered = await BleakScanner.discover(timeout=timeout, return_adv=True)
    matches: list[dict[str, Any]] = []
    for _addr, (device, adv) in discovered.items():
        name = device.name or getattr(adv, "local_name", None)
        if _matches_prefix(name, prefixes):
            matches.append({
                "name": name,
                "address": device.address,
                "rssi": getattr(adv, "rssi", None),
                "device": device,
            })
    matches.sort(key=lambda d: d["rssi"] if d["rssi"] is not None else -999, reverse=True)
    return matches


class NiimbotBleSession:
    """BLE session over a single NIIMBOT printer."""

    def __init__(self, device: Any, *, pace_s: float = PACE_S) -> None:
        self._device = device
        self._pace_s = pace_s
        self._client: BleakClient | None = None
        self._waiters: list[tuple[int | None, asyncio.Future[Packet]]] = []
        self._last_unsolicited: Packet | None = None
        self._rows_seen_max: int | None = None

    def _on_notify(self, _sender: Any, raw: bytearray) -> None:
        pkt = unpack(raw)
        if pkt is None:
            return
        if pkt.cmd == RESP_ROW_COUNTER and len(pkt.data) >= 2:
            row_idx = (pkt.data[0] << 8) | pkt.data[1]
            if self._rows_seen_max is None or row_idx > self._rows_seen_max:
                self._rows_seen_max = row_idx
        for i, (want_cmd, fut) in enumerate(self._waiters):
            if not fut.done() and (want_cmd is None or want_cmd == pkt.cmd):
                self._waiters.pop(i)
                fut.set_result(pkt)
                return
        self._last_unsolicited = pkt

    async def __aenter__(self) -> "NiimbotBleSession":
        self._client = BleakClient(self._device, timeout=10.0)
        await self._client.connect()
        await self._client.start_notify(CHAR_UUID, self._on_notify)
        await self._write_raw(CONNECT_PACKET, pace=False)
        await asyncio.sleep(0.20)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._client is not None:
            try:
                if self._client.is_connected:
                    try:
                        await self._client.stop_notify(CHAR_UUID)
                    except Exception:
                        pass
                    await self._client.disconnect()
            finally:
                self._client = None

    async def _write_raw(self, data: bytes, *, pace: bool = True) -> None:
        if self._client is None or not self._client.is_connected:
            raise RuntimeError("Not connected to the printer over BLE.")
        last_err: Exception | None = None
        for _ in range(15):
            try:
                await self._client.write_gatt_char(CHAR_UUID, data, response=False)
                if pace and self._pace_s > 0:
                    await asyncio.sleep(self._pace_s)
                return
            except Exception as err:
                last_err = err
                await asyncio.sleep(0.01)
        raise RuntimeError(f"BLE write failed: {last_err}")

    async def send_frame(self, frame: bytes, *, pace: bool = True) -> None:
        await self._write_raw(frame, pace=pace)

    async def send_wait(
        self,
        cmd: int,
        data: bytes | list[int] = b"",
        want_resp: int | None = None,
        timeout: float = 1.0,
    ) -> Packet | None:
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Packet] = loop.create_future()
        entry = (want_resp, fut)
        self._waiters.append(entry)
        try:
            await self._write_raw(pack(cmd, data), pace=False)
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            if entry in self._waiters:
                self._waiters.remove(entry)
            return None

    async def send_frame_wait(
        self,
        frame: bytes,
        want_resp: int | None,
        timeout: float = 1.0,
    ) -> Packet | None:
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Packet] = loop.create_future()
        entry = (want_resp, fut)
        self._waiters.append(entry)
        try:
            await self._write_raw(frame, pace=False)
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            if entry in self._waiters:
                self._waiters.remove(entry)
            return None

    async def identify(self) -> dict[str, Any]:
        proto_ver: int | None = None
        model_id: int | None = None
        s = await self.send_wait(CMD_PRINTER_STATUS, [0x01], RESP_PRINTER_STATUS, timeout=1.0)
        if s is not None:
            proto_ver = decode_protocol_version(s.data)
        r = await self.send_wait(CMD_PRINTER_INFO, [0x08], RESP_MODEL_ID, timeout=1.0)
        if r is not None:
            model_id = decode_model_id(r.data)
        meta = MODEL_IDS.get(model_id) if model_id is not None else None
        return {
            "model_id": model_id,
            "protocol_version": proto_ver,
            "label": meta["label"] if meta else (f"Unknown (id {model_id})" if model_id is not None else "Unknown"),
            "task": meta["task"] if meta else None,
            "dpi": meta["dpi"] if meta else None,
        }

    async def read_consumable_status(self, model_id: int | None) -> dict[str, Any]:
        hb_pkt = await self.send_wait(CMD_HEARTBEAT, [0x04], None, timeout=1.0)
        rf_pkt = await self.send_wait(CMD_RFID_INFO, [0x01], RESP_RFID_INFO, timeout=0.6)
        hb = decode_heartbeat(hb_pkt.cmd, hb_pkt.data, model_id=model_id) if hb_pkt else None
        rfid = decode_rfid(rf_pkt.data) if rf_pkt else None
        battery = decode_battery(hb.get("charge_level") if hb else None, model_id)
        return {
            "heartbeat": hb,
            "battery": battery,
            "rfid": rfid,
        }

    async def get_print_status(self, timeout: float = 0.9) -> dict[str, int] | None:
        self._last_unsolicited = None
        pkt = await self.send_wait(CMD_PRINT_STATUS, [0x01], RESP_PRINT_STATUS, timeout=timeout)
        if pkt is None and self._last_unsolicited and self._last_unsolicited.cmd == RESP_PRINT_STATUS:
            pkt = self._last_unsolicited
        if pkt is None:
            return None
        return decode_print_status(pkt.data)

    async def print_v4_plan(self, plan: dict[str, Any]) -> dict[str, Any]:
        """Execute a pre-built V4 (B1 Pro) packet plan over BLE."""
        self._rows_seen_max = None
        copies = int(plan["copies"])

        await self.send_frame_wait(plan["set_density"], RESP_SET_DENSITY, timeout=1.0)
        await self.send_frame_wait(plan["set_label_type"], RESP_SET_LABEL_TYPE, timeout=1.0)
        await self.send_frame_wait(plan["print_start"], RESP_PRINT_START, timeout=2.0)

        await self.send_frame(plan["print_status_probe"], pace=False)
        await asyncio.sleep(0.03)
        await self.send_frame_wait(plan["set_page_size"], RESP_SET_PAGE_SIZE, timeout=2.0)

        for row_frame in plan["row_frames"]:
            await self.send_frame(row_frame, pace=True)

        page_end_ack = await self.send_frame_wait(plan["page_end"], RESP_PAGE_END, timeout=PAGE_ACK_S)
        if page_end_ack is None:
            await self.send_frame_wait(plan["print_end"], RESP_PRINT_END, timeout=2.5)
            raise RuntimeError(
                f"Printer did not acknowledge PageEnd (0xE4) after {PAGE_ACK_S:.0f}s. "
                "Sent PrintEnd to eject the label."
            )

        # Wait for page counter to reach `copies`, then always send PrintEnd
        deadline = time.monotonic() + PAGE_WAIT_S
        last_page: int | None = None
        reached = False
        while time.monotonic() < deadline:
            st = await self.get_print_status(timeout=0.9)
            if st is not None:
                last_page = st["page"]
                if st["page"] >= copies:
                    reached = True
                    break
            await asyncio.sleep(0.15)

        await self.send_frame_wait(plan["print_end"], RESP_PRINT_END, timeout=2.5)
        if not reached:
            raise RuntimeError(
                f"Print not confirmed: page counter stopped at {last_page} of {copies} "
                f"after {PAGE_WAIT_S:.0f}s. Sent PrintEnd to eject the label."
            )

        return {
            "confirmed": True,
            "copies": copies,
            "rows_seen_max": self._rows_seen_max,
            "stats": plan["stats"],
        }


async def probe_printer_status(
    *,
    scan_timeout: float = 4.0,
    prefixes: tuple[str, ...] = ("B1",),
    read_details: bool = True,
) -> dict[str, Any]:
    """Scan for a B1 Pro and (when reachable) query identity, battery, lid/paper, and RFID (read-only)."""
    try:
        devices = await scan_printers(timeout=scan_timeout, prefixes=prefixes)
    except Exception as err:
        return {
            "available": False,
            "state": "bluetooth_error",
            "error": str(err),
            "devices": [],
        }

    if not devices:
        return {
            "available": False,
            "state": "not_found",
            "message": "No powered-on NIIMBOT B1 Pro found nearby over BLE.",
            "devices": [],
        }

    chosen = devices[0]
    result: dict[str, Any] = {
        "available": True,
        "state": "found",
        "device": {
            "name": chosen["name"],
            "address": chosen["address"],
            "rssi": chosen["rssi"],
        },
        "devices": [
            {"name": d["name"], "address": d["address"], "rssi": d["rssi"]}
            for d in devices
        ],
    }

    if not read_details:
        return result

    try:
        async with NiimbotBleSession(chosen["device"]) as session:
            info = await session.identify()
            status = await session.read_consumable_status(info.get("model_id"))
            result["state"] = "ready"
            result["printer"] = info
            result["heartbeat"] = status["heartbeat"]
            result["battery"] = status["battery"]
            result["rfid"] = status["rfid"]
            hb = status["heartbeat"] or {}
            reasons: list[str] = []
            if hb.get("lid_closed") is False:
                reasons.append("lid open")
            if hb.get("paper_inserted") is False:
                reasons.append("no paper")
            result["readiness"] = {
                "ready": (len(reasons) == 0) if ("lid_closed" in hb or "paper_inserted" in hb) else None,
                "reasons": reasons,
            }
    except Exception as err:
        # Printer may be busy (connected to another device) or powering off
        result["available"] = False
        result["state"] = "busy_or_unreachable"
        result["error"] = str(err)

    return result


async def print_packed_ble(
    buf: bytes,
    width: int,
    height: int,
    stride: int,
    *,
    density: int = 3,
    copies: int = 1,
    scan_timeout: float = 5.0,
) -> dict[str, Any]:
    """Scan, verify B1 Pro (300 dpi, task='v4'), and print over BLE."""
    plan = build_v4_print_packets(
        buf,
        width,
        height,
        stride,
        density=density,
        copies=copies,
        label_type=B1_PRO_DEFAULTS["label_type"],
        speed=B1_PRO_DEFAULTS["speed"],
    )
    devices = await scan_printers(timeout=scan_timeout, prefixes=B1_PRO_DEFAULTS["name_prefixes"])
    if not devices:
        raise RuntimeError("No powered-on NIIMBOT B1 Pro found nearby over BLE.")

    chosen = devices[0]
    async with NiimbotBleSession(chosen["device"]) as session:
        info = await session.identify()
        if info.get("task") not in (None, "v4"):
            raise RuntimeError(
                f"Connected printer is {info.get('label')} (task={info.get('task')}, "
                f"{info.get('dpi')} dpi), not a NIIMBOT B1 Pro (task='v4', 300 dpi)."
            )
        job_res = await session.print_v4_plan(plan)
        return {
            "device": {"name": chosen["name"], "address": chosen["address"]},
            "printer": info,
            **job_res,
        }
