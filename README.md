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

## Get it running on your computer — step by step (no experience needed)

You run Ticker Forge directly on your own computer from its source code.
That sounds technical, but it's really just: get the code, install Python,
copy-paste two commands. Nothing is uploaded anywhere — everything happens
on your machine.

**First, get the code (same for every computer):**

1. Open a web browser (Chrome, Edge, Safari — any of them) and go to
   **<https://github.com/AppleExpl01t/Ticker-Forge>**. The page you're
   looking at is this project's home.
2. Click the green **<> Code** button near the top of the page, then click
   **Download ZIP**. A file called `Ticker-Forge-main.zip` lands in your
   **Downloads** folder.
3. Unzip it:
   - **Windows:** right-click the zip → **Extract All…** → **Extract**
   - **Mac:** double-click the zip
   - **Linux:** right-click the zip → **Extract Here**

   You now have a folder called **Ticker-Forge-main**. That's the whole app.

Now follow the part for your computer:

### Windows

4. Install Python: go to
   [python.org/downloads](https://www.python.org/downloads/), click the big
   yellow **Download Python** button, and open the installer.
   **Important:** on the installer's first screen, tick the little box that
   says **"Add python.exe to PATH"** *before* clicking **Install Now**.
   (That box is what lets the commands below work.)
5. Open the **Ticker-Forge-main** folder in File Explorer, click once in the
   **address bar** at the top (where the folder location is shown), type
   `cmd` and press **Enter**. A black command window opens, already pointed
   at the right folder.
6. Copy-paste this line into the black window, press **Enter**, and wait for
   it to finish (it downloads the parts the app needs — one-time only):

   ```
   pip install pillow numpy pywebview
   ```

7. Copy-paste this and press **Enter**:

   ```
   python app.py
   ```

The app opens in its own window. From now on you only need steps 5 and 7.

### macOS

4. Install Python: go to
   [python.org/downloads](https://www.python.org/downloads/), click the big
   yellow **Download Python** button, open the downloaded installer and
   click through it (Continue → Continue → Install).
5. Open **Terminal**: press **Cmd + Space**, type `terminal`, press
   **Enter**. (It's just a window you type commands into.)
6. Type `cd ` (the letters c, d, then a space), then **drag the
   Ticker-Forge-main folder from your Downloads into the Terminal window** —
   its location appears by itself. Press **Enter**.
7. Copy-paste this line into Terminal, press **Enter**, and wait for it to
   finish (one-time only):

   ```sh
   pip3 install pillow numpy pywebview
   ```

8. Copy-paste this and press **Enter**:

   ```sh
   python3 app.py
   ```

The app opens in its own window. From now on you only need steps 5, 6 and 8.

### Linux

4. Install Python and pip if you don't have them — open a terminal and run:
   - Debian / Ubuntu / Mint: `sudo apt install python3 python3-pip`
   - Fedora: `sudo dnf install python3 python3-pip`
5. Go into the extracted folder and install the two libraries the app needs
   (one-time only):

   ```sh
   cd ~/Downloads/Ticker-Forge-main
   pip3 install pillow numpy
   ```

6. Start the app:

   ```sh
   python3 app.py
   ```

   It opens in your web browser automatically. Optional extras:
   `pip3 install pywebview` gives it its own window instead of a browser
   tab, and `sudo apt install gifsicle` makes exported files smaller.

> **Want a single double-clickable app file instead?** After the steps
> above work, see [Build a portable app yourself](#build-a-portable-app-yourself)
> below — two more commands turn it into a standalone
> `Ticker Forge.exe` / `.app` you can put anywhere.

## What it does (features)

- **Text & symbols** — free text, a click-to-insert symbol palette
  (✦ ★ ♥ …), and vector symbol replacement (4/5-point star, diamond, circle)
  that renders crisp shapes even when your font has no glyph for them.
- **Fonts** — every font installed on your computer, drag-and-drop
  .ttf/.otf upload, and Google Fonts by name, `<link>` tag, or URL
  (downloaded automatically).
- **Colors** — solid or multi-stop gradients (up to 4 colors) independently
  for fill, outline, **and background**. Horizontal gradients cycle a whole
  number of times per loop so they tile seamlessly across the restart. Every
  layer has its own opacity — make the fill see-through for hollow "knockout"
  letters, or fade the background from solid at the top to invisible at the
  bottom.
- **Effects** — drop shadow (any color, offset, strength) or a soft neon
  glow around the letters. Both loop seamlessly. Where GIF's all-or-nothing
  transparency would kill a soft fade, the app automatically switches to a
  fine dot pattern so fades and glows still work over a transparent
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
