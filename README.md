# niim-cli

**English** | [Español](README.es.md)

A self-contained macOS command-line tool to design, preview, and print crisp 1-bit thermal labels directly to a **NIIMBOT B1 Pro** over Bluetooth Low Energy (BLE) — no browser or proprietary app required.

- **True 1-bit 300 dpi renderer**: 5 layouts, 12 vector borders, 34 crisp 1-bit icons, QR codes, numbered recipe steps, and 4 bundled open-source font families (works 100% offline).
- **15 built-in presets** for recipes, food containers, home storage, Wi-Fi cards, and freeform labels — plus optional remote template sync via `--url` or `NIIM_API_URL`.
- **Native macOS CoreBluetooth printing** via `bleak` implementing the NIIMBOT V4 protocol (`0x84`/`0x85` RLE rows, 10 ms CoreBluetooth pacing, page confirmation, and guaranteed `PrintEnd` ejection).
- **Automatic +90° clockwise rotation** when printing portrait labels (`354×576 px` → `576×354 px` printhead).
- **AI-agent ready**: ships with a reusable [`skills/niim-print/SKILL.md`](skills/niim-print/SKILL.md) workflow with mandatory preview & confirmation before printing.

---

## Gallery

Rendered directly with `niim-cli render --framed`:

| Portrait Recipe (`30×50 mm`) | Freezer Container (`50×30 mm`) |
| :---: | :---: |
| ![Recipe label preview](docs/examples/recipe-band-header.png) | ![Tupper label preview](docs/examples/tupper-kitchen-grid.png) |

| Home Storage (`50×30 mm`) | Guest Wi-Fi + QR (`50×30 mm`) |
| :---: | :---: |
| ![Home storage label preview](docs/examples/home-split-icon.png) | ![Guest Wi-Fi label preview](docs/examples/free-wifi-qr.png) |

### Printed Label Photo

> **Coming soon**: Real-world photo of a printed label on a NIIMBOT B1 Pro will be added here (`docs/examples/printed-label-photo.jpg`).

<!--
![Real printed label on NIIMBOT B1 Pro](docs/examples/printed-label-photo.jpg)
-->

---

## Hardware & Compatibility

| Feature | Support |
| --- | --- |
| **Printer** | **NIIMBOT B1 Pro** (model ID `4097`, 300 dpi, BLE V4 protocol) |
| **Label roll** | `50 × 30 mm` thermal labels (`576 × 354 px` landscape / `354 × 576 px` portrait) |
| **Auto-rotation** | Portrait `354 × 576 px` labels are automatically rotated `+90°` clockwise before transmission (`--no-rotate` disables this) |
| **Operating system** | macOS (CoreBluetooth via `bleak`) for BLE `status` & `print`; `render` and `templates` work cross-platform (macOS & Linux) |
| **Python** | Python `3.10+` |

> **macOS Bluetooth permission**: The first time you run `niim-cli status` or `niim-cli print`, macOS will prompt to allow Bluetooth access for your terminal app (Terminal, iTerm2, Ghostty, VS Code, etc.) under **System Settings → Privacy & Security → Bluetooth**.

---

## Installation (macOS)

`niim-cli` bundles all `.woff2` fonts and `presets.json` inside the Python package, so it works standalone after installation.

### With `uv` (recommended)

```sh
uv tool install git+https://github.com/kiwimaker/niim-cli.git
```

### With `pipx`

```sh
pipx install git+https://github.com/kiwimaker/niim-cli.git
```

### From a local clone (editable / development)

```sh
git clone https://github.com/kiwimaker/niim-cli.git
cd niim-cli
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/niim-cli --version
```

---

## Quick Start & Subcommands

### 1. Check printer status (read-only BLE)

Scans for a nearby powered-on NIIMBOT B1 Pro and reads model ID, protocol version, battery percentage, lid/paper readiness, and RFID roll usage:

```sh
niim-cli status
niim-cli status --json
niim-cli status --scan-only
```

### 2. List templates & bundled presets

Works completely offline using the 15 bundled presets:

```sh
niim-cli templates
niim-cli templates --json
```

Optionally merge with a self-hosted template API by passing `--url` or setting `NIIM_API_URL` (falls back cleanly to bundled presets if unreachable):

```sh
niim-cli templates --url https://your-server.example/app
NIIM_API_URL=https://your-server.example niim-cli templates --json
```

### 3. Render a label (exact 1-bit PNG or framed preview)

Generate an exact 1-bit PNG ready to print:

```sh
niim-cli render \
  --spec '{"mode":"tupper","dish":"CHICKEN BROTH","madeDate":"2026-12-13","expDate":"2027-01-13","notes":"2 servings · thaw overnight in fridge","valign":"middle"}' \
  --template preset-tupper-ficha-congelador \
  --out /tmp/broth.png
```

Generate a framed thermal-paper preview (`--framed`) for visual review before printing (never pass `--framed` images to `print`):

```sh
niim-cli render \
  --spec recipe.json \
  --template preset-receta-banda-chef \
  --framed \
  --out /tmp/recipe_preview.png \
  --json
```

You can pass `--spec` as a path to a JSON file, an inline JSON object, or `-` to read JSON from `stdin`.

### 4. Print over BLE (with `--dry-run` validation)

Validate 1-bit conversion, automatic `+90°` clockwise rotation, and V4 packet encoding without touching the printer:

```sh
niim-cli print /tmp/broth.png --density 3 --copies 1 --dry-run
niim-cli print /tmp/broth.png --density 3 --copies 1 --dry-run --json
```

Print for real over BLE:

```sh
niim-cli print /tmp/broth.png --density 3 --copies 1
```

Options:
- `--density`: thermal darkness from `1` (lightest) to `5` (darkest), default `3`.
- `--copies`: `1`–`99`, default `1`.
- `--no-rotate`: disable automatic `+90°` clockwise rotation for portrait images.
- `--timeout`: BLE scan timeout in seconds, default `5.0`.

---

## Label Spec Reference

A spec JSON object can combine any bundled preset (`--template <id>`) with field and style overrides:

- **Modes (`mode`)**:
  - `recipe`: `title`, `recipe` (put `---` on its own line to split ingredients and numbered steps), `withDate`, `qr`
  - `tupper`: `dish`, `madeDate` (`YYYY-MM-DD`), `expDate` (`YYYY-MM-DD`), `servings`, `notes`
  - `home`: `title`, `subtitle`, `code` (pill badge)
  - `free`: `title`, `text`, `badge`, `qrText`
- **Sizes (`sizeId`)**: `T30x50v` (`354×576` portrait) or `T50x30` (`576×354` landscape)
- **Layouts (`layout`)**: `classic`, `band-header`, `split-icon`, `kitchen-grid`, `hero-pill`
- **Borders (`border`)**: `none`, `thin`, `double`, `rounded`, `corner-marks`, `kitchen-header`, `dashed`, `ticket`, `ribbon`, `classic-ornate`, `bold-frame`, `notched`
- **Fonts (`fontFamily`)**: `sans` (Barlow Condensed), `serif` (Playfair Display), `mono` (JetBrains Mono), `hand` (Patrick Hand)
- **Alignment & size**: `align` (`left` | `center` | `right`), `valign` (`top` | `middle` | `bottom`), `fontSizePx` (`14`–`140`)
- **Icons (`icon`)**: 34 built-in 1-bit icons (`pot`, `utensils`, `snowflake`, `fridge`, `microwave`, `flame`, `clock`, `leaf`, `fish`, `meat`, `bread`, `coffee`, `jar`, `bottle`, `box`, `wrench`, `plug`, `bulb`, `folder`, `book`, `shirt`, `first-aid`, `spray`, `plant`, `key`, `battery`, `wifi`, `usb`, `star`, `heart`, `warning`, `check`, `recycle`, `gift`)

---

## Use with AI Agents

`niim-cli` includes a ready-to-use agent skill at [`skills/niim-print/SKILL.md`](skills/niim-print/SKILL.md).

It teaches coding and desktop AI agents (Claude Code, Codex, Antigravity, Cursor, etc.) to:
1. Render both the printable 1-bit PNG and a `--framed` preview PNG.
2. Check `--json` output for text clipping (`overflow`).
3. Show the framed preview and **ask for explicit user confirmation** before running `niim-cli print`.
4. Verify printer readiness with `niim-cli status --json` and send the unframed 1-bit image.

To install the skill locally for your agent tool, copy `skills/niim-print/` into your agent's skills directory (for example `~/.agents/skills/niim-print/`).

---

## Development & Tests

```sh
pytest -v
```

---

## License

- Code: [MIT License](LICENSE) — Copyright (c) 2026 kiwimaker.
- Bundled fonts (Barlow Condensed, Playfair Display, JetBrains Mono, Patrick Hand): SIL Open Font License 1.1 — see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
