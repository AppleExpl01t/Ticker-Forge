#!/usr/bin/env python3
"""Ticker Forge — portable desktop app for building seamless looping stream
ticker GIFs.

Run from source:  python3 app.py            (native window, or browser fallback)
Build a portable app for the current OS:  python3 build_app.py

Flags: --browser (use web browser instead of the native window),
       --headless (server only, no UI), --port N (default: auto)
"""
import argparse
import base64
import json
import os
import re
import shutil
import sys
import threading
import traceback
import subprocess
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import ImageFont

APP_NAME = "TickerForge"
FROZEN = getattr(sys, "frozen", False)
RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, RESOURCE_DIR)
import engine


def data_dir():
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Application Support", APP_NAME)
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("APPDATA", home), APP_NAME)
    base = os.environ.get("XDG_DATA_HOME", os.path.join(home, ".local", "share"))
    return os.path.join(base, APP_NAME)


DATA_DIR = data_dir()
FONTS_DIR = os.path.join(DATA_DIR, "fonts")
OUTPUT_DIR = os.path.join(DATA_DIR, "output")
CACHE_FILE = os.path.join(DATA_DIR, "fonts_cache.json")
FONT_EXT = (".ttf", ".otf", ".ttc")


def find_gifsicle():
    exe = "gifsicle.exe" if sys.platform.startswith("win") else "gifsicle"
    bundled = os.path.join(RESOURCE_DIR, "bin", exe)
    if os.path.isfile(bundled):
        return bundled
    return shutil.which("gifsicle")


def migrate_legacy():
    """One-time copy of fonts downloaded by the pre-portable version."""
    legacy = os.path.join(APP_DIR, "fonts")
    if not FROZEN and os.path.isdir(legacy) and legacy != FONTS_DIR:
        for fn in os.listdir(legacy):
            src, dst = os.path.join(legacy, fn), os.path.join(FONTS_DIR, fn)
            if fn.lower().endswith(FONT_EXT) and not os.path.exists(dst):
                shutil.copy2(src, dst)


def font_dirs():
    home = os.path.expanduser("~")
    dirs = [FONTS_DIR]
    if sys.platform == "darwin":
        dirs += ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental",
                 "/Library/Fonts", os.path.join(home, "Library/Fonts")]
    elif sys.platform.startswith("win"):
        dirs += [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""),
                              "Microsoft", "Windows", "Fonts")]
    else:
        dirs += ["/usr/share/fonts", "/usr/local/share/fonts",
                 os.path.join(home, ".fonts"), os.path.join(home, ".local/share/fonts")]
    dirs.append(os.path.join(home, "Downloads"))
    return [d for d in dirs if os.path.isdir(d)]


def scan_fonts():
    """[{name, style, path}] for every readable font; cached by path+mtime."""
    try:
        with open(CACHE_FILE) as fh:
            cache = json.load(fh)
    except Exception:
        cache = {}
    found, fresh = [], {}
    for base in font_dirs():
        max_depth = base.count(os.sep) + 2
        for root, subdirs, files in os.walk(base):
            if root.count(os.sep) > max_depth:
                subdirs[:] = []
                continue
            for fn in files:
                if not fn.lower().endswith(FONT_EXT):
                    continue
                path = os.path.join(root, fn)
                try:
                    key = f"{path}:{int(os.path.getmtime(path))}"
                except OSError:
                    continue
                if key in cache:
                    entry = cache[key]
                elif key in fresh:
                    continue
                else:
                    try:
                        fam, style = ImageFont.truetype(path, 24).getname()
                        entry = {"name": fam, "style": style, "path": path}
                    except Exception:
                        entry = None
                fresh[key] = entry
                if entry:
                    found.append(entry)
    try:
        with open(CACHE_FILE, "w") as fh:
            json.dump(fresh, fh)
    except OSError:
        pass
    seen, out = set(), []
    for e in sorted(found, key=lambda e: (e["name"].lower(), e["style"].lower())):
        k = (e["name"], e["style"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


GF_UAS = [None,  # python default UA -> Google serves TTF
          "Mozilla/4.0 (compatible; MSIE 6.0; Windows NT 5.1)"]


def _ssl_context():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch(url, ua=None, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": ua} if ua else {})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
        return r.read()


def add_google_font(query):
    """Accepts a family name, css2 URL/<link>, or fonts.google.com specimen URL."""
    q = query.strip().strip('"').strip("'")
    m = re.search(r'href=["\']([^"\']+)["\']', q)
    if m:
        q = m.group(1)
    if "fonts.google.com/specimen/" in q:
        fam = urllib.parse.unquote(q.split("specimen/")[1].split("?")[0].split("/")[0])
        fam = fam.replace("+", " ")
        urls = [f"https://fonts.googleapis.com/css2?family="
                f"{urllib.parse.quote(fam)}:wght@400;700&display=swap",
                f"https://fonts.googleapis.com/css2?family={urllib.parse.quote(fam)}"]
    elif "fonts.googleapis.com" in q:
        urls = [q]
    else:
        fam = q.replace("+", " ")
        urls = [f"https://fonts.googleapis.com/css2?family="
                f"{urllib.parse.quote(fam)}:wght@400;700&display=swap",
                f"https://fonts.googleapis.com/css2?family={urllib.parse.quote(fam)}"]

    css = None
    last_err = "no response"
    for css_url in urls:
        for ua in GF_UAS:
            try:
                body = fetch(css_url, ua, timeout=15).decode("utf-8", "replace")
                if ".ttf" in body or ".otf" in body:
                    css = body
                    break
                css = css or body
            except Exception as exc:
                last_err = str(exc)
        if css and (".ttf" in css or ".otf" in css):
            break
    if not css:
        raise ValueError(f"Could not fetch Google Fonts CSS: {last_err}")

    file_urls = re.findall(r"url\((https://[^)]+\.(?:ttf|otf))\)", css)
    if not file_urls:
        file_urls = re.findall(r"url\((https://[^)]+\.woff2?)\)", css)
    if not file_urls:
        raise ValueError("No downloadable font files found in the Google Fonts CSS")

    added, seen = [], set()
    for fu in list(dict.fromkeys(file_urls))[:8]:
        try:
            data = fetch(fu, "TickerForge")
            tmp = os.path.join(FONTS_DIR, "_dl.tmp")
            with open(tmp, "wb") as fh:
                fh.write(data)
            fam, style = ImageFont.truetype(tmp, 24).getname()
            if (fam, style) in seen:
                os.remove(tmp)
                continue
            seen.add((fam, style))
            safe = re.sub(r"[^A-Za-z0-9_-]+", "", f"{fam}-{style}") or "font"
            ext = os.path.splitext(urllib.parse.urlparse(fu).path)[1] or ".ttf"
            dest = os.path.join(FONTS_DIR, safe + ext)
            os.replace(tmp, dest)
            added.append({"name": fam, "style": style, "path": dest})
        except Exception:
            continue
    if not added:
        raise ValueError("Downloaded files could not be loaded as fonts "
                         "(the family may only ship woff2, which Pillow can't read)")
    return added


def reveal(path):
    """Show a file in the OS file manager (only allowed inside OUTPUT_DIR)."""
    rp = os.path.realpath(path)
    if not rp.startswith(os.path.realpath(OUTPUT_DIR) + os.sep):
        raise ValueError("Path is outside the output folder")
    if not os.path.exists(rp):
        raise ValueError("File no longer exists")
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", rp])
    elif sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", rp])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(rp)])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(os.path.join(RESOURCE_DIR, "static", "index.html"), "rb") as fh:
                self._send(200, fh.read(), "text/html; charset=utf-8")
        elif path == "/api/state":
            self._send(200, {
                "fonts": scan_fonts(),
                "gifsicle": bool(engine.GIFSICLE_PATH),
                "delays": engine.VALID_DELAYS,
                "max_frames": engine.MAX_EXPORT_FRAMES,
                "output_dir": OUTPUT_DIR,
            })
        elif path.startswith("/output/"):
            name = os.path.basename(urllib.parse.unquote(path[len("/output/"):]))
            fp = os.path.join(OUTPUT_DIR, name)
            if os.path.isfile(fp):
                with open(fp, "rb") as fh:
                    self._send(200, fh.read(), "image/gif")
            else:
                self._send(404, {"error": "not found"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path == "/api/strip":
                p = self._json_body()
                png, bg_png, meta = engine.preview_png(p)
                meta["png"] = "data:image/png;base64," + base64.b64encode(png).decode()
                meta["bg_png"] = ("data:image/png;base64," +
                                  base64.b64encode(bg_png).decode()) if bg_png else None
                self._send(200, meta)
            elif path == "/api/export":
                body = self._json_body()
                name = re.sub(r"[^A-Za-z0-9._-]+", "_",
                              body.get("filename") or "ticker.gif")
                if not name.lower().endswith(".gif"):
                    name += ".gif"
                out = os.path.join(OUTPUT_DIR, name)
                res = engine.export_gif(body["params"], out, body.get("optimize"))
                res.update(file=out, url="/output/" + urllib.parse.quote(name))
                self._send(200, res)
            elif path == "/api/googlefont":
                added = add_google_font(self._json_body().get("query", ""))
                self._send(200, {"added": added})
            elif path == "/api/uploadfont":
                n = int(self.headers.get("Content-Length", 0))
                if n > 40 * 1024 * 1024:
                    raise ValueError("Font file too large")
                data = self.rfile.read(n)
                raw = os.path.basename(self.headers.get("X-Filename", "font.ttf"))
                safe = re.sub(r"[^A-Za-z0-9._-]+", "_", raw) or "font.ttf"
                dest = os.path.join(FONTS_DIR, safe)
                with open(dest, "wb") as fh:
                    fh.write(data)
                fam, style = ImageFont.truetype(dest, 24).getname()
                self._send(200, {"added": [{"name": fam, "style": style, "path": dest}]})
            elif path == "/api/reveal":
                reveal(self._json_body().get("file", ""))
                self._send(200, {"ok": True})
            else:
                self._send(404, {"error": "not found"})
        except Exception as exc:
            traceback.print_exc()
            self._send(400, {"error": str(exc)})


def start_server(port):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return srv, srv.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0, help="0 = pick a free port")
    ap.add_argument("--browser", action="store_true",
                    help="open in the default web browser instead of a window")
    ap.add_argument("--headless", action="store_true", help="server only, no UI")
    args = ap.parse_args()

    os.makedirs(FONTS_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    migrate_legacy()
    engine.GIFSICLE_PATH = find_gifsicle()

    try:
        srv, port = start_server(args.port)
    except OSError:
        srv, port = start_server(0)
    url = f"http://127.0.0.1:{port}"
    print(f"Ticker Forge running at {url}")
    print(f"Exports go to {OUTPUT_DIR}")

    if args.headless:
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return

    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    if not args.browser and not os.environ.get("TICKERFORGE_BROWSER"):
        try:
            import webview
            webview.create_window("Ticker Forge", url, width=1300, height=920,
                                  min_size=(760, 560), background_color="#0e0e12")
            webview.start()
            return
        except Exception:
            traceback.print_exc()
            print("Native window unavailable — falling back to browser.")
    webbrowser.open(url)
    try:
        while True:
            t.join(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
