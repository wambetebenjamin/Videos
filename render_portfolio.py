#!/usr/bin/env python3
"""Neno Publishers — premium vertical book reel, exactly per spec.

1080x1920 @ 25 fps, H.264.  Structure (n books):
  opening 4s  ->  each book 5s  ->  [2s break every 20 books]  ->  closing 5s
Transitions: opening -> white bloom (fadewhite 0.8),
  books 1-10 out: cross dissolve 0.6, books 11-20 out: wipe left 0.5,
  break -> next: cross dissolve 0.6, closing end: fade to black (baked).
Book slides: blurred cover bg at 40% brightness, sharp raw cover (85% width,
drop shadow), alternating fly-in (odd right / even left), zoom-in every 5th,
15px slow float, rust-red number badge with bounce pop at +0.3s.
Music: bg.mp3 at 0.7 with slight rise on opening/closing, 2s in / 3s out.
Contact line is baked at the top of every frame (standing request).
"""
import glob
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
D_OPEN, D_BOOK, D_BREAK, D_CLOSE = 4.0, 5.0, 2.0, 5.0
BOOKS_DIR = "assets/books"
MUSIC = "assets/music/bg.mp3"
OUT = "output/neno_publishers_portfolio.mp4"
WORK = os.path.join("output", "_work")
SCENES = os.path.join(WORK, "scenes")
STILLS = os.path.join(WORK, "stills")
BGS = os.path.join(WORK, "bgs")
TEXTS = os.path.join(WORK, "texts")
TAG = "r2"                       # bump when the design changes (cache key)

WARM = (26, 16, 8)               # #1A1008
GOLD = (232, 184, 75)            # amber/gold
RUST = (166, 58, 43)             # badge
WHITE = (255, 255, 255)
CONTACT = "Contact us at 0748 227 571  \u00b7  www.nenopublishers.co.ke"

FONT_DIR = "/usr/share/fonts/truetype/dejavu"
FONT_SERIF = os.path.join(FONT_DIR, "DejaVuSerif.ttf")
FONT_SERIF_B = os.path.join(FONT_DIR, "DejaVuSerif-Bold.ttf")
FONT_SANS_B = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")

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


def font(path, size):
    return ImageFont.truetype(path, size)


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


def text_png(text, fpath, size, color, spacing=0, italic=False, wrap_w=None,
             line_gap=1.28, pad=16, out=None, smallcaps=False):
    """Rasterize text (letter-spacing, optional faux-italic slant, wrapping)."""
    if out and os.path.exists(out):
        return out
    f = font(fpath, size)
    src = text.upper() if smallcaps else text
    lines = _wrap(src, f, wrap_w) if wrap_w else [src]
    asc, desc = f.getmetrics()
    lh = int(asc * line_gap)
    # measure each line with letter spacing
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
    if italic:
        # faux slant: shift top right relative to bottom
        slant = 0.20
        extra = int(slant * canvas.height) + 2
        padded = Image.new("RGBA", (canvas.width + extra, canvas.height), (0, 0, 0, 0))
        padded.alpha_composite(canvas, (extra, 0))
        canvas = padded.transform(padded.size, Image.AFFINE,
                                  (1, slant, 0, 0, 1, 0), resample=Image.BICUBIC)
    if out:
        canvas.save(out)
        return out
    return canvas


def badge_png(n, out):
    if os.path.exists(out):
        return out
    S = 84
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([3, 3, S - 4, S - 4], fill=RUST + (255,),
              outline=(255, 255, 255, 90), width=3)
    f = font(FONT_SANS_B, 40)
    t = str(n)
    bb = d.textbbox((0, 0), t, font=f)
    d.text(((S - (bb[2] - bb[0])) / 2 - bb[0], (S - (bb[3] - bb[1])) / 2 - bb[1]),
           t, font=f, fill=WHITE + (255,))
    im.save(out)
    return out


def contact_png(out):
    if os.path.exists(out):
        return out
    f = font(FONT_SANS_B, 27)
    im = Image.new("RGBA", (W, 76), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bb = d.textbbox((0, 0), CONTACT, font=f)
    tw = bb[2] - bb[0]
    x = (W - tw) // 2
    y = 30
    d.text((x + 1, y + 2), CONTACT, font=f, fill=(0, 0, 0, 140))   # soft shadow
    d.text((x, y), CONTACT, font=f, fill=(255, 255, 255, 215))
    im.save(out)
    return out


# ----------------------------------------------------------------- stills
def solid_still(name):
    path = os.path.join(STILLS, f"{TAG}_{name}.png")
    if os.path.exists(path):
        return path
    im = Image.new("RGBA", (W, H), WARM + (255,))
    im.alpha_composite(Image.open(contact_png(os.path.join(TEXTS, "contact.png"))))
    im.convert("RGB").save(path)
    return path


def glow_png(out):
    """Soft golden vignette glow from center (RGBA)."""
    if os.path.exists(out):
        return out
    g = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(g)
    d.ellipse([W * 0.02, H * 0.10, W * 0.98, H * 0.78], fill=190)
    g = g.filter(ImageFilter.GaussianBlur(260))
    rgba = Image.new("RGBA", (W, H), (255, 198, 96, 0))
    rgba.putalpha(g)
    rgba.save(out)
    return out


def book_bg(idx, cover_path):
    """Same cover, fit to frame, Gaussian-blurred, darkened to 40% + contact."""
    path = os.path.join(BGS, f"{TAG}_book{idx:02d}.png")
    if os.path.exists(path):
        return path
    im = Image.open(cover_path).convert("RGB")
    im = ImageOps.fit(im, (W, H), Image.LANCZOS)
    im = im.filter(ImageFilter.GaussianBlur(46))
    im = ImageEnhance.Brightness(im).enhance(0.40)
    im = im.convert("RGBA")
    im.alpha_composite(Image.open(contact_png(os.path.join(TEXTS, "contact.png"))))
    im.convert("RGB").save(path)
    return path


def cover_png(idx, cover_path):
    """Raw cover (no enhancement) + baked drop shadow below, RGBA."""
    path = os.path.join(TEXTS, f"{TAG}_cover{idx:02d}.png")
    if os.path.exists(path):
        return path
    cov = Image.open(cover_path).convert("RGBA")
    max_w, max_h = int(W * 0.85), 1580          # 85% of screen width
    cov = ImageOps.contain(cov, (max_w, max_h), Image.LANCZOS)
    pad, shadow_drop = 46, 30
    cw, ch = cov.width + 2 * pad, cov.height + pad + 70
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    alpha = cov.getchannel("A").filter(ImageFilter.GaussianBlur(24))
    sil = Image.new("RGBA", cov.size, (0, 0, 0, 130))
    sil.putalpha(alpha)
    canvas.alpha_composite(sil, (pad + 4, pad + shadow_drop + 8))
    canvas.alpha_composite(cov, (pad, pad))
    canvas.save(path)
    return path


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
    """Wipe left-to-right reveal."""
    def frame(t):
        p = min(1.0, max(0.0, t / reveal_dur))
        a = np.zeros((h, w), np.float32)
        a[:, :max(1, int(w * p))] = 1.0
        return a
    return VideoClip(frame_function=frame, is_mask=True).with_duration(total_dur)


def anim_text(path, scene_dur, t_in, y, entrance="fade", fin=0.6, fout=None,
              rise=140, rise_dur=1.0, wipe=0.5, x=None, scale_fn=None,
              pulse=None, mask_fade=True):
    """Layer with timed entrance; fades are applied to the MASK (correct
    compositing), motion/pulse via resized + position lambdas (local time)."""
    im = Image.open(path)
    w, h = im.size
    x0 = (W - w) // 2 if x is None else x
    y0 = y
    dur = scene_dur - t_in

    if entrance == "wipe":
        m0 = reveal_mask(w, h, wipe, dur)
    else:
        m0 = full_mask(w, h).with_duration(dur)
    fx = []
    if mask_fade and entrance in ("fade", "float"):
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

    def pos(t, x0=x0, y0=y0, sc=sc, entrance=entrance):
        s = sc(t) if sc else 1.0
        dy = 0.0
        if entrance == "float":
            p = min(1.0, t / rise_dur)
            dy = rise * (1 - ease_out(p))
        px = x0 - (w * (s - 1)) / 2
        py = y0 - (h * (s - 1)) / 2 + dy
        return (int(px), int(py))

    return c.with_position(pos)


def encode(clip, dest):
    clip.write_videofile(
        dest, fps=FPS, codec="libx264", preset="veryfast", audio=False,
        logger=None, ffmpeg_params=["-crf", "16", "-pix_fmt", "yuv420p"],
    )


# ------------------------------------------------------------ scene builds
def render_open(still):
    dest = os.path.join(SCENES, f"{TAG}_open_{int(D_OPEN*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    L = TEXTS
    t1 = text_png("NENO PUBLISHERS", FONT_SERIF_B, 84, WHITE + (255,),
                  spacing=14, out=os.path.join(L, f"{TAG}_o_title.png"))
    t2 = text_png("Our Complete Book Collection", FONT_SERIF, 46,
                  GOLD + (255,), italic=True,
                  out=os.path.join(L, f"{TAG}_o_sub.png"))
    t3 = text_png("Discover. Read. Grow.", FONT_SERIF, 28, WHITE + (235,),
                  spacing=10, smallcaps=True,
                  out=os.path.join(L, f"{TAG}_o_tag.png"))
    base = ImageClip(np.array(Image.open(still))).with_duration(D_OPEN)
    im1, im2, im3 = (Image.open(p) for p in (t1, t2, t3))
    layers = [
        # float up + fade in, then one gentle pulse
        anim_text(t1, D_OPEN, 0.2, (H - im1.height) // 2 - 60,
                  entrance="float", fin=0.8, rise=150, rise_dur=1.1,
                  pulse=(1.25, 0.9)),
        # wipe left -> right 0.5s after the title lands
        anim_text(t2, D_OPEN, 1.5, (H - im2.height) // 2 + 95,
                  entrance="wipe", wipe=0.5),
        # fade in, then a very slow zoom over 3s
        anim_text(t3, D_OPEN, 2.0, (H - im3.height) // 2 + 185,
                  entrance="fade", fin=0.6,
                  scale_fn=lambda t: 1 + 0.06 * min(1.0, t / 3.0)),
    ]
    comp = CompositeVideoClip([base] + layers, size=(W, H)).with_duration(D_OPEN)
    encode(comp, dest)
    comp.close()
    log("  scene opening ->", os.path.basename(dest))
    return dest


def render_book(idx, bg_path, cover_path, n_books):
    dest = os.path.join(SCENES, f"{TAG}_book{idx:02d}_{int(D_BOOK*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    base = ImageClip(np.array(Image.open(bg_path))).with_duration(D_BOOK)
    im = Image.open(cover_path)
    w, h = im.size
    land_x, land_y = (W - w) // 2, (H - h) // 2
    land_cx, land_cy = W // 2, H // 2

    if idx % 5 == 0:
        # zoom entrance 0.8 -> 1.0, ease out
        def sc(t):
            return 0.8 + 0.2 * ease_out(min(1.0, t / 0.7))

        def pos(t, w=w, h=h, lx=land_cx, ly=land_cy):
            s = sc(t)
            fl = 15 * min(1.0, t / D_BOOK)
            return (int(lx - w * s / 2), int(ly - h * s / 2 - fl))
        cover = (img_clip(cover_path).with_duration(D_BOOK)
                 .resized(sc).with_position(pos))
    else:
        # fly in from right (odd) / left (even), ease-out landing + slow float
        from_right = idx % 2 == 1

        def pos(t, w=w, lx=land_x, ly=land_y, right=from_right):
            p = ease_out(min(1.0, t / 0.7))
            if right:
                x = lx + (W - lx) * (1 - p)
            else:
                x = lx - (lx + w) * (1 - p)
            fl = 15 * min(1.0, t / D_BOOK)
            return (int(x), int(ly - fl))
        cover = img_clip(cover_path).with_duration(D_BOOK).with_position(pos)

    # rust-red number badge: bounce pop 0.3s after the book appears
    bpng = badge_png(idx, os.path.join(TEXTS, f"{TAG}_badge{idx:02d}.png"))
    S = Image.open(bpng).width

    def bsc(t):
        # easeOutBack starts at exactly 0 — clamp so PIL never gets size 0
        return max(0.05, ease_out_back(min(1.0, t / 0.5)))

    def bpos(t, S=S):
        s = bsc(t)
        return (int(946 - S * s / 2), int(1792 - S * s / 2))
    badge = (img_clip(bpng).with_start(0.3).with_duration(D_BOOK - 0.3)
             .resized(bsc).with_position(bpos))

    comp = CompositeVideoClip([base, cover, badge], size=(W, H)) \
        .with_duration(D_BOOK)
    encode(comp, dest)
    comp.close()
    log(f"  scene book {idx}/{n_books} ->", os.path.basename(dest))
    return dest


def render_break(still):
    dest = os.path.join(SCENES, f"{TAG}_break_{int(D_BREAK*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    t = text_png("More great reads from Neno Publishers", FONT_SERIF_B, 54,
                 WHITE + (255,), wrap_w=900,
                 out=os.path.join(TEXTS, f"{TAG}_break.png"))
    im = Image.open(t)
    base = ImageClip(np.array(Image.open(still))).with_duration(D_BREAK)
    layer = anim_text(t, D_BREAK, 0.15, (H - im.height) // 2,
                      entrance="fade", fin=0.6, fout=0.5,
                      scale_fn=lambda u: 1 + 0.05 * min(1.0, u / 2.0))
    comp = CompositeVideoClip([base, layer], size=(W, H)).with_duration(D_BREAK)
    encode(comp, dest)
    comp.close()
    log("  scene break ->", os.path.basename(dest))
    return dest


def render_close(still):
    dest = os.path.join(SCENES, f"{TAG}_close_{int(D_CLOSE*FPS)}f.mp4")
    if os.path.exists(dest):
        return dest
    L = TEXTS
    t1 = text_png("Thank You for Reading With Us", FONT_SERIF_B, 76,
                  WHITE + (255,), wrap_w=940,
                  out=os.path.join(L, f"{TAG}_c_t1.png"))
    t2 = text_png("NENO PUBLISHERS", FONT_SERIF_B, 60, GOLD + (255,),
                  spacing=12, out=os.path.join(L, f"{TAG}_c_t2.png"))
    t3 = text_png("Building a Reading Culture", FONT_SERIF, 34,
                  WHITE + (240,), italic=True,
                  out=os.path.join(L, f"{TAG}_c_t3.png"))
    base = ImageClip(np.array(Image.open(still))).with_duration(D_CLOSE)
    # glow opacity ramps 0 -> 1 over the whole card (fade the MASK, not RGB)
    gim = Image.open(glow_png(os.path.join(L, f"{TAG}_glow.png"))).convert("RGBA")
    glow = (ImageClip(np.array(gim.convert("RGB")))
            .with_mask(full_mask(W, H).with_duration(D_CLOSE)
                       .with_effects([FadeIn(D_CLOSE)]))
            .with_duration(D_CLOSE))
    # keep the glow's own soft alpha shape: multiply base alpha into the mask
    glow_alpha = np.asarray(gim.getchannel("A"), dtype=np.float32) / 255.0
    ramp = np.zeros((H, W), np.float32)

    def glow_mask(t, ga=glow_alpha):
        p = min(1.0, max(0.0, t / D_CLOSE))
        return ga * p
    glow = (ImageClip(np.array(gim.convert("RGB")))
            .with_mask(VideoClip(frame_function=glow_mask, is_mask=True)
                       .with_duration(D_CLOSE))
            .with_duration(D_CLOSE))
    im1, im2, im3 = (Image.open(p) for p in (t1, t2, t3))
    y1 = (H - im1.height) // 2 - 110
    y2 = y1 + im1.height + 55
    y3 = y2 + im2.height + 45
    layers = [
        glow,
        # float up + fade in
        anim_text(t1, D_CLOSE, 0.2, y1, entrance="float", fin=0.8,
                  rise=150, rise_dur=1.1),
        # wipe 0.8s after text 1, then one gentle pulse
        anim_text(t2, D_CLOSE, 1.0, y2, entrance="wipe", wipe=0.6,
                  pulse=(1.15, 0.9)),
        # fade in 0.5s after text 2, slow zoom over 4s
        anim_text(t3, D_CLOSE, 1.7, y3, entrance="fade", fin=0.6,
                  scale_fn=lambda t: 1 + 0.05 * min(1.0, t / 4.0)),
        # fade to black at the very end (mask ramp — FadeIn on black RGB
        # would be a no-op)
        ColorClip(size=(W, H), color=(0, 0, 0))
        .with_mask(full_mask(W, H).with_duration(1.0)
                   .with_effects([FadeIn(1.0)]))
        .with_start(4.0).with_duration(1.0),
    ]
    comp = CompositeVideoClip([base] + layers, size=(W, H)) \
        .with_duration(D_CLOSE)
    encode(comp, dest)
    comp.close()
    log("  scene closing ->", os.path.basename(dest))
    return dest


# ------------------------------------------------------------- join/audio
def build_transitions(n_books, quick):
    """(name, duration) for every join: opening->b1 ... break->closing."""
    T = [("fadewhite", 0.8)]                     # light burn / white bloom
    for k in range(1, n_books + 1):              # out of slide k
        if k <= 10:
            T.append(("fade", 0.6))              # cross dissolve
        else:
            T.append(("wipeleft", 0.5))          # wipe left
        if (k % 20 == 0) or (quick and k == n_books):
            T.append(("fade", 0.6))              # break -> next (dissolve)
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
        off = acc - sub
        name = transitions[k - 1][0]
        tdur = transitions[k - 1][1]
        out = f"[v{k}]" if k < n - 1 else "[vout]"
        fc.append(f"{prev}[{k}:v]xfade=transition={name}:duration={tdur}:"
                  f"offset={off:.3f}{out}")
        prev = out
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(fc), "-map", "[vout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
         "-pix_fmt", "yuv420p", dest])
    return total


def build_audio_track(total):
    """bg.mp3 at 70%, slight rise on opening/closing, 2s in / 3s out."""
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
    Tc = total - 6
    # 0.7 base; +0.15 rise over opening [0,5] and closing [T-6, T]
    expr = ("0.7+0.15*("
            "if(lt(t,1),t,if(lt(t,4),1,if(lt(t,5),5-t,0)))"
            f"+if(gt(t,{Tc:.3f}),if(lt(t,{Tc + 1:.3f}),t-{Tc:.3f},1),0)"
            ")")
    fade = (f"afade=t=in:st=0:d=2,afade=t=out:st={total - 3:.3f}:d=3")
    if n <= 1:
        fc = f"[0:a]volume='{expr}':eval=frame,{fade}[a]"
    else:
        segs, prev = [], "[0:a]"
        for i in range(1, n):
            segs.append(f"{prev}[{i}:a]acrossfade=d=1[a{i}]")
            prev = f"[a{i}]"
        segs.append(f"{prev},volume='{expr}':eval=frame,{fade}[a]")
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
    books = sorted(glob.glob(os.path.join(BOOKS_DIR, "*.*")))
    books = [b for b in books if b.lower().endswith((".jpg", ".jpeg", ".png"))]
    if quick:
        books = books[:2]
    if not books:
        raise SystemExit("no book covers found")
    if not os.path.exists(MUSIC):
        raise SystemExit("missing music")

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
        files.append(render_book(i, bgs[i - 1], covers[i - 1], n))
        if (i % 20 == 0) or (quick and i == n):
            files.append(render_break(break_still))
    files.append(render_close(close_still))
    if len(files) != len(transitions) + 1:
        raise RuntimeError(f"scene/transition mismatch: "
                           f"{len(files)} vs {len(transitions)+1}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    silent = os.path.join(WORK, f"{TAG}_silent.mp4")
    log("joining scenes (spec transitions) ...")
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
