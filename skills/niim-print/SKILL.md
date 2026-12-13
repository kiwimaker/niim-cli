---
name: niim-print
description: Design, preview, and print 1-bit thermal labels on a NIIMBOT B1 Pro over BLE using `niim-cli`. Use when the user asks to create, preview, or print a label (recipes, food containers/tuppers, home storage, QR codes, Wi-Fi cards, or freeform text) or check printer status. Always render a `--framed` preview first and obtain explicit user confirmation before running `niim-cli print`.
---

# NIIMBOT Label Design & Printing (`niim-cli`)

Use `niim-cli` to render exact 1-bit (300 dpi) thermal labels and print them over Bluetooth Low Energy (BLE) to a **NIIMBOT B1 Pro** on macOS.

## Hard Safety Rules

1. **Always preview before printing.** Generate both the printable 1-bit PNG and a `--framed` preview PNG first, and show the framed preview to the user (or describe/open it if your environment cannot render images inline).
2. **Never run `niim-cli print` (without `--dry-run`) until the user explicitly confirms** the preview, copy count (`--copies`), and thermal density (`--density`, default `3`).
3. **Never pass a `--framed` image to `niim-cli print`.** `--framed` adds a gray border and drop shadow for visual review only. Always pass the unframed 1-bit PNG (`354×576` portrait or `576×354` landscape) to `niim-cli print`.
4. **Check for text clipping.** Inspect the JSON output of `niim-cli render --json` (specifically `overflow`). If `overflow` is non-null, adjust text length, font size, or split across two labels before asking to print.

## Workflow

### 1. Discover templates (optional)

List bundled local presets (works fully offline, or merges with a remote backend if `NIIM_API_URL` or `--url` is set):

```sh
niim-cli templates --json
```

### 2. Design & render both preview and printable PNG

Choose an orientation matching the 50 × 30 mm roll:
- **Portrait (`T30x50v`)**: `354 × 576 px` — great for recipes, multi-line lists, tall cards. (`niim-cli print` rotates portrait images +90° clockwise automatically.)
- **Landscape (`T50x30`)**: `576 × 354 px` — great for food containers, storage boxes, Wi-Fi cards, and short notices.

Supported `mode` values:
- `recipe`: `title`, `recipe` (use `---` on its own line to split ingredients and numbered steps), optional `withDate`, `qr`.
- `tupper`: `dish`, `madeDate` (`YYYY-MM-DD`), `expDate` (`YYYY-MM-DD`), `servings`, `notes`.
- `home`: `title`, `subtitle`, `code` (rendered as an inverted pill badge).
- `free`: `title`, `text`, optional `badge`, `qrText`.

Supported visual options:
- `layout`: `classic`, `band-header`, `split-icon`, `kitchen-grid`, `hero-pill`
- `fontFamily`: `sans` (Barlow Condensed), `serif` (Playfair Display), `mono` (JetBrains Mono), `hand` (Patrick Hand)
- `border`: `none`, `thin`, `double`, `rounded`, `corner-marks`, `kitchen-header`, `dashed`, `ticket`, `ribbon`, `classic-ornate`, `bold-frame`, `notched`
- `align`: `left`, `center`, `right` | `valign`: `top`, `middle`, `bottom` | `fontSizePx`: `14`–`140`

Render the printable 1-bit PNG and a framed preview PNG:

```sh
# 1) Printable 1-bit PNG
niim-cli render \
  --spec '{"mode":"tupper","dish":"CHICKEN BROTH","madeDate":"2026-12-13","expDate":"2027-01-13","notes":"2 servings · thaw in fridge"}' \
  --template preset-tupper-ficha-congelador \
  --out /tmp/label.png \
  --json

# 2) Framed preview PNG for the user to review
niim-cli render \
  --spec '{"mode":"tupper","dish":"CHICKEN BROTH","madeDate":"2026-12-13","expDate":"2027-01-13","notes":"2 servings · thaw in fridge"}' \
  --template preset-tupper-ficha-congelador \
  --framed \
  --out /tmp/label_preview.png \
  --json
```

### 3. Validate with `--dry-run` (optional, safe)

Verify dimensions, auto-rotation, and V4 BLE packet generation without touching the printer:

```sh
niim-cli print /tmp/label.png --density 3 --copies 1 --dry-run --json
```

### 4. Ask the user for confirmation

Show `/tmp/label_preview.png` to the user and clearly state:
- Label size/orientation (`30×50 mm portrait` or `50×30 mm landscape`)
- Copies and thermal density (e.g., `1 copy, density 3/5`)
- Ask for explicit approval to print.

### 5. Check printer readiness and print (only after confirmation)

```sh
# Read-only BLE status check (battery, lid, paper, RFID)
niim-cli status --json

# Print the unframed 1-bit PNG
niim-cli print /tmp/label.png --density 3 --copies 1 --json
```

If `status` reports `not_found`, `lid open`, `no paper`, or `busy_or_unreachable`, report the exact condition to the user and do not retry blindly.
