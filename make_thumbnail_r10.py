#!/usr/bin/env python3
"""Thumbnail for the r10 portfolio video (1080x1920, original's design language).

Follows the original intro/outro page: white textured paper, feather top-left,
inkwell bottom-right, NENO logo box top-center, big blue title + red underline,
all-20-covers grid, contact footer, blue bottom bar. Bans respected: no cards,
no gold/dashes, no AI signatures/lines/diamonds, no number badges.
"""
import os
import subprocess
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FF = imageio_ffmpeg.get_ffmpeg_exe()
SRC = "google_drive/Neno Publishers - Complete Book Portfolio.mp4"
OUT = "output/_work/r10/thumbnail_r10.png"
W, H = 1080, 1920
S = 2.25  # 480x854 -> 1080x1920

FDIR = "assets/fonts"
F_EXB = lambda s: ImageFont.truetype(f"{FDIR}/Poppins-ExtraBold.ttf", s)
F_BD = lambda s: ImageFont.truetype(f"{FDIR}/Poppins-Bold.ttf", s)
F_MD = lambda s: ImageFont.truetype(f"{FDIR}/Poppins-Medium.ttf", s)
F_SB = lambda s: ImageFont.truetype(f"{FDIR}/Poppins-SemiBold.ttf", s)

BLUE = (28, 78, 148)
RED = (207, 76, 82)
CYAN = (31, 163, 221)
GRAY = (110, 110, 110)
INK = (20, 20, 20)


def frame_at(t):
    raw = subprocess.run(
        [FF, "-loglevel", "error", "-ss", f"{t:.3f}", "-i", SRC, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True).stdout
    return Image.frombytes("RGB", (480, 854), raw)


def fit_font(text, path, size, max_w):
    while size > 10:
        f = ImageFont.truetype(path, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 2
    return ImageFont.truetype(path, 10)


def centered(img, canvas, x_c, y):
    canvas.paste(img, (int(x_c - img.width / 2), int(y)), img if img.mode == "RGBA" else None)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    intro = frame_at(2.0)

    # --- paper background (mirror-tiled patch) ---
    patch = intro.crop((20, 560, 300, 720)).resize(
        (int(280 * S), int(160 * S)), Image.LANCZOS)
    pw, ph = patch.size
    canvas = Image.new("RGB", (W, H))
    for iy in range(0, H + ph, ph):
        for ix in range(0, W + pw, pw):
            tile = patch
            if (ix // pw) % 2:
                tile = tile.transpose(Image.FLIP_LEFT_RIGHT)
            if (iy // ph) % 2:
                tile = tile.transpose(Image.FLIP_TOP_BOTTOM)
            canvas.paste(tile, (ix, iy))

    # --- feather top-left ---
    feather = intro.crop((0, 0, 170, 140)).resize(
        (int(170 * S), int(140 * S)), Image.LANCZOS)
    canvas.paste(feather, (6, 6))

    # --- inkwell bottom-right ---
    ink = intro.crop((300, 715, 480, 845)).resize(
        (int(180 * S), int(130 * S)), Image.LANCZOS)
    canvas.paste(ink, (W - ink.width - 10, 1600))

    # --- logo box (white box with the red NENO mark) ---
    a = np.asarray(intro).astype(int)
    white = (a[:, :, 0] >= 250) & (a[:, :, 1] >= 250) & (a[:, :, 2] >= 250)
    rows = np.where(white.sum(axis=1) >= 200)[0]
    cols = np.where(white.sum(axis=0) >= 60)[0]
    if len(rows) and len(cols):
        bbox = (cols[0], rows[0], cols[-1] + 1, rows[-1] + 1)
    else:
        bbox = (87, 116, 395, 261)
    logo = intro.crop(bbox)
    lw = 560
    lh = int(logo.height * lw / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    canvas.paste(logo, ((W - lw) // 2, 44))

    d = ImageDraw.Draw(canvas)

    # --- titles ---
    y = 44 + lh + 40
    t1 = "NENO PUBLISHERS"
    f1 = fit_font(t1, f"{FDIR}/Poppins-ExtraBold.ttf", 84, W - 120)
    d.text(((W - f1.getlength(t1)) / 2, y), t1, font=f1, fill=BLUE)
    y += int(f1.size * 1.15)
    # red underline (part of the original's design)
    uw = 360
    d.rectangle([(W - uw) // 2, y, (W + uw) // 2, y + 9], fill=RED)
    y += 34
    t2 = "COMPLETE BOOK COLLECTION"
    f2 = fit_font(t2, f"{FDIR}/Poppins-Bold.ttf", 46, W - 140)
    d.text(((W - f2.getlength(t2)) / 2, y), t2, font=f2, fill=INK)
    y += int(f2.size * 1.3)
    t3 = "Featuring all 20 titles"
    f3 = ImageFont.truetype(f"{FDIR}/Poppins-Medium.ttf", 36)
    d.text(((W - f3.getlength(t3)) / 2, y), t3, font=f3, fill=GRAY)
    y += int(f3.size * 1.6)

    # --- all 20 covers, 5 x 4 grid ---
    import glob
    covers = sorted(glob.glob("assets/books/*.jpg"))
    assert len(covers) == 20, len(covers)
    ncol, nrow, gap = 5, 4, 14
    y0 = max(y, 560)
    y_bot = 1516  # leave room for the contact footer
    cell_h = int((y_bot - y0 - (nrow - 1) * gap) / nrow)
    # derive cell_w from the first cover's aspect (contain-fit)
    ar = Image.open(covers[0]).size  # (w, h)
    cell_w = min(160, int(cell_h * ar[0] / ar[1]))
    grid_w = ncol * cell_w + (ncol - 1) * gap
    x0 = (W - grid_w) // 2
    # recenter vertically if the grid is shorter than the band
    y0 = y0 + ((y_bot - y0) - (nrow * cell_h + (nrow - 1) * gap)) // 2

    for i, path in enumerate(covers):
        r, c = divmod(i, ncol)
        cx = x0 + c * (cell_w + gap)
        cy = y0 + r * (cell_h + gap)
        im = Image.open(path).convert("RGB")
        scale = min(cell_w / im.width, cell_h / im.height)
        nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
        im = im.resize((nw, nh), Image.LANCZOS)
        ox, oy = cx + (cell_w - nw) // 2, cy + (cell_h - nh) // 2
        # neutral soft shadow only (books raw, no color changes)
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rectangle([ox + 5, oy + 9, ox + nw + 5, oy + nh + 9], fill=(0, 0, 0, 90))
        sh = sh.filter(ImageFilter.GaussianBlur(7))
        canvas = Image.alpha_composite(canvas.convert("RGBA"), sh).convert("RGB")
        canvas.paste(im, (ox, oy))
        d = ImageDraw.Draw(canvas)

    # --- contact footer (large, fully inside the frame) ---
    t4 = "Contact us at 0748 227 571 · www.nenopublishers.co.ke"
    f4 = fit_font(t4, f"{FDIR}/Poppins-SemiBold.ttf", 42, W - 80)
    d.text(((W - f4.getlength(t4)) / 2, 1548), t4, font=f4, fill=BLUE)

    # --- blue bottom bar ---
    d.rectangle([0, H - 16, W, H], fill=CYAN)

    canvas.save(OUT)
    print("saved", OUT, canvas.size)


if __name__ == "__main__":
    main()
