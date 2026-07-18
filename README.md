# ⚡ Ticker Forge

Local web app that builds **seamlessly looping marquee ticker GIFs** for stream
overlays (OBS, TikTok Live Studio, etc.). The text block is rendered once as a
single period, tiled, and scrolled exactly one period per loop — the last frame
hands off to frame 0 with zero jump, verified pixel-exact on every export.

## Portable app (recommended)

```sh
python3 build_app.py
```

builds a self-contained app for the OS you run it on — no Python needed on
the machine that runs it:

- **macOS** → `dist/Ticker Forge.app` (drag anywhere; a `.zip` is also
  produced for sharing)
- **Windows** → `dist/Ticker Forge.exe` (single portable file)
- **Linux** → `dist/Ticker Forge` (single portable binary)

If `gifsicle` is on PATH at build time it is **bundled into the app**, so end
users get full optimization with zero installs. The app opens in its own
native window (WKWebView / WebView2 / GTK), with a browser fallback.

Build requirements: `pip install pyinstaller pywebview pillow numpy certifi`.

User data (downloaded fonts, exports, font cache) lives in the standard
per-OS app-data folder, e.g. `~/Library/Application Support/TickerForge`
on macOS — the app itself stays read-only and portable.

## Run from source

```sh
python3 app.py             # native window (or browser fallback)
python3 app.py --browser   # force web browser UI
python3 app.py --headless --port 8765   # server only
```

**Requirements:** Python 3.9+, `pillow`, `numpy`
(`pip install pillow numpy`). Optional: `pywebview` (native window),
`gifsicle` on PATH (extra GIF optimization + lossy mode).

## Features

- **Text & symbols** — free text, click-to-insert symbol palette, and vector
  symbol replacement (4/5-point star, diamond, circle) for characters your
  font doesn't have.
- **Fonts** — every installed system font (plus `~/Downloads`), drag-and-drop
  .ttf/.otf upload, and Google Fonts by name, `<link>` tag, or URL
  (downloaded automatically).
- **Colors** — solid or multi-stop gradients (up to 4 colors) independently
  for fill and outline; horizontal gradients cycle a whole number of times per
  loop so they tile seamlessly; vertical gradients span the glyph height.
  Transparent or solid background.
- **Motion** — speed (px/s), GIF-valid frame rates (delays are 10 ms
  multiples, so e.g. exact 24 fps doesn't exist in GIF), scroll direction,
  extra end-gap. Speed is rounded to a whole px/frame so the loop stays exact;
  the actual speed is always shown.
- **Canvas** — overlay presets (1080-wide portrait, 1920-wide landscape, …)
  or fully custom resolution.
- **Output** — shared global palette (8–256 colors), optional dithering,
  1-bit alpha threshold (GIF has no soft transparency), gifsicle -O1/-O2/-O3
  and lossy slider. Every export reports size, frame count, loop length, and
  an automatic seam verification.
- **Live preview** — animates the actual quantized strip at exact GIF timing
  over a checkerboard, with an optional seam marker. What you see is what
  exports.

Exports land in `output/`.
