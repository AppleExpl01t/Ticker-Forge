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

## Get it running — step by step (no experience needed)

Everyone starts the same way, no matter which computer you have:

1. Open a web browser (Chrome, Edge, Safari — any of them) and go to
   **<https://github.com/AppleExpl01t/Ticker-Forge>**. That page is this
   project's home — every step below starts from there.

### Windows

1. Sign in to GitHub (or create a free account at
   [github.com/signup](https://github.com/signup)) — the download button in
   step 4 only works while you're signed in.
2. On the project page, click the **Actions** tab along the top.
3. In the list of runs, click the newest **"Build Windows exe"** entry that
   has a green ✓ next to it.
4. Scroll to the **Artifacts** box at the bottom of that page and click
   **TickerForge-windows-exe**. A `.zip` file downloads to your **Downloads**
   folder.
5. Open your Downloads folder, right-click the zip file → **Extract All…** →
   **Extract**.
6. Open the extracted folder and double-click **Ticker Forge.exe**.
7. If a blue box saying *"Windows protected your PC"* appears, click
   **More info**, then **Run anyway**. (Windows shows this for any app that
   isn't from the Microsoft Store — nothing is wrong.)

Done — the app opens in its own window. No installation, no other software
needed.

### macOS

**The easy way — a ready-made app** (if one is listed):

1. On the project page, look for **Releases** on the right-hand side and
   click it.
2. Download the newest **TickerForge-macos-…zip** and double-click it in
   your Downloads folder to unzip.
3. Right-click (or hold Control and click) **Ticker Forge.app** → **Open** →
   **Open**. You only have to do this once — macOS is cautious about apps
   that don't come from the App Store. After that, open it like any app.

**No release listed? Run it from the source code** (about 5 minutes):

1. Install Python: go to
   [python.org/downloads](https://www.python.org/downloads/), click the big
   download button, open the installer and click through it.
2. Back on the project page, click the green **<> Code** button →
   **Download ZIP**, then double-click the zip in Downloads to unzip it.
3. Open **Terminal**: press **Cmd + Space**, type `terminal`, press Enter.
   (It's just a window you type commands into.)
4. Type `cd ` (with a space after it), then **drag the unzipped
   Ticker-Forge folder from Finder into the Terminal window** — its location
   appears automatically. Press **Enter**.
5. Copy-paste this line into Terminal and press Enter, then wait for it to
   finish:

   ```sh
   pip3 install pillow numpy pywebview
   ```

6. Copy-paste this and press Enter:

   ```sh
   python3 app.py
   ```

The app opens in its own window. Next time, you only need steps 3, 4 and 6.

### Linux

1. On the project page, click the green **<> Code** button →
   **Download ZIP**, and extract it (right-click → *Extract Here* in most
   file managers).
2. Install Python and pip if you don't have them — in a terminal:
   - Debian / Ubuntu / Mint: `sudo apt install python3 python3-pip`
   - Fedora: `sudo dnf install python3 python3-pip`
3. In the terminal, go into the extracted folder and install the two
   libraries the app needs:

   ```sh
   cd ~/Downloads/Ticker-Forge-main
   pip3 install pillow numpy
   ```

4. Start the app:

   ```sh
   python3 app.py
   ```

   It opens in your web browser automatically. Optional extras:
   `pip3 install pywebview` gives it its own window instead of a browser
   tab, and `sudo apt install gifsicle` makes exported files smaller.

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
