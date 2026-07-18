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
from PIL import Image, ImageDraw, ImageFont

# GIF frame delays are multiples of 10ms; these are the usable ones.
VALID_DELAYS = [20, 30, 40, 50, 60, 70, 80, 100]
MAX_EXPORT_FRAMES = 4000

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


# ------------------------------------------------------------------- layout
def text_len(font, s, tracking):
    if not s:
        return 0.0
    if tracking == 0:
        return font.getlength(s)
    return sum(font.getlength(ch) + tracking for ch in s)


def draw_run(draw, font, s, x, baseline, tracking, **kw):
    if tracking == 0:
        draw.text((x, baseline), s, font=font, anchor="ls", **kw)
        return
    for ch in s:
        draw.text((x, baseline), ch, font=font, anchor="ls", **kw)
        x += font.getlength(ch) + tracking


def missing_glyphs(font, text):
    """Chars that render identically to .notdef (tofu) or as nothing."""
    try:
        notdef = font.getmask("\U0010FFFD")
        nd_bytes = notdef.tobytes() if notdef.getbbox() else None
    except Exception:
        nd_bytes = None
    missing = []
    for ch in sorted(set(text)):
        if ch.isspace():
            continue
        try:
            m = font.getmask(ch)
            if not m.getbbox():
                missing.append(ch)
            elif nd_bytes is not None and m.size == notdef.size and m.tobytes() == nd_bytes:
                missing.append(ch)
        except Exception:
            missing.append(ch)
    return missing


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

    # --- masks on a margined canvas, then fold the stroke bleed around
    B = stroke + 12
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

    def fold(a):
        out = a[:, B:B + W].copy()
        out[:, W - B:] = np.maximum(out[:, W - B:], a[:, :B])
        out[:, :B] = np.maximum(out[:, :B], a[:, B + W:B + W + B])
        return out

    fill_p, outer_p = fold(fa), fold(oa)
    if stroke <= 0:
        outer_p = np.maximum(outer_p, fill_p)

    # --- colors
    gy0, gy1 = baseline - cap_h, baseline
    fill_col = layer_colors(p.get("fill", {}), W, H, gy0, gy1)
    stroke_col = layer_colors(p.get("stroke", {}), W, H, gy0, gy1)
    f = (fill_p / 255.0)[:, :, None]
    rgb = fill_col * f + stroke_col * (1 - f)

    bg = p.get("bg", {})
    transparent = bool(bg.get("transparent", True))
    warnings = []
    if transparent:
        thr = int(p.get("threshold", 128))
        alpha = np.where(outer_p >= thr, 255, 0).astype(np.uint8)
    else:
        o = (outer_p / 255.0)[:, :, None]
        bg_col = np.array(hex_rgb(bg.get("color", "#000000")), float)
        rgb = rgb * o + bg_col[None, None, :] * (1 - o)
        alpha = np.full((H, W), 255, np.uint8)
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)

    # --- warnings
    checked = "".join(seg for _x, seg in runs)
    miss = missing_glyphs(font, checked)
    if miss:
        warnings.append("Font has no glyph for: " + " ".join(miss) +
                        " — pick another font or use a vector symbol for it")
    rows = np.nonzero(outer_p.max(axis=1))[0]
    if len(rows) and (rows[0] == 0 or rows[-1] == H - 1):
        warnings.append("Text is clipped vertically — increase height or reduce size")
    if frames > MAX_EXPORT_FRAMES:
        warnings.append(f"{frames} frames exceeds export cap of {MAX_EXPORT_FRAMES} "
                        "— raise speed/fps or shorten text")

    return {
        "rgb": rgb, "alpha": alpha, "W": W, "H": H, "cw": cw,
        "step": step, "delay": delay, "frames": frames,
        "transparent": transparent, "warnings": warnings,
        "actual_speed": step * 1000 / delay,
    }


def quantize_period(r, palette_colors, dither):
    """Shared-palette indices for one period + palette + transparency index."""
    n = int(palette_colors)
    n_content = max(2, min(255, n - 1 if r["transparent"] else n))
    opaque = r["rgb"][r["alpha"] == 255]
    if opaque.size == 0:
        raise ValueError("Nothing visible to render")
    pal_src = Image.fromarray(opaque.reshape(1, -1, 3))
    pal_q = pal_src.quantize(colors=n_content, method=Image.Quantize.MEDIANCUT)
    palette = pal_q.getpalette()[:n_content * 3]
    trans_idx = None
    if r["transparent"]:
        trans_idx = len(palette) // 3
        palette += [0, 0, 0]
    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(palette)
    d = Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE
    idx = np.array(Image.fromarray(r["rgb"]).quantize(palette=pal_img, dither=d))
    if trans_idx is not None:
        idx = idx.copy()
        idx[r["alpha"] == 0] = trans_idx
    return idx, palette, trans_idx


def preview_png(p):
    """Quantized one-period strip as PNG bytes — the exact final look."""
    r = render_period(p)
    idx, palette, trans_idx = quantize_period(
        r, p.get("palette_colors", 128), p.get("dither", False))
    pal = np.array(palette, np.uint8).reshape(-1, 3)
    rgb = pal[idx]
    if trans_idx is not None:
        rgba = np.dstack([rgb, np.where(idx == trans_idx, 0, 255).astype(np.uint8)])
        img = Image.fromarray(rgba, "RGBA")
    else:
        img = Image.fromarray(rgb, "RGB")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    meta = {k: r[k] for k in ("W", "H", "cw", "step", "delay", "frames",
                              "transparent", "warnings", "actual_speed")}
    return buf.getvalue(), meta


def export_gif(p, out_path, optimize=None):
    """Full pipeline: render, quantize, save, optionally gifsicle, verify seam."""
    r = render_period(p)
    if r["frames"] > MAX_EXPORT_FRAMES:
        raise ValueError(f"{r['frames']} frames exceeds the {MAX_EXPORT_FRAMES}-frame "
                         "export cap — raise speed/fps or shorten the text")
    idx, palette, trans_idx = quantize_period(
        r, p.get("palette_colors", 128), p.get("dither", False))
    W, H, cw, step = r["W"], r["H"], r["cw"], r["step"]
    reps = math.ceil((W + cw) / W) + 1
    idx_m = np.tile(idx, (1, reps))[:, :W + cw]
    alpha_m = np.tile(r["alpha"], (1, reps))[:, :W + cw]

    offsets = range(0, W, step)
    if p.get("direction", "left") == "right":
        offsets = reversed(list(offsets))
    frames = []
    for x in offsets:
        sl = idx_m[:, x:x + cw].copy()
        if trans_idx is not None:
            sl[alpha_m[:, x:x + cw] == 0] = trans_idx
        fr = Image.fromarray(sl, "P")
        fr.putpalette(palette)
        frames.append(fr)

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

    seam = verify_seam(out_path, step, p.get("direction", "left"))
    return {
        "bytes": os.path.getsize(out_path), "raw_bytes": raw_bytes,
        "frames": r["frames"], "delay": r["delay"], "period": W,
        "loop_seconds": r["frames"] * r["delay"] / 1000,
        "actual_speed": r["actual_speed"], "seam": seam,
        "gifsicle_used": gifsicle_used, "warnings": r["warnings"],
    }


def verify_seam(path, step, direction="left"):
    """Last frame advanced one step must equal frame 0 in every visible pixel."""
    im = Image.open(path)
    n = im.n_frames
    im.seek(0)
    f0 = np.array(im.convert("RGBA"))
    im.seek(n - 1)
    fl = np.array(im.convert("RGBA"))
    if direction == "right":
        f0, fl = fl, f0
    a, b = fl[:, step:], f0[:, :-step]
    alpha_diff = int(np.abs(a[:, :, 3].astype(int) - b[:, :, 3].astype(int)).max())
    vis = (a[:, :, 3] == 255) & (b[:, :, 3] == 255)
    if vis.any():
        rgb_diff = int(np.abs(a[:, :, :3].astype(int)
                              - b[:, :, :3].astype(int)).max(axis=2)[vis].max())
    else:
        rgb_diff = 0
    return {"exact": alpha_diff == 0 and rgb_diff == 0,
            "alpha_diff": alpha_diff, "rgb_diff": rgb_diff, "frames": n}
