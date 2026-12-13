"""End-to-end tests for CLI subcommands (`templates`, `render`, `print --dry-run`)."""

from __future__ import annotations

import json
from pathlib import Path
from PIL import Image

from niim_cli.cli import main
from niim_cli.templates import ENV_API_URL, normalize_api_url


def test_cli_templates_local_bundled_without_url(monkeypatch, capsys):
    monkeypatch.delenv(ENV_API_URL, raising=False)
    rc = main(["templates", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["endpoint"] is None
    assert out["remote_ok"] is False
    assert out["remote_error"] is None
    assert out["fallback_used"] is False
    assert out["preset_count"] >= 15
    assert any(t["id"] == "preset-receta-banda-chef" for t in out["templates"])


def test_cli_templates_fallback_when_explicit_url_unreachable(capsys):
    rc = main(["templates", "--url", "http://127.0.0.1:9", "--timeout", "0.2", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["endpoint"] == "http://127.0.0.1:9/api/templates"
    assert out["remote_ok"] is False
    assert out["fallback_used"] is True
    assert out["preset_count"] >= 15
    assert any(t["id"] == "preset-receta-banda-chef" for t in out["templates"])


def test_templates_env_var_normalization(monkeypatch):
    monkeypatch.delenv(ENV_API_URL, raising=False)
    assert normalize_api_url(None) is None

    monkeypatch.setenv(ENV_API_URL, "https://labels.example.test/app/")
    assert normalize_api_url(None) == "https://labels.example.test/api/templates"
    assert normalize_api_url("https://other.example.test/api/templates") == "https://other.example.test/api/templates"


def test_cli_render_and_print_dry_run_vertical(tmp_path: Path, capsys):
    spec_path = tmp_path / "recipe.json"
    out_png = tmp_path / "recipe.png"
    spec_path.write_text(
        json.dumps({
            "mode": "recipe",
            "title": "YOGURT CAKE",
            "recipe": "1 yogurt · 3 flour · 2 sugar\n---\n1 Whisk everything until smooth.\n2 Bake at 180 °C · 35 min.",
            "valign": "middle",
            "fontSizePx": 24,
        }),
        encoding="utf-8",
    )

    rc = main([
        "render",
        "--spec", str(spec_path),
        "--template", "preset-receta-banda-chef",
        "--out", str(out_png),
        "--json",
    ])
    assert rc == 0
    render_res = json.loads(capsys.readouterr().out)
    assert render_res["ok"] is True
    assert render_res["width_px"] == 354
    assert render_res["height_px"] == 576
    assert out_png.is_file()
    with Image.open(out_png) as im:
        assert im.size == (354, 576)
        assert im.mode == "1"

    rc2 = main(["print", str(out_png), "--density", "3", "--copies", "2", "--dry-run", "--json"])
    assert rc2 == 0
    print_res = json.loads(capsys.readouterr().out)
    assert print_res["ok"] is True
    assert print_res["dry_run"] is True
    assert print_res["source_size"] == [354, 576]
    assert print_res["physical_size"] == [576, 354]
    assert print_res["rotated_deg"] == 90
    assert print_res["density"] == 3
    assert print_res["copies"] == 2
    assert print_res["stats"]["pixel_row_packets"] > 0
    assert print_res["stats"]["total_packets"] > 10


def test_cli_print_dry_run_horizontal_no_rotation(tmp_path: Path, capsys):
    out_png = tmp_path / "tupper.png"
    spec_inline = json.dumps({
        "mode": "tupper",
        "dish": "PUMPKIN SOUP",
        "madeDate": "2026-12-13",
        "expDate": "2026-12-16",
        "notes": "Dairy-free · 2 servings",
    })
    rc = main([
        "render",
        "--spec", spec_inline,
        "--template", "preset-tupper-ficha-congelador",
        "--out", str(out_png),
        "--json",
    ])
    assert rc == 0
    capsys.readouterr()

    rc2 = main(["print", str(out_png), "--density", "4", "--copies", "1", "--dry-run", "--json"])
    assert rc2 == 0
    print_res = json.loads(capsys.readouterr().out)
    assert print_res["source_size"] == [576, 354]
    assert print_res["physical_size"] == [576, 354]
    assert print_res["rotated_deg"] == 0
    assert print_res["density"] == 4
