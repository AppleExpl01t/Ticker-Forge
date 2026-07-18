#!/usr/bin/env python3
"""Build a portable Ticker Forge app for the current OS with PyInstaller.

  python3 build_app.py

macOS   -> dist/Ticker Forge.app  (+ a zip for sharing)
Windows -> dist/Ticker Forge.exe  (single portable file)
Linux   -> dist/Ticker Forge      (single portable binary)

If gifsicle is on PATH it is bundled into the app so users don't need it
installed. Requires: pip install pyinstaller pywebview pillow numpy certifi
"""
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)


# ------------------------------------------------------------------ icon
def make_icon_png(path, size=1024):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = size * 0.06
    d.rounded_rectangle([m, m, size - m, size - m], radius=size * 0.22,
                        fill=(23, 23, 29, 255), outline=(42, 42, 53, 255),
                        width=max(2, size // 128))

    def grad_bar(y0, y1, x0, x1, c0, c1, alpha=255):
        w = int(x1 - x0)
        bar = Image.new("RGBA", (w, int(y1 - y0)), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bar)
        for x in range(w):
            t = x / max(1, w - 1)
            col = tuple(int(c0[i] * (1 - t) + c1[i] * t) for i in range(3)) + (alpha,)
            bd.line([(x, 0), (x, bar.height)], fill=col)
        mask = Image.new("L", bar.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, bar.width - 1, bar.height - 1], radius=bar.height // 2, fill=255)
        img.paste(bar, (int(x0), int(y0)), mask)

    pink, cyan = (255, 95, 162), (95, 216, 255)
    cy = size / 2
    bh = size * 0.115
    grad_bar(cy - bh * 2.1, cy - bh * 1.1, size * 0.20, size * 0.62, pink, cyan, 120)
    grad_bar(cy - bh * 0.5, cy + bh * 0.5, size * 0.14, size * 0.86, pink, cyan)
    grad_bar(cy + bh * 1.1, cy + bh * 2.1, size * 0.38, size * 0.80, pink, cyan, 120)

    # 4-point star accent, white
    c, R, r = (size * 0.80, cy - bh * 1.6), size * 0.085, size * 0.028
    pts = []
    for k in range(4):
        ao = math.pi / 2 - math.pi / 2 * k
        ai = ao - math.pi / 4
        pts.append((c[0] + R * math.cos(ao), c[1] - R * math.sin(ao)))
        pts.append((c[0] + r * math.cos(ai), c[1] - r * math.sin(ai)))
    d.polygon(pts, fill=(255, 255, 255, 235))
    img.save(path)
    return path


def make_icns(png):
    from PIL import Image
    iconset = os.path.join(HERE, "build", "icon.iconset")
    os.makedirs(iconset, exist_ok=True)
    src = Image.open(png)
    for s in (16, 32, 128, 256, 512):
        src.resize((s, s), Image.LANCZOS).save(
            os.path.join(iconset, f"icon_{s}x{s}.png"))
        src.resize((s * 2, s * 2), Image.LANCZOS).save(
            os.path.join(iconset, f"icon_{s}x{s}@2x.png"))
    icns = os.path.join(HERE, "build", "icon.icns")
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", icns], check=True)
    return icns


def make_ico(png):
    from PIL import Image
    ico = os.path.join(HERE, "build", "icon.ico")
    Image.open(png).save(ico, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    return ico


# ------------------------------------------------------------------ build
def main():
    os.makedirs("build", exist_ok=True)
    png = make_icon_png(os.path.join(HERE, "build", "icon.png"))

    sep = ";" if sys.platform.startswith("win") else ":"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--windowed", "--name", "Ticker Forge",
           "--add-data", f"static{sep}static"]

    gifsicle = shutil.which("gifsicle")
    if gifsicle:
        cmd += ["--add-binary", f"{gifsicle}{sep}bin"]
        print(f"Bundling gifsicle from {gifsicle}")
    else:
        print("gifsicle not found on PATH — app will still work, "
              "but without gifsicle optimization")

    if sys.platform == "darwin":
        cmd += ["--icon", make_icns(png),
                "--hidden-import", "webview.platforms.cocoa",
                "--osx-bundle-identifier", "com.tickerforge.app"]
    elif sys.platform.startswith("win"):
        cmd += ["--onefile", "--icon", make_ico(png),
                "--hidden-import", "webview.platforms.winforms",
                "--hidden-import", "webview.platforms.edgechromium"]
    else:
        cmd += ["--onefile", "--hidden-import", "webview.platforms.gtk"]

    cmd.append("app.py")
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)

    if sys.platform == "darwin":
        app = os.path.join(HERE, "dist", "Ticker Forge.app")
        import platform
        zip_path = os.path.join(HERE, "dist",
                                f"TickerForge-macos-{platform.machine()}.zip")
        if os.path.exists(zip_path):
            os.remove(zip_path)
        subprocess.run(["ditto", "-c", "-k", "--keepParent", app, zip_path],
                       check=True)
        print(f"\nDone:\n  {app}\n  {zip_path}  (share this)")
    else:
        print(f"\nDone: see the dist folder")


if __name__ == "__main__":
    main()
