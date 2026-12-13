"""CLI entry point for `niim-cli`."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .ble import print_packed_ble, probe_printer_status
from .geometry import prepare_image_for_print
from .protocol import B1_PRO_DEFAULTS, build_v4_print_packets, validate_copies, validate_density
from .render import render_label_image
from .templates import ENV_API_URL, list_templates, resolve_template


def _dump_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _load_spec(spec_arg: str) -> dict[str, Any]:
    raw = spec_arg.strip()
    if raw == "-":
        text = sys.stdin.read()
    elif raw.startswith("{"):
        text = raw
    else:
        path = Path(raw)
        if not path.is_file():
            raise FileNotFoundError(f"Spec file not found: {spec_arg}")
        text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Spec must be a JSON object.")
    return data


def cmd_status(args: argparse.Namespace) -> int:
    res = asyncio.run(
        probe_printer_status(
            scan_timeout=args.timeout,
            read_details=not args.scan_only,
        )
    )
    if args.json:
        _dump_json(res)
        return 0 if res.get("available") else 1

    state = res.get("state")
    if state == "ready":
        dev = res["device"]
        pr = res.get("printer") or {}
        bat = res.get("battery") or {}
        rfid = res.get("rfid") or {}
        rd = res.get("readiness") or {}
        print(f"Printer ready: {pr.get('label', 'NIIMBOT')} ({dev['name']}, RSSI {dev.get('rssi')})")
        print(f"  Model ID: {pr.get('model_id')} | Protocol: v{pr.get('protocol_version')} | DPI: {pr.get('dpi')}")
        if bat.get("percent") is not None:
            print(f"  Battery: {bat['percent']}% (raw={bat.get('raw')})")
        if rd.get("ready") is True:
            print("  Status: ready (lid closed, paper loaded)")
        elif rd.get("ready") is False:
            print(f"  Status: attention ({', '.join(rd.get('reasons', []))})")
        if rfid.get("tag_present"):
            cap = rfid.get("capacity")
            used = rfid.get("used_paper")
            extra = f" | used {used}/{cap}" if cap is not None else (f" | used {used}" if used is not None else "")
            print(f"  RFID roll: {rfid.get('barcode') or rfid.get('uuid')}{extra}")
        return 0

    if state == "found":
        dev = res["device"]
        print(f"Printer found over BLE: {dev['name']} (RSSI {dev.get('rssi')}, {dev['address']})")
        return 0

    if state == "busy_or_unreachable":
        dev = res.get("device") or {}
        print(f"Printer found ({dev.get('name')}) but busy or unreachable: {res.get('error')}", file=sys.stderr)
        return 1

    if state == "not_found":
        print(res.get("message", "No NIIMBOT B1 Pro found over BLE."), file=sys.stderr)
        return 1

    print(f"Bluetooth error: {res.get('error')}", file=sys.stderr)
    return 1


def cmd_templates(args: argparse.Namespace) -> int:
    res = list_templates(url=args.url, timeout=args.timeout)
    if args.json:
        _dump_json(res)
        return 0

    if res["endpoint"] is None:
        print(f"Templates ({res['preset_count']} bundled local presets):")
    elif res["remote_ok"]:
        print(f"Templates (remote OK: {res['remote_count']} + {res['preset_count']} bundled local presets):")
    else:
        print(f"Templates (local fallback after remote error: {res['remote_error']} — {res['preset_count']} presets):")

    for item in res["templates"]:
        tid = item.get("id", "—")
        name = item.get("name", "Untitled")
        mode = item.get("mode", "?")
        size = item.get("sizeId", "?")
        layout = item.get("layout", "classic")
        src = "remote" if item.get("source") == "remote" else "preset"
        print(f"  - {tid} [{src}] | {name} ({mode}, {size}, {layout})")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    spec = _load_spec(args.spec)
    template_obj = None
    tpl_id = args.template or spec.get("template") or spec.get("templateId")
    if tpl_id:
        template_obj = resolve_template(str(tpl_id), url=args.url)
        if template_obj is None:
            raise ValueError(f"Template not found: {tpl_id}")

    img, meta = render_label_image(spec, template=template_obj, framed=args.framed)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")

    payload = {
        "ok": True,
        "out": str(out_path.resolve()),
        "template": template_obj.get("id") if template_obj else None,
        **meta,
    }
    if args.json:
        _dump_json(payload)
    else:
        kind = "framed preview" if args.framed else "exact 1-bit"
        print(
            f"Saved {out_path} ({meta['output_size'][0]}×{meta['output_size'][1]} px, {kind}, "
            f"mode={meta['mode']}, layout={meta['layout']}, border={meta['border']})"
        )
        if meta.get("overflow"):
            print(f"Warning: text clipped ({meta['overflow']})", file=sys.stderr)
    return 0


def cmd_print(args: argparse.Namespace) -> int:
    density = validate_density(args.density)
    copies = validate_copies(args.copies)
    img_path = Path(args.image)
    if not img_path.is_file():
        raise FileNotFoundError(f"Image not found: {args.image}")

    prepared = prepare_image_for_print(img_path, auto_rotate=not args.no_rotate)
    phys_w, phys_h = prepared.physical_size
    plan = build_v4_print_packets(
        prepared.packed_buf,
        phys_w,
        phys_h,
        prepared.stride,
        density=density,
        copies=copies,
        label_type=B1_PRO_DEFAULTS["label_type"],
        speed=B1_PRO_DEFAULTS["speed"],
    )

    if args.dry_run:
        payload = {
            "ok": True,
            "dry_run": True,
            "image": str(img_path.resolve()),
            "source_size": list(prepared.source_size),
            "physical_size": list(prepared.physical_size),
            "rotated_deg": prepared.rotated_deg,
            "stride": prepared.stride,
            "black_pixels": prepared.black_pixels,
            "density": density,
            "copies": copies,
            "task": plan["task"],
            "stats": plan["stats"],
        }
        if args.json:
            _dump_json(payload)
        else:
            rot_txt = f"rotated +{prepared.rotated_deg}° clockwise" if prepared.rotated_deg else "no rotation"
            print(
                f"[DRY-RUN] {img_path.name}: {prepared.source_size[0]}×{prepared.source_size[1]} → "
                f"{phys_w}×{phys_h} px ({rot_txt}), density={density}, copies={copies}"
            )
            print(
                f"  Packets prepared: {plan['stats']['total_packets']} "
                f"({plan['stats']['row_packets']} rows: {plan['stats']['pixel_row_packets']} pixel, "
                f"{plan['stats']['empty_row_packets']} empty; {plan['stats']['total_bytes']} bytes)"
            )
        return 0

    res = asyncio.run(
        print_packed_ble(
            prepared.packed_buf,
            phys_w,
            phys_h,
            prepared.stride,
            density=density,
            copies=copies,
            scan_timeout=args.timeout,
        )
    )
    payload = {
        "ok": True,
        "dry_run": False,
        "image": str(img_path.resolve()),
        "source_size": list(prepared.source_size),
        "physical_size": list(prepared.physical_size),
        "rotated_deg": prepared.rotated_deg,
        "density": density,
        "copies": copies,
        **res,
    }
    if args.json:
        _dump_json(payload)
    else:
        print(
            f"Print confirmed on {res['printer']['label']} ({res['device']['name']}): "
            f"{copies} copy/copies, density {density}, {phys_w}×{phys_h} px."
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="niim-cli",
        description="macOS CLI to design, preview, and print crisp 1-bit labels on NIIMBOT B1 Pro over BLE.",
    )
    parser.add_argument("--version", action="version", version=f"niim-cli {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Scan BLE on macOS and inspect NIIMBOT B1 Pro status (read-only).")
    p_status.add_argument("--json", action="store_true", help="Structured JSON output.")
    p_status.add_argument("--timeout", type=float, default=4.0, help="BLE scan duration in seconds (default: 4.0).")
    p_status.add_argument("--scan-only", action="store_true", help="Only scan BLE advertisements without connecting.")
    p_status.set_defaults(func=cmd_status)

    p_tpl = sub.add_parser("templates", help="List bundled local presets (and optional remote templates).")
    p_tpl.add_argument(
        "--url",
        default=None,
        help=f"Optional remote templates backend URL (or set {ENV_API_URL}).",
    )
    p_tpl.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds (default: 5.0).")
    p_tpl.add_argument("--json", action="store_true", help="Structured JSON output.")
    p_tpl.set_defaults(func=cmd_templates)

    p_render = sub.add_parser("render", help="Render an exact 1-bit label PNG (354×576 portrait or 576×354 landscape).")
    p_render.add_argument("--spec", required=True, help="Path to a JSON file, inline JSON object, or '-' for stdin.")
    p_render.add_argument("--out", required=True, help="Output PNG path.")
    p_render.add_argument("--template", default=None, help="Preset or template ID/name to apply as base.")
    p_render.add_argument(
        "--url",
        default=None,
        help=f"Optional remote backend URL to resolve remote templates (or set {ENV_API_URL}).",
    )
    p_render.add_argument("--framed", action="store_true", help="Render a framed thermal-paper preview image.")
    p_render.add_argument("--json", action="store_true", help="Structured JSON output.")
    p_render.set_defaults(func=cmd_render)

    p_print = sub.add_parser("print", help="Validate 1-bit, auto-rotate portrait +90° CW, and print over BLE.")
    p_print.add_argument("image", help="Path to the label PNG image.")
    p_print.add_argument("--density", type=int, default=3, help="Thermal print density 1–5 (default: 3).")
    p_print.add_argument("--copies", type=int, default=1, help="Number of copies 1–99 (default: 1).")
    p_print.add_argument("--dry-run", action="store_true", help="Prepare and validate all V4 packets without printing.")
    p_print.add_argument("--no-rotate", action="store_true", help="Disable automatic +90° clockwise rotation of portrait labels.")
    p_print.add_argument("--timeout", type=float, default=5.0, help="BLE scan duration in seconds (default: 5.0).")
    p_print.add_argument("--json", action="store_true", help="Structured JSON output.")
    p_print.set_defaults(func=cmd_print)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as err:
        if getattr(args, "json", False):
            _dump_json({"ok": False, "error": str(err)})
        else:
            print(f"Error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
