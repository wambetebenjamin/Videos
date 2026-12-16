#!/usr/bin/env python3
"""Neno Publishers — premium vertical book reel (r3).

User revisions in r3:
  * total runtime 5-7 minutes -> 18s per book, generous intro/break/closing
  * real per-letter text animations (stagger float-in, spread-in, pulses),
    drop shadows + gold glow — no flat "AI default" type
  * premium fonts: Playfair Display (+Italic) and Montserrat (Google Fonts,
    fetched into assets/fonts/)
  * no number badges on the slides

1080x1920 @ 25 fps.  Structure: opening 7s -> 20 books x 18s (2s break after
book 20) -> closing 9s.  Transitions: white bloom 1.2s into book 1,
cross-dissolve 1.2s (slides 1-10 outs), wipe-left 1.0s (slides 11-20 outs),
dissolve into/out of the break, fade-to-black baked at the end.
Music: bg.mp3 looped, 70% with opening/closing rise, 2s in / 3s out.
Contact line baked at the top of every frame (standing request).
"""
import glob
import hashlib
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
from moviepy import ColorClip, CompositeVideoClip, ImageClip, VideoClip
from moviepy.video.fx import FadeIn, FadeOut

# --------------------------------------------------------------- constants
W, H, FPS = 1080, 1920, 25
D_OPEN, D_BOOK, D_BREAK, D_CLOSE = 7.0, 10.0, 4.0, 9.0
LAND_CY = 810                       # cover centre (leaves room for captions)
TITLE_Y1, TITLE_Y2, AUTHOR_Y = 1556, 1630, 1712
BOOKS_DIR = "assets/books"
MUSIC = "assets/music/bg.mp3"
OUT = "output/neno_publishers_portfolio.mp4"
WORK = os.path.join("output", "_work")
SCENES = os.path.join(WORK, "scenes")
STILLS = os.path.join(WORK, "stills")
BGS = os.path.join(WORK, "bgs")
TEXTS = os.path.join(WORK, "texts")
TAG = "r5"

WARM = (26, 16, 8)               # #1A1008
GOLD = (238, 190, 84)
WHITE = (255, 255, 255)
CONTACT = "Contact us at 0748 227 571  \u00b7  www.nenopublishers.co.ke"

FONTS = {
    "playfair": "assets/fonts/PlayfairDisplay.ttf",
    "playfair_i": "assets/fonts/PlayfairDisplay-Italic.ttf",
    "montserrat": "assets/fonts/Montserrat.ttf",
}

try:
    import imageio_ffmpeg
    FFMPEG = os.environ.get("FFMPEG_BINARY") or imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = os.environ.get("FFMPEG_BINARY") or "ffmpeg"


def log(*a):
    print(*a, flush=True)


def run(cmd, fatal=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 and fatal:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-8:]
        raise RuntimeError("ffmpeg failed:\n" + "\n".join(tail))
    return r


def probe_duration(path):
    r = run([FFMPEG, "-i", path], fatal=False)
    for line in (r.stderr or "").splitlines():
        if "Duration" in line:
            i = line.find("Duration:")
            j = line.find(",", i)
            h, m, s = line[i + 10:j].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def ease_out(p):
    return 1 - (1 - p) ** 3


def ease_out_back(p):
    c1, c3 = 1.70158, 2.70158
    q = p - 1
    return 1 + c3 * q * q * q + c1 * q * q


def mkfont(key, size, styles=("Regular",)):
    f = ImageFont.truetype(FONTS[key], size)
    try:
        avail = [n.decode() if isinstance(n, bytes) else n
                 for n in f.get_variation_names()]
        for s in styles:
            if s in avail:
                f.set_variation_by_name(s)
                break
    except Exception:
        pass
    return f


def _cache_path(prefix, *parts):
    key = "|".join(str(p) for p in parts)
    h = hashlib.md5(key.encode()).hexdigest()[:16]
    return os.path.join(TEXTS, f"{TAG}_{prefix}_{h}.png")


def gold_gradient(im, top=(255, 233, 168), bot=(211, 152, 52)):
    """Recolor opaque pixels with a vertical gold gradient (keeps alpha)."""
    a = im.getchannel("A")
    h = max(1, im.height)
    grad = Image.new("RGB", (1, h))
    gd = ImageDraw.Draw(grad)
    for y in range(h):
        p = y / (h - 1) if h > 1 else 0
        c = tuple(int(top[i] + (bot[i] - top[i]) * p) for i in range(3))
        gd.point((0, y), fill=c)
    grad = grad.resize(im.size)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(grad, (0, 0), a)
    return out


def particle_clip(dur, seed=7, n=26):
    """Drifting warm dust/bokeh motes — keeps every scene alive."""
    rng = np.random.RandomState(seed)
    dots = [dict(x0=rng.uniform(0, W), y0=rng.uniform(0, H + 120),
                 r=rng.uniform(2.5, 7.5), spd=rng.uniform(7, 24),
                 per=rng.uniform(4.5, 10.0), ph=rng.uniform(0, 6.28),
                 a=int(rng.uniform(26, 88))) for _ in range(n)]

    def frame(t):
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        for p in dots:
            y = (p["y0"] - p["spd"] * t) % (H + 140) - 70
            x = p["x0"] + 11 * math.sin(2 * math.pi * t / p["per"] + p["ph"])
            r = p["r"]
            d.ellipse([x - r, y - r, x + r, y + r], fill=p["a"])
        return np.asarray(im, dtype=np.float32) / 255.0

    mask = VideoClip(frame_function=frame, is_mask=True).with_duration(dur)
    return (ColorClip(size=(W, H), color=(255, 231, 185))
            .with_mask(mask).with_duration(dur))


# ------------------------------------------------------------ text raster
def _wrap(text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        trial = (cur + " " + w_).strip()
        if f.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def text_png(text, fkey, styles, size, color, spacing=0, wrap_w=None,
             line_gap=1.3, pad=18, shadow=None, glow=None, smallcaps=False,
             gold_grad=False, out=None):
    """Rasterize text with optional letter-spacing, wrapping, drop shadow,
    outer glow and vertical gold-gradient fill."""
    if out and os.path.exists(out):
        return out
    out = out or _cache_path("txt", text, fkey, styles, size, color, spacing,
                             wrap_w, shadow, glow, smallcaps, gold_grad)
    if os.path.exists(out):
        return out
    f = mkfont(fkey, size, styles if isinstance(styles, (list, tuple))
               else (styles,))
    src = text.upper() if smallcaps else text
    lines = _wrap(src, f, wrap_w) if wrap_w else [src]
    asc, desc = f.getmetrics()
    lh = int(asc * line_gap)

    def line_img(s):
        widths = [f.getlength(ch) for ch in s]
        tw = int(sum(widths) + spacing * max(0, len(s) - 1))
        im = Image.new("RGBA", (tw + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x = pad
        for ch, wd in zip(s, widths):
            d.text((x, pad), ch, font=f, fill=color)
            x += wd + spacing
        return im

    rendered = [line_img(s) for s in lines]
    cw = max(im.width for im in rendered)
    ch_ = lh * (len(rendered) - 1) + rendered[0].height
    canvas = Image.new("RGBA", (cw, ch_), (0, 0, 0, 0))
    for i, im in enumerate(rendered):
        canvas.alpha_composite(im, ((cw - im.width) // 2, i * lh))
    if gold_grad:
        canvas = gold_gradient(canvas)

    if glow:
        gcol, gradius, galpha = glow
        halo = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        g = canvas.getchannel("A").filter(ImageFilter.GaussianBlur(gradius))
        g = g.point(lambda v: int(v * galpha / 255))
        tint = Image.new("RGBA", canvas.size, gcol + (255,))
        tint.putalpha(g)
        base = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        base.alpha_composite(tint)
        base.alpha_composite(canvas)
        canvas = base
    if shadow:
        dx, dy, scol, salpha = shadow
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        a = canvas.getchannel("A").point(lambda v: int(v * salpha / 255))
        st = Image.new("RGBA", canvas.size, scol + (255,))
        st.putalpha(a)
        sh.alpha_composite(st, (dx, dy))
        sh.alpha_composite(canvas)
        canvas = sh

    canvas.save(out)
    return out


def contact_png():
    out = os.path.join(TEXTS, f"{TAG}_contact.png")
    if os.path.exists(out):
        return out
    f = mkfont("montserrat", 25, ("Medium", "Regular"))
    im = Image.new("RGBA", (W, 74), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bb = d.textbbox((0, 0), CONTACT, font=f)
    x = (W - (bb[2] - bb[0])) // 2
    d.text((x + 1, 31), CONTACT, font=f, fill=(0, 0, 0, 150))
    d.text((x, 30), CONTACT, font=f, fill=(255, 255, 255, 215))
    im.save(out)
    return out


# ---------------------------------------------------- per-letter animation
def letter_png(ch, fkey, styles, size, color, spacing, shadow, glow,
               gold_grad=False):
    if ch == " ":
        return None, 0.0
    out = _cache_path("let", ch, fkey, styles, size, color, shadow, glow,
                      gold_grad)
    if os.path.exists(out):
        im = Image.open(out)
        f = mkfont(fkey, size, styles if isinstance(styles, (list, tuple))
                   else (styles,))
        return out, f.getlength(ch)
    f = mkfont(fkey, size, styles if isinstance(styles, (list, tuple))
               else (styles,))
    adv = f.getlength(ch)
    asc, desc = f.getmetrics()
    pad = 22
    im = Image.new("RGBA", (int(adv) + 2 * pad, asc + desc + 2 * pad),
                   (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((pad, pad), ch, font=f, fill=color)
    if gold_grad:
        im = gold_gradient(im)
    # glyph-only alpha: the shadow must hug the glyph, not the glow haze —
    # otherwise neighbouring letters stack haze-shaped black shadows into a
    # solid bar behind the whole line
    glyph_a = im.getchannel("A")
    base = Image.new("RGBA", im.size, (0, 0, 0, 0))
    if shadow:
        dx, dy, scol, salpha = shadow
        a = glyph_a.point(lambda v: int(v * salpha / 255))
        st = Image.new("RGBA", im.size, scol + (255,))
        st.putalpha(a)
        base.alpha_composite(st, (dx, dy))
    if glow:
        gcol, gradius, galpha = glow
        g = glyph_a.filter(ImageFilter.GaussianBlur(gradius))
        g = g.point(lambda v: int(v * galpha / 255))
        tint = Image.new("RGBA", im.size, gcol + (255,))
        tint.putalpha(g)
        base.alpha_composite(tint)
    base.alpha_composite(im)
    im = base
    im.save(out)
    return out, adv


def letter_line(text, fkey, styles, size, color, spacing=0, shadow=None,
                glow=None, y=0, t0=0.0, step=0.05, rise=30, rise_dur=0.55,
                scene_dur=7.0, fin=0.4, fout=None, pulse=None,
                scale_fn=None, entrance="float", cx=W // 2,
                gold_grad=False):
    """One anim clip per visible letter, staggered t0 + i*step.
    Returns (clips, line_width)."""
    f = mkfont(fkey, size, styles if isinstance(styles, (list, tuple))
               else (styles,))
    advs = [f.getlength(ch) for ch in text]
    total = sum(advs) + spacing * max(0, len(text) - 1)
    x = cx - total / 2
    clips, i = [], 0
    for ch, a in zip(text, advs):
        x0 = x
        x += a + spacing
        if ch == " ":
            continue
        png, adv = letter_png(ch, fkey, styles, size, color, spacing,
                              shadow, glow, gold_grad)
        w = Image.open(png).width
        # png has pad on both sides; glyph left edge sits at x0 + pad
        lx = int(x0 + 22 - w / 2 + adv / 2 - adv / 2)  # center on glyph
        lx = int(x0 + 22 + adv / 2 - w / 2)
        clips.append(anim_text(png, scene_dur, t0 + i * step, y,
                               entrance=entrance, fin=fin, fout=fout,
                               rise=rise, rise_dur=rise_dur, x=lx,
                               pulse=pulse, scale_fn=scale_fn))
        i += 1
    return clips, total


# ------------------------------------------------------- clip composition
def img_clip(path):
    im = Image.open(path).convert("RGBA")
    rgb = ImageClip(np.array(im.convert("RGB")))
    # moviepy masks must be float in [0,1] — uint8 renders invisible
    mask = ImageClip(np.array(im.getchannel("A"), dtype=np.float32) / 255.0,
                     is_mask=True)
    return rgb.with_mask(mask)


def full_mask(w, h):
    return ImageClip(np.ones((h, w), np.float32), is_mask=True)


def reveal_mask(w, h, reveal_dur, total_dur):
    def frame(t):
        p = min(1.0, max(0.0, t / reveal_dur))
        a = np.zeros((h, w), np.float32)
        a[:, :max(1, int(w * p))] = 1.0
        return a
    return VideoClip(frame_function=frame, is_mask=True).with_duration(total_dur)


def anim_text(path, scene_dur, t_in, y, entrance="fade", fin=0.6, fout=None,
              rise=140, rise_dur=1.0, wipe=0.5, x=None, scale_fn=None,
              pulse=None, compress=0.55):
    """Timed layer. Fades run on the MASK (correct compositing); float/spread
    and scale/pulse run on local time via position/resized lambdas."""
    im = Image.open(path)
    w, h = im.size
    x0 = (W - w) // 2 if x is None else x
    y0 = y
    dur = scene_dur - t_in

    if entrance == "wipe":
        m0 = reveal_mask(w, h, wipe, dur)
    else:
        # mask with the PNG's own alpha — a full-rectangle mask paints each
        # letter's whole canvas (black box + opaque glow tiles)
        m0 = ImageClip(np.array(im.getchannel("A"), dtype=np.float32) / 255.0,
                       is_mask=True).with_duration(dur)
    fx = []
    if entrance in ("fade", "float", "spread"):
        fx.append(FadeIn(fin))
    if fout:
        fx.append(FadeOut(fout))
    m = m0.with_effects(fx) if fx else m0

    rgb = ImageClip(np.array(im.convert("RGB")))
    c = rgb.with_mask(m).with_start(t_in).with_duration(dur)

    sc = None
    if pulse:
        p0, pd = pulse

        def sc(t, p0=p0, pd=pd):
            u = (t - p0) / pd
            if u <= 0 or u >= 1:
                return 1.0
            return 1 + 0.05 * math.sin(math.pi * u)
    elif scale_fn:
        sc = scale_fn
    if sc is not None:
        c = c.resized(sc)

    def pos(t, x0=x0, y0=y0, sc=sc, entrance=entrance, w=w, h=h):
        s = sc(t) if sc else 1.0
        dy = 0.0
        px = float(x0)
        if entrance == "float":
            p = min(1.0, t / rise_dur)
            dy = rise * (1 - ease_out(p))
        elif entrance == "spread":
            p = min(1.0, t / (rise_dur * 2.2))
            e = ease_out(p)
            px = x0 + compress * (W / 2 - x0) * (1 - e)
        px = px - (w * (s - 1)) / 2
        py = y0 - (h * (s - 1)) / 2 + dy
        return (int(px), int(py))

    return c.with_position(pos)


def encode(clip, dest):
    clip.write_videofile(
        dest, fps=FPS, codec="libx264", preset="veryfast", audio=False,
        logger=None, ffmpeg_params=["-crf", "16", "-pix_fmt", "yuv420p"],
    )


# ----------------------------------------------------------------- stills
def solid_still(name):
    path = os.path.join(STILLS, f"{TAG}_{name}.png")
    if os.path.exists(path):
        return path
    # rich radial warm gradient (not flat) + contact line
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W * 0.78)) ** 2
                + ((yy - H * 0.40) / (H * 0.60)) ** 2)
    d = np.clip(d, 0, 1)[..., None]
    inner = np.array([66, 43, 26], np.float32)
    outer = np.array([15, 10, 6], np.float32)
    arr = (inner * (1 - d) + outer * d).astype(np.uint8)
    im = Image.fromarray(arr).convert("RGBA")
    im.alpha_composite(Image.open(contact_png()))
    im.convert("RGB").save(path)
    return path


def glow_png():
    out = os.path.join(TEXTS, f"{TAG}_glow.png")
    if os.path.exists(out):
        return out
    g = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(g)
    d.ellipse([W * 0.02, H * 0.10, W * 0.98, H * 0.78], fill=200)
    g = g.filter(ImageFilter.GaussianBlur(270))
    rgba = Image.new("RGBA", (W, H), (255, 200, 100, 0))
    rgba.putalpha(g)
    rgba.save(out)
    return out


def book_bg(idx, cover_path):
    path = os.path.join(BGS, f"{TAG}_book{idx:02d}.png")
    if os.path.exists(path):
        return path
    im = Image.open(cover_path).convert("RGB")
    im = ImageOps.fit(im, (W, H), Image.LANCZOS)
    im = im.filter(ImageFilter.GaussianBlur(46))
    im = ImageEnhance.Brightness(im).enhance(0.42)
    arr = np.asarray(im).astype(np.float32)
    # baked vignette so the cover pops
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W * 0.72)) ** 2
                + ((yy - H * 0.45) / (H * 0.62)) ** 2)
    vig = np.clip(1.0 - 0.42 * np.clip(d - 0.45, 0, 1) / 0.9, 0.55, 1.0)
    arr *= vig[..., None]
    im = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
    im.alpha_composite(Image.open(contact_png()))
    im.convert("RGB").save(path)
    return path


def cover_png(idx, cover_path):
    """Raw cover (no enhancement) + warm halo, gold hairline frame, shadow."""
    path = os.path.join(TEXTS, f"{TAG}_cover{idx:02d}.png")
    if os.path.exists(path):
        return path
    cov = Image.open(cover_path).convert("RGBA")
    cov = ImageOps.contain(cov, (int(W * 0.85), 1300), Image.LANCZOS)
    pad, drop = 64, 30
    cw, ch = cov.width, cov.height
    canvas = Image.new("RGBA", (cw + 2 * pad, ch + pad + 70), (0, 0, 0, 0))
    # warm halo behind the cover
    halo = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([pad - 54, pad - 54, pad + cw + 54, pad + ch + 54],
               fill=(255, 202, 120, 96))
    halo = halo.filter(ImageFilter.GaussianBlur(46))
    canvas.alpha_composite(halo)
    # soft drop shadow
    alpha = cov.getchannel("A").filter(ImageFilter.GaussianBlur(24))
    sil = Image.new("RGBA", cov.size, (0, 0, 0, 140))
    sil.putalpha(alpha)
    canvas.alpha_composite(sil, (pad + 5, pad + drop + 10))
    canvas.alpha_composite(cov, (pad, pad))
    # gold hairline frame
    ImageDraw.Draw(canvas).rectangle(
        [pad - 5, pad - 5, pad + cw + 4, pad + ch + 4],
        outline=(240, 196, 96, 235), width=3)
    canvas.save(path)
    return path


# ------------------------------------------------------------ scene builds
SHADOW_W = (0, 4, (0, 0, 0), 170)            # white text drop shadow
GLOW_G = (GOLD, 20, 130)                     # gold outer glow


def render_open(still):
    dest = os.path.join(SCENES, f"{TAG}_open_{int(D_OPEN*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    y_title, y_sub, y_tag = 760, 950, 1075

    title_clips, tw = letter_line(
        "NENO PUBLISHERS", "playfair", ("Bold",), 84, WHITE + (255,),
        spacing=16, shadow=SHADOW_W, glow=(GOLD, 9, 120), gold_grad=True,
        y=y_title, t0=0.5, step=0.06,
        rise=34, rise_dur=0.6, scene_dur=D_OPEN, fin=0.45,
        pulse=(3.1, 1.3))
    sub_clips, sw = letter_line(
        "Our Complete Book Collection", "playfair_i", ("Italic",), 46,
        WHITE + (250,), spacing=2, glow=(GOLD, 7, 80),
        shadow=(0, 3, (0, 0, 0), 160),
        y=y_sub, t0=2.3, step=0.045, rise=22, rise_dur=0.5,
        scene_dur=D_OPEN, fin=0.4)
    tag_clips, gw = letter_line(
        "DISCOVER. READ. GROW.", "montserrat", ("SemiBold", "Bold"), 26,
        (246, 218, 150, 255), spacing=12, shadow=(0, 2, (0, 0, 0), 170),
        y=y_tag, t0=4.2, step=0.025, rise=0, scene_dur=D_OPEN, fin=0.5,
        entrance="spread", scale_fn=lambda t: 1 + 0.05 * min(1.0, t / 3.0))

    base = ImageClip(np.array(Image.open(still))).with_duration(D_OPEN)
    comp = CompositeVideoClip(
        [base, particle_clip(D_OPEN, seed=11)] + title_clips + sub_clips
        + tag_clips, size=(W, H)).with_duration(D_OPEN)
    encode(comp, dest)
    comp.close()
    log(f"  scene opening -> {os.path.basename(dest)} "
        f"({len(title_clips)+len(sub_clips)+len(tag_clips)} letter clips)")
    return dest


def render_book(idx, bg_path, cover_path, n_books, title, author):
    dest = os.path.join(SCENES, f"{TAG}_book{idx:02d}_{int(D_BOOK*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    # living background: very slow zoom, centred
    def bg_sc(t):
        return 1 + 0.055 * min(1.0, t / D_BOOK)

    base = (ImageClip(np.array(Image.open(bg_path)))
            .with_duration(D_BOOK).resized(bg_sc)
            .with_position(lambda t: (int(-W * (bg_sc(t) - 1) / 2),
                                      int(-H * (bg_sc(t) - 1) / 2))))
    particles = particle_clip(D_BOOK, seed=idx * 13 + 5)

    im = Image.open(cover_path)
    w, h = im.size
    land_x, land_y = (W - w) // 2, int(LAND_CY - h / 2)
    ENTR = 1.4
    FLOAT = 16

    def breathe(t):
        if t <= ENTR:
            return 1.0
        return 1 + 0.007 * math.sin(2 * math.pi * (t - ENTR) / 9.0)

    if idx % 5 == 0:
        def ent(t):
            return 0.78 + 0.22 * ease_out(min(1.0, t / ENTR))

        def sc(t):
            return ent(t) * breathe(t)

        def pos(t, w=w, h=h):
            s = sc(t)
            fl = FLOAT * min(1.0, t / D_BOOK)
            return (int(W / 2 - w * s / 2), int(LAND_CY - h * s / 2 - fl))
        cover = (img_clip(cover_path).with_duration(D_BOOK)
                 .resized(sc).with_position(pos))
    else:
        from_right = idx % 2 == 1

        def pos(t, w=w, lx=land_x, ly=land_y, right=from_right):
            p = ease_out(min(1.0, t / ENTR))
            if right:
                x = lx + (W - lx) * (1 - p)
            else:
                x = lx - (lx + w) * (1 - p)
            fl = FLOAT * min(1.0, t / D_BOOK)
            s = breathe(t)
            px = x - (w * (s - 1)) / 2
            py = ly - (h * (s - 1)) / 2 - fl
            return (int(px), int(py))
        cover = (img_clip(cover_path).with_duration(D_BOOK)
                 .resized(breathe).with_position(pos))

    # ---- caption block: dark band + big title + bright gold author ----
    tf = None
    for size in (48, 44, 40):
        tf = mkfont("playfair", size, ("Bold",))
        if len(_wrap(title, tf, 930)) <= 2:
            break
    lines = _wrap(title, tf, 930)
    tsize = size
    af = mkfont("playfair_i", 32, ("Italic",))
    widths = [tf.getlength(l) for l in lines]
    aw = af.getlength(f"\u2014 {author}") if author else 0.0
    bw = min(1016, int(max(widths + [aw]) + 100))
    last_y = (AUTHOR_Y + 46) if author else (
        TITLE_Y1 + (len(lines) - 1) * 74 + 60)
    band_h = last_y + 18 - 1526
    band_path = _cache_path("band", title, author, tsize, bw, band_h)
    if not os.path.exists(band_path):
        band = Image.new("RGBA", (bw, band_h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        bd.rounded_rectangle([0, 0, bw - 1, band_h - 1], radius=22,
                             fill=(8, 6, 5, 145),
                             outline=(240, 196, 96, 160), width=2)
        band.save(band_path)
    band_layer = anim_text(band_path, D_BOOK, 0.5, 1526,
                           entrance="fade", fin=0.5)

    caption = []
    n_vis = 0
    t0 = 0.8
    for li, line in enumerate(lines):
        clips, _ = letter_line(
            line, "playfair", ("Bold",), tsize, WHITE + (255,), spacing=3,
            shadow=(0, 3, (0, 0, 0), 160), glow=(GOLD, 7, 70),
            y=TITLE_Y1 + li * 74, t0=t0 + n_vis * 0.03,
            step=0.03, rise=24, rise_dur=0.5, scene_dur=D_BOOK, fin=0.4)
        caption += clips
        n_vis += len(clips)
    if author:
        clips, _ = letter_line(
            f"\u2014 {author}", "playfair_i", ("Italic",), 32,
            (255, 209, 112, 255), spacing=2, glow=(GOLD, 7, 100),
            shadow=(0, 2, (0, 0, 0), 170), y=AUTHOR_Y,
            t0=t0 + n_vis * 0.03 + 0.35, step=0.028, rise=18,
            rise_dur=0.45, scene_dur=D_BOOK, fin=0.4)
        caption += clips

    comp = CompositeVideoClip([base, particles, cover, band_layer] + caption,
                              size=(W, H)).with_duration(D_BOOK)
    encode(comp, dest)
    comp.close()
    log(f"  scene book {idx}/{n_books} -> {os.path.basename(dest)} "
        f"({len(caption)} caption letters, band {bw}x{band_h})")
    return dest


def render_break(still):
    dest = os.path.join(SCENES, f"{TAG}_break_{int(D_BREAK*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    zoom = lambda t: 1 + 0.045 * min(1.0, t / D_BREAK)   # slow zoom in
    l1, w1 = letter_line(
        "More great reads from", "playfair", ("Bold",), 56, WHITE + (255,),
        spacing=2, shadow=SHADOW_W, glow=(GOLD, 8, 80), y=870, t0=0.35,
        step=0.04, rise=26, scene_dur=D_BREAK, fin=0.4, fout=0.7,
        scale_fn=zoom)
    l2, w2 = letter_line(
        "Neno Publishers", "playfair", ("Bold",), 60, WHITE + (255,),
        spacing=2, glow=(GOLD, 9, 110), shadow=(0, 3, (0, 0, 0), 150),
        gold_grad=True, y=975, t0=0.9, step=0.04, rise=26,
        scene_dur=D_BREAK, fin=0.4, fout=0.7, scale_fn=zoom)
    base = ImageClip(np.array(Image.open(still))).with_duration(D_BREAK)
    comp = CompositeVideoClip(
        [base, particle_clip(D_BREAK, seed=23)] + l1 + l2,
        size=(W, H)).with_duration(D_BREAK)
    encode(comp, dest)
    comp.close()
    log("  scene break ->", os.path.basename(dest))
    return dest


def render_close(still):
    dest = os.path.join(SCENES, f"{TAG}_close_{int(D_CLOSE*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    t1a, wa = letter_line(
        "Thank You for Reading", "playfair", ("Bold",), 74,
        WHITE + (255,), spacing=4, shadow=SHADOW_W, y=660, t0=0.4,
        step=0.05, rise=32, scene_dur=D_CLOSE, fin=0.45)
    t1b, wb = letter_line(
        "With Us", "playfair", ("Bold",), 74, WHITE + (255,), spacing=4,
        shadow=SHADOW_W, y=775, t0=1.3, step=0.05, rise=32,
        scene_dur=D_CLOSE, fin=0.45)
    t1_clips = t1a + t1b
    t2_clips, w2 = letter_line(
        "NENO PUBLISHERS", "playfair", ("Bold",), 62, WHITE + (255,),
        spacing=14, glow=(GOLD, 9, 120), shadow=(0, 3, (0, 0, 0), 150),
        gold_grad=True, y=905, t0=3.0, step=0.05, rise=26,
        scene_dur=D_CLOSE, fin=0.45, pulse=(4.9, 1.3))
    t3 = text_png("Building a Reading Culture", "playfair_i", ("Italic",),
                  34, WHITE + (245,), spacing=1, glow=(GOLD, 7, 80),
                  out=None)
    im3 = Image.open(t3)

    base = ImageClip(np.array(Image.open(still))).with_duration(D_CLOSE)
    gim = Image.open(glow_png()).convert("RGBA")
    glow_alpha = np.asarray(gim.getchannel("A"), dtype=np.float32) / 255.0

    def glow_mask(t, ga=glow_alpha):
        p = min(1.0, max(0.0, t / D_CLOSE))
        return ga * p
    glow = (ImageClip(np.array(gim.convert("RGB")))
            .with_mask(VideoClip(frame_function=glow_mask, is_mask=True)
                       .with_duration(D_CLOSE))
            .with_duration(D_CLOSE))
    t3_layer = anim_text(t3, D_CLOSE, 4.6, 1030, entrance="fade", fin=0.6,
                         scale_fn=lambda t: 1 + 0.05 * min(1.0, t / 4.0))
    black = (ColorClip(size=(W, H), color=(0, 0, 0))
             .with_mask(full_mask(W, H).with_duration(1.6)
                        .with_effects([FadeIn(1.6)]))
             .with_start(D_CLOSE - 1.6).with_duration(1.6))
    comp = CompositeVideoClip([base, glow, particle_clip(D_CLOSE, seed=31)]
                              + t1_clips + t2_clips
                              + [t3_layer, black],
                              size=(W, H)).with_duration(D_CLOSE)
    encode(comp, dest)
    comp.close()
    log(f"  scene closing -> {os.path.basename(dest)} "
        f"({len(t1_clips)+len(t2_clips)} letter clips)")
    return dest


# ------------------------------------------------------------- join/audio
def build_transitions(n_books, quick):
    T = [("fadewhite", 1.2)]                    # white bloom into book 1
    for k in range(1, n_books + 1):
        T.append(("fade", 1.2) if k <= 10 else ("wipeleft", 1.0))
        if (k % 20 == 0) or (quick and k == n_books):
            T.append(("fade", 1.2))             # break -> next
    return T


def ffmpeg_xfade(scene_files, transitions, dest):
    n = len(scene_files)
    durs, inputs = [], []
    for f in scene_files:
        d = probe_duration(f)
        if d <= 0:
            raise RuntimeError(f"bad scene duration: {f}")
        durs.append(d)
        inputs += ["-i", f]
    total = sum(durs) - sum(d for _, d in transitions)
    fc, prev, acc, sub = [], "[0:v]", 0.0, 0.0
    for k in range(1, n):
        acc += durs[k - 1]
        sub += transitions[k - 1][1]
        name, tdur = transitions[k - 1]
        out = f"[v{k}]" if k < n - 1 else "[vout]"
        fc.append(f"{prev}[{k}:v]xfade=transition={name}:duration={tdur}:"
                  f"offset={acc - sub:.3f}{out}")
        prev = out
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(fc), "-map", "[vout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
         "-pix_fmt", "yuv420p", dest])
    return total


def build_audio_track(total):
    """bg.mp3 looped to length, 70% with rise on opening/closing, 2s/3s fades."""
    dst = os.path.join(WORK, f"{TAG}_track_{total:.2f}.wav")
    if os.path.exists(dst):
        return dst
    src_len = probe_duration(MUSIC)
    if src_len <= 0:
        raise RuntimeError("cannot probe music")
    n = 1 if total <= src_len else max(
        1, math.ceil((total - 1) / (src_len - 1)))
    inputs = []
    for _ in range(n):
        inputs += ["-i", MUSIC]
    Tc = total - 8
    expr = ("0.7+0.15*("
            f"if(lt(t,1),t,if(lt(t,{D_OPEN:.1f}),1,if(lt(t,{D_OPEN+1:.1f}),"
            f"{D_OPEN+1:.1f}-t,0)))"
            f"+if(gt(t,{Tc:.3f}),if(lt(t,{Tc+1:.3f}),t-{Tc:.3f},1),0)"
            ")")
    fade = f"afade=t=in:st=0:d=2,afade=t=out:st={total - 3:.3f}:d=3"
    if n <= 1:
        fc = f"[0:a]volume='{expr}':eval=frame,{fade}[a]"
    else:
        segs, prev = [], "[0:a]"
        for i in range(1, n):
            segs.append(f"{prev}[{i}:a]acrossfade=d=1[a{i}]")
            prev = f"[a{i}]"
        # prev is an output label: filters follow it directly (no comma)
        segs.append(f"{prev}volume='{expr}':eval=frame,{fade}[a]")
        fc = ";".join(segs)
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", fc, "-map", "[a]",
         "-c:a", "pcm_s16le", "-ar", "44100", dst])
    return dst


def mux(final, silent, track):
    run([FFMPEG, "-y", "-loglevel", "error", "-i", silent, "-i", track,
         "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", "-shortest", final])


# ------------------------------------------------------------------- main
def main():
    quick = "--quick" in sys.argv
    for p in FONTS.values():
        if not os.path.exists(p):
            raise SystemExit(f"missing font: {p}")
    books = sorted(glob.glob(os.path.join(BOOKS_DIR, "*.*")))
    books = [b for b in books if b.lower().endswith((".jpg", ".jpeg", ".png"))]
    if quick:
        books = books[:2]
    if not books:
        raise SystemExit("no book covers found")
    if not os.path.exists(MUSIC):
        raise SystemExit("missing music")

    with open("assets/books.json", encoding="utf-8") as fh:
        meta = json.load(fh)
    by_file = {m["file"]: m for m in meta}

    n = len(books)
    transitions = build_transitions(n, quick)
    breaks = sum(1 for k in range(1, n + 1)
                 if k % 20 == 0 or (quick and k == n))
    total = (D_OPEN + n * D_BOOK + breaks * D_BREAK + D_CLOSE
             - sum(d for _, d in transitions))
    log(f"books={n} breaks={breaks} | open {D_OPEN}s book {D_BOOK}s "
        f"break {D_BREAK}s close {D_CLOSE}s @ {FPS}fps | "
        f"total {total:.2f}s ({int(total//60)}:{total%60:04.1f})")

    for d in (SCENES, STILLS, BGS, TEXTS):
        os.makedirs(d, exist_ok=True)

    log("building stills ...")
    open_still = solid_still("open")
    break_still = solid_still("break")
    close_still = solid_still("close")
    bgs, covers = [], []
    for i, cov in enumerate(books, 1):
        bgs.append(book_bg(i, cov))
        covers.append(cover_png(i, cov))

    log("rendering scenes ...")
    files = [render_open(open_still)]
    for i in range(1, n + 1):
        m = by_file.get(os.path.basename(books[i - 1]), {})
        files.append(render_book(i, bgs[i - 1], covers[i - 1], n,
                                 m.get("title", ""),
                                 m.get("author", "")))
        if (i % 20 == 0) or (quick and i == n):
            files.append(render_break(break_still))
    files.append(render_close(close_still))
    if len(files) != len(transitions) + 1:
        raise RuntimeError(f"scene/transition mismatch: "
                           f"{len(files)} vs {len(transitions)+1}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    silent = os.path.join(WORK, f"{TAG}_silent.mp4")
    if os.path.exists(silent) and abs(probe_duration(silent) - total) < 0.5:
        log("join cached ->", silent)
    else:
        log("joining scenes ...")
        got = ffmpeg_xfade(files, transitions, silent)
        if abs(got - total) > 0.5:
            log(f"WARNING: joined {got:.2f} != expected {total:.2f}")

    log("building audio track ...")
    track = build_audio_track(total)
    log("muxing final file ...")
    mux(OUT, silent, track)
    log(f"done -> {os.path.abspath(OUT)}  "
        f"({os.path.getsize(OUT)/1e6:.1f} MB, {total:.1f}s)")


if __name__ == "__main__":
    main()
