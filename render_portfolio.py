#!/usr/bin/env python3
"""
Neno Publishers — vertical book-reel renderer (1080x1920, 9:16).

  * intro card  (4 s: 3 s hold + 1 s fade) — "Neno Publishers", bold white
    on a dark warm background
  * 20 book slides (6 s each: 5 s hold + 1 s fade) — the cover perfectly
    still and centred over a soft, blurred, warm-neutral copy of itself
  * outro card  (3 s) — "Explore our full catalogue" with the Neno
    Publishers name below
  * every boundary is a gentle 1.0 s cross-dissolve (no movement at all)
  * audio: assets/music/bg.mp3 looped to the exact length at -15 dB,
    2 s fade-in / 3 s fade-out

Each scene is rendered on its own (low memory), then ffmpeg xfade joins them.

Usage:
  python render_portfolio.py           # full render
  python render_portfolio.py --quick   # smoke test: 2 books
"""

import argparse
import gc
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
BOOKS_DIR = ASSETS / "books"
MUSIC = ASSETS / "music" / "bg.mp3"
OUTPUT_DIR = ROOT / "output"
FINAL = OUTPUT_DIR / "neno_publishers_portfolio.mp4"

W, H, FPS = 1080, 1920, 30
TRANS = 1.0                  # gentle cross-dissolve length
INTRO_DUR = 4.0              # 3 s hold + 1 s fade out
BOOK_DUR = 6.0               # 5 s hold + 1 s fade out
OUTRO_DUR = 3.0              # 3 s (fades in from the last book)

WARM_DARK_TOP = (36, 27, 20)  # dark warm background, top
WARM_DARK_BOT = (22, 16, 11)  # dark warm background, bottom
VEIL = (255, 250, 242)        # warm-white veil for the background blur

FG_MAX_W, FG_MAX_H = 864, 1306   # centred cover bounds (80% x 68%)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def find_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        sys.exit("ffmpeg not found — install ffmpeg or imageio-ffmpeg")


FFMPEG = find_ffmpeg()


def run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr[-4000:] + "\n")
        sys.exit(f"command failed ({proc.returncode}): {' '.join(map(str, cmd[:6]))} ...")
    return proc


_font_cache = {}


def font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    key = (bold, size)
    if key in _font_cache:
        return _font_cache[key]
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for base in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
                 "/usr/share/fonts/TTF", "/usr/local/share/fonts"):
        path = Path(base) / name
        if path.exists():
            _font_cache[key] = ImageFont.truetype(str(path), size)
            return _font_cache[key]
    sys.exit(f"font not found: {name} (install fonts-dejavu-core)")


def probe_duration(path: Path) -> float:
    # `ffmpeg -i` with no output always exits 1 — read stderr directly
    proc = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr or "")
    if not m:
        sys.exit(f"could not read duration of {path}")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


def build_audio_track(total: float, out_wav: Path):
    """bg.mp3 at -15 dB, 2 s fade-in / 3 s fade-out, looped if ever needed."""
    if out_wav.exists():
        return
    src_len = probe_duration(MUSIC)
    xf = 1.0
    n = max(1, math.ceil((total - xf) / (src_len - xf))) if total > src_len else 1

    inputs = []
    for _ in range(n):
        inputs += ["-i", str(MUSIC)]

    if n <= 1:
        chain = "[0:a]"
    elif n == 2:
        chain = "[0:a][1:a]acrossfade=d=1"
    else:
        parts, prev = [], "[0:a]"
        for i in range(1, n):
            label = f"[c{i}]" if i < n - 1 else "[mix]"
            parts.append(f"{prev}[{i}:a]acrossfade=d=1{label}")
            prev = label
        chain = ";".join(parts)

    fade = (f"volume=-15dB,afade=t=in:st=0:d=2,"
            f"afade=t=out:st={total - 3:.3f}:d=3")
    fc = f"[0:a]{fade}[a]" if n <= 1 else f"{chain},{fade}[a]"
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", fc, "-map", "[a]",
         "-t", f"{total:.3f}", "-c:a", "pcm_s16le",
         "-ar", "44100", "-ac", "2", str(out_wav)])


def draw_spaced(draw, cx, y, text, fnt, fill, spacing=6):
    """Horizontally centred text with manual letter-spacing."""
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill, anchor="lm")
        x += w + spacing


# --------------------------------------------------------------------------
# stills
# --------------------------------------------------------------------------
def warm_dark_bg() -> Image.Image:
    top = np.array(WARM_DARK_TOP, dtype=np.float64)
    bot = np.array(WARM_DARK_BOT, dtype=np.float64)
    t = np.linspace(0.0, 1.0, H)[:, None, None]
    rows = top * (1.0 - t) + bot * t
    return Image.fromarray(np.repeat(rows, W, axis=1).astype(np.uint8))


def make_intro_png(path: Path):
    img = warm_dark_bg()
    d = ImageDraw.Draw(img)
    draw_spaced(d, W // 2, H // 2, "Neno Publishers",
                font(True, 100), (255, 255, 255), spacing=8)
    img.save(path)


def make_outro_png(path: Path):
    img = warm_dark_bg()
    d = ImageDraw.Draw(img)
    draw_spaced(d, W // 2, H // 2 - 60, "Explore our full catalogue",
                font(True, 66), (255, 255, 255), spacing=4)
    draw_spaced(d, W // 2, H // 2 + 90, "Neno Publishers",
                font(True, 46), (255, 255, 255), spacing=6)
    img.save(path)


def book_slide(cover_path: Path, path: Path):
    """Still slide: warm blurred cover background + centred cover, soft shadow."""
    cov = Image.open(cover_path).convert("RGB")

    # background: cover-filling crop, heavy blur, warm neutral treatment
    bg = ImageOps.fit(cov, (W, H), method=Image.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(70))
    bg = ImageEnhance.Brightness(bg).enhance(1.05)
    bg = ImageEnhance.Color(bg).enhance(0.82)
    bg = Image.blend(bg, Image.new("RGB", (W, H), VEIL), 0.15)

    # foreground: cover centred, perfectly still, soft drop shadow
    fg = ImageOps.contain(cov, (FG_MAX_W, FG_MAX_H), method=Image.LANCZOS)
    x, y = (W - fg.width) // 2, (H - fg.height) // 2

    mask = Image.new("L", (W, H), 0)
    mask.paste(Image.new("L", fg.size, 255), (x, y + 20))
    mask = mask.filter(ImageFilter.GaussianBlur(42))
    bg = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), bg,
                         mask.point(lambda v: int(v * 0.50)))
    bg.paste(fg, (x, y))
    bg.save(path)


# --------------------------------------------------------------------------
# scene rendering + join
# --------------------------------------------------------------------------
def write_scene(clip, path: Path, label: str):
    if not path.exists():
        clip.write_videofile(
            str(path), fps=FPS, codec="libx264", audio=False,
            preset="faster", pixel_format="yuv420p",
            ffmpeg_params=["-crf", "16"], threads=2, logger=None)
    print(f"  scene {label} -> {path.name}", flush=True)


def ffmpeg_xfade(files, durs, out: Path):
    """Join scenes with gentle 1.0 s cross-dissolves only."""
    inputs = []
    for f in files:
        inputs += ["-i", str(f)]
    parts, prev, acc = [], "[0:v]", durs[0]
    for k in range(1, len(files)):
        offset = acc - TRANS * k
        label = f"[v{k}]" if k < len(files) - 1 else "[vout]"
        parts.append(f"{prev}[{k}:v]xfade=transition=fade:duration={TRANS}:"
                     f"offset={offset:.3f}{label}")
        prev = label
        acc += durs[k]
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(parts), "-map", "[vout]",
         "-c:v", "libx264", "-preset", "faster", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", "30", str(out)])


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Render the Neno Publishers vertical reel")
    ap.add_argument("--quick", action="store_true",
                    help="smoke test: 2 books")
    args = ap.parse_args()

    exts = {".jpg", ".jpeg", ".png", ".webp"}
    books = sorted(p for p in BOOKS_DIR.iterdir() if p.suffix.lower() in exts)
    if not books:
        sys.exit(f"no cover images found in {BOOKS_DIR}")
    if args.quick:
        books = books[:2]
    print(f"books: {len(books)} | intro {INTRO_DUR}s | book {BOOK_DUR}s | outro {OUTRO_DUR}s")

    OUTPUT_DIR.mkdir(exist_ok=True)
    work = OUTPUT_DIR / "_work"
    scenes_dir = work / "scenes"
    slides_dir = work / "slides"
    for d in (scenes_dir, slides_dir):
        d.mkdir(parents=True, exist_ok=True)

    from moviepy import ImageClip

    # stills
    intro_png, outro_png = work / "intro.png", work / "outro.png"
    make_intro_png(intro_png)
    make_outro_png(outro_png)
    slide_pngs = []
    for i, b in enumerate(books, 1):
        p = slides_dir / f"{i:02d}.png"
        book_slide(b, p)
        slide_pngs.append(p)
    print("stills ready", flush=True)

    # scenes (one at a time — low memory)
    scene_files = []

    def render_scene(png: Path, dur: float, name: str, label: str):
        path = scenes_dir / f"{name}_{round(dur * FPS)}f.mp4"
        write_scene(ImageClip(str(png)).with_duration(dur), path, label)
        scene_files.append(path)
        gc.collect()

    print("rendering scenes ...", flush=True)
    render_scene(intro_png, INTRO_DUR, "00", "intro")
    for i, p in enumerate(slide_pngs, 1):
        render_scene(p, BOOK_DUR, f"{i:02d}", f"book {i}/{len(books)}")
    render_scene(outro_png, OUTRO_DUR, "21", "outro")

    durations = [probe_duration(p) for p in scene_files]
    total = sum(durations) - TRANS * (len(durations) - 1)
    print(f"total duration: {total:.2f}s ({int(total // 60)}:{total % 60:05.2f})", flush=True)

    silent = OUTPUT_DIR / "_video_silent.mp4"
    print("joining scenes (cross-dissolves) ...", flush=True)
    ffmpeg_xfade(scene_files, durations, silent)

    print("building audio track ...", flush=True)
    track = OUTPUT_DIR / f"_bg_track_{total:.2f}.wav"
    build_audio_track(total, track)

    print("muxing final file ...", flush=True)
    run([FFMPEG, "-y", "-loglevel", "error",
         "-i", str(silent), "-i", str(track),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-shortest", str(FINAL)])

    size = FINAL.stat().st_size
    print(f"\ndone -> {FINAL}  ({size / 1e6:.1f} MB, {total:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
