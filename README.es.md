# niim-cli

[English](README.md) | **Español**

Herramienta CLI autocontenida para macOS que diseña, previsualiza e imprime etiquetas térmicas 1-bit nítidas directamente en una **NIIMBOT B1 Pro** por Bluetooth Low Energy (BLE), sin navegador ni app propietaria.

- **Renderizador 1-bit exacto a 300 dpi**: 5 layouts, 12 bordes vectoriales, 34 iconos 1-bit, códigos QR, pasos numerados para recetas y 4 familias tipográficas abiertas empaquetadas (funciona 100% sin conexión).
- **15 presets integrados** para recetas, tuppers/congelador, organización del hogar, tarjetas Wi-Fi y etiquetas libres — además de soporte opcional para backend remoto mediante `--url` o `NIIM_API_URL`.
- **Impresión nativa CoreBluetooth en macOS** con `bleak` implementando el protocolo NIIMBOT V4 (filas RLE `0x84`/`0x85`, pacing de 10 ms en CoreBluetooth, confirmación de página y `PrintEnd` garantizado).
- **Rotación automática +90° horario** al imprimir etiquetas verticales (`354×576 px` → cabezal físico `576×354 px`).
- **Listo para agentes IA**: incluye el skill reutilizable [`skills/niim-print/SKILL.md`](skills/niim-print/SKILL.md) con vista previa `--framed` y confirmación obligatoria antes de imprimir.

---

## Galería

Generadas directamente con `niim-cli render --framed`:

| Receta vertical (`30×50 mm`) | Ficha congelador (`50×30 mm`) |
| :---: | :---: |
| ![Vista previa receta](docs/examples/recipe-band-header.png) | ![Vista previa tupper](docs/examples/tupper-kitchen-grid.png) |

| Organización hogar (`50×30 mm`) | Wi-Fi invitados + QR (`50×30 mm`) |
| :---: | :---: |
| ![Vista previa caja cables](docs/examples/home-split-icon.png) | ![Vista previa Wi-Fi QR](docs/examples/free-wifi-qr.png) |

### Foto de etiqueta real impresa

> **Próximamente**: aquí añadiremos una foto real de una etiqueta impresa en la NIIMBOT B1 Pro (`docs/examples/printed-label-photo.jpg`).

<!--
![Foto real de etiqueta impresa en NIIMBOT B1 Pro](docs/examples/printed-label-photo.jpg)
-->

---

## Compatibilidad de hardware y sistema

| Característica | Soporte |
| --- | --- |
| **Impresora** | **NIIMBOT B1 Pro** (model ID `4097`, 300 dpi, protocolo BLE V4) |
| **Rollo de papel** | Etiquetas térmicas `50 × 30 mm` (`576 × 354 px` horizontal / `354 × 576 px` vertical) |
| **Rotación automática** | Las etiquetas verticales `354 × 576 px` se rotan automáticamente `+90°` en sentido horario antes de enviarlas (`--no-rotate` lo desactiva) |
| **Sistema operativo** | macOS (CoreBluetooth vía `bleak`) para `status` y `print` por BLE; `render` y `templates` funcionan también en Linux |
| **Python** | Python `3.10+` |

> **Permiso Bluetooth en macOS**: la primera vez que ejecutes `niim-cli status` o `niim-cli print`, macOS pedirá permiso de Bluetooth para tu terminal (Terminal, iTerm2, Ghostty, VS Code, etc.) en **Ajustes del Sistema → Privacidad y seguridad → Bluetooth**.

---

## Instalación (macOS)

`niim-cli` empaqueta todas las fuentes `.woff2` y `presets.json` dentro del paquete Python, así que funciona de forma independiente nada más instalarlo.

### Con `uv` (recomendado)

```sh
uv tool install git+https://github.com/kiwimaker/niim-cli.git
```

### Con `pipx`

```sh
pipx install git+https://github.com/kiwimaker/niim-cli.git
```

### Desde un clon local (modo editable / desarrollo)

```sh
git clone https://github.com/kiwimaker/niim-cli.git
cd niim-cli
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/niim-cli --version
```

---

## Guía rápida y subcomandos

### 1. Consultar estado de la impresora (solo lectura BLE)

Escanea una NIIMBOT B1 Pro encendida cerca y lee modelo, versión de protocolo, batería, estado de tapa/papel y contador del rollo RFID:

```sh
niim-cli status
niim-cli status --json
niim-cli status --scan-only
```

### 2. Listar plantillas y presets integrados

Funciona completamente offline usando los 15 presets incluidos:

```sh
niim-cli templates
niim-cli templates --json
```

Opcionalmente puedes combinarlos con un backend propio pasando `--url` o definiendo `NIIM_API_URL` (si no responde, hace fallback automático a los presets locales):

```sh
niim-cli templates --url https://tu-servidor.example/app
NIIM_API_URL=https://tu-servidor.example niim-cli templates --json
```

### 3. Renderizar una etiqueta (PNG 1-bit exacto o vista previa con marco)

Genera un PNG 1-bit exacto listo para imprimir:

```sh
niim-cli render \
  --spec '{"mode":"tupper","dish":"CALDO DE POLLO","madeDate":"2026-12-13","expDate":"2027-01-13","notes":"2 raciones · descongelar en nevera","valign":"middle"}' \
  --template preset-tupper-ficha-congelador \
  --out /tmp/caldo.png
```

Genera una vista previa con marco de papel térmico (`--framed`) para revisarla visualmente (no pases nunca imágenes `--framed` a `print`):

```sh
niim-cli render \
  --spec receta.json \
  --template preset-receta-banda-chef \
  --framed \
  --out /tmp/receta_preview.png \
  --json
```

`--spec` acepta la ruta a un fichero JSON, un objeto JSON inline o `-` para leer desde `stdin`.

### 4. Imprimir por BLE (con validación `--dry-run`)

Comprueba la conversión 1-bit, la rotación automática `+90°` horario y los paquetes V4 sin tocar la impresora:

```sh
niim-cli print /tmp/caldo.png --density 3 --copies 1 --dry-run
niim-cli print /tmp/caldo.png --density 3 --copies 1 --dry-run --json
```

Imprimir en la B1 Pro por BLE:

```sh
niim-cli print /tmp/caldo.png --density 3 --copies 1
```

Opciones:
- `--density`: intensidad térmica de `1` (suave) a `5` (muy oscura), por defecto `3`.
- `--copies`: de `1` a `99`, por defecto `1`.
- `--no-rotate`: desactiva la rotación automática `+90°` horario de etiquetas verticales.
- `--timeout`: segundos de escaneo BLE, por defecto `5.0`.

---

## Referencia rápida del JSON de especificación

Un objeto JSON de `--spec` puede combinar cualquier preset (`--template <id>`) con campos y ajustes propios:

- **Modos (`mode`)**:
  - `recipe`: `title`, `recipe` (usa `---` en una línea para separar ingredientes de pasos numerados), `withDate`, `qr`
  - `tupper`: `dish`, `madeDate` (`YYYY-MM-DD`), `expDate` (`YYYY-MM-DD`), `servings`, `notes`
  - `home`: `title`, `subtitle`, `code` (etiqueta tipo pastilla)
  - `free`: `title`, `text`, `badge`, `qrText`
- **Tamaños (`sizeId`)**: `T30x50v` (`354×576` vertical) o `T50x30` (`576×354` horizontal)
- **Layouts (`layout`)**: `classic`, `band-header`, `split-icon`, `kitchen-grid`, `hero-pill`
- **Bordes (`border`)**: `none`, `thin`, `double`, `rounded`, `corner-marks`, `kitchen-header`, `dashed`, `ticket`, `ribbon`, `classic-ornate`, `bold-frame`, `notched`
- **Tipografías (`fontFamily`)**: `sans` (Barlow Condensed), `serif` (Playfair Display), `mono` (JetBrains Mono), `hand` (Patrick Hand)
- **Alineación y tamaño**: `align` (`left` | `center` | `right`), `valign` (`top` | `middle` | `bottom`), `fontSizePx` (`14`–`140`)
- **Iconos (`icon`)**: 34 iconos vectoriales 1-bit (`pot`, `utensils`, `snowflake`, `fridge`, `microwave`, `flame`, `clock`, `leaf`, `fish`, `meat`, `bread`, `coffee`, `jar`, `bottle`, `box`, `wrench`, `plug`, `bulb`, `folder`, `book`, `shirt`, `first-aid`, `spray`, `plant`, `key`, `battery`, `wifi`, `usb`, `star`, `heart`, `warning`, `check`, `recycle`, `gift`)

---

## Uso con agentes IA

`niim-cli` incluye un skill genérico listo para usar en [`skills/niim-print/SKILL.md`](skills/niim-print/SKILL.md).

Enseña a agentes IA (Claude Code, Codex, Antigravity, Cursor, etc.) a:
1. Renderizar tanto el PNG 1-bit imprimible como la vista previa `--framed`.
2. Comprobar la salida `--json` para evitar texto recortado (`overflow`).
3. Mostrar la vista previa y **pedir confirmación explícita al usuario** antes de ejecutar `niim-cli print`.
4. Verificar la impresora con `niim-cli status --json` y enviar el PNG 1-bit sin marco.

Para instalar el skill en tu herramienta de agentes, copia la carpeta `skills/niim-print/` a tu directorio de skills (por ejemplo `~/.agents/skills/niim-print/`).

---

## Desarrollo y tests

```sh
pytest -v
```

---

## Licencia

- Código: [Licencia MIT](LICENSE) — Copyright (c) 2026 kiwimaker.
- Fuentes empaquetadas (Barlow Condensed, Playfair Display, JetBrains Mono, Patrick Hand): SIL Open Font License 1.1 — consulta [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
