#!/usr/bin/env python3
"""Neno Publishers product show (r8).

Replicates the five Drive reference templates:
  ref1 -> filmstrip showcase: left thumb column + white outline on the
          active item, hero product on a themed studio backdrop
          (orange / navy / white-green / light themes, as in ref1)
  ref2 -> bold announcement: dim full-bleed product pile + heavy headline
          + rounded info pills (as in the NANA TOKO announcement)
  ref3 -> magazine page scroll: center column of editorial pages drifting
          up over a dark stage
  ref4 -> dark rapid-cut montage: hard cuts between beats, triple-flash
          recall ending
  ref5 -> warm bookstore outro: serif brand line over a cozy store aisle

r8: photographic backgrounds (no solid colors), larger type (footer
biggest), livelier pacing/music (Kevin MacLeod "The Hustle" CC-BY),
ref2-style mid announcement between books and scroll.

Standing rules: no cards, no gold, no dashes, no rules / diamond shapes /
decorative lines, contact baked into every frame, books raw (contain-fit +
neutral shadow only), 1080x1920, 5-7 minutes.
"""

import glob
import hashlib
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from moviepy import ColorClip, CompositeVideoClip, ImageClip
from moviepy.video.fx import FadeIn, FadeOut

# ------------------------------------------------------------------ config
W, H, FPS = 1080, 1920, 25
D_INTRO, D_BOOK, D_MID, D_SCROLL, D_MONT, D_OUTRO = 14.0, 12.0, 14.0, 24.0, 22.0, 20.0
PAGE_W, PAGE_H = 680, 520
XFADE = 0.8

BOOKS_DIR = "assets/books"
MUSIC = "assets/music/hustle.mp3"
BOOKSTORE = "assets/bg_bookstore.png"
OUT = "output/neno_publishers_portfolio.mp4"
WORK = os.path.join("output", "_work")
SCENES = os.path.join(WORK, "scenes")
STILLS = os.path.join(WORK, "stills")
TEXTS = os.path.join(WORK, "texts")
TAG = "r8"

CONTACT = "Contact us at 0748 227 571  \u00b7  www.nenopublishers.co.ke"
WHITE = (255, 255, 255)
INK = (43, 37, 31)
SUB_DARK = (236, 236, 236)
SUB_LIGHT = (100, 94, 88)

THEMES = [
    dict(name="orange", top=(243, 181, 101), bot=(212, 138, 52),
         dark=True, slab=None, bg="assets/bg/orange.jpg"),
    dict(name="navy", top=(46, 66, 116), bot=(24, 38, 78),
         dark=True, slab=None, bg="assets/bg/navy.jpg"),
    dict(name="whitegreen", top=(243, 241, 235), bot=(223, 221, 213),
         dark=False, slab=(36, 95, 62), bg="assets/bg/white.jpg"),
    dict(name="light", top=(235, 234, 238), bot=(213, 211, 215),
         dark=False, slab=None, bg="assets/bg/light.jpg"),
]

FONTS = {
    "poppins": "assets/fonts/Poppins-SemiBold.ttf",
    "poppins_xb": "assets/fonts/Poppins-ExtraBold.ttf",
    "poppins_b": "assets/fonts/Poppins-Bold.ttf",
    "poppins_m": "assets/fonts/Poppins-Medium.ttf",
    "poppins_r": "assets/fonts/Poppins-Regular.ttf",
    "playfair": "assets/fonts/PlayfairDisplay.ttf",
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


def _still_path(prefix, *parts):
    key = "|".join(str(p) for p in parts)
    h = hashlib.md5(key.encode()).hexdigest()[:16]
    return os.path.join(STILLS, f"{TAG}_{prefix}_{h}.png")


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


# ------------------------------------------------------------- text assets
def text_png(text, fkey, size, color, styles=("Regular",), max_w=None,
             line_gap=0.16, spacing=0, shadow=None, align="center"):
    """Multi-line text block PNG. shadow=(dx,dy,rgb,alpha). Returns path."""
    path = _cache_path("txt", text, fkey, size, color, styles, max_w,
                       line_gap, spacing, shadow, align)
    if os.path.exists(path):
        im = Image.open(path)
        return path, im.width, im.height
    f = mkfont(fkey, size, styles)
    lines = [text] if not max_w else _wrap(text, f, max_w)
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * (1 + line_gap))
    widths = []
    for ln in lines:
        w = f.getlength(ln) + spacing * max(0, len(ln) - 1)
        widths.append(int(w))
    pad = 14
    dx = dy = 0
    scol = (0, 0, 0)
    salpha = 0
    if shadow:
        dx, dy, scol, salpha = shadow
    cw = max(widths) + 2 * pad + abs(dx)
    ch = lh * len(lines) + 2 * pad + abs(dy)
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    def draw_line(d, ln, x, y, fill):
        if spacing:
            cx = x
            for ch_ in ln:
                d.text((cx, y), ch_, font=f, fill=fill)
                cx += f.getlength(ch_) + spacing
        else:
            d.text((x, y), ln, font=f, fill=fill)

    if salpha:
        sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        for i, ln in enumerate(lines):
            x = pad + (max(widths) - widths[i]) // 2 if align == "center" \
                else pad
            draw_line(ds, ln, x, pad + i * lh,
                      scol + (salpha,))
        im.alpha_composite(sh, (dx, dy))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        x = pad + (max(widths) - widths[i]) // 2 if align == "center" else pad
        draw_line(d, ln, x, pad + i * lh,
                  color + (255,) if len(color) == 3 else color)
    im.save(path)
    return path, im.width, im.height


def pill_png(text, fill, tcol, size=34, fkey="poppins"):
    path = _cache_path("pill", text, fill, tcol, size, fkey)
    if os.path.exists(path):
        im = Image.open(path)
        return path, im.width, im.height
    f = mkfont(fkey, size, ("SemiBold",))
    tw = int(f.getlength(text))
    h = int(size * 1.75)
    pad_x = int(size * 1.1)
    im = Image.new("RGBA", (tw + 2 * pad_x + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([4, 4, im.width - 5, im.height - 5],
                        radius=(h + 8) // 2, fill=fill + (255,))
    asc, desc = f.getmetrics()
    ty = 4 + (h - (asc + desc)) // 2
    d.text(((im.width - tw) / 2, ty), text, font=f, fill=tcol + (255,))
    im.save(path)
    return path, im.width, im.height


def chrome_png(light_bg, top=True):
    """Wordmark + contact, no rules / diamonds / bars."""
    path = _still_path("chrome", light_bg, top)
    if os.path.exists(path):
        return path
    color = INK if light_bg else WHITE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if top:
        wp, _, wh = text_png("NENO PUBLISHERS", "poppins", 38, color,
                             styles=("SemiBold",), spacing=14,
                             shadow=None if light_bg else (0, 2, (0, 0, 0),
                                                           95))
        wimg = Image.open(wp)
        im.alpha_composite(wimg, ((W - wimg.width) // 2, 52))
    csize = 46
    while csize > 24:
        cp, cwid, chh = text_png(CONTACT, "poppins_m", csize, color,
                                 shadow=None if light_bg else
                                 (0, 2, (0, 0, 0), 110))
        if cwid <= 1030:
            break
        csize -= 2
    cimg = Image.open(cp)
    im.alpha_composite(cimg, ((W - cimg.width) // 2, H - 104 - chh // 2))
    im.save(path)
    return path


# ----------------------------------------------------------- scene assets
def studio_bg(theme):
    key = theme["name"]
    out = _still_path("bg", key, theme["top"], theme["bot"],
                      theme["slab"])
    if os.path.exists(out):
        return out
    # photographic backdrop (r8): never a solid/gradient fill
    im = Image.open(theme["bg"]).convert("RGB").resize((W, H), Image.LANCZOS)
    if theme["slab"]:
        # thick rounded shelf slab behind the hero (ref1 green beam)
        ds = ImageDraw.Draw(im)
        ds.rounded_rectangle([250, 1148, 1050, 1338], radius=52,
                             fill=theme["slab"])
        ds.rounded_rectangle([250, 1148, 1050, 1196], radius=40,
                             fill=tuple(min(255, c + 16)
                                        for c in theme["slab"]))
    im.save(out)
    return out


def contain(cover, bw, bh):
    c = Image.open(cover).convert("RGB")
    r = min(bw / c.width, bh / c.height)
    return c.resize((max(1, int(c.width * r)), max(1, int(c.height * r))),
                    Image.LANCZOS)


def filmstrip_png(covers, active):
    out = _still_path("strip", *covers, active)
    if os.path.exists(out):
        return out
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x, tw, th, y0, gap = 44, 158, 280, 170, 36
    for i, cov in enumerate(covers):
        y = y0 + i * (th + gap)
        act = (i == active)
        s = 1.08 if act else 1.0
        w, h = int(tw * s), int(th * s)
        tx, ty = int(x - (w - tw) / 2), int(y - (th and (h - th) / 2))
        d.rounded_rectangle([tx, ty, tx + w, ty + h], radius=10,
                            fill=(252, 252, 252, 255))
        cc = contain(cov, w - 10, h - 10)
        im.paste(cc, (tx + (w - cc.width) // 2, ty + (h - cc.height) // 2))
        if act:
            d.rounded_rectangle([tx - 4, ty - 4, tx + w + 4, ty + h + 4],
                                radius=14, outline=(255, 255, 255, 255),
                                width=6)
    out_im = im
    out_im.save(out)
    return out


def hero_png(cover):
    out = _still_path("hero", os.path.basename(cover))
    if os.path.exists(out):
        return out
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cc = contain(cover, 760, 900)
    cx, cy = 650, 830
    bx, by = cx - cc.width // 2, cy - cc.height // 2
    bot = by + cc.height
    # neutral soft shadow (no halo, no glow)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sh)
    rw, rh = int(cc.width * 0.54), 30
    ds.ellipse([cx - rw, bot + 2 - rh, cx + rw, bot + 2 + rh],
               fill=(18, 14, 10, 105))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    im.alpha_composite(sh)
    im.paste(cc, (bx, by))
    im.save(out)
    return out


def pile_png(covers):
    out = _still_path("pile", len(covers))
    if os.path.exists(out):
        return out
    rng = np.random.default_rng(11)
    im = Image.new("RGB", (W, H), (18, 16, 14))
    cols, rows = 4, 5
    for i, cov in enumerate(covers[:20]):
        r_, c_ = divmod(i, cols)
        tw, th = 340, 480
        x = int(-70 + c_ * 300 + rng.integers(-26, 26))
        y = int(-120 + r_ * 430 + rng.integers(-30, 30))
        cc = contain(cov, tw, th)
        ang = float(rng.uniform(-5, 5))
        rot = cc.rotate(ang, expand=True, fillcolor=(18, 16, 14))
        im.paste(rot, (x, y))
    dim = Image.new("RGBA", (W, H), (8, 7, 6, 165))
    im = im.convert("RGBA")
    im.alpha_composite(dim)
    # extra bottom shade for headline zone
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([0, 560, W, 1180], fill=(8, 7, 6, 70))
    im.convert("RGB").save(out)
    return out


_DESC = None


def desc_for(cov):
    global _DESC
    if _DESC is None:
        with open("assets/books.json", encoding="utf-8") as fh:
            _DESC = {m["file"]: m.get("description", "")
                     for m in json.load(fh)}
    return _DESC.get(os.path.basename(cov), "")


def page_png(entry):
    cov, title, author = entry
    desc = desc_for(cov)
    out = _still_path("page", os.path.basename(cov), title[:40])
    if os.path.exists(out):
        return out
    pw, ph = PAGE_W, PAGE_H
    im = Image.new("RGBA", (pw, ph), (252, 251, 249, 255))
    d = ImageDraw.Draw(im)
    cc = contain(cov, 320, 444)
    im.paste(cc, (24, (ph - cc.height) // 2))
    x0 = 24 + 320 + 26
    wt = pw - x0 - 24
    ft = mkfont("poppins_b", 32)
    lines = _wrap(title, ft, wt)[:3]
    d.text((x0, 34), "NENO PUBLISHERS", font=mkfont("poppins", 18),
           fill=(36, 95, 62, 255))
    y = 76
    for ln in lines:
        d.text((x0, y), ln, font=ft, fill=(43, 37, 31, 255))
        y += 44
    if author:
        d.text((x0, y + 8), author[:44], font=mkfont("poppins_m", 23),
               fill=(100, 94, 88, 255))
        y += 42
    df = mkfont("poppins_r", 19)
    dlines = _wrap(desc[:120] + ("..." if len(desc) > 120 else ""), df, wt)[:5]
    for ln in dlines:
        d.text((x0, y + 16), ln, font=df, fill=(128, 123, 117, 255))
        y += 27
    im.save(out)
    return out


def scroll_strip_png(entries):
    out = _still_path("scrollstrip", len(entries))
    gap = 18
    pages = [Image.open(page_png(e)) for e in entries]
    total_h = sum(p.height for p in pages) + gap * (len(pages) - 1)
    if not os.path.exists(out):
        im = Image.new("RGBA", (pages[0].width, total_h), (0, 0, 0, 0))
        y = 0
        for p in pages:
            im.paste(p, (0, y))
            y += p.height + gap
        im.save(out)
    return out, total_h


def dark_stage():
    out = _still_path("darkstage")
    if os.path.exists(out):
        return out
    im = Image.open("assets/bg/dark.jpg").convert("RGB").resize(
        (W, H), Image.LANCZOS)
    im.save(out)
    return out


def outro_bg():
    out = _still_path("outrobg")
    if os.path.exists(out):
        return out
    im = Image.open(BOOKSTORE).convert("RGB").resize((W, H), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    a *= 0.94
    # darken lower third for white text legibility
    grad = np.ones((H, 1, 1), np.float32)
    zone = slice(H - 520, H)
    ramp = np.linspace(1.0, 0.45, 520).reshape(-1, 1, 1)
    grad[zone] = ramp
    a *= grad
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out)
    return out


def black_fade_png():
    out = _still_path("blackfade")
    if os.path.exists(out):
        return out
    Image.new("RGB", (W, H), (0, 0, 0)).save(out)
    return out


# ------------------------------------------------------------------ clips
def img_clip(path):
    im = Image.open(path).convert("RGBA")
    rgb = ImageClip(np.array(im.convert("RGB")))
    mask = ImageClip(np.array(im.getchannel("A"), dtype=np.float32) / 255.0,
                     is_mask=True)
    return rgb.with_mask(mask)


def anim(path, dur, t_in, y=None, x=None, fin=0.5, rise=0, rise_dur=0.6,
         scale_fn=None, fout=None, t_out=None):
    """Timed layer. scale_fn/pos receive LOCAL time (0 at t_in).
    t_out ends the clip early (hard cuts); default holds to scene end."""
    im = Image.open(path)
    w, h = im.size
    x0 = (W - w) // 2 if x is None else x
    y0 = (H - h) // 2 if y is None else y
    d = (t_out if t_out is not None else dur) - t_in
    m0 = ImageClip(np.array(im.getchannel("A"), dtype=np.float32) / 255.0,
                   is_mask=True).with_duration(d)
    fx = [FadeIn(fin)]
    if fout:
        fx.append(FadeOut(fout))
    # mask timeline must start with the clip or fades run at t=0
    m = m0.with_effects(fx).with_start(t_in)
    rgb = ImageClip(np.array(im.convert("RGB")))
    c = rgb.with_mask(m).with_start(t_in).with_duration(d)
    if scale_fn is not None:
        c = c.resized(scale_fn)

    def pos(t, x0=x0, y0=y0, w=w, h=h, rise=rise):
        s = scale_fn(t) if scale_fn else 1.0
        dy = 0.0
        if rise:
            p = min(1.0, t / rise_dur)
            dy = rise * (1 - ease_out(p))
        px = x0 - (w * (s - 1)) / 2
        py = y0 - (h * (s - 1)) / 2 + dy
        return (int(px), int(py))

    return c.with_position(pos)


def encode(clip, dest):
    clip.write_videofile(
        dest, fps=FPS, codec="libx264", preset="veryfast", audio=False,
        logger=None, ffmpeg_params=["-crf", "15", "-pix_fmt", "yuv420p"],
    )


def zoom_of(dur, amount=0.035):
    def sc(t):
        return 1 + amount * (t / dur)

    def pos(t):
        s = sc(t)
        return (int((W - W * s) / 2), int((H - H * s) / 2))
    return sc, pos


# ------------------------------------------------------------ scene render
def render_intro(pile):
    dest = os.path.join(SCENES, f"{TAG}_intro_{int(D_INTRO*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    sc, pos = zoom_of(D_INTRO, 0.03)
    bg = (ImageClip(np.array(Image.open(pile).convert("RGB")))
          .with_duration(D_INTRO).resized(sc).with_position(pos))
    layers = [bg]
    hs = 96
    while hs > 60:
        hf = mkfont("poppins_xb", hs)
        if len(_wrap("NENO PUBLISHERS", hf, 1030)) == 1:
            break
        hs -= 4
    hp, hw, hh = text_png("NENO PUBLISHERS", "poppins_xb", hs, WHITE,
                          max_w=1030, spacing=2,
                          shadow=(0, 4, (0, 0, 0), 130))
    layers.append(anim(hp, D_INTRO, 0.5, y=690, fin=0.45, rise=34,
                       scale_fn=lambda t: 0.93 + 0.07 * ease_out_back(
                           min(1.0, max(0.0, t / 0.5)))))
    sp, sw, sh_ = text_png("Better books for the life you're building.",
                           "poppins_m", 48, (245, 243, 240), max_w=1010,
                           shadow=(0, 2, (0, 0, 0), 120))
    layers.append(anim(sp, D_INTRO, 1.3, y=866, fin=0.45, rise=26))
    p1, w1, h1 = pill_png("TWENTY BOOKS", (232, 144, 58), WHITE, size=44)
    p2, w2, h2 = pill_png("ONE COLLECTION", (225, 219, 84), INK, size=44)
    gap = 32
    total = w1 + w2 + gap
    x1 = (W - total) // 2
    layers.append(anim(p1, D_INTRO, 1.9, x=x1, y=995, fin=0.3,
                       scale_fn=lambda t: 0.85 + 0.15 * ease_out_back(
                           min(1.0, max(0.0, t / 0.45)))))
    layers.append(anim(p2, D_INTRO, 2.25, x=x1 + w1 + gap, y=995, fin=0.3,
                       scale_fn=lambda t: 0.85 + 0.15 * ease_out_back(
                           min(1.0, max(0.0, t / 0.45)))))
    layers.append(img_clip(chrome_png(False, top=False)))
    comp = CompositeVideoClip(layers, size=(W, H)).with_duration(D_INTRO)
    encode(comp, dest)
    comp.close()
    log(f"  scene intro -> {os.path.basename(dest)}")
    return dest


def render_book(i, entry, group_covers, theme):
    cov, title, author = entry
    dest = os.path.join(SCENES, f"{TAG}_book{i:02d}_{int(D_BOOK*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    sc, pos = zoom_of(D_BOOK, 0.035)
    bg = (ImageClip(np.array(Image.open(studio_bg(theme)).convert("RGB")))
          .with_duration(D_BOOK).resized(sc).with_position(pos))
    layers = [bg]

    strip = img_clip(filmstrip_png(group_covers, i % 5))

    def strip_pos(t):
        return (0, int(-30 * (t / D_BOOK)))
    strip = strip.with_start(0).with_duration(D_BOOK).with_position(strip_pos)
    layers.append(strip)

    layers.append(anim(hero_png(cov), D_BOOK, 0.3, fin=0.45, rise=30,
                       scale_fn=lambda t: 0.92 + 0.08 * ease_out_back(
                           min(1.0, max(0.0, t / 0.45)))))

    dark = theme["dark"]
    tcol = WHITE if dark else INK
    acol = SUB_DARK if dark else SUB_LIGHT
    tshadow = (0, 3, (0, 0, 0), 125) if dark else None
    size = 54
    for s in (54, 50, 46):
        f = mkfont("poppins_xb", s)
        lines = _wrap(title, f, 810)
        if len(lines) <= 3 and all(f.getlength(l) <= 810 for l in lines):
            size = s
            break
    tp, tw, th_ = text_png(title, "poppins_xb", size, tcol, max_w=810,
                           shadow=tshadow)
    ty = 1330
    layers.append(anim(tp, D_BOOK, 0.7, x=650 - tw // 2, y=ty, fin=0.45,
                       rise=28))
    if author:
        ap, aw, ah = text_png(author, "poppins_m", 38, acol, max_w=810,
                              shadow=(0, 2, (0, 0, 0), 110) if dark else None)
        ay = ty + th_ + 16
        layers.append(anim(ap, D_BOOK, 1.05, x=650 - aw // 2, y=ay, fin=0.45,
                           rise=20))
    layers.append(img_clip(chrome_png(not dark)))
    comp = CompositeVideoClip(layers, size=(W, H)).with_duration(D_BOOK)
    encode(comp, dest)
    comp.close()
    log(f"  scene book {i+1:02d} -> {os.path.basename(dest)}")
    return dest


def render_mid():
    """ref2-style announcement beat between books and scroll."""
    dest = os.path.join(SCENES, f"{TAG}_mid_{int(D_MID*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    sc, pos = zoom_of(D_MID, 0.045)
    bg = (ImageClip(np.array(Image.open("assets/bg/dark.jpg").convert("RGB")))
          .with_duration(D_MID).resized(sc).with_position(pos))
    layers = [bg]
    hp, hw, hh = text_png("THE COMPLETE COLLECTION", "poppins_xb", 88, WHITE,
                          max_w=960, spacing=2,
                          shadow=(0, 4, (0, 0, 0), 150))
    layers.append(anim(hp, D_MID, 0.5, y=620, fin=0.45, rise=34,
                       scale_fn=lambda t: 0.93 + 0.07 * ease_out_back(
                           min(1.0, max(0.0, t / 0.5)))))
    sp, sw, sh_ = text_png("Twenty titles. One collection.",
                           "poppins_m", 48, (245, 243, 240), max_w=1010,
                           shadow=(0, 2, (0, 0, 0), 130))
    layers.append(anim(sp, D_MID, 1.2, y=980, fin=0.45, rise=26))
    p1, w1, h1 = pill_png("NENO PUBLISHERS", (232, 144, 58), WHITE, size=44)
    layers.append(anim(p1, D_MID, 1.7, x=(W - w1) // 2, y=1110, fin=0.3,
                       scale_fn=lambda t: 0.85 + 0.15 * ease_out_back(
                           min(1.0, max(0.0, t / 0.4)))))
    layers.append(img_clip(chrome_png(False)))
    comp = CompositeVideoClip(layers, size=(W, H)).with_duration(D_MID)
    encode(comp, dest)
    comp.close()
    log(f"  scene mid -> {os.path.basename(dest)}")
    return dest


def render_scroll(entries):
    dest = os.path.join(SCENES, f"{TAG}_scroll_{int(D_SCROLL*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    bg = ImageClip(np.array(Image.open(dark_stage()).convert("RGB"))) \
        .with_duration(D_SCROLL)
    strip_path, total_h = scroll_strip_png(entries)
    strip = img_clip(strip_path)
    travel_from = 1900
    travel_to = 600 - (total_h - PAGE_H)   # last page rests mid-screen
    speed = (travel_from - travel_to) / D_SCROLL

    def spos(t):
        return ((W - PAGE_W) // 2, int(travel_from - speed * t))
    strip = strip.with_start(0).with_duration(D_SCROLL).with_position(spos)
    layers = [bg, strip, img_clip(chrome_png(False))]
    comp = CompositeVideoClip(layers, size=(W, H)).with_duration(D_SCROLL)
    encode(comp, dest)
    comp.close()
    log(f"  scene scroll -> {os.path.basename(dest)} ({total_h}px strip)")
    return dest


def render_montage(entries):
    dest = os.path.join(SCENES, f"{TAG}_mont_{int(D_MONT*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    bg = ImageClip(np.array(Image.open("assets/bg/mont.jpg").convert("RGB"))) \
        .with_duration(D_MONT)
    layers = [bg]
    beat = 0.95
    t0 = 0.3
    for k, (cov, title, author) in enumerate(entries):
        t_k = t0 + k * beat
        t_end = t_k + beat
        hp = hero_montage_png(cov)
        layers.append(anim(hp, D_MONT, t_k, fin=0.14,
                           scale_fn=lambda t: 0.965 + 0.035 * ease_out(
                               min(1.0, max(0.0, t / 0.3))),
                           fout=0.03, t_out=t_end))
        tp, tw, th_ = text_png(title, "poppins_xb", 52, WHITE, max_w=860,
                               shadow=(0, 3, (0, 0, 0), 140))
        layers.append(anim(tp, D_MONT, t_k + 0.08, y=1350, fin=0.12, rise=16,
                           t_out=t_end))
        if author:
            ap, aw, ah = text_png(author, "poppins_m", 36, (212, 212, 212),
                                  max_w=860,
                                  shadow=(0, 2, (0, 0, 0), 130))
            layers.append(anim(ap, D_MONT, t_k + 0.2,
                               y=1350 + th_ + 18, fin=0.12, rise=14,
                               t_out=t_end))
    # triple-flash recall (ref4 ending), hard cuts
    flash_t = t0 + len(entries) * beat
    for j, idx in enumerate((0, 9, 15)):
        hp = hero_montage_png(entries[idx][0])
        layers.append(anim(hp, D_MONT, flash_t + j * 0.36, fin=0.08,
                           fout=0.03, t_out=flash_t + (j + 1) * 0.36))
    layers.append(img_clip(chrome_png(False)))
    comp = CompositeVideoClip(layers, size=(W, H)).with_duration(D_MONT)
    encode(comp, dest)
    comp.close()
    log(f"  scene montage -> {os.path.basename(dest)}")
    return dest


def hero_montage_png(cover):
    out = _still_path("mhero", os.path.basename(cover))
    if os.path.exists(out):
        return out
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cc = contain(cover, 720, 980)
    cx, cy = 540, 740
    bx, by = cx - cc.width // 2, cy - cc.height // 2
    bot = by + cc.height
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sh)
    rw = int(cc.width * 0.5)
    ds.ellipse([cx - rw, bot + 4 - 26, cx + rw, bot + 4 + 26],
               fill=(0, 0, 0, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(20))
    im.alpha_composite(sh)
    im.paste(cc, (bx, by))
    im.save(out)
    return out


def render_outro():
    dest = os.path.join(SCENES, f"{TAG}_outro_{int(D_OUTRO*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    sc, pos = zoom_of(D_OUTRO, 0.06)
    bg = (ImageClip(np.array(Image.open(outro_bg()).convert("RGB")))
          .with_duration(D_OUTRO).resized(sc).with_position(pos))
    layers = [bg]
    sp, sw, sh_ = text_png("Neno Publishers", "playfair", 116, WHITE,
                           max_w=1040, shadow=(0, 4, (0, 0, 0), 160))
    layers.append(anim(sp, D_OUTRO, 0.7, y=660, fin=0.6, rise=34))
    tp, tw, th_ = text_png("Thank you for watching", "poppins_m", 48,
                           (246, 243, 239), max_w=1010,
                           shadow=(0, 2, (0, 0, 0), 150))
    layers.append(anim(tp, D_OUTRO, 1.5, y=900, fin=0.55, rise=26))
    layers.append(img_clip(chrome_png(False)))
    black = (ImageClip(np.array(Image.open(black_fade_png()).convert("RGB")))
             .with_duration(1.6).with_start(D_OUTRO - 1.6)
             .with_effects([FadeIn(1.6)]))
    layers.append(black)
    comp = CompositeVideoClip(layers, size=(W, H)).with_duration(D_OUTRO)
    encode(comp, dest)
    comp.close()
    log(f"  scene outro -> {os.path.basename(dest)}")
    return dest


# -------------------------------------------------------------- pipeline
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
    # join = delivery encode: photo textures need bits, but stay under
    # the 100 MiB Drive cap -> crf19 (~2 Mbps, above r7's crf16 bitrate)
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(fc), "-map", "[vout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
         "-pix_fmt", "yuv420p", dest])
    return total


def join_scenes(files, transitions, dest):
    try:
        return ffmpeg_xfade(files, transitions, dest)
    except RuntimeError as e:
        log("  full join failed, splitting halves ->", str(e)[:80])
        if len(files) <= 2:
            raise
        mid = len(files) // 2
        t1 = transitions[:mid - 1]
        t2 = transitions[mid - 1:]
        a = os.path.join(WORK, f"{TAG}_join_a.mp4")
        b = os.path.join(WORK, f"{TAG}_join_b.mp4")
        join_scenes(files[:mid], t1, a)
        join_scenes(files[mid:], t2, b)
        return ffmpeg_xfade([a, b], [("fade", XFADE)], dest)


def build_audio_track(total):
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
            "if(lt(t,1),t,if(lt(t,6),1,if(lt(t,7),7-t,0)))"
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


def main():
    quick = "--quick" in sys.argv
    for p in FONTS.values():
        if not os.path.exists(p):
            raise SystemExit(f"missing font: {p}")
    if not os.path.exists(BOOKSTORE):
        raise SystemExit("missing bookstore bg")
    books = sorted(glob.glob(os.path.join(BOOKS_DIR, "*.*")))
    books = [b for b in books if b.lower().endswith((".jpg", ".jpeg",
                                                     ".png"))]
    if len(books) != 20:
        raise SystemExit(f"expected 20 covers, found {len(books)}")
    if not os.path.exists(MUSIC):
        raise SystemExit("missing music")
    with open("assets/books.json", encoding="utf-8") as fh:
        meta = json.load(fh)
    by_file = {m["file"]: m for m in meta}
    entries = []
    for cov in books:
        m = by_file.get(os.path.basename(cov), {})
        entries.append((cov, m.get("title", ""), m.get("author", "")))

    groups = [entries[i:i + 5] for i in range(0, 20, 5)]
    n_books = 1 if quick else 20
    n_scenes = 1 + n_books + 4              # intro + books + mid + scroll
    #                                          + montage + outro
    transitions = [("fade", XFADE)] * (n_scenes - 1)
    total = (D_INTRO + n_books * D_BOOK + D_MID + D_SCROLL + D_MONT + D_OUTRO
             - XFADE * (n_scenes - 1))
    log(f"books={n_books} scenes={n_scenes} | intro {D_INTRO} book "
        f"{D_BOOK} mid {D_MID} scroll {D_SCROLL} mont {D_MONT} "
        f"outro {D_OUTRO} | total {total:.2f}s "
        f"({int(total//60)}:{total%60:04.1f})")

    for d in (SCENES, STILLS, TEXTS):
        os.makedirs(d, exist_ok=True)

    log("rendering scenes ...")
    files = [render_intro(pile_png([e[0] for e in entries]))]
    sel = entries[:1] if quick else entries
    for i, ent in enumerate(sel):
        grp = groups[i // 5]
        files.append(render_book(i, ent, [g[0] for g in grp],
                                 THEMES[i // 5]))
    files.append(render_mid())
    files.append(render_scroll(entries))
    files.append(render_montage(entries))
    files.append(render_outro())
    if len(files) != len(transitions) + 1:
        raise RuntimeError("scene/transition mismatch")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    silent = os.path.join(WORK, f"{TAG}_silent.mp4")
    if os.path.exists(silent) and abs(probe_duration(silent) - total) < 0.5:
        log("join cached ->", silent)
    else:
        log("joining scenes ...")
        got = join_scenes(files, transitions, silent)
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
