#!/usr/bin/env python3
"""
Neno Publishers — automated book-portfolio video renderer.

Builds a 1920x1080 / 30 fps H.264 MP4 (output/neno_publishers_portfolio.mp4)
from the assets/ directory:

  * 0:00-0:15  Intro  — deep-navy gradient, crisp white typography, a quick
                        0.6 s flash montage of every cover.
  * main       Books  — ~13 s each: cover on the left with a soft drop shadow
                        and a Ken Burns zoom (100% -> 107%), plus a white text
                        card that slides in on the right (title/author/desc).
  * transitions      — 0.8 s cross-dissolves alternating with subtle
                        directional slide (push) transitions.
  * outro      0:20   — services + contact placeholders.
  * audio             — assets/music/bg.mp3 looped seamlessly to the exact
                        video length at -15 dB, 2 s fade-in / 3 s fade-out.

Usage:
  python render_portfolio.py           # full render (~4:38)
  python render_portfolio.py --quick   # smoke test: 2 books, short scenes
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
BOOKS_DIR = ASSETS / "books"
BOOKS_JSON = ASSETS / "books.json"
MUSIC = ASSETS / "music" / "bg.mp3"
OUTPUT_DIR = ROOT / "output"
FINAL = OUTPUT_DIR / "neno_publishers_portfolio.mp4"

W, H, FPS = 1920, 1080, 30
NAVY_TOP = (10, 25, 47)        # #0A192F
NAVY_BOT = (17, 34, 64)        # #112240
WHITE = (255, 255, 255)
INK = (10, 25, 47)             # card title colour
GRAY = (74, 78, 88)            # card author colour
DARK = (51, 51, 51)            # card description colour

INTRO_DUR = 15.0
BOOK_DUR = 13.0                # per book
OUTRO_DUR = 20.0
TRANS = 0.8                    # cross-dissolve / slide length
ZOOM_END = 1.07                # Ken Burns 100% -> 107%
CARD_SLIDE = 0.9               # white card slide-in duration

COVER_H = 860                  # cover height inside a book scene
COVER_X = 300                  # cover left edge
CARD_W = 760                   # white text card width
CARD_X = 1060                  # white text card left edge (final position)

# outro contact placeholders — replace with real details when available
CONTACT = {
    "phone": "[phone number]",
    "email": "[email address]",
    "web": "[website address]",
    "address": "[physical address]",
}
SERVICES = "Publishing  \u2022  Editing  \u2022  Printing  \u2022  Proofreading"


# --------------------------------------------------------------------------
# small helpers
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
    candidates = [
        Path("/usr/share/fonts/truetype/dejavu") / name,
        Path("/usr/share/fonts/dejavu") / name,
        Path("/usr/share/fonts/TTF") / name,
        Path("/usr/local/share/fonts") / name,
        Path.home() / ".fonts" / name,
    ]
    for path in candidates:
        if path.exists():
            _font_cache[key] = ImageFont.truetype(str(path), size)
            return _font_cache[key]
    sys.exit(f"font not found: {name} (install fonts-dejavu-core)")


_GRADIENT_CACHE: Image.Image | None = None


def gradient_image(width=W, height=H) -> Image.Image:
    """Vertical deep-navy gradient #0A192F -> #112240 (cached — reused everywhere)."""
    global _GRADIENT_CACHE
    if _GRADIENT_CACHE is not None and width == W and height == H:
        return _GRADIENT_CACHE.copy()
    top = np.array(NAVY_TOP, dtype=np.float64)
    bot = np.array(NAVY_BOT, dtype=np.float64)
    t = np.linspace(0.0, 1.0, height)[:, None, None]
    rows = top * (1.0 - t) + bot * t
    arr = np.repeat(rows, width, axis=1).astype(np.uint8)
    img = Image.fromarray(arr)
    if width == W and height == H:
        _GRADIENT_CACHE = img
    return img


def wrap_text(draw, text, fnt, max_w):
    lines, cur = [], ""
    for word in str(text).split():
        trial = (cur + " " + word).strip()
        if not cur or draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_spaced(draw, cx, y, text, fnt, fill, spacing=8):
    """Horizontally centred text with manual letter-spacing."""
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill, anchor="lm")
        x += w + spacing
    return total


# --------------------------------------------------------------------------
# assets: books.json
# --------------------------------------------------------------------------
def load_books():
    if not BOOKS_DIR.is_dir():
        sys.exit(f"missing directory: {BOOKS_DIR}")
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    files = sorted(p for p in BOOKS_DIR.iterdir() if p.suffix.lower() in exts)
    if not files:
        sys.exit(f"no cover images found in {BOOKS_DIR}")

    meta = {}
    if BOOKS_JSON.exists():
        entries = json.loads(BOOKS_JSON.read_text(encoding="utf-8"))
        meta = {e["file"]: e for e in entries}
    else:
        template = [
            {
                "file": p.name,
                "title": p.stem.replace("_", " ").replace("-", " ").title(),
                "author": "Author Name",
                "description": "Short one- or two-sentence book description.",
            }
            for p in files
        ]
        BOOKS_JSON.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
        print(f"created template {BOOKS_JSON} — fill in titles/authors and re-run")

    books = []
    for p in files:
        m = meta.get(p.name, {})
        books.append({
            "path": p,
            "file": p.name,
            "title": m.get("title") or p.stem.replace("_", " ").replace("-", " ").title(),
            "author": (m.get("author") or "").strip(),
            "description": (m.get("description") or "").strip(),
        })
    return books


# --------------------------------------------------------------------------
# static artwork
# --------------------------------------------------------------------------
def book_base_frame(cover_path: Path) -> Image.Image:
    """Navy gradient + cover (soft drop shadow) at 100%, left/center."""
    bg = gradient_image()
    cov = Image.open(cover_path).convert("RGB")
    scale = COVER_H / cov.height
    cov = cov.resize((max(1, round(cov.width * scale)), COVER_H), Image.LANCZOS)
    x, y = COVER_X, (H - COVER_H) // 2

    mask = Image.new("L", bg.size, 0)
    mask.paste(Image.new("L", cov.size, 255), (x, y + 24))
    mask = mask.filter(ImageFilter.GaussianBlur(30))
    bg = Image.composite(Image.new("RGB", bg.size, (0, 0, 0)), bg,
                         mask.point(lambda v: int(v * 0.55)))
    bg.paste(cov, (x, y))
    return bg


def make_card(book, out_png: Path) -> tuple[Path, int, int]:
    """White rounded text card: title / accent / author / description."""
    pad, inner = 56, CARD_W - 112
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))

    title_fnt = font(True, 52)
    title_lines = wrap_text(probe, book["title"], title_fnt, inner)
    while len(title_lines) > 3 and title_fnt.size > 36:
        title_fnt = font(True, title_fnt.size - 6)
        title_lines = wrap_text(probe, book["title"], title_fnt, inner)

    author_fnt = font(False, 34)
    desc_fnt = font(False, 30)
    desc_lines = wrap_text(probe, book["description"], desc_fnt, inner) if book["description"] else []
    if len(desc_lines) > 7:
        desc_lines = desc_lines[:7]
        desc_lines[-1] = desc_lines[-1].rstrip(". ") + "\u2026"

    title_lh = title_fnt.size + 14
    desc_lh = 40
    title_h = len(title_lines) * title_lh
    author_h = (34 + 20) if book["author"] else 0
    desc_h = len(desc_lines) * desc_lh
    card_h = pad + title_h + 26 + 6 + 26 + author_h + desc_h + pad

    shadow_pad = 48
    canvas = Image.new("RGBA", (CARD_W + 2 * shadow_pad, card_h + 2 * shadow_pad), (0, 0, 0, 0))
    sh = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle(
        [shadow_pad, shadow_pad + 14, shadow_pad + CARD_W, shadow_pad + card_h + 14],
        radius=28, fill=200)
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    canvas = Image.composite(Image.new("RGBA", canvas.size, (0, 0, 0, 130)), canvas, sh)

    card = Image.new("RGBA", (CARD_W, card_h), (255, 255, 255, 255))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, CARD_W - 1, card_h - 1], radius=28, fill=(255, 255, 255, 255))

    y = pad
    for line in title_lines:
        d.text((pad, y), line, font=title_fnt, fill=INK, anchor="la")
        y += title_lh
    y += 26
    d.rectangle([pad, y, pad + 96, y + 6], fill=INK)
    y += 26
    if book["author"]:
        d.text((pad, y), book["author"], font=author_fnt, fill=GRAY, anchor="la")
        y += 34 + 20
    for line in desc_lines:
        d.text((pad, y), line, font=desc_fnt, fill=DARK, anchor="la")
        y += desc_lh

    canvas.alpha_composite(card, (shadow_pad, shadow_pad))
    canvas.save(out_png)
    return out_png, canvas.width, canvas.height


def make_intro_title_png(out_png: Path):
    img = Image.new("RGBA", (1500, 440), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f1, f2 = font(True, 112), font(True, 46)
    draw_spaced(d, 750, 140, "NENO PUBLISHERS", f1, WHITE, spacing=12)
    w = d.textlength("COMPLETE BOOK COLLECTION", font=f2)
    d.rectangle([750 - 70, 250, 750 + 70, 255], fill=WHITE)
    d.text((750, 330), "COMPLETE BOOK COLLECTION", font=f2, fill=WHITE, anchor="mm")
    _ = w
    img.save(out_png)


def make_intro_sub_png(out_png: Path):
    img = Image.new("RGBA", (1700, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f1, f2 = font(True, 56), font(False, 40)
    draw_spaced(d, 850, 130, "FEATURING ALL 20 TITLES", f1, WHITE, spacing=8)
    d.text((850, 270), SERVICES, font=f2, fill=(214, 224, 240), anchor="mm")
    img.save(out_png)


def make_outro_png(out_png: Path):
    img = Image.new("RGBA", (1700, 900), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f_head, f_sec, f_body = font(True, 92), font(True, 44), font(False, 38)
    draw_spaced(d, 850, 90, "NENO PUBLISHERS", f_head, WHITE, spacing=10)
    d.rectangle([850 - 80, 180, 850 + 80, 185], fill=WHITE)

    d.text((850, 280), "OUR SERVICES", font=f_sec, fill=WHITE, anchor="mm")
    d.text((850, 360), SERVICES, font=f_body, fill=(214, 224, 240), anchor="mm")

    d.text((850, 490), "CONTACT US", font=f_sec, fill=WHITE, anchor="mm")
    lines = [
        f"Call:   {CONTACT['phone']}",
        f"Email:  {CONTACT['email']}",
        f"Web:    {CONTACT['web']}",
        f"Visit:  {CONTACT['address']}",
    ]
    y = 580
    for line in lines:
        d.text((850, y), line, font=f_body, fill=WHITE, anchor="mm")
        y += 62
    img.save(out_png)


def make_flash_clip_image(cover_path: Path, out_png: Path, height=760):
    cov = Image.open(cover_path).convert("RGB")
    scale = height / cov.height
    cov = cov.resize((max(1, round(cov.width * scale)), height), Image.LANCZOS)
    frame = gradient_image()
    frame.paste(cov, ((W - cov.width) // 2, (H - height) // 2))
    frame.save(out_png)
    return frame


# --------------------------------------------------------------------------
# ffmpeg pieces
# --------------------------------------------------------------------------
def render_zoom(base_png: Path, out_mp4: Path, cx: int, frames: int):
    """Ken Burns: slow zoom 100% -> ZOOM_END anchored near the cover."""
    if out_mp4.exists():
        return
    z = ZOOM_END - 1.0
    vf = (
        f"zoompan=z='1+{z:.4f}*on/{frames}':"
        f"x='max(0,min(iw-iw/zoom,{cx}-(iw/zoom/2)))':"
        f"y='max(0,min(ih-ih/zoom,540-(ih/zoom/2)))':"
        f"d={frames}:s={W}x{H}:fps={FPS}"
    )
    run([FFMPEG, "-y", "-loglevel", "error", "-i", str(base_png),
         "-vf", vf, "-frames:v", str(frames),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-pix_fmt", "yuv420p", str(out_mp4)])


def probe_duration(path: Path) -> float:
    # `ffmpeg -i` with no output always exits 1 — read stderr directly
    proc = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr or "")
    if not m:
        sys.exit(f"could not read duration of {path}")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


def build_audio_track(total: float, out_wav: Path):
    """Loop bg.mp3 seamlessly (crossfade at loop points), -15 dB, fades."""
    if out_wav.exists():
        return
    src_len = probe_duration(MUSIC)
    xf = 1.0
    n = max(2, math.ceil((total - xf) / (src_len - xf)))

    inputs = []
    for _ in range(n):
        inputs += ["-i", str(MUSIC)]

    if n == 2:
        chain = "[0:a][1:a]acrossfade=d=1"
    else:
        parts, prev = [], "[0:a]"
        for i in range(1, n):
            label = f"[c{i}]" if i < n - 1 else "[mix]"
            parts.append(f"{prev}[{i}:a]acrossfade=d=1{label}")
            prev = label
        chain = ";".join(parts)

    fc = (f"{chain},volume=-15dB,"
          f"afade=t=in:st=0:d=2,afade=t=out:st={total - 3:.3f}:d=3[a]")
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", fc, "-map", "[a]",
         "-t", f"{total:.3f}", "-c:a", "pcm_s16le",
         "-ar", "44100", "-ac", "2", str(out_wav)])


# --------------------------------------------------------------------------
# scenes
# --------------------------------------------------------------------------
def write_scene(clip, path: Path, label: str):
    """Render one scene on its own — keeps peak memory low (moviepy
    CompositeVideoClip objects are expensive, so never hold many at once)."""
    if not path.exists():
        clip.write_videofile(
            str(path), fps=FPS, codec="libx264", audio=False,
            preset="faster", pixel_format="yuv420p",
            ffmpeg_params=["-crf", "16"], threads=2, logger=None)
    print(f"  scene {label} -> {path.name}", flush=True)


def ffmpeg_xfade(files, durs, out: Path):
    """Join scenes: 0.8 s cross-dissolves alternating with directional slides."""
    inputs = []
    for f in files:
        inputs += ["-i", str(f)]
    parts, prev, acc = [], "[0:v]", durs[0]
    for k in range(1, len(files)):
        offset = acc - TRANS * k
        transition = "fade" if k % 2 == 1 else "slideleft"
        label = f"[v{k}]" if k < len(files) - 1 else "[vout]"
        parts.append(f"{prev}[{k}:v]xfade=transition={transition}:"
                     f"duration={TRANS}:offset={offset:.3f}{label}")
        prev = label
        acc += durs[k]
    run([FFMPEG, "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(parts), "-map", "[vout]",
         "-c:v", "libx264", "-preset", "faster", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", "30", str(out)])


def build_intro(books, work: Path):
    from moviepy import ImageClip, CompositeVideoClip, vfx

    grad = ImageClip(np.array(gradient_image())).with_duration(INTRO_DUR)

    title = (ImageClip(np.array(Image.open(work / "intro_title.png")))
             .with_start(0.8).with_duration(6.2)
             .with_effects([vfx.CrossFadeIn(TRANS)]))
    sub = (ImageClip(np.array(Image.open(work / "intro_sub.png")))
           .with_start(6.2).with_duration(6.8)
           .with_effects([vfx.CrossFadeIn(TRANS)]))
    # gradient-only layer fades the typography back out before the flash
    clear = (ImageClip(np.array(gradient_image()))
             .with_start(12.2).with_duration(2.8)
             .with_effects([vfx.CrossFadeIn(TRANS)]))

    # 0.6 s flash montage: every cover, exactly one frame each
    layers = [grad, title, sub, clear]
    flash_start_frame = round(13.4 * FPS)          # 402 -> 13.4 s
    for i, book in enumerate(books):
        png = work / f"flash_{i:02d}.png"
        make_flash_clip_image(book["path"], png)
        layers.append(
            ImageClip(np.array(Image.open(png)))
            .with_start((flash_start_frame + i) / FPS)
            .with_duration(1.0 / FPS))

    return CompositeVideoClip(layers, size=(W, H)).with_duration(INTRO_DUR)


def build_book_scene(zoom_mp4: Path, card_png: Path, card_size):
    from moviepy import ImageClip, CompositeVideoClip, VideoFileClip

    vid = VideoFileClip(str(zoom_mp4))

    _, cw, ch = card_size
    card_y = (H - ch) // 2

    def card_pos(t):
        p = min(t / CARD_SLIDE, 1.0)
        e = 1 - (1 - p) ** 3                      # easeOutCubic slide-in
        x = CARD_X + (W - CARD_X) * (1 - e)
        return (int(round(x)), card_y)

    card = (ImageClip(str(card_png))
            .with_start(CARD_SLIDE)
            .with_duration(BOOK_DUR - CARD_SLIDE)
            .with_position(card_pos))

    return CompositeVideoClip([vid, card], size=(W, H)).with_duration(BOOK_DUR)


def build_outro(work: Path):
    from moviepy import ImageClip, CompositeVideoClip, vfx

    grad = ImageClip(np.array(gradient_image())).with_duration(OUTRO_DUR)
    txt = (ImageClip(np.array(Image.open(work / "outro.png")))
           .with_start(0.4).with_duration(OUTRO_DUR - 0.4)
           .with_effects([vfx.CrossFadeIn(TRANS)]))
    return CompositeVideoClip([grad, txt], size=(W, H)).with_duration(OUTRO_DUR)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    global INTRO_DUR, BOOK_DUR, OUTRO_DUR

    ap = argparse.ArgumentParser(description="Render the Neno Publishers portfolio video")
    ap.add_argument("--quick", action="store_true",
                    help="smoke test: 2 books with shortened scenes")
    args = ap.parse_args()

    if args.quick:
        INTRO_DUR, BOOK_DUR, OUTRO_DUR = 5.0, 4.0, 5.0

    from moviepy import ImageClip  # noqa: F401  (fail early if moviepy missing)

    books = load_books()
    if args.quick:
        books = books[:2]
    print(f"books: {len(books)} | intro {INTRO_DUR}s | book {BOOK_DUR}s | outro {OUTRO_DUR}s")

    OUTPUT_DIR.mkdir(exist_ok=True)
    work = OUTPUT_DIR / "_work"
    for sub in ("base", "zoom", "cards"):
        (work / sub).mkdir(parents=True, exist_ok=True)

    # static artwork
    make_intro_title_png(work / "intro_title.png")
    make_intro_sub_png(work / "intro_sub.png")
    make_outro_png(work / "outro.png")

    # per-book base frame -> Ken Burns clip, plus text card
    frames = round(BOOK_DUR * FPS)
    book_assets = []
    for i, book in enumerate(books, 1):
        base = work / "base" / f"{i:02d}.png"
        if not base.exists():
            book_base_frame(book["path"]).save(base)

        cov = Image.open(book["path"])
        cov_w = round(cov.width * (COVER_H / cov.height))
        cx = COVER_X + cov_w // 2

        zoom = work / "zoom" / f"{i:02d}_{frames}f.mp4"
        render_zoom(base, zoom, cx, frames)

        card_png = work / "cards" / f"{i:02d}.png"
        card_size = make_card(book, card_png)
        book_assets.append((zoom, card_png, card_size))
        print(f"  [{i:02d}/{len(books)}] {book['title'][:52]}")

    # render each scene on its own (low memory), then join with ffmpeg xfade
    import gc

    scenes_dir = work / "scenes"
    scenes_dir.mkdir(exist_ok=True)
    scene_files = []

    def render_scene(clip, name, label):
        path = scenes_dir / f"{name}_{round(clip.duration * FPS)}f.mp4"
        write_scene(clip, path, label)
        scene_files.append(path)
        del clip
        gc.collect()

    print("rendering scenes ...")
    render_scene(build_intro(books, work), "00", "intro")
    for i, (zoom, card_png, card_size) in enumerate(book_assets, 1):
        render_scene(build_book_scene(zoom, card_png, card_size),
                     f"{i:02d}", f"book {i}/{len(books)}")
    render_scene(build_outro(work), "21", "outro")

    durations = [probe_duration(p) for p in scene_files]
    total = sum(durations) - TRANS * (len(durations) - 1)
    print(f"total duration: {total:.2f}s ({int(total // 60)}:{total % 60:05.2f})")

    silent = OUTPUT_DIR / "_video_silent.mp4"
    print("joining scenes (cross-dissolves + slides) ...")
    ffmpeg_xfade(scene_files, durations, silent)

    # looped, faded background music (keyed by duration — never reuse a stale track)
    print("building audio track ...")
    track = OUTPUT_DIR / f"_bg_track_{total:.2f}.wav"
    build_audio_track(total, track)

    print("muxing final file ...")
    run([FFMPEG, "-y", "-loglevel", "error",
         "-i", str(silent), "-i", str(track),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-shortest", str(FINAL)])

    size = FINAL.stat().st_size
    print(f"\ndone -> {FINAL}  ({size / 1e6:.1f} MB, {total:.1f}s)")


if __name__ == "__main__":
    main()
