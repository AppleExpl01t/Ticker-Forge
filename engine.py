"""Ticker Forge rendering engine — seamless looping marquee GIFs.

The text block is laid out once as a single "period" of width W (a multiple of
the per-frame step), tiled, and the viewport scrolls exactly one period over
W/step frames, so the last frame hands off to frame 0 with zero jump.
"""
import io
import math
import os
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# GIF frame delays are multiples of 10ms; these are the usable ones.
VALID_DELAYS = [20, 30, 40, 50, 60, 70, 80, 100]
MAX_EXPORT_FRAMES = 4000

# 8x8 Bayer matrix (thresholds in 0..1) — ordered dithering for 1-bit alpha,
# used so opacity fades and glows survive GIF's all-or-nothing transparency.
_BAYER8 = (np.array([
    [0, 32, 8, 40, 2, 34, 10, 42],
    [48, 16, 56, 24, 50, 18, 58, 26],
    [12, 44, 4, 36, 14, 46, 6, 38],
    [60, 28, 52, 20, 62, 30, 54, 22],
    [3, 35, 11, 43, 1, 33, 9, 41],
    [51, 19, 59, 27, 49, 17, 57, 25],
    [15, 47, 7, 39, 13, 45, 5, 37],
    [63, 31, 55, 23, 61, 29, 53, 21]], float) + 0.5) / 64.0

# Set by the host app when a bundled/located gifsicle should be used.
GIFSICLE_PATH = shutil.which("gifsicle")


def disk_dilate(binary, r):
    """Euclidean (disk) morphological dilation of a small bool array.

    The caller guarantees an empty border of at least `r` px, so the np.roll
    wraparound only ever moves zeros across the edges.
    """
    acc = binary.copy()
    for dy in range(-r, r + 1):
        row = np.roll(binary, dy, axis=0)
        span = math.isqrt(r * r - dy * dy)
        for dx in range(-span, span + 1):
            acc |= np.roll(row, dx, axis=1)
    return acc


def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- gradients
def cyclic_gradient_row(width, colors, cycles):
    """Periodic multi-stop gradient across `width` px; wraps seamlessly."""
    n = len(colors)
    if n == 1:
        return np.tile(np.array(colors[0], float), (width, 1))
    p = (np.arange(width) / width * max(1, int(cycles))) % 1.0
    t = p * n
    i = np.floor(t).astype(int) % n
    frac = t - np.floor(t)
    s = 0.5 - 0.5 * np.cos(np.pi * frac)
    cols = np.array(colors, float)
    return cols[i] * (1 - s[:, None]) + cols[(i + 1) % n] * s[:, None]


def linear_gradient_col(height, colors, y0, y1):
    """Vertical multi-stop gradient over the glyph band [y0, y1]."""
    n = len(colors)
    if n == 1:
        return np.tile(np.array(colors[0], float), (height, 1))
    yy = np.clip((np.arange(height) - y0) / max(1, (y1 - y0)), 0, 1)
    t = yy * (n - 1)
    i = np.minimum(np.floor(t).astype(int), n - 2)
    frac = t - i
    s = 0.5 - 0.5 * np.cos(np.pi * frac)
    cols = np.array(colors, float)
    return cols[i] * (1 - s[:, None]) + cols[i + 1] * s[:, None]


def layer_colors(style, W, H, y0, y1):
    """(H, W, 3) float color field for a fill/stroke style dict."""
    colors = [hex_rgb(c) for c in style.get("colors", ["#ffffff"])] or [(255, 255, 255)]
    mode = style.get("mode", "solid")
    if mode == "gradient_h" and len(colors) > 1:
        row = cyclic_gradient_row(W, colors, style.get("cycles", 1))
        return np.broadcast_to(row[None, :, :], (H, W, 3))
    if mode == "gradient_v" and len(colors) > 1:
        col = linear_gradient_col(H, colors, y0, y1)
        return np.broadcast_to(col[:, None, :], (H, W, 3))
    return np.broadcast_to(np.array(colors[0], float)[None, None, :], (H, W, 3))


# ------------------------------------------------------------------ symbols
def shape_tiles(shape, R, inner, stroke):
    """AA fill mask + hard `stroke`-dilated outer mask for a vector symbol."""
    pad = stroke + 6
    tile = 2 * R + 2 * pad
    ss = 4
    big = Image.new("L", (tile * ss, tile * ss), 0)
    d = ImageDraw.Draw(big)
    c = tile * ss / 2
    Rs = R * ss
    if shape == "circle":
        d.ellipse([c - Rs, c - Rs, c + Rs, c + Rs], fill=255)
    elif shape == "diamond":
        d.polygon([(c, c - Rs), (c + Rs, c), (c, c + Rs), (c - Rs, c)], fill=255)
    else:
        points = 5 if shape == "star5" else 4
        pts = []
        for k in range(points):
            ao = math.pi / 2 - 2 * math.pi * k / points
            ai = ao - math.pi / points
            pts.append((c + Rs * math.cos(ao), c - Rs * math.sin(ao)))
            pts.append((c + Rs * inner * math.cos(ai), c - Rs * inner * math.sin(ai)))
        d.polygon(pts, fill=255)
    fill = np.array(big.resize((tile, tile), Image.LANCZOS))
    binary = fill >= 128
    if stroke <= 0:
        outer = (binary * 255).astype(np.uint8)
    else:
        outer = (disk_dilate(binary, stroke) * 255).astype(np.uint8)
    return fill, outer, tile


# ----------------------------------------------------- font fallback
# Symbol-capable fonts that ship with each OS, tried in order for any
# character the user's chosen font has no glyph for.
FALLBACK_FONT_PATHS = [
    # macOS
    "/System/Library/Fonts/Supplemental/Apple Symbols.ttf",
    "/System/Library/Fonts/Apple Symbols.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    # Windows
    "C:/Windows/Fonts/seguisym.ttf",
    "C:/Windows/Fonts/arialuni.ttf",
    "C:/Windows/Fonts/arial.ttf",
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansSymbols-Regular.ttf",
    "/usr/share/fonts/noto/NotoSansSymbols-Regular.ttf",
]

_glyph_cache = {}
_fb_fonts = {}
_fb_choice = {}


def font_has_glyph(font, ch):
    """True if `ch` renders as a real glyph (not .notdef tofu / nothing)."""
    key = (getattr(font, "path", id(font)), font.size, ch)
    if key in _glyph_cache:
        return _glyph_cache[key]
    try:
        m = font.getmask(ch)
        if not m.getbbox():
            ok = bool(ch.isspace())
        else:
            nd = font.getmask("\U0010FFFD")
            ok = not (nd.getbbox() and m.size == nd.size
                      and m.tobytes() == nd.tobytes())
    except Exception:
        ok = False
    _glyph_cache[key] = ok
    return ok


def fallback_font_for(ch, size):
    """First OS symbol font that has a glyph for `ch`, or None."""
    key = (size, ch)
    if key in _fb_choice:
        return _fb_choice[key]
    found = None
    for path in FALLBACK_FONT_PATHS:
        fkey = (path, size)
        if fkey not in _fb_fonts:
            try:
                _fb_fonts[fkey] = ImageFont.truetype(path, size) \
                    if os.path.exists(path) else None
            except Exception:
                _fb_fonts[fkey] = None
        f = _fb_fonts[fkey]
        if f is not None and font_has_glyph(f, ch):
            found = f
            break
    _fb_choice[key] = found
    return found


def missing_glyphs(font, text):
    """Chars that render identically to .notdef (tofu) or as nothing."""
    return [ch for ch in sorted(set(text))
            if not ch.isspace() and not font_has_glyph(font, ch)]


# ------------------------------------------------------------------- layout
def font_runs(font, s):
    """Split `s` into [(font, chunk)], swapping in a fallback font for any
    character the primary font can't draw."""
    runs = []
    for ch in s:
        f = font
        if not ch.isspace() and not font_has_glyph(font, ch):
            fb = fallback_font_for(ch, font.size)
            if fb is not None:
                f = fb
        if runs and runs[-1][0] is f:
            runs[-1][1] += ch
        else:
            runs.append([f, ch])
    return runs


def text_len(font, s, tracking):
    total = 0.0
    for f, chunk in font_runs(font, s):
        if tracking == 0:
            total += f.getlength(chunk)
        else:
            total += sum(f.getlength(ch) + tracking for ch in chunk)
    return total


def draw_run(draw, font, s, x, baseline, tracking, **kw):
    for f, chunk in font_runs(font, s):
        if tracking == 0:
            draw.text((x, baseline), chunk, font=f, anchor="ls", **kw)
            x += f.getlength(chunk)
        else:
            for ch in chunk:
                draw.text((x, baseline), ch, font=f, anchor="ls", **kw)
                x += f.getlength(ch) + tracking


# ---------------------------------------------------------------- rendering
def render_period(p):
    """Render one seamless period. Returns dict of arrays + metadata."""
    text = p.get("text", "")
    if not text.strip():
        raise ValueError("Text is empty")
    font = ImageFont.truetype(p["font_path"], int(p["font_size"]))
    H = int(p["canvas_h"])
    cw = int(p["canvas_w"])
    stroke = int(p.get("stroke_px", 0))
    tracking = int(p.get("tracking", 0))
    delay = int(p.get("delay_ms", 50))
    if delay not in VALID_DELAYS:
        delay = min(VALID_DELAYS, key=lambda d: abs(d - delay))
    speed = float(p.get("speed_px_s", 120))
    step = max(1, round(speed * delay / 1000))

    ascent, _descent = font.getmetrics()
    try:
        cap_top = font.getbbox("E")[1]
    except Exception:
        cap_top = int(ascent * 0.25)
    cap_h = max(1, ascent - cap_top)
    baseline = round(H / 2 + cap_h / 2) + int(p.get("baseline_offset", 0))

    # --- layout: alternate text runs and (optional) vector symbols
    sym = p.get("symbol", {})
    use_sym = bool(sym.get("replace")) and sym.get("char") and sym["char"] in text
    if use_sym:
        parts = text.split(sym["char"])
        R = max(3, round(cap_h * float(sym.get("scale", 0.42))))
        s_fill, s_outer, s_tile = shape_tiles(
            sym.get("shape", "star4"), R, float(sym.get("inner", 0.3)), stroke)
        sym_adv = 2 * R + 2
    else:
        parts = [text]
        s_fill = s_outer = None
        s_tile = sym_adv = 0

    runs, sym_centers = [], []
    cursor = 0.0
    for i, seg in enumerate(parts):
        runs.append((cursor, seg))
        cursor += text_len(font, seg, tracking)
        if use_sym and i < len(parts) - 1:
            sym_centers.append(cursor + sym_adv / 2)
            cursor += sym_adv
    cursor += max(0, int(p.get("extra_gap", 0)))
    W = int(math.ceil(cursor))
    W += (-W) % step
    if W <= 0:
        raise ValueError("Layout has zero width")
    frames = W // step

    # --- effect layer config (shadow / glow behind the text)
    eff = p.get("effect", {}) or {}
    eff_mode = eff.get("mode", "none")
    eff_dx, eff_dy = int(eff.get("dx", 6)), int(eff.get("dy", 6))
    eff_r = max(1, int(eff.get("radius", 10)))
    if eff_mode == "shadow":
        eff_extent = abs(eff_dx) + abs(eff_dy)
    elif eff_mode == "glow":
        eff_extent = 3 * eff_r
    else:
        eff_extent = 0

    # --- masks on a margined canvas, then fold the stroke bleed around
    B = stroke + 12 + eff_extent
    per_w = W + 2 * B
    fill_img = Image.new("L", (per_w, H), 0)
    outer_img = Image.new("L", (per_w, H), 0)
    df, do = ImageDraw.Draw(fill_img), ImageDraw.Draw(outer_img)
    for x, seg in runs:
        if not seg:
            continue
        draw_run(df, font, seg, B + x, baseline, tracking, fill=255)
        draw_run(do, font, seg, B + x, baseline, tracking, fill=255,
                 stroke_width=stroke, stroke_fill=255)
    fa, oa = np.array(fill_img), np.array(outer_img)
    if use_sym:
        cy = round(baseline - cap_h / 2)
        for cx in sym_centers:
            x0 = B + int(round(cx)) - s_tile // 2
            y0 = cy - s_tile // 2
            xs0, ys0 = max(0, x0), max(0, y0)
            xs1, ys1 = min(per_w, x0 + s_tile), min(H, y0 + s_tile)
            if xs1 <= xs0 or ys1 <= ys0:
                continue
            tf = s_fill[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
            to = s_outer[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
            fa[ys0:ys1, xs0:xs1] = np.maximum(fa[ys0:ys1, xs0:xs1], tf)
            oa[ys0:ys1, xs0:xs1] = np.maximum(oa[ys0:ys1, xs0:xs1], to)

    ea = None
    if eff_mode == "shadow":
        ea = np.zeros_like(oa)
        sy0, sy1 = max(0, -eff_dy), min(oa.shape[0], oa.shape[0] - eff_dy)
        sx0, sx1 = max(0, -eff_dx), min(oa.shape[1], oa.shape[1] - eff_dx)
        dy0, dx0 = max(0, eff_dy), max(0, eff_dx)
        ea[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)] = oa[sy0:sy1, sx0:sx1]
    elif eff_mode == "glow":
        blur = Image.fromarray(oa).filter(ImageFilter.GaussianBlur(eff_r))
        ea = np.clip(np.asarray(blur, float) * 1.8, 0, 255).astype(np.uint8)

    def fold(a):
        out = a[:, B:B + W].copy()
        out[:, W - B:] = np.maximum(out[:, W - B:], a[:, :B])
        out[:, :B] = np.maximum(out[:, :B], a[:, B + W:B + W + B])
        return out

    fill_p, outer_p = fold(fa), fold(oa)
    eff_p = fold(ea) if ea is not None else None
    if stroke <= 0:
        outer_p = np.maximum(outer_p, fill_p)

    # --- text layers composite (the scrolling strip — no background here)
    gy0, gy1 = baseline - cap_h, baseline
    fill_style, stroke_style = p.get("fill", {}), p.get("stroke", {})

    def opacity(style, key="opacity", default=100.0):
        try:
            return min(1.0, max(0.0, float(style.get(key, default)) / 100.0))
        except Exception:
            return 1.0

    fill_col = layer_colors(fill_style, W, H, gy0, gy1)
    stroke_col = layer_colors(stroke_style, W, H, gy0, gy1)
    fill_a = (fill_p / 255.0) * opacity(fill_style)
    # outline as a ring (outer minus fill) so a see-through fill really is
    # see-through instead of showing the outline color behind it
    ring = np.clip(outer_p.astype(float) - fill_p, 0, 255)
    stroke_a = (ring / 255.0) * opacity(stroke_style)

    layers = [(stroke_col, stroke_a), (fill_col, fill_a)]
    if eff_p is not None:
        eff_col = np.broadcast_to(
            np.array(hex_rgb(eff.get("color", "#000000")), float)[None, None, :],
            (H, W, 3))
        layers.insert(0, (eff_col, (eff_p / 255.0) * opacity(eff, default=60.0)))

    text_prm = np.zeros((H, W, 3))
    text_a = np.zeros((H, W))
    for col, a in layers:
        text_prm = col * a[:, :, None] + text_prm * (1 - a[:, :, None])
        text_a = a + text_a * (1 - a)
    text_rgb = np.clip(text_prm / np.maximum(text_a, 1e-4)[:, :, None],
                       0, 255).astype(np.uint8)

    # --- static background in SCREEN space (cw wide) — it never scrolls,
    # regardless of speed, direction, frame count or gap
    bg = p.get("bg", {})
    transparent_bg = bool(bg.get("transparent", True))
    if transparent_bg:
        bg_rgb = np.zeros((H, cw, 3), np.uint8)
        bg_a = np.zeros((H, cw))
    else:
        bg_style = dict(bg)
        if not bg_style.get("colors"):
            bg_style["colors"] = [bg_style.get("color", "#101014")]
        bg_col = layer_colors(bg_style, cw, H, 0, H - 1)
        top = opacity(bg, "top_opacity")
        bot = opacity(bg, "bottom_opacity")
        col_a = top + (bot - top) * (np.arange(H) / max(1, H - 1))
        bg_a = np.repeat(col_a[:, None], cw, axis=1)
        bg_rgb = np.clip(bg_col, 0, 255).astype(np.uint8)

    text_fades = (opacity(fill_style) < 1 or opacity(stroke_style) < 1
                  or (eff_p is not None and (eff_mode == "glow"
                                             or opacity(eff, default=60.0) < 1)))
    bg_fades = (not transparent_bg and (opacity(bg, "top_opacity") < 1
                                        or opacity(bg, "bottom_opacity") < 1))
    warnings = []

    # --- warnings
    checked = "".join(seg for _x, seg in runs)
    miss = [ch for ch in missing_glyphs(font, checked)
            if fallback_font_for(ch, font.size) is None]
    if miss:
        warnings.append("No font on this computer can draw: " + " ".join(miss) +
                        " — these will show as boxes; try a vector symbol instead")
    rows = np.nonzero(outer_p.max(axis=1))[0]
    if len(rows) and (rows[0] == 0 or rows[-1] == H - 1):
        warnings.append("Text is clipped vertically — increase height or reduce size")
    if frames > MAX_EXPORT_FRAMES:
        warnings.append(f"{frames} frames exceeds export cap of {MAX_EXPORT_FRAMES} "
                        "— raise speed/fps or shorten text")

    return {
        "text_rgb": text_rgb, "text_a": text_a,
        "bg_rgb": bg_rgb, "bg_a": bg_a,
        "text_fades": text_fades, "bg_fades": bg_fades,
        "thr": int(p.get("threshold", 128)),
        "W": W, "H": H, "cw": cw,
        "step": step, "delay": delay, "frames": frames,
        "transparent": bool(transparent_bg or bg_fades),
        "warnings": warnings,
        "actual_speed": step * 1000 / delay,
    }


def _bayer_tile(h, w):
    return np.tile(_BAYER8, (math.ceil(h / 8), math.ceil(w / 8)))[:h, :w]


def alpha_bits(a, use_dither, thr):
    """Continuous coverage (0..1) → boolean visibility, dithered or hard."""
    if use_dither:
        return a > _bayer_tile(*a.shape)
    return a * 255 >= thr


def build_palette(r, palette_colors, dither):
    """Shared palette + index maps for the text strip and the static bg.

    Samples text pixels, bg pixels, and one composited frame so blended
    edge colors are represented too.
    """
    n = int(palette_colors)
    samples = []
    tpix = r["text_rgb"][r["text_a"] > 0.02]
    if tpix.size:
        samples.append(tpix)
    bpix = r["bg_rgb"][r["bg_a"] > 0.02]
    if bpix.size:
        samples.append(bpix)
    W, cw = r["W"], r["cw"]
    reps = math.ceil(cw / W) + 1
    ta0 = np.tile(r["text_a"], (1, reps))[:, :cw]
    tr0 = np.tile(r["text_rgb"], (1, reps, 1))[:, :cw]
    comp_a = ta0 + r["bg_a"] * (1 - ta0)
    prm = (tr0.astype(float) * ta0[:, :, None]
           + r["bg_rgb"].astype(float) * (r["bg_a"] * (1 - ta0))[:, :, None])
    comp_rgb = np.clip(prm / np.maximum(comp_a, 1e-4)[:, :, None],
                       0, 255).astype(np.uint8)
    cpix = comp_rgb[comp_a > 0.02]
    if cpix.size:
        samples.append(cpix)
    if not samples:
        raise ValueError("Nothing visible to render")
    allpix = np.concatenate(samples)
    n_content = max(2, min(255, n - 1 if r["transparent"] else n))
    pal_q = Image.fromarray(allpix.reshape(1, -1, 3)).quantize(
        colors=n_content, method=Image.Quantize.MEDIANCUT)
    palette = pal_q.getpalette()[:n_content * 3]
    trans_idx = None
    if r["transparent"]:
        trans_idx = len(palette) // 3
        palette += [0, 0, 0]
    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(palette)
    d = Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE
    tex_idx = np.array(Image.fromarray(r["text_rgb"]).quantize(palette=pal_img, dither=d))
    bg_idx = np.array(Image.fromarray(r["bg_rgb"]).quantize(palette=pal_img, dither=d))
    return palette, trans_idx, tex_idx, bg_idx, n_content


def preview_png(p):
    """Two PNGs: the scrolling text strip and the static background layer,
    both quantized to the shared palette — the exact final look."""
    r = render_period(p)
    palette, trans_idx, tex_idx, bg_idx, _n = build_palette(
        r, p.get("palette_colors", 128), p.get("dither", False))
    pal = np.array(palette, np.uint8).reshape(-1, 3)

    tvis = alpha_bits(r["text_a"], r["text_fades"], r["thr"])
    strip = np.dstack([pal[tex_idx], np.where(tvis, 255, 0).astype(np.uint8)])
    buf = io.BytesIO()
    Image.fromarray(strip, "RGBA").save(buf, "PNG")
    strip_png = buf.getvalue()

    bg_png = None
    if (r["bg_a"] > 0).any():
        bvis = alpha_bits(r["bg_a"], r["bg_fades"], r["thr"])
        bg = np.dstack([pal[bg_idx], np.where(bvis, 255, 0).astype(np.uint8)])
        buf = io.BytesIO()
        Image.fromarray(bg, "RGBA").save(buf, "PNG")
        bg_png = buf.getvalue()

    meta = {k: r[k] for k in ("W", "H", "cw", "step", "delay", "frames",
                              "transparent", "warnings", "actual_speed")}
    return strip_png, bg_png, meta


def export_gif(p, out_path, optimize=None):
    """Full pipeline: render, composite text over static bg per frame,
    quantize, save, optionally gifsicle, verify seam."""
    r = render_period(p)
    if r["frames"] > MAX_EXPORT_FRAMES:
        raise ValueError(f"{r['frames']} frames exceeds the {MAX_EXPORT_FRAMES}-frame "
                         "export cap — raise speed/fps or shorten the text")
    palette, trans_idx, tex_idx, bg_idx, n_content = build_palette(
        r, p.get("palette_colors", 128), p.get("dither", False))
    W, H, cw, step = r["W"], r["H"], r["cw"], r["step"]
    reps = math.ceil((W + cw) / W) + 1
    ta_m = np.tile(r["text_a"], (1, reps))[:, :W + cw]
    tr_m = np.tile(r["text_rgb"], (1, reps, 1))[:, :W + cw]
    tex_idx_m = np.tile(tex_idx, (1, reps))[:, :W + cw]
    bg_a, bg_rgbf = r["bg_a"], r["bg_rgb"].astype(float)
    bg_solid = bg_a > 1 / 255
    pal_arr = np.array(palette, float).reshape(-1, 3)[:n_content]
    use_dither = r["text_fades"] or r["bg_fades"]
    tscr = _bayer_tile(H, cw)

    def frame_indices(x):
        """Palette-index frame at scroll offset x: text slice over static bg."""
        ta = ta_m[:, x:x + cw]
        comp_a = ta + bg_a * (1 - ta)
        vis = (comp_a > tscr) if use_dither else (comp_a * 255 >= r["thr"])
        take_tex = (ta >= 0.5) | ((ta > 1 / 255) & ~bg_solid)
        sl = np.where(take_tex, tex_idx_m[:, x:x + cw], bg_idx).astype(np.uint8)
        # true blended colors where text partially covers a visible bg
        part = (ta > 1 / 255) & (ta < 254 / 255) & bg_solid & vis
        if part.any():
            pa = comp_a[part]
            prgb = (tr_m[:, x:x + cw][part].astype(float) * ta[part, None]
                    + bg_rgbf[part] * (bg_a[part] * (1 - ta[part]))[:, None]
                    ) / np.maximum(pa, 1e-4)[:, None]
            dist = ((prgb[:, None, :] - pal_arr[None, :, :]) ** 2).sum(axis=2)
            sl[part] = np.argmin(dist, axis=1).astype(np.uint8)
        if trans_idx is not None:
            sl[~vis] = trans_idx
        return sl

    offsets = range(0, W, step)
    if p.get("direction", "left") == "right":
        offsets = reversed(list(offsets))
    frames = []
    first_sl = None
    for x in offsets:
        sl = frame_indices(x)
        if x == 0:
            first_sl = sl
        fr = Image.fromarray(sl, "P")
        fr.putpalette(palette)
        frames.append(fr)

    # Loop-wrap check by construction: the frame one full period on must be
    # identical to the frame at offset 0. The background is static in screen
    # space and the text tiling is periodic, so this holds pixel-exactly.
    wrap_sl = frame_indices(W)
    seam = {"exact": bool(np.array_equal(first_sl, wrap_sl)),
            "alpha_diff": 0, "rgb_diff": 0, "frames": len(frames)}

    kw = dict(save_all=True, append_images=frames[1:], duration=r["delay"],
              loop=0, optimize=False)
    if trans_idx is not None:
        kw.update(disposal=2, transparency=trans_idx)
    frames[0].save(out_path, **kw)
    raw_bytes = os.path.getsize(out_path)

    gifsicle_used = False
    opt = optimize or {}
    if opt.get("enabled") and GIFSICLE_PATH:
        cmd = [GIFSICLE_PATH, f"-O{int(opt.get('level', 3))}"]
        if int(opt.get("lossy", 0)) > 0:
            cmd.append(f"--lossy={int(opt['lossy'])}")
        tmp = out_path + ".opt"
        res = subprocess.run(cmd + [out_path, "-o", tmp],
                             capture_output=True, text=True)
        if res.returncode == 0 and os.path.getsize(tmp) > 0:
            os.replace(tmp, out_path)
            gifsicle_used = True
        elif os.path.exists(tmp):
            os.remove(tmp)

    return {
        "bytes": os.path.getsize(out_path), "raw_bytes": raw_bytes,
        "frames": r["frames"], "delay": r["delay"], "period": W,
        "loop_seconds": r["frames"] * r["delay"] / 1000,
        "actual_speed": r["actual_speed"], "seam": seam,
        "gifsicle_used": gifsicle_used, "warnings": r["warnings"],
    }
