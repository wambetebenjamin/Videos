#!/usr/bin/env python3
"""Neno Publishers — vertical reel r6 (product-design restyle).

User direction for r6:
  * text style for intros/outros/lower-thirds taken from the FSY Super Store
    poster: geometric sans (Poppins) — bold two-tone headline + medium subline
  * book presentation = the poster's product design: light studio with soft
    spotlights, products standing on cool-white stepped podium blocks
  * NO more one-book slideshow; books shown in grouped showcase scenes
  * covers stay completely raw (contain-fit + soft shadow only); backgrounds
    may be restyled per the product-design inspiration
  * reel aspect 1080x1920, contact baked at the bottom of every frame

Structure: intro 7s -> 4 showcase scenes x 14s (5 books each, all 20)
-> outro 9s, 1.0s cross-dissolves. Total 67.0s @ 25fps.
Music: bg.mp3 looped, 70% with open/close rise, 2s in / 3s out.
"""
import glob
import hashlib
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from moviepy import ColorClip, CompositeVideoClip, ImageClip, VideoClip
from moviepy.video.fx import FadeIn, FadeOut

# --------------------------------------------------------------- constants
W, H, FPS = 1080, 1920, 25
D_OPEN, D_SCENE, D_CLOSE = 7.0, 14.0, 9.0
BOOKS_DIR = "assets/books"
MUSIC = "assets/music/bg.mp3"
OUT = "output/neno_publishers_portfolio.mp4"
WORK = os.path.join("output", "_work")
SCENES = os.path.join(WORK, "scenes")
STILLS = os.path.join(WORK, "stills")
TEXTS = os.path.join(WORK, "texts")
TAG = "r6"

GOLD = (238, 190, 84)
WHITE = (255, 255, 255)
INK = (36, 29, 22)                     # headline dark warm
CREAM_TOP, CREAM_BOT = (252, 249, 243), (237, 228, 213)
BAR_FILL = (30, 24, 19)                # contact / lower-third bar
BAR_GOLD = (243, 210, 140)
RULE_GOLD = (196, 156, 72)
CONTACT = "Contact us at 0748 227 571  \u00b7  www.nenopublishers.co.ke"

# showcase podium layout: (cx, top_y, w, floor_y)
PODIUM = [
    (540, 840, 470, 1500),             # hero
    (262, 1010, 340, 1500),            # mid left
    (818, 1010, 340, 1500),            # mid right
    (140, 1165, 300, 1500),            # low left (slight bleed, FSY-style)
    (940, 1165, 300, 1500),            # low right
]
BOOK_SIZE = [(400, 470), (290, 375), (290, 375), (250, 315), (250, 315)]

# intro/outro mini row: (cx, top_y, w, floor) + book (maxw, maxh)
ROW = [
    (115, 1310, 190, 1500), (330, 1270, 190, 1500), (540, 1230, 190, 1500),
    (750, 1270, 190, 1500), (965, 1310, 190, 1500),
]
ROW_BOOK = [(155, 200), (155, 230), (155, 250), (155, 230), (155, 200)]

FONTS = {
    "poppins": "assets/fonts/Poppins-SemiBold.ttf",
    "poppins_xb": "assets/fonts/Poppins-ExtraBold.ttf",
    "poppins_b": "assets/fonts/Poppins-Bold.ttf",
    "poppins_m": "assets/fonts/Poppins-Medium.ttf",
    "poppins_r": "assets/fonts/Poppins-Regular.ttf",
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


def gold_apply(im, gold_grad):
    """gold_grad may be True (default warm) or (top, bot) colour pair."""
    if not gold_grad:
        return im
    if isinstance(gold_grad, (tuple, list)) and len(gold_grad) == 2:
        return gold_gradient(im, tuple(gold_grad[0]), tuple(gold_grad[1]))
    return gold_gradient(im)


def particle_clip(dur, seed=7, n=22, color=(255, 206, 130)):
    """Drifting warm bokeh motes — keeps every scene alive."""
    rng = np.random.RandomState(seed)
    dots = [dict(x0=rng.uniform(0, W), y0=rng.uniform(0, H + 120),
                 r=rng.uniform(2.5, 7.5), spd=rng.uniform(7, 24),
                 per=rng.uniform(4.5, 10.0), ph=rng.uniform(0, 6.28),
                 a=int(rng.uniform(26, 80))) for _ in range(n)]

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
    return (ColorClip(size=(W, H), color=color)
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
    im = gold_apply(im, gold_grad)
    # glyph-only alpha: shadow hugs the glyph, not the glow haze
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
    """One anim clip per visible letter, staggered t0 + i*step."""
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
    mask = ImageClip(np.array(im.getchannel("A"), dtype=np.float32) / 255.0,
                     is_mask=True)
    return rgb.with_mask(mask)


def full_mask(w, h):
    return ImageClip(np.ones((h, w), np.float32), is_mask=True)


def anim_text(path, scene_dur, t_in, y, entrance="fade", fin=0.6, fout=None,
              rise=140, rise_dur=1.0, wipe=0.5, x=None, scale_fn=None,
              pulse=None, compress=0.55):
    """Timed layer. Fades run on the MASK; float/scale run on local time."""
    im = Image.open(path)
    w, h = im.size
    x0 = (W - w) // 2 if x is None else x
    y0 = y
    dur = scene_dur - t_in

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
def studio_base():
    """Zoomable studio: cream gradient, glowing arches, soft spotlights."""
    path = os.path.join(STILLS, f"{TAG}_studio_base.png")
    if os.path.exists(path):
        return path
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        p = y / (H - 1)
        c = tuple(int(CREAM_TOP[i] + (CREAM_BOT[i] - CREAM_TOP[i]) * p)
                  for i in range(3))
        d.line([(0, y), (W, y)], fill=c)

    # two tall glowing arches (FSY poster motif, warmed up)
    arches = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arches)
    for ax in (175, 905):
        ad.rounded_rectangle([ax - 130, 150, ax + 130, 1460], radius=130,
                             fill=(255, 255, 252, 95))
    arches = arches.filter(ImageFilter.GaussianBlur(26))
    img = Image.alpha_composite(img.convert("RGBA"), arches)

    # spotlight cones from the top
    beams = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beams)
    for bx, spread in ((300, 260), (540, 330), (790, 260)):
        bd.polygon([(bx - 46, -20), (bx + 46, -20),
                    (bx + spread, 1520), (bx - spread, 1520)],
                   fill=(255, 255, 250, 46))
    beams = beams.filter(ImageFilter.GaussianBlur(38))
    img = Image.alpha_composite(img, beams)

    # warm center glow behind the podiums
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse([90, 640, 990, 1520], fill=52)
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    img = Image.composite(Image.new("RGB", (W, H), (255, 250, 240)),
                          img.convert("RGB"), glow).convert("RGBA")
    img.convert("RGB").save(path)
    return path


def studio_chrome():
    """Static top layer: wordmark + gold rule + dark contact bar."""
    path = os.path.join(STILLS, f"{TAG}_studio_chrome.png")
    if os.path.exists(path):
        return path
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # wordmark (FSY logo slot)
    fw = mkfont("poppins", 34, ("SemiBold",))
    wm = "NENO PUBLISHERS"
    wpx = sum(fw.getlength(c) for c in wm) + 11 * (len(wm) - 1)
    x = (W - wpx) / 2
    for c in wm:
        if c != " ":
            d.text((x, 58), c, font=fw, fill=(54, 42, 32, 255))
        x += fw.getlength(c) + 11
    d.line([(W / 2 - 110, 122), (W / 2 + 110, 122)],
           fill=RULE_GOLD + (255,), width=2)
    d.ellipse([W / 2 - 5, 117, W / 2 + 5, 127], fill=RULE_GOLD + (255,))

    # contact bar (rounded top, bottom bleeds off-frame)
    d.rounded_rectangle([0, 1790, W, H + 60], radius=44,
                        fill=BAR_FILL + (255,))
    d.line([(44, 1792), (W - 44, 1792)], fill=RULE_GOLD + (200,), width=2)
    fc = mkfont("poppins_m", 30, ("Medium",))
    cpx = d.textlength(CONTACT, font=fc)
    d.text(((W - cpx) / 2, 1846), CONTACT, font=fc,
           fill=BAR_GOLD + (255,))
    im.save(path)
    return path


def block_png(cx, top_y, w, floor_y):
    """Cool-white podium block (front + slanted top + side), full frame."""
    out = _cache_path("block", cx, top_y, w, floor_y)
    if os.path.exists(out):
        return out
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, x1 = cx - w // 2, cx + w // 2
    depth = 26
    # front face
    d.rectangle([x0, top_y, x1, floor_y], fill=(243, 246, 251, 255))
    # right side
    d.polygon([(x1, top_y), (x1 + depth, top_y - depth),
               (x1 + depth, floor_y - depth), (x1, floor_y)],
              fill=(224, 229, 239, 255))
    # top face
    d.polygon([(x0, top_y), (x1, top_y), (x1 + depth, top_y - depth),
               (x0 + depth, top_y - depth)], fill=(252, 253, 255, 255))
    # outlines
    d.rectangle([x0, top_y, x1, floor_y], outline=(206, 213, 224, 255),
                width=2)
    d.line([(x0, top_y), (x1, top_y), (x1 + depth, top_y - depth),
            (x0 + depth, top_y - depth), (x0, top_y)],
           fill=(214, 220, 231, 255), width=2)
    im.save(out)
    return out


def book_raw(cover_path, maxw, maxh):
    """Raw cover (contain-fit, NO enhancement) + soft contact shadow."""
    out = _cache_path("bkraw", os.path.basename(cover_path), maxw, maxh)
    if os.path.exists(out):
        return out
    cov = ImageOps.contain(Image.open(cover_path).convert("RGBA"),
                           (maxw, maxh), Image.LANCZOS)
    canvas = Image.new("RGBA", (cov.width, cov.height + 36), (0, 0, 0, 0))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse([4, cov.height - 6, cov.width - 4, cov.height + 30],
               fill=(96, 100, 116, 105))
    sh = sh.filter(ImageFilter.GaussianBlur(13))
    canvas.alpha_composite(sh)
    canvas.alpha_composite(cov, (0, 0))
    canvas.save(out)
    return out


def lower_third_strip():
    path = os.path.join(TEXTS, f"{TAG}_lthird.png")
    if os.path.exists(path):
        return path
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([56, 1552, 1024, 1748], radius=26,
                        fill=BAR_FILL + (242,))
    d.rounded_rectangle([56, 1552, 1024, 1748], radius=26,
                        outline=RULE_GOLD + (210,), width=2)
    im.save(path)
    return path


# ------------------------------------------------------------ scene builds
def _zoom(dur, amount=0.045):
    def bg_sc(t):
        return 1 + amount * min(1.0, t / dur)

    def pos(t):
        s = bg_sc(t)
        return (int(-W * (s - 1) / 2), int(-H * (s - 1) / 2))
    return bg_sc, pos


def _row_books(covers, dur, t_block0=0.55, t_book0=0.9):
    """Blocks + books for intro/outro bottom row. Returns clip list."""
    clips = []
    for i, ((cx, top_y, w, floor), (mw, mh)) in enumerate(zip(ROW, ROW_BOOK)):
        tb = t_block0 + i * 0.14
        bp = block_png(cx, top_y, w, floor)
        clips.append(anim_text(bp, dur, tb, 0, entrance="float", rise=70,
                               rise_dur=0.7, fin=0.45))
        bk = book_raw(covers[i], mw, mh)
        bw, bh = Image.open(bk).size
        pop = (lambda t: 0.84 + 0.16 * ease_out_back(
            min(1.0, max(0.0, t / 0.55))))
        clips.append(anim_text(
            bk, dur, t_book0 + i * 0.16,
            top_y + 10 - bh, x=cx - bw // 2, entrance="float", rise=34,
            rise_dur=0.55, fin=0.4, scale_fn=pop))
    return clips


def render_intro(books5):
    dest = os.path.join(SCENES, f"{TAG}_intro_{int(D_OPEN*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    l1, _ = letter_line(
        "Discover Your", "poppins_xb", (), 96, INK + (255,), spacing=3,
        shadow=(0, 4, (150, 128, 104), 140), y=600, t0=0.5, step=0.055,
        rise=34, rise_dur=0.6, scene_dur=D_OPEN, fin=0.45)
    l2, _ = letter_line(
        "Next Great Read", "poppins_xb", (), 96, WHITE + (255,), spacing=3,
        shadow=(0, 4, (150, 128, 104), 160), gold_grad=((226, 176, 66),
                                                        (156, 106, 20)),
        y=720, t0=1.5, step=0.055, rise=34, rise_dur=0.6,
        scene_dur=D_OPEN, fin=0.45, pulse=(4.6, 1.6))
    sub, _ = letter_line(
        "Better books for the life you're building.", "poppins_m", (), 40,
        (96, 79, 64, 255), spacing=1, y=870, t0=3.2, step=0.03,
        rise=22, rise_dur=0.5, scene_dur=D_OPEN, fin=0.4)

    bg_sc, bg_pos = _zoom(D_OPEN)
    base = (ImageClip(np.array(Image.open(studio_base())))
            .with_duration(D_OPEN).resized(bg_sc).with_position(bg_pos))
    chrome = ImageClip(np.array(Image.open(studio_chrome())
                                .convert("RGB"))).with_duration(D_OPEN)
    chrome = chrome.with_mask(ImageClip(
        np.array(Image.open(studio_chrome()).getchannel("A"),
                 dtype=np.float32) / 255.0, is_mask=True)).with_duration(D_OPEN)
    bokeh = particle_clip(D_OPEN, seed=11)
    row = _row_books(books5, D_OPEN)

    comp = CompositeVideoClip([base, chrome, bokeh] + l1 + l2 + sub + row,
                              size=(W, H)).with_duration(D_OPEN)
    encode(comp, dest)
    comp.close()
    log(f"  scene intro -> {os.path.basename(dest)} "
        f"({len(l1)+len(l2)+len(sub)+len(row)} clips)")
    return dest


def render_showcase(gidx, entries):
    """entries: [(cover_path, title, author), ...] exactly 5."""
    dest = os.path.join(SCENES, f"{TAG}_show{gidx}_{int(D_SCENE*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    t_block = [0.5, 0.85, 1.05, 1.35, 1.55]
    layers = []
    for i, ((cx, top_y, w, floor), (mw, mh)) in enumerate(
            zip(PODIUM, BOOK_SIZE)):
        bp = block_png(cx, top_y, w, floor)
        layers.append(anim_text(bp, D_SCENE, t_block[i], 0,
                                entrance="float", rise=70, rise_dur=0.75,
                                fin=0.5))
        cover = entries[i][0]
        bk = book_raw(cover, mw, mh)
        bw, bh = Image.open(bk).size
        pop = (lambda t: 0.84 + 0.16 * ease_out_back(
            min(1.0, max(0.0, t / 0.55))))
        layers.append(anim_text(
            bk, D_SCENE, t_block[i] + 0.3, top_y + 10 - bh, x=cx - bw // 2,
            entrance="float", rise=36, rise_dur=0.6, fin=0.45,
            scale_fn=pop))

    # lower third: strip once, then each book's title/author in turn
    strip = anim_text(lower_third_strip(), D_SCENE, 0.6, 0,
                      entrance="float", rise=44, rise_dur=0.6, fin=0.5,
                      fout=0.5)
    texts = []
    for i, (_, title, author) in enumerate(entries):
        t_i = 1.1 + i * 2.5
        t_end = t_i + 2.65        # letters die right after the strip swaps
        fout = 0.4
        tf = None
        for size in (42, 38, 34):
            tf = mkfont("poppins_xb", size, ())
            if len(_wrap(title, tf, 860)) <= 2:
                break
        lines = _wrap(title, tf, 860)
        n_vis = 0
        # long titles must finish rising inside the 2.5s window
        t_step = min(0.024, 1.35 / max(1, len(title)))
        y0 = 1574 if len(lines) > 1 or author else 1610
        if len(lines) == 1 and author:
            y0 = 1596
        for li, line in enumerate(lines):
            clips, _ = letter_line(
                line, "poppins_xb", (), size, WHITE + (255,), spacing=2,
                shadow=(0, 2, (0, 0, 0), 150), y=y0 + li * 52,
                t0=t_i + n_vis * t_step, step=t_step, rise=18, rise_dur=0.4,
                scene_dur=t_end, fin=0.35, fout=fout)
            texts += clips
            n_vis += len(clips)
        if author:
            asize = 30
            af = mkfont("poppins", asize, ("SemiBold",))
            while af.getlength(author) > 870 and asize > 24:
                asize -= 2
                af = mkfont("poppins", asize, ("SemiBold",))
            ay = y0 + len(lines) * 52 + 8
            a_step = min(0.02, 0.4 / max(1, len(author) + 2))
            clips, _ = letter_line(
                "\u2014 " + author, "poppins", ("SemiBold",), asize,
                (243, 204, 128, 255), spacing=1, shadow=(0, 2, (0, 0, 0), 170),
                y=ay, t0=t_i + 1.6, step=a_step, rise=16,
                rise_dur=0.4, scene_dur=t_end, fin=0.35, fout=fout)
            texts += clips

    bg_sc, bg_pos = _zoom(D_SCENE)
    base = (ImageClip(np.array(Image.open(studio_base())))
            .with_duration(D_SCENE).resized(bg_sc).with_position(bg_pos))
    ch_img = Image.open(studio_chrome())
    chrome = (ImageClip(np.array(ch_img.convert("RGB")))
              .with_mask(ImageClip(np.array(ch_img.getchannel("A"),
                                            dtype=np.float32) / 255.0,
                                   is_mask=True))
              .with_duration(D_SCENE))
    bokeh = particle_clip(D_SCENE, seed=40 + gidx)

    comp = CompositeVideoClip([base, chrome, bokeh] + layers + [strip] + texts,
                              size=(W, H)).with_duration(D_SCENE)
    encode(comp, dest)
    comp.close()
    log(f"  scene showcase {gidx} -> {os.path.basename(dest)} "
        f"({len(layers)} block/book clips, {len(texts)} text clips)")
    return dest


def render_outro(books5):
    dest = os.path.join(SCENES, f"{TAG}_outro_{int(D_CLOSE*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    l1, _ = letter_line(
        "Thank You", "poppins_xb", (), 96, INK + (255,), spacing=3,
        shadow=(0, 4, (150, 128, 104), 140), y=600, t0=0.4, step=0.06,
        rise=34, rise_dur=0.6, scene_dur=D_CLOSE, fin=0.45)
    l2, _ = letter_line(
        "for Reading", "poppins_xb", (), 96, WHITE + (255,), spacing=3,
        shadow=(0, 4, (150, 128, 104), 160), gold_grad=((226, 176, 66),
                                                        (156, 106, 20)),
        y=720, t0=1.3, step=0.06, rise=34, rise_dur=0.6,
        scene_dur=D_CLOSE, fin=0.45, pulse=(4.4, 1.6))
    sub, _ = letter_line(
        "Twenty titles. One collection.", "poppins_m", (), 40,
        (96, 79, 64, 255), spacing=1, y=870, t0=3.0, step=0.032,
        rise=22, rise_dur=0.5, scene_dur=D_CLOSE, fin=0.4)

    bg_sc, bg_pos = _zoom(D_CLOSE)
    base = (ImageClip(np.array(Image.open(studio_base())))
            .with_duration(D_CLOSE).resized(bg_sc).with_position(bg_pos))
    ch_img = Image.open(studio_chrome())
    chrome = (ImageClip(np.array(ch_img.convert("RGB")))
              .with_mask(ImageClip(np.array(ch_img.getchannel("A"),
                                            dtype=np.float32) / 255.0,
                                   is_mask=True))
              .with_duration(D_CLOSE))
    bokeh = particle_clip(D_CLOSE, seed=31)
    row = _row_books(books5, D_CLOSE)
    black = (ColorClip(size=(W, H), color=(0, 0, 0))
             .with_mask(full_mask(W, H).with_duration(1.5)
                        .with_effects([FadeIn(1.5)]))
             .with_start(D_CLOSE - 1.5).with_duration(1.5))

    comp = CompositeVideoClip([base, chrome, bokeh] + l1 + l2 + sub + row
                              + [black],
                              size=(W, H)).with_duration(D_CLOSE)
    encode(comp, dest)
    comp.close()
    log(f"  scene outro -> {os.path.basename(dest)} "
        f"({len(l1)+len(l2)+len(sub)+len(row)} clips)")
    return dest


# ------------------------------------------------------------- join/audio
def build_transitions(n_scenes):
    return [("fade", 1.0)] * (n_scenes - 1)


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
    if not books:
        raise SystemExit("no book covers found")
    if not os.path.exists(MUSIC):
        raise SystemExit("missing music")

    with open("assets/books.json", encoding="utf-8") as fh:
        meta = json.load(fh)
    by_file = {m["file"]: m for m in meta}

    groups = [books[i:i + 5] for i in range(0, len(books), 5)]
    if quick:
        groups = groups[:1]
    entries_groups = []
    for g in groups:
        ent = []
        for cov in g:
            m = by_file.get(os.path.basename(cov), {})
            ent.append((cov, m.get("title", ""), m.get("author", "")))
        entries_groups.append(ent)

    n_scenes = 1 + len(entries_groups) + 1
    transitions = build_transitions(n_scenes)
    total = (D_OPEN + len(entries_groups) * D_SCENE + D_CLOSE
             - sum(d for _, d in transitions))
    log(f"showcases={len(entries_groups)} books={sum(len(g) for g in groups)} "
        f"| intro {D_OPEN}s scene {D_SCENE}s outro {D_CLOSE}s @ {FPS}fps | "
        f"total {total:.2f}s ({int(total//60)}:{total%60:04.1f})")

    for d in (SCENES, STILLS, TEXTS):
        os.makedirs(d, exist_ok=True)

    log("building studio ...")
    studio_base()
    studio_chrome()
    lower_third_strip()
    # warm-up block + book caches used by every scene
    for (cx, ty, w, fl) in PODIUM:
        block_png(cx, ty, w, fl)
    for (cx, ty, w, fl) in ROW:
        block_png(cx, ty, w, fl)
    for g in entries_groups:
        for i, ((mw, mh), (cov, _, _)) in enumerate(zip(
                BOOK_SIZE if len(g) == 5 else ROW_BOOK, g)):
            book_raw(cov, mw, mh)

    log("rendering scenes ...")
    intro_row = [book_raw(c, mw, mh)
                 for c, (mw, mh) in zip([e[0] for e in entries_groups[0]],
                                        ROW_BOOK)]
    outro_group = entries_groups[-1]
    outro_row = [book_raw(c, mw, mh)
                 for c, (mw, mh) in zip([e[0] for e in outro_group],
                                        ROW_BOOK)]
    files = [render_intro(intro_row)]
    for gi, ent in enumerate(entries_groups, 1):
        files.append(render_showcase(gi, ent))
    files.append(render_outro(outro_row))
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
