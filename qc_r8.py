#!/usr/bin/env python3
"""Numeric QC for the r8 full render (no vision needed)."""
import subprocess, re, sys
import numpy as np

FF = "/usr/local/lib/python3.11/dist-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2"
V = "output/neno_publishers_portfolio.mp4"
FPS = 25.0

def frame(t):
    raw = subprocess.run([FF, "-loglevel", "error", "-ss", f"{t:.3f}", "-i", V,
                          "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-"], capture_output=True).stdout
    assert len(raw) == 1920 * 1080 * 3, f"bad frame at {t}: {len(raw)}"
    return np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3).astype(int)

ok = True
def chk(name, cond, info=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("  " + info if info else ""))

def wf(f, y0, y1, x0, x1, thr=220):
    return (f[y0:y1, x0:x1].min(axis=2) >= thr).mean()

def bands(f, y0, y1, x0, x1, thr=220, minf=0.01):
    out = []
    for y in range(y0, y1):
        if wf(f, y, y + 1, x0, x1, thr) > minf:
            if out and y == out[-1][1] + 1:
                out[-1][1] = y
            else:
                out.append([y, y])
    return out

def real_lines(blist, gap=20):
    """Merge fragments separated by < gap px into logical text lines."""
    merged = []
    for b in blist:
        if merged and b[0] - merged[-1][1] <= gap:
            merged[-1][1] = b[1]
        else:
            merged.append(list(b))
    return merged

# ---- timeline (xfade offset_k = sum(durs[:k]) - 0.8*k)
D = [14.0] + [12.0] * 20 + [14.0, 24.0, 22.0, 20.0]
starts = []
acc, sub = 0.0, 0.0
for k in range(25):
    if k:
        acc += D[k - 1]
        sub += 0.8
    starts.append(acc - sub)
# starts: intro 0, book0..19, mid, scroll, mont, outro
book_s = starts[1:21]
mid_s, scroll_s, mont_s, outro_s = starts[21], starts[22], starts[23], starts[24]
total = starts[24] + D[24]
print(f"timeline ok: total={total:.2f}s books[0]={book_s[0]} mid={mid_s} "
      f"scroll={scroll_s} mont={mont_s} outro={outro_s}")

# ---- duration
d = re.search(r"Duration: (\d+):(\d+):([\d.]+)",
              subprocess.run([FF, "-i", V], capture_output=True, text=True).stderr)
secs = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3))
chk("duration 314-316s", 314 <= secs <= 316, f"{secs:.2f}")

# ---- intro
f = frame(7.0)
chk("intro contact", wf(f, 1795, 1865, 60, 1020) > 0.02, f"wf={wf(f,1795,1865,60,1020):.3f}")
hl = real_lines(bands(f, 650, 880, 40, 1040, 235))
chk("intro headline", len(hl) == 1 and hl[0][1] - hl[0][0] >= 55, f"{hl}")
chk("intro sub", len(real_lines(bands(f, 885, 975, 60, 1020, 235))) >= 1)
chk("intro pills", len(real_lines(bands(f, 990, 1090, 150, 930, 200))) >= 1)
std = f[200:500, 850:1050].std()
chk("intro bg texture", std > 4, f"std={std:.1f}")

# ---- all 20 books: contact, wordmark, hero, title lines, author
for k in range(20):
    t = book_s[k] + 6.0
    f = frame(t)
    chk(f"book{k+1:02d} contact", wf(f, 1795, 1865, 60, 1020) > 0.02,
        f"wf={wf(f,1795,1865,60,1020):.3f}")
    chk(f"book{k+1:02d} wordmark", wf(f, 58, 148, 300, 780) > 0.02,
        f"wf={wf(f,58,148,300,780):.3f}")
    # hero: cover art present mid-frame (colorful pixels vs photo bg)
    hero = f[430:1230, 300:1000]
    sat = (hero.max(axis=2) - hero.min(axis=2)).mean()
    chk(f"book{k+1:02d} hero", hero.std() > 18, f"std={hero.std():.1f} sat={sat:.1f}")
    # title lines: merged bands, separated >=20px, all above 1760
    tl = real_lines(bands(f, 1330, 1770, 235, 1065, 235, 0.012), gap=24)
    tl = [b for b in tl if b[1] - b[0] >= 14]   # drop1-2px noise
    chk(f"book{k+1:02d} title>=1line", len(tl) >= 1, f"{tl}")
    if len(tl) >= 2:
        sep = all(tl[i + 1][0] - tl[i][1] >= 18 for i in range(len(tl) - 1))
        chk(f"book{k+1:02d} title lines separated", sep, f"{tl}")
        chk(f"book{k+1:02d} title <=3lines", len(tl) <= 3, f"n={len(tl)}")
    if tl:
        chk(f"book{k+1:02d} title above footer", tl[-1][1] < 1770, f"bottom={tl[-1][1]}")

# ---- mid scene
f = frame(mid_s + 7.0)
chk("mid contact", wf(f, 1795, 1865, 60, 1020) > 0.02, f"wf={wf(f,1795,1865,60,1020):.3f}")
hl = real_lines(bands(f, 600, 960, 60, 1020, 235, 0.012))
chk("mid headline 2 lines", len(hl) == 2, f"{hl}")
if len(hl) == 2:
    chk("mid headline separated", hl[1][0] - hl[0][1] >= 40, f"gap={hl[1][0]-hl[0][1]}")
chk("mid sub", len(real_lines(bands(f, 975, 1075, 60, 1020, 235))) >= 1)
chk("mid pill", len(real_lines(bands(f, 1100, 1215, 150, 930, 200))) >= 1)
chk("mid bg texture", f[200:500, 850:1050].std() > 4, f"std={f[200:500,850:1050].std():.1f}")

# ---- scroll: pages + text + contact
f = frame(scroll_s + 12.0)
bright = (f.mean(axis=2) > 200).mean()
chk("scroll pages visible", bright > 0.08, f"bright={bright:.3f}")
dark = (f[400:1500, 250:830].max(axis=2) < 120).mean()
chk("scroll page text", dark > 0.01, f"dark={dark:.3f}")
chk("scroll contact", wf(f, 1795, 1865, 60, 1020) > 0.02, f"wf={wf(f,1795,1865,60,1020):.3f}")

# ---- montage: title/author on beat + contact
# beats local: t0=0.3 + k*0.95; sample 3 beats
for k in (3, 11, 17):
    lt = 0.3 + k * 0.95 + 0.45
    f = frame(mont_s + lt)
    tl = real_lines(bands(f, 1330, 1690, 60, 1020, 235, 0.012))
    tl = [b for b in tl if b[1] - b[0] >= 14]
    chk(f"mont beat{k} title", len(tl) >= 1, f"{tl}")
    chk(f"mont beat{k} contact", wf(f, 1795, 1865, 60, 1020) > 0.02,
        f"wf={wf(f,1795,1865,60,1020):.3f}")
f = frame(mont_s + 10.4)
chk("mont bg texture", f[200:500, 850:1050].std() > 3, f"std={f[200:500,850:1050].std():.1f}")

# ---- outro
f = frame(outro_s + 9.0)
chk("outro contact", wf(f, 1795, 1865, 60, 1020) > 0.02, f"wf={wf(f,1795,1865,60,1020):.3f}")
sl = real_lines(bands(f, 640, 890, 60, 1020, 235, 0.015))
chk("outro serif", len(sl) == 1 and sl[0][1] - sl[0][0] >= 70, f"{sl}")
chk("outro sub", len(real_lines(bands(f, 900, 1015, 60, 1020, 235, 0.012))) >= 1)
chk("outro bg texture", f[200:500, 850:1050].std() > 4, f"std={f[200:500,850:1050].std():.1f}")

# ---- joins non-black (sampled) + last frame
for idx in (1, 8, 21, 22, 23, 24):
    t = starts[idx] + 0.4
    m = frame(t).mean()
    chk(f"join@{t:.1f} non-black", m > 10, f"mean={m:.1f}")
last = frame(secs - 0.2).mean()
chk("last frame black", last < 3, f"mean={last:.1f}")

# ---- audio
r = subprocess.run([FF, "-i", V, "-af", "volumedetect", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
mean = float(re.search(r"mean_volume: ([-\d.]+) dB", r).group(1))
maxv = float(re.search(r"max_volume: ([-\d.]+) dB", r).group(1))
chk("audio lively mean -16..-12", -16 <= mean <= -12, f"mean={mean}")
chk("audio max >= -6", maxv >= -6, f"max={maxv}")

# ---- size
import os
sz = os.path.getsize(V)
chk("file <= 100 MiB", sz <= 104857600, f"{sz} bytes ({sz/1e6:.1f} MB)")

print("\n" + ("ALL PASS" if ok else "SOME FAIL"))
sys.exit(0 if ok else 1)
