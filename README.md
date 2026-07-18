# ⚡ Ticker Forge

**Make scrolling-text ticker GIFs that loop forever — with no visible jump.**

Ticker Forge is a small desktop app that turns a line of text into a smooth,
news-ticker-style scrolling GIF, ready to drop into your stream overlay. Type
your message, pick a font and colors, press **Export GIF**, and you get a file
that loops seamlessly — the last frame hands off to the first with zero jump,
verified pixel-exact on every export.

## Who it's for

- **TikTok LIVE, Twitch, and YouTube streamers** who want a scrolling rules /
  info / shout-out bar in their overlay (OBS, TikTok Live Studio, Streamlabs —
  anything that accepts a GIF or image source).
- **Anyone who needs animated marquee text** — Discord banners, digital
  signage, video intros, web pages.
- **Complete beginners.** Every control in the app has a plain-English tooltip
  — hover over anything and it explains itself. No design or video-editing
  experience needed.

## Why it's useful

Most "text GIF" generators get the loop wrong: the animation visibly stutters
or snaps when it restarts, which looks unprofessional running 24/7 on a
stream. Ticker Forge renders your text as a single repeating strip and scrolls
it **exactly one period per loop**, so the seam is mathematically invisible.
It also:

- keeps files small (shared color palette, gifsicle optimization, optional
  lossy compression) so they load fast and stay under platform size limits;
- shows a **live preview at exact GIF timing** — what you see is precisely
  what exports;
- runs **100% locally**. No uploads, no accounts, no watermarks.

## Download

Grab the latest build for your OS:

- **Windows** — `Ticker Forge.exe` from the
  [latest build](../../actions/workflows/build-windows.yml) (Artifacts →
  `TickerForge-windows-exe`). Single portable file, nothing to install.
- **macOS / Linux** — build it yourself in one command (below), or check
  [Releases](../../releases).

## What it does (features)

- **Text & symbols** — free text, a click-to-insert symbol palette
  (✦ ★ ♥ …), and vector symbol replacement (4/5-point star, diamond, circle)
  that renders crisp shapes even when your font has no glyph for them.
- **Fonts** — every font installed on your computer, drag-and-drop
  .ttf/.otf upload, and Google Fonts by name, `<link>` tag, or URL
  (downloaded automatically).
- **Colors** — solid or multi-stop gradients (up to 4 colors) independently
  for fill and outline. Horizontal gradients cycle a whole number of times per
  loop so they tile seamlessly across the restart. Transparent or solid
  background.
- **Motion** — speed in px/s, GIF-valid frame rates, scroll direction, and an
  optional end gap. Speed is rounded to a whole number of pixels per frame so
  the loop stays exact — the true speed is always shown.
- **Canvas** — presets for common overlay sizes (1080-wide portrait,
  1920-wide landscape, …) or any custom resolution.
- **Output** — palette size (8–256 colors), optional dithering, alpha
  threshold, gifsicle -O1/-O2/-O3 and a lossy slider for extra-small files.
  Every export reports size, frame count, loop length, and an automatic seam
  verification.
- **Live preview** — animates the actual quantized frames at exact GIF timing
  over a checkerboard, with an optional seam marker so you can watch the loop
  point yourself.

## Build a portable app yourself

```sh
pip install pyinstaller pywebview pillow numpy certifi
python3 build_app.py
```

builds a self-contained app for the OS you run it on — no Python needed on
the machine that runs it:

- **macOS** → `dist/Ticker Forge.app` (a share-ready `.zip` is also produced)
- **Windows** → `dist/Ticker Forge.exe` (single portable file)
- **Linux** → `dist/Ticker Forge` (single portable binary)

If `gifsicle` is on PATH at build time it is **bundled into the app**, so end
users get full optimization with zero installs. A GitHub Actions workflow in
this repo builds the Windows exe automatically on every push.

User data (downloaded fonts, exports, font cache) lives in the standard
per-OS app-data folder, e.g. `~/Library/Application Support/TickerForge` on
macOS — the app itself stays read-only and portable.

## Run from source

```sh
pip install pillow numpy          # core
pip install pywebview             # optional: native window
python3 app.py                    # native window (or browser fallback)
python3 app.py --browser          # force web browser UI
python3 app.py --headless --port 8765   # server only
```

Requires Python 3.9+. Optional: `gifsicle` on PATH for extra GIF optimization
and lossy mode. Exports land in `output/`.

---

Made by [AppleExpl01t](https://AppleExpl01t.com)
