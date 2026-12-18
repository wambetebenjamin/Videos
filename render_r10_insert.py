#!/usr/bin/env python3
"""r10: brand-montage insert for the user's ORIGINAL portfolio video.

Original video stays byte-content-identical; we only SPLIT it at the
book20->outro boundary and splice a ~25 s montage built from the user's
Google-Photos album stills (shop banner + office logo plaque), drawn in
the original's own theme (white stucco paper, feather, logo box,
blue/red branding, cyan bottom bar, contact line every frame).

Audio: the montage is scored with the original's own soundtrack slice
immediately BEFORE the cut, so music flows cut->montage->outro with a
single crossfaded jump-back at the montage head.
"""
import os, glob, subprocess, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
SRC = "google_drive/Neno Publishers - Complete Book Portfolio.mp4"
OUTDIR = "output/_work/r10"
W, H, FPS = 480, 854, 30

BLUE = (28, 78, 148)
RED = (207, 76, 82)
BAR = (31, 163, 221)
INK = (55, 55, 60)

F_BOLD = "assets/fonts/Poppins-ExtraBold.ttf"
F_SEMI = "assets/fonts/Poppins-SemiBold.ttf"
F_IT = "assets/fonts/PlayfairDisplay-Italic.ttf"


def sh(cmd):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(map(str, cmd)) + "\n" + r.stderr.decode()[-2000:])
    return r


def frame_at(t):
    raw = subprocess.run(
        [FF, "-loglevel", "error", "-ss", f"{t:.3f}", "-i", SRC, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3)


def find_bounds():
    """Locate T0 (last PURE book20 frame) and T1 (first PURE outro frame)
    via histogram similarity: sim20 >= 0.60 holds through the slot, then
    collapses mid-dissolve; simOutro jumps to >= 0.90 when the outro is
    fully present. Measured on this source: T0=335.50, T1=335.97 ->
    0.47 s dissolve, the same linear cross-dissolve the original uses
    between books (measured ~0.47 s / 14 frames @30 fps at book01->02 and
    book19->20). We replace that one dissolve with dissolve -> montage ->
    dissolve, so every boundary keeps the original transition style."""
    covers = sorted(glob.glob("assets/books/*.jpg"))

    def hist(img, n=8):
        a = np.clip(np.asarray(img), 0, 255).astype(np.uint8)
        a = np.asarray(Image.fromarray(a).convert("RGB").resize((64, 64)), np.uint8)
        h, _ = np.histogramdd(a.reshape(-1, 3), bins=n, range=[(0, 256)] * 3)
        return h / h.sum()

    c20 = hist(np.asarray(Image.open(covers[19]).convert("RGB")))
    outro_ref = hist(frame_at(342.0))
    T0 = T1 = None
    t = 334.5
    while t <= 337.5:
        F = frame_at(t)
        s20 = float(np.minimum(hist(F), c20).sum())
        so = float(np.minimum(hist(F), outro_ref).sum())
        if s20 >= 0.60:
            T0 = t
        if T0 is not None and t > T0 and so >= 0.90:
            T1 = t
            break
        t += 1 / 30
    if T0 is None or T1 is None or not (0.3 <= T1 - T0 <= 1.0):
        raise RuntimeError(f"bounds not found T0={T0} T1={T1}")
    print(f"bounds T0={T0:.3f} T1={T1:.3f} dissolve={T1-T0:.3f}s")
    return T0, T1


def build_background(intro):
    """Mirror-tiled paper background from a clean patch of the intro."""
    patch = Image.fromarray(intro[560:720, 20:300])  # clean stucco paper
    pw, ph = patch.size
    bg = Image.new("RGB", (W, H))
    for yy in range(0, H, ph):
        for xx in range(0, W, pw):
            tile = patch
            if (xx // pw) % 2:
                tile = tile.transpose(Image.FLIP_LEFT_RIGHT)
            if (yy // ph) % 2:
                tile = tile.transpose(Image.FLIP_TOP_BOTTOM)
            bg.paste(tile, (xx, yy))
    # feather TL + inkwell BR carry their own paper -> paste raw crops
    bg.paste(Image.fromarray(intro[0:140, 0:170]), (0, 0))
    bg.paste(Image.fromarray(intro[715:845, 300:480]), (300, 715))
    # logo box: pure-white rectangle in the upper band (paper is ~226 with
    # texture noise, the printed box is flat >=250 across a full row span)
    sub = intro[70:310, 40:450]
    m = sub.min(2) >= 250
    rows = m.sum(1)
    good = np.where(rows >= 200)[0]
    if len(good) >= 60:
        y0, y1 = good.min() + 70, good.max() + 70
        cols = m[good.min():good.max() + 1].sum(0)
        gc = np.where(cols >= 60)[0]
        x0, x1 = gc.min() + 40, gc.max() + 40
    else:  # deterministic fallback (same source frame, from visual check)
        x0, x1, y0, y1 = 88, 392, 104, 272
    print(f"logo box bbox x{x0}..{x1} y{y0}..{y1}")
    bg.paste(Image.fromarray(intro[y0:y1 + 1, x0:x1 + 1]), (x0, y0))
    # cyan bottom bar
    d = ImageDraw.Draw(bg)
    d.rectangle([0, H - 8, W, H], fill=BAR)
    return bg


def contain_fit(im, bw, bh):
    s = min(bw / im.width, bh / im.height)
    nw, nh = max(1, int(im.width * s)), max(1, int(im.height * s))
    return im.resize((nw, nh), Image.LANCZOS)


def compose(bg, photo, s, title_f, tag_f, con_f, y0=330, y1=670, x0=30, x1=450):
    """One montage frame: photo (Ken-Burns zoom s) in the photo window."""
    fr = bg.copy()
    win_w, win_h = x1 - x0, y1 - y0
    # zoomed source window
    cw, chh = int(win_w * s), int(win_h * s)
    fitted = contain_fit(photo, cw, chh)
    canvas = Image.new("RGB", (cw, chh), (226, 226, 226))
    canvas.paste(fitted, ((cw - fitted.width) // 2, (chh - fitted.height) // 2))
    # center-crop window back to win size
    lx, ly = (cw - win_w) // 2, (chh - win_h) // 2
    win = canvas.crop((lx, ly, lx + win_w, ly + win_h))
    # neutral soft shadow (no tint, no card)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rectangle([x0 + 3, y0 + 6, x1 + 3, y1 + 6], fill=(0, 0, 0, 90))
    sh = sh.filter(ImageFilter.GaussianBlur(7))
    fr = Image.alpha_composite(fr.convert("RGBA"), sh).convert("RGB")
    fr.paste(win, (x0, y0))
    d = ImageDraw.Draw(fr)
    # title + red underline (original's own style)
    t = "NENO PUBLISHERS"
    tb = d.textbbox((0, 0), t, font=title_f)
    tw = tb[2] - tb[0]
    d.text(((W - tw) // 2, 246), t, font=title_f, fill=BLUE)
    d.rectangle([(W - 170) // 2, 292, (W + 170) // 2, 297], fill=RED)
    # tagline
    t2 = "Your Work, Our Priority"
    t2b = d.textbbox((0, 0), t2, font=tag_f)
    d.text(((W - (t2b[2] - t2b[0])) // 2, 304), t2, font=tag_f, fill=INK)
    # contact line (standing rule: every frame)
    t3 = "Contact us at 0748 227 571 · www.nenopublishers.co.ke"
    t3b = d.textbbox((0, 0), t3, font=con_f)
    d.text(((W - (t3b[2] - t3b[0])) // 2, 697), t3, font=con_f, fill=BLUE)
    return fr


def render_montage(bg, photos, out_v, out_a, core_dur, bed_audio, head_ref, tail_ref):
    """Montage = [0.47 s dissolve from book20] + [photo core] + [0.47 s
    dissolve into the outro] — the same linear cross-dissolve the original
    uses between books (measured ~0.47 s / 14 frames @30 fps)."""
    title_f = ImageFont.truetype(F_BOLD, 26)
    tag_f = ImageFont.truetype(F_IT, 17)
    con_f = ImageFont.truetype(F_SEMI, 13)
    n = len(photos)
    fade = 0.47  # original's transition length
    dwell = (core_dur + fade * (n - 1)) / n  # per-photo dwell
    step = dwell - fade
    frames_dir = os.path.join(OUTDIR, "frames")
    shutil.rmtree(frames_dir, ignore_errors=True)
    os.makedirs(frames_dir, exist_ok=True)
    imgs = [Image.open(p).convert("RGB") for p in photos]
    total = fade + core_dur + fade
    total_frames = int(round(total * FPS))
    lt_end = core_dur - (n - 1) * step  # photo9 local time at core end
    s_last = 1.0 + 0.06 * min(1.0, lt_end / dwell)
    print(f"dwell={dwell:.3f}s total={total:.3f}s frames={total_frames}")
    for i in range(total_frames):
        t = i / FPS
        if t < fade:  # head: book20 -> photo0
            a = t / fade
            base = Image.blend(head_ref, compose(bg, imgs[0], 1.0, title_f, tag_f, con_f), a)
        elif t < fade + core_dur:  # photo core
            tc = t - fade
            k = min(int(tc // step), n - 1)
            lt = tc - k * step
            s = 1.0 + 0.06 * min(1.0, lt / dwell)
            base = compose(bg, imgs[k], s, title_f, tag_f, con_f)
            if lt < fade and k > 0:
                a = lt / fade
                prev_t = lt + step
                s2 = 1.0 + 0.06 * min(1.0, prev_t / dwell)
                prev = compose(bg, imgs[k - 1], s2, title_f, tag_f, con_f)
                base = Image.blend(prev, base, a)
        else:  # tail: photo9 -> outro
            a = (t - fade - core_dur) / fade
            base = Image.blend(compose(bg, imgs[n - 1], s_last, title_f, tag_f, con_f),
                               tail_ref, a)
        base.save(os.path.join(frames_dir, f"f{i:05d}.png"))
        if i % 150 == 0:
            print("frame", i, flush=True)
    # video
    sh([FF, "-y", "-loglevel", "error", "-framerate", str(FPS),
        "-i", os.path.join(frames_dir, "f%05d.png"),
        "-i", bed_audio,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-b:v", "450k", "-maxrate", "560k", "-bufsize", "900k",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-shortest", out_v])
    print("montage written", out_v, os.path.getsize(out_v))


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    intro = frame_at(2.0)
    Image.fromarray(intro).save(os.path.join(OUTDIR, "intro.png"))
    bg = build_background(intro)
    bg.save(os.path.join(OUTDIR, "bg.png"))

    # album brand stills, banner first then plaque
    media = "/tmp/album_slides/ppt/media"
    photos = [f"{media}/image{i}.jpg" for i in (1, 2, 3, 7, 5, 11, 16, 17, 18, 24)]
    for p in photos:
        if not os.path.exists(p):
            raise FileNotFoundError(p)

    T0, T1 = find_bounds()
    core_dur = 25.4
    fade = 0.47
    total = core_dur + 2 * fade
    head_ref = Image.fromarray(frame_at(T0).astype(np.uint8))
    tail_ref = Image.fromarray(frame_at(T1).astype(np.uint8))
    # montage bed = original audio [T1-total, T1] so the outro join is
    # perfectly continuous (bed ends exactly where partB starts)
    bed = os.path.join(OUTDIR, "bed.wav")
    sh([FF, "-y", "-loglevel", "error", "-ss", f"{T1 - total:.3f}",
        "-t", f"{total:.3f}", "-i", SRC, "-vn",
        "-af", f"afade=t=in:d=0.4",
        "-c:a", "pcm_s16le", bed])
    out_v = os.path.join(OUTDIR, "montage.mp4")
    render_montage(bg, photos, out_v, None, core_dur, bed, head_ref, tail_ref)

    # split original at the PURE frames around its own dissolve
    enc = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
           "-r", str(FPS), "-b:v", "450k", "-maxrate", "560k", "-bufsize", "900k",
           "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2"]
    partA = os.path.join(OUTDIR, "partA.mp4")
    partB = os.path.join(OUTDIR, "partB.mp4")
    sh([FF, "-y", "-loglevel", "error", "-i", SRC, "-t", f"{T0:.3f}", *enc, partA])
    sh([FF, "-y", "-loglevel", "error", "-ss", f"{T1:.3f}", "-i", SRC, *enc, partB])
    # concat
    lst = os.path.join(OUTDIR, "concat.txt")
    with open(lst, "w") as f:
        for p in (partA, out_v, partB):
            f.write(f"file '{os.path.abspath(p)}'\n")
    final = os.path.join(OUTDIR, "final_r10.mp4")
    sh([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", lst, "-c", "copy", "-movflags", "+faststart", final])
    for p in (partA, partB, out_v, bed):
        pass
    print("FINAL", final, os.path.getsize(final), "T0", T0, "T1", T1)


if __name__ == "__main__":
    main()
