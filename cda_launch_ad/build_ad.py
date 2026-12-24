"""CHRISCO Digital Academy launch ad - 2D motion build (Pillow + ffmpeg).
1080x1920, 24 fps, 684 frames (28.5 s), 120 BPM (12 frames per beat), every cut on a beat.
"""
import math, os, random, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import imageio_ffmpeg

W, H, FPS, N = 1080, 1920, 24, 684
ROOT = '/home/user/Videos/cda_launch_ad'
ASSETS = ROOT + '/assets'
OUT = ROOT + '/out'
POSTER = '/tmp/arena-coding-uploads/image_e61a7f43.jpg'
AUD = OUT + '/music.wav'
MP4 = OUT + '/CDA_Christmas_Launch_Ad_1080x1920_24fps.mp4'
FF = imageio_ffmpeg.get_ffmpeg_exe()
os.makedirs(ASSETS, exist_ok=True); os.makedirs(OUT, exist_ok=True)

RED = (139, 0, 0); DEEP = (96, 0, 0); GOLD = (255, 199, 44); CREAM = (250, 244, 230)
WHITE = (255, 255, 255); BLUSH = (176, 52, 62); SKY = (135, 200, 235); MINT = (168, 230, 207)
GREEN = (34, 120, 70); INK = (40, 30, 28); DGREEN = (30, 110, 70)
BOLD = '/home/user/Videos/cda_launch_ad/fonts/Poppins-Bold.ttf'
SERIF = '/home/user/Videos/cda_launch_ad/fonts/GreatVibes.ttf'

# ---------- helpers ----------
_fc = {}
def F(path, size):
    k = (path, int(size))
    if k not in _fc:
        _fc[k] = ImageFont.truetype(path, int(size))
    return _fc[k]

def fit(s, path, maxw, size=220):
    while size > 12 and F(path, size).getlength(s) > maxw:
        size -= 2
    return size

def p(f, a, d):
    return min(1.0, max(0.0, (f - a) / float(d)))

def ease_out_back(t):
    """Anticipation dip (-6%) then overshoot and settle, for hero entries."""
    t = min(max(t, 0.0), 1.0)
    if t <= 0: return 0.0
    dip = -0.06 * math.sin(math.pi * min(t / 0.25, 1.0)) * (1 - min(t / 0.25, 1.0))
    return dip + 1 - math.exp(-6.5 * t) * (math.cos(10 * t) + 0.5 * math.sin(10 * t))

def ease_out(t):
    """Damped-spring settle: overshoot ~6% then settle (replaces plain cubic ease-out)."""
    t = min(max(t, 0.0), 1.0)
    if t <= 0: return 0.0
    return 1 - math.exp(-7 * t) * (math.cos(11 * t) + 0.4 * math.sin(11 * t))

def lerp(a, b, t):
    return a + (b - a) * t

def sim(y0, floor, delay, n, g=None, e=0.42):
    """Rigid vertical drop with gravity and restitution; holds y0 until delay.
    Gravity is solved so the object reaches the floor ~72% into the shot (lands on screen)."""
    if g is None:
        T = max(4.0, n * 0.72 - delay)
        g = 2.0 * (floor - y0) / (T * T)
    ys, y, v = [], y0, 0.0
    for f in range(n):
        if f < delay:
            ys.append(y0); continue
        v += g; y += v
        if y >= floor:
            y = floor; v = -v * e
            if abs(v) < 1.2: v = 0.0
        ys.append(y)
    return ys

def grad_img(w, h, phase=0.0):
    t = (np.linspace(0, 1, h) + phase) % 1.0
    t = t[:, None]
    c1 = np.array([255, 240, 170.]); c2 = np.array([255, 199, 44.]); c3 = np.array([176, 110, 18.])
    col = np.where(t < 0.5, c3 + (c2 - c3) * (t * 2), c2 + (c1 - c2) * ((t - 0.5) * 2))
    arr = np.repeat(col[:, None, :], w, axis=1).astype(np.uint8)
    return Image.fromarray(arr, 'RGB').convert('RGBA')

def text(s, size, color, path=BOLD, grad=False, phase=0.0, shadow=True):
    f = F(path, size)
    l, t, r, b = f.getbbox(s)
    w, h = r - l + 20, b - t + 20
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).text((10 - l, 10 - t), s, font=f, fill=255)
    if grad:
        layer = grad_img(w, h, phase)
    else:
        layer = Image.new('RGBA', (w, h), tuple(color) + (255,))
    layer.putalpha(mask)
    if not shadow:
        return layer
    out = Image.new('RGBA', (w + 30, h + 30), (0, 0, 0, 0))
    sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sh.putalpha(mask.filter(ImageFilter.GaussianBlur(8)).point(lambda v: int(v * 0.4)))
    out.alpha_composite(sh, (15, 20)); out.alpha_composite(layer, (15, 15))
    return out

def wrap(s, path, size, maxw):
    f = F(path, size); words = s.split(); lines = []; cur = ''
    for wd in words:
        t = (cur + ' ' + wd).strip()
        if f.getlength(t) <= maxw: cur = t
        else: lines.append(cur); cur = wd
    if cur: lines.append(cur)
    return lines

def rr(w, h, r, fill, outline=None, ow=0):
    im = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, int(w) - 1, int(h) - 1), r, fill=fill, outline=outline, width=ow)
    return im

def edge(im, r=None, col=(255, 255, 255, 90), w=5):
    r = r or 24
    ImageDraw.Draw(im).rounded_rectangle((4, 4, im.width - 5, im.height - 5), max(2, r - 4), outline=col, width=w)
    return im

def place(c, s, cx, cy, scale=1.0, sx=1.0, sy=1.0, rot=0.0, alpha=1.0):
    w, h = s.size
    nw = max(1, int(round(w * scale * abs(sx)))); nh = max(1, int(round(h * scale * abs(sy))))
    if nw < 2 or nh < 2: return
    if (nw, nh) != (w, h): s = s.resize((nw, nh), Image.LANCZOS)
    if rot: s = s.rotate(rot, resample=Image.BICUBIC, expand=True)
    if alpha < 1.0:
        s = s.copy(); s.putalpha(s.getchannel('A').point(lambda v: int(v * max(0.0, alpha))))
    x = int(round(cx - s.width / 2)); y = int(round(cy - s.height / 2))
    x0 = max(0, -x); y0 = max(0, -y); x1 = min(s.width, c.width - x); y1 = min(s.height, c.height - y)
    if x1 <= x0 or y1 <= y0: return
    c.alpha_composite(s.crop((x0, y0, x1, y1)), (x + x0, y + y0))

def canvas(bg):
    return Image.new('RGBA', (W, H), tuple(bg) + (255,))

def pool(c, cx, cy, r, col, a):
    ys, xs = np.ogrid[0:H, 0:W]
    d = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2) / float(r)
    al = (np.clip(1 - d, 0, 1) ** 1.6 * a * 255).astype(np.uint8)
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = col[0], col[1], col[2]; arr[..., 3] = al
    c.alpha_composite(Image.fromarray(arr, 'RGBA'))

def snow(c, f, seed, count=70):
    rnd = random.Random(seed)
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for i in range(count):
        x = rnd.random() * W; y0 = rnd.random() * H; sp = 0.5 + rnd.random() * 2
        y = (y0 + f * sp * 4) % H; r = 2 + rnd.random() * 4
        a = int(max(0, min(255, 120 + 120 * math.sin(f * 0.3 + i))))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, a))
    c.alpha_composite(ov)

def cshadow(c, cx, cy, w, h, k=0.35):
    sh = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((0, 0, int(w) - 1, int(h) - 1), fill=(0, 0, 0, int(255 * k)))
    place(c, sh.filter(ImageFilter.GaussianBlur(max(4, h / 5))), cx, cy)

def fairy(c, f, y, amp, n=28):
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    cols = [(255, 214, 90), (255, 90, 80), (120, 255, 150), (120, 200, 255)]
    pts = []
    for i in range(n):
        x = i * W / (n - 1); yy = y + amp * math.sin(i * 0.9)
        pts.append((x, yy))
    for i in range(len(pts) - 1):
        d.line([pts[i], pts[i + 1]], fill=(60, 60, 60, 160), width=3)
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    for i, (x, yy) in enumerate(pts):
        col = cols[(i + f // 6) % 4]; a = 200 + int(55 * math.sin(f * 0.4 + i))
        gd.ellipse((x - 16, yy - 16, x + 16, yy + 16), fill=col + (110,))
        d.ellipse((x - 5, yy - 5, x + 5, yy + 5), fill=col + (min(255, a),))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    c.alpha_composite(glow); c.alpha_composite(ov)

# ---------- assets ----------
def make_logo():
    im = Image.open(POSTER).convert('RGBA').crop((540, 42, 610, 112))
    im = im.resize((480, 480), Image.LANCZOS)
    m = Image.new('L', (480, 480), 0)
    ImageDraw.Draw(m).ellipse((4, 4, 475, 475), fill=255)
    im.putalpha(m)
    im.save(ASSETS + '/cda_logo_badge_from_poster.png')
    return im

LOGO = make_logo()

def tile(size=520):
    base = grad_img(size, size, 0.0)
    m = Image.new('L', (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), 96, fill=255)
    base.putalpha(m)
    inner = rr(size - 56, size - 56, 74, RED)
    base.alpha_composite(inner, (28, 28))
    logo = LOGO.resize((int(size * 0.62), int(size * 0.62)), Image.LANCZOS)
    base.alpha_composite(logo, (size // 2 - logo.width // 2, size // 2 - logo.height // 2))
    gl = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(gl).ellipse((50, 20, size - 50, size * 0.55), fill=(255, 255, 255, 60))
    base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(10)))
    return base

TILE = tile()

def laptop():
    base = edge(rr(560, 390, 30, (188, 190, 196, 255)))
    scr = rr(500, 300, 14, (18, 18, 22, 255)); base.alpha_composite(scr, (30, 28))
    ui = Image.new('RGBA', (472, 272), RED + (255,)); d = ImageDraw.Draw(ui)
    d.rounded_rectangle((18, 18, 454, 60), 10, fill=(255, 255, 255, 255))
    d.rounded_rectangle((18, 80, 300, 150), 10, fill=(255, 199, 44, 255))
    d.rounded_rectangle((18, 170, 454, 200), 8, fill=(255, 255, 255, 230))
    d.rounded_rectangle((18, 215, 454, 250), 8, fill=(255, 255, 255, 180))
    d.ellipse((330, 84, 400, 154), fill=(255, 255, 255, 255))
    base.alpha_composite(ui, (44, 42))
    base.alpha_composite(rr(480, 46, 12, (120, 122, 128, 255)), (40, 332))
    return base

def phone():
    im = edge(rr(230, 470, 46, (18, 18, 22, 255)))
    scr = Image.new('RGBA', (200, 440), RED + (255,)); d = ImageDraw.Draw(scr)
    d.rounded_rectangle((12, 14, 188, 60), 12, fill=(255, 255, 255, 255))
    d.rounded_rectangle((12, 80, 188, 260), 14, fill=(255, 199, 44, 255))
    d.polygon([(88, 140), (88, 200), (134, 170)], fill=(139, 0, 0, 255))
    d.rounded_rectangle((12, 280, 188, 310), 10, fill=(255, 255, 255, 230))
    d.rounded_rectangle((12, 320, 150, 350), 10, fill=(255, 255, 255, 200))
    im.alpha_composite(scr, (15, 15))
    return im

def tablet():
    im = edge(rr(420, 560, 40, (28, 28, 32, 255)))
    scr = Image.new('RGBA', (380, 520), CREAM + (255,)); d = ImageDraw.Draw(scr)
    for i in range(4):
        d.rounded_rectangle((20, 20 + i * 70, 360, 70 + i * 70), 12, fill=(139, 0, 0, 230))
    im.alpha_composite(scr, (20, 20))
    return im

def notebook():
    im = edge(rr(340, 440, 16, (246, 238, 222, 255)))
    im.alpha_composite(rr(40, 440, 8, RED + (255,)), (0, 0))
    d = ImageDraw.Draw(im)
    for i in range(7):
        d.line([(80, 80 + i * 45), (320, 80 + i * 45)], fill=(180, 170, 160, 255), width=3)
    return im

def mug():
    im = Image.new('RGBA', (260, 260), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse((0, 0, 259, 259), fill=(250, 250, 250, 255))
    d.ellipse((30, 30, 230, 230), fill=(92, 52, 30, 255))
    d.ellipse((60, 60, 120, 120), fill=(120, 74, 44, 255))
    d.arc((200, 90, 290, 170), 270, 90, fill=(250, 250, 250, 255), width=22)
    return im

def giftbox():
    im = edge(rr(200, 200, 12, RED + (255,)))
    d = ImageDraw.Draw(im)
    d.rectangle((90, 0, 110, 199), fill=GOLD + (255,))
    d.rectangle((0, 90, 199, 110), fill=GOLD + (255,))
    d.ellipse((60, 40, 100, 80), fill=GOLD + (255,)); d.ellipse((100, 40, 140, 80), fill=GOLD + (255,))
    return im

def coin():
    im = grad_img(160, 160, 0.2)
    m = Image.new('L', (160, 160), 0); ImageDraw.Draw(m).ellipse((2, 2, 157, 157), fill=255)
    im.putalpha(m)
    ImageDraw.Draw(im).ellipse((22, 22, 138, 138), outline=(150, 100, 20, 255), width=5)
    return im

def cap():
    im = Image.new('RGBA', (520, 360), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((120, 170, 400, 300), 40, fill=(30, 30, 36, 255))
    d.polygon([(260, 40), (510, 140), (260, 240), (10, 140)], fill=(24, 24, 30, 255))
    d.line([(440, 150), (470, 230)], fill=GOLD + (255,), width=6)
    d.ellipse((458, 222, 482, 246), fill=GOLD + (255,))
    return im

def tree():
    im = Image.new('RGBA', (520, 700), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for i, (y, w) in enumerate([(120, 200), (300, 300), (480, 380)]):
        d.polygon([(260, y - 150), (260 - w / 2, y + 60), (260 + w / 2, y + 60)], fill=(22, 96, 52, 255))
    d.rectangle((235, 540, 285, 690), fill=(90, 56, 30, 255))
    d.polygon([(260, 0), (280, 40), (324, 40), (290, 62), (302, 104), (260, 80), (218, 104), (230, 62), (196, 40), (240, 40)], fill=GOLD + (255,))
    rnd = random.Random(3)
    for i in range(22):
        x = rnd.randint(120, 400); y = rnd.randint(150, 520)
        col = [(200, 30, 30), (255, 199, 44), (240, 240, 240)][i % 3]
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=col + (255,))
    return im

def wreath():
    im = Image.new('RGBA', (320, 320), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse((20, 20, 300, 300), outline=(30, 110, 60, 255), width=44)
    rnd = random.Random(5)
    for i in range(18):
        a = i * 2 * math.pi / 18
        x = 160 + 130 * math.cos(a); y = 160 + 130 * math.sin(a)
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=[(200, 30, 30), GOLD, (240, 240, 240)][i % 3] + (255,))
    d.ellipse((120, 252, 170, 302), fill=RED + (255,))
    d.ellipse((150, 252, 200, 302), fill=RED + (255,))
    return im

def card(lines, w, h, bg=WHITE, fg=RED, size=48, r=28):
    im = edge(rr(w, h, r, bg + (255,)))
    d = ImageDraw.Draw(im); y = 30
    for s, sz, col in lines:
        sz = fit(s, BOLD, w - 60, sz)
        d.text((30, y), s, font=F(BOLD, sz), fill=tuple(col) + (255,))
        y += sz + 14
    return im

_cache = {}
def cached(key, fn):
    if key not in _cache: _cache[key] = fn()
    return _cache[key]

def calendar():
    im = edge(rr(340, 340, 26, WHITE + (255,)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 339, 100), 26, fill=RED + (255,))
    d.text((150, 36), 'JAN', font=F(BOLD, 52), fill=WHITE + (255,))
    for r_ in range(4):
        for c_ in range(5):
            x = 30 + c_ * 60; y = 130 + r_ * 48
            d.rounded_rectangle((x, y, x + 44, y + 34), 6, fill=(240, 232, 220, 255))
    return im

def certificate():
    im = rr(460, 320, 14, CREAM + (255,))
    d = ImageDraw.Draw(im)
    d.rectangle((14, 14, 446, 306), outline=GOLD + (255,), width=8)
    d.text((40, 60), 'Certificate', font=F(BOLD, 52), fill=RED + (255,))
    d.text((40, 150), 'CHRISCO Digital Academy', font=F(BOLD, 30), fill=INK + (255,))
    d.text((40, 200), 'Equipping Youth with Honor', font=F(BOLD, 26), fill=INK + (255,))
    return im

_wood = None
def wood_desk(w, h):
    global _wood
    if _wood is None:
        _wood = Image.open(ASSETS + '/../assets/textures_cc0/wood_table_large_diff_1k.jpg').convert('RGBA')
    t = _wood.resize((1024, 1024), Image.LANCZOS).crop((0, 0, 1024, 1024))
    tile = Image.new('RGBA', (w, h))
    for x in range(0, w, 1024):
        tile.paste(t.crop((0, 0, min(1024, w - x), min(1024, h))), (x, 0))
    shade = Image.new('RGBA', (w, h), (40, 15, 5, 70))
    tile.alpha_composite(shade)
    top = Image.new('RGBA', (w, 14), (255, 240, 220, 60))
    tile.alpha_composite(top, (0, 0))
    return tile

# ---------- shots ----------
def s1(f, n):
    """Shot 1: real Blender 3D logo spin (anim/shot01) over deep red, with type."""
    c = canvas(RED); pool(c, 540, 700, 900, (255, 120, 80), 0.35); snow(c, f, 1)
    fr = Image.open(ASSETS + '/../anim/shot01/%04d.png' % min(f, 35)).convert('RGBA')
    fr = fr.resize((W, H), Image.LANCZOS)
    c.alpha_composite(fr)
    s1a = fit('CHRISCO Digital Academy', BOLD, 980, 70)
    place(c, text('CHRISCO Digital Academy', s1a, WHITE), 540, 1240, alpha=ease_out(p(f, 10, 8)))
    s1b = fit('in Conjunction with CHRISCO Youth Aflame', BOLD, 980, 46)
    place(c, text('in Conjunction with CHRISCO Youth Aflame', s1b, GOLD, shadow=False), 540, 1320, alpha=ease_out(p(f, 14, 8)))
    return c

def cshadow_free(im):
    # soft shadow sprite for the tile (no-op visual helper)
    sh = Image.new('RGBA', (im.width + 80, im.height + 80), (0, 0, 0, 0))
    sh.alpha_composite(im.point(lambda v: 0 if v < 0 else v).convert('RGBA'), (40, 60))
    sh = sh.filter(ImageFilter.GaussianBlur(24))
    sh.putalpha(sh.getchannel('A').point(lambda v: int(v * 0.5)))
    return sh

def s2(f, n):
    c = canvas(RED)
    t = p(f, 0, 20)
    full = text('Wishing You a Blessed', fit('Wishing You a Blessed', SERIF, 900, 118), CREAM, path=SERIF, shadow=False)
    w_ = int(full.width * ease_out(t))
    if w_ > 2:
        part = full.crop((0, 0, w_, full.height))
        place(c, part, 540 - full.width / 2 + w_ / 2, 760)
    t2 = p(f, 20, 10)
    cs = fit('Christmas', BOLD, 1000, 300)
    xm = text('Christmas', cs, None, grad=True, phase=f * 0.01)
    place(c, xm, 540, 1000, scale=lerp(2.2, 1.0, ease_out_back(t2)), alpha=min(1.0, t2 * 3))
    ww = xm.width
    wy = sim(-400, 880, 12, n)[f]
    if f >= 12:
        place(c, wreath(), 540 + ww / 2 - 60, wy, scale=1.0)
    return c

def s3(f, n):
    """Shot 3: real Blender 3D frames (anim/shot03) with 2D type composited on top."""
    fr = Image.open(ASSETS + '/../anim/shot03/%04d.png' % min(f, 35)).convert('RGBA')
    c = fr.resize((W, H), Image.LANCZOS)
    top = Image.new('RGBA', (W, 760), (0, 0, 0, 0))
    g = np.zeros((760, W, 4), np.uint8)
    g[..., 0], g[..., 1], g[..., 2] = CREAM
    g[..., 3] = (np.linspace(235, 0, 760)[:, None] * np.ones((1, W))).astype(np.uint8)
    c.alpha_composite(Image.fromarray(g, 'RGBA'))
    place(c, text('Built for', 88, RED, shadow=False), 540, 300, alpha=ease_out(p(f, 0, 6)))
    ht = fit('HONOR', BOLD, 980, 250)
    place(c, text('HONOR', ht, RED), 540, 440, scale=lerp(1.8, 1.0, ease_out_back(p(f, 4, 8))), alpha=min(1, p(f, 4, 4)))
    return c

def s4(f, n):
    c = canvas(CREAM); pool(c, 540, 960, 900, (255, 230, 190), 0.4)
    t = p(f, 0, 20)
    items = [giftbox(), mug(), phone(), notebook(), coin(), tree(), cap(), tablet()]
    for i, spr in enumerate(items):
        a = i * 2 * math.pi / len(items) - math.pi / 2
        rx, ry = 470, 620
        x = 540 + rx * math.cos(a) * ease_out_back(t)
        y = 960 + ry * math.sin(a) * ease_out_back(t) + 10 * math.sin(f * 0.25 + i)
        sc = 0.42 if spr.width > 300 else 0.6
        place(c, spr, x, y, scale=sc, rot=math.sin(f * 0.2 + i) * 8)
    place(c, text('Built for Honor & Purpose', fit('Built for Honor & Purpose', BOLD, 880, 84), RED), 540, 930, alpha=ease_out(p(f, 4, 8)))
    place(c, text('(Proverbs 22:29)', 46, INK, path=SERIF, shadow=False), 540, 1020, alpha=ease_out(p(f, 8, 8)))
    return c

def s5(f, n):
    c = canvas((246, 248, 250)); pool(c, 700, 380, 1100, (255, 214, 150), 0.35)
    snow(c, f, 5, count=40)
    place(c, text('FORM 4 & 6', fit('FORM 4 & 6', BOLD, 990, 150), RED), 540, 560,
          scale=lerp(1.5, 1.0, ease_out_back(p(f, 0, 8))), alpha=min(1, p(f, 0, 4)))
    place(c, text('LEAVERS', fit('LEAVERS', BOLD, 990, 210), RED), 540, 760,
          scale=lerp(1.5, 1.0, ease_out_back(p(f, 3, 8))), alpha=min(1, p(f, 3, 4)))
    specs = [(tree(), 380, 1260, 0, 0.5, 0.55), (giftbox(), 760, 1340, 6, 0.0, 0.55), (cap(), 240, 1420, 10, 0.0, 0.5),
             (giftbox(), 640, 1500, 12, 0.0, 0.5)]
    for spr, x, ty, dl, _, sc in specs:
        y = sim(-400, ty, dl, n)[f]
        cshadow(c, x, y + 20, spr.width * sc * 0.8, 50)
        place(c, spr, x, y, scale=sc, rot=(1 - p(f, dl + 10, 10)) * 20)
    # phone drops past the camera: starts large, shrinks as it passes
    py = sim(-600, 1640, 4, n)[f]
    ps = lerp(1.9, 0.7, p(f, 4, 26))
    cshadow(c, 540, 1620, 200, 40, 0.3)
    place(c, phone(), 540, py, scale=ps, rot=(f * 4) % 360)
    q = p(f, 24, 12)
    r = lerp(1400, 330, ease_out(q))
    if q > 0:
        m = Image.new('L', (W, H), 0)
        ImageDraw.Draw(m).ellipse((540 - r, 960 - r, 540 + r, 960 + r), fill=255)
        c = Image.composite(c, canvas(RED), m)
    return c

def s6(f, n):
    bgc = tuple(int(lerp(RED[i], CREAM[i], ease_out(p(f, 0, 8)))) for i in range(3))
    c = canvas(bgc)
    q = ease_out_back(p(f, 0, 12))
    pw, ph_ = lerp(640, 880, q), lerp(640, 900, q)
    cr = int(lerp(320, 56, q))
    c.alpha_composite(rr(max(2, int(pw)), max(2, int(ph_)), cr, GOLD + (255,)), (int(540 - pw / 2), int(780 - ph_ / 2)))
    place(c, laptop(), 540, 760, scale=0.78, alpha=ease_out(p(f, 6, 8)))
    place(c, text('What We Will Teach', fit('What We Will Teach', BOLD, 960, 78), RED), 540, 230, alpha=ease_out(p(f, 0, 6)))
    titles = ['Mobile Video & Content Creation', 'Graphic Design & Personal Branding',
              'AI & Digital Operations', 'Web & Tech Foundations']
    for i, ttl in enumerate(titles):
        spr = card([(ttl, 36, RED)], 860, 84, bg=WHITE, size=36, r=22)
        y = sim(-300, 1420 + i * 96, 4 + i * 3, n)[f]
        place(c, spr, 540, y, rot=(i - 1.5) * 1.2)
    place(c, text('from January', fit('from January', BOLD, 960, 64), RED), 540, 1800, alpha=ease_out(p(f, 14, 6)))
    return c

def s7(f, n):
    c = canvas(BLUSH); pool(c, 540, 700, 800, (255, 170, 160), 0.35)
    launch = lerp(2100, 700, ease_out_back(p(f, 0, 14)))
    y = launch if f < 24 else sim(700, 1300, 24, n)[f]
    if f < 24:
        y = launch + 12 * math.sin(f * 0.5) * p(f, 14, 8)
    ring = Image.new('RGBA', (900, 900), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((120, 120, 780, 780), outline=(255, 255, 255, 230), width=14)
    place(c, ring.filter(ImageFilter.GaussianBlur(3)), 540, y, alpha=0.8)
    cshadow(c, 540, 1320, 260, 50, 0.3)
    place(c, phone(), 540, y, scale=1.2)
    l1 = fit('Mobile', BOLD, 400, 110); l2 = fit('& Content', BOLD, 400, 110)
    l1 = fit('Mobile', BOLD, 300, 90); l2 = fit('& Content', BOLD, 300, 90)
    place(c, text('Mobile', l1, WHITE), 170, 760, alpha=ease_out(p(f, 6, 8)))
    place(c, text('Video', l1, WHITE), 170, 880, alpha=ease_out(p(f, 8, 8)))
    place(c, text('& Content', l2, WHITE), 910, 1000, alpha=ease_out(p(f, 10, 8)))
    place(c, text('Creation', l2, WHITE), 910, 1120, alpha=ease_out(p(f, 12, 8)))
    return c

MENU_ITEMS = [
    ('Mobile Video & Content Creation', 'CapCut, Reels & Storytelling'),
    ('Graphic Design & Personal Branding', 'Canva & Visual Identity'),
    ('AI & Digital Operations', 'Prompting, Docs & Social Media'),
    ('Web & Tech Foundations', 'No Code Sites, HTML/CSS & Freelancing'),
]
def menu_card():
    im = edge(rr(900, 1240, 22, CREAM + (255,)))
    d = ImageDraw.Draw(im)
    y = 60
    for i, (h_, s_) in enumerate(MENU_ITEMS):
        hs = fit(h_, BOLD, 820, 46)
        d.text((40, y), h_, font=F(BOLD, hs), fill=RED + (255,))
        d.text((40, y + hs + 10), s_, font=F(BOLD, fit(s_, BOLD, 820, 34)), fill=INK + (255,))
        y += 290
        if i < 3: d.line([(40, y - 30), (860, y - 30)], fill=(200, 180, 160, 255), width=3)
    return im

def s8(f, n):
    c = canvas(DEEP)
    t = p(f, 0, 18)
    card_s = menu_card()
    place(c, card_s, 540, 960, sy=max(0.02, ease_out(t)))
    objs = [(phone(), 110, 1500, 0.35, 14), (mug(), 990, 430, 0.5, -16), (giftbox(), 120, 420, 0.25, -10),
            (coin(), 980, 1480, 0.45, 12), (cap(), 960, 1100, 0.6, 9)]
    for i, (spr, x, y, sc, base) in enumerate(objs):
        ang = base * math.exp(-4 * p(f, 4 + i, 14)) * math.cos(f * 0.5 + i)
        place(c, spr, x, y, scale=sc * 0.5, rot=ang, alpha=ease_out(p(f, 2 + i, 6)))
    return c

SKILLS = ['CapCut', 'Canva', 'AI', 'Web']
def s9(f, n):
    c = canvas(GOLD)
    for i, sk in enumerate(SKILLS):
        t = p(f, i * 3, 9)
        x = lerp(-300 if i % 2 == 0 else 1380, 540 + (i - 1.5) * 230, ease_out_back(t))
        spr = card([(sk, 58, RED)], 200, 280, bg=WHITE, size=58, r=30)
        cshadow(c, x, 980 + 20, 200, 40, 0.25)
        place(c, spr, x, 960)
    return c

def s10(f, n):
    c = canvas(MINT)
    pool(c, 180, 240, 700, (255, 220, 140), 0.45 * ease_out(p(f, 0, 12)))
    t = p(f, 2, 12)
    lines = wrap('Practical, guided training using your smartphone or PC', BOLD, 66, 800)
    spr = card([(l, 66, WHITE) for l in lines], 900, 300, bg=DGREEN, size=66, r=36)
    place(c, spr, 540, 720, sy=max(0.02, ease_out(t)))
    chips = ['Building real portfolio projects', 'Setting up a brand of honor']
    for i, ch in enumerate(chips):
        ttl = text(ch, 46, RED, shadow=False)
        pill = rr(ttl.width + 70, 92, 46, WHITE + (255,))
        pill.alpha_composite(ttl, (35, 18))
        y = sim(-200, 1060 + i * 130, 16 + i * 4, n)[f]
        place(c, pill, 540, y)
    return c

def s11(f, n):
    c = canvas(RED); pool(c, 540, 900, 1000, (255, 120, 110), 0.28)
    xs = [230, 540, 850]; names = ['Create', 'Design', 'Earn']
    for i in range(3):
        y = sim(-400, 1000, 2 + i * 4, n)[f]
        x = lerp(xs[i], 540, ease_out(p(f, 30, 14)))
        spin = math.cos(p(f, 2 + i * 4, 12) * math.pi * 2) if f < 30 else 1
        a = 1 - p(f, 34, 10)
        place(c, phone(), x, y, scale=0.5, sx=max(0.02, abs(spin)), alpha=a)
        if f >= 20:
            place(c, text(names[i], 40, CREAM, shadow=False), xs[i], 1290, alpha=ease_out(p(f, 20 + i * 3, 6)) * a)
    place(c, laptop(), 540, 1000, scale=0.85, alpha=ease_out(p(f, 36, 8)))
    place(c, text('ONE', fit('ONE', BOLD, 900, 230), WHITE), lerp(-300, 540, ease_out_back(p(f, 0, 10))), 560)
    place(c, text('FUTURE', fit('FUTURE', BOLD, 980, 230), WHITE), lerp(1380, 540, ease_out_back(p(f, 2, 10))), 1480)
    return c

def s12(f, n):
    c = canvas(CREAM)
    d = ImageDraw.Draw(c)
    c.alpha_composite(wood_desk(W, 320), (0, 1180))
    place(c, text('Monetizing skills', fit('Monetizing skills', BOLD, 980, 92), RED), 540, 420, alpha=ease_out(p(f, 0, 6)))
    place(c, text('through freelancing', fit('through freelancing', BOLD, 980, 68), INK), 540, 520, alpha=ease_out(p(f, 4, 6)))
    tr = sim(-500, 1340, 0, n)[f]
    place(c, tree(), 180, tr, scale=0.5)
    for i, (x, dl) in enumerate([(850, 3), (300, 6), (760, 9)]):
        cy_ = sim(-100, 1420, dl, n)[f]
        place(c, coin(), x, cy_, scale=0.6)
    place(c, giftbox(), 880, sim(-200, 1420, 5, n)[f], scale=0.45)
    return c

def s13(f, n):
    c = canvas(SKY)
    stroke = rr(900, 360, 60, (255, 225, 60, 255))
    place(c, stroke, 540, 880, sx=max(0.02, ease_out(p(f, 0, 10))))
    place(c, text('JAN 2027 COHORT', fit('JAN 2027 COHORT', BOLD, 820, 110), RED), 540, 880, alpha=ease_out(p(f, 8, 6)))
    for i, ch in enumerate(['East Africa Bound', 'Online & Hybrid']):
        ttl = text(ch, 46, RED, shadow=False)
        pill = rr(ttl.width + 70, 90, 45, WHITE + (255,)); pill.alpha_composite(ttl, (35, 18))
        y = sim(-200, 1100 + i * 110, 6 + i * 3, n)[f]
        place(c, pill, 540, y)
    bob = math.sin(f * 0.3) * 12
    place(c, giftbox(), 210, 1420 + bob, scale=0.7, rot=-6)
    place(c, calendar(), 850, 1420 - bob, scale=0.9, rot=4)
    return c

def s14(f, n):
    c = canvas(WHITE)
    full = 'Equipping Youth with Honor'
    k = int(round(p(f, 4, 26) * len(full)))
    bar = rr(900, 130, 65, WHITE + (255,), outline=(200, 200, 200, 255), ow=4)
    place(c, bar, 540, 440)
    typed = full[:k]
    ts = fit(full, BOLD, 800, 56)
    if typed:
        tt = text(typed, ts, RED, shadow=False)
        c.alpha_composite(tt, (int(130), int(440 - tt.height / 2)))
    if (f // 6) % 2 == 0:
        c.alpha_composite(rr(5, 80, 2, RED + (255,)), (int(130 + F(BOLD, ts).getlength(typed) + 4), 400))
    cols = [GOLD, CREAM, SKY, MINT]; angs = [-12, -4, 4, 12]
    for i, a in enumerate(angs):
        t = p(f, 3 + i * 1.5, 10)
        x = lerp(540, 540 + (i - 1.5) * 220, ease_out_back(t))
        y = lerp(1500, 1000, ease_out_back(t))
        spr = card([('Portfolio', 46, RED), ('Project %d' % (i + 1), 34, INK)], 340, 460, bg=cols[i], size=46, r=30)
        place(c, spr, x, y, rot=a * ease_out(t))
    place(c, certificate(), 540, 1620, scale=0.85, alpha=ease_out(p(f, 14, 8)), rot=-2)
    return c

HERO = [
    ('VIDEO', RED, WHITE, 'CapCut'), ('DESIGN', GOLD, RED, 'Canva'), ('AI', SKY, WHITE, 'Prompting'),
    ('WEB', GREEN, WHITE, 'No-Code'), ('PORTFOLIO', CREAM, RED, 'Projects'), ('PAID', MINT, RED, 'M-PESA'),
]
def hero(i, f, n):
    word, bgc, fg, label = HERO[i]
    c = canvas(bgc)
    if i in (0, 3): pool(c, 540, 1000, 900, (255, 150, 120) if i == 0 else (150, 230, 170), 0.3)
    s_ = fit(word, BOLD, 960, 230)
    place(c, text(word, s_, fg, grad=(fg == WHITE and False)), 540, 520,
          scale=lerp(1.4, 1.0, ease_out_back(p(f, 0, 4))), alpha=min(1, p(f, 0, 3)))
    sc = lerp(0.6, 1.0, ease_out(p(f, 0, 8)))
    place(c, laptop(), 540, 1040, scale=sc * 0.95, rot=math.sin(f * 0.3) * 2)
    kc = card([(label, 60, RED)], 520, 260, bg=WHITE, size=60, r=30)
    lift = 0 if f < n - 8 else ((f - (n - 8)) ** 2) * 14
    place(c, kc, 540, 1480 - lift, rot=-4)
    return c

def s16(f, n):
    c = canvas(RED); pool(c, 540, 500, 900, (255, 120, 80), 0.3)
    t = p(f, 0, 14); ang = (1 - ease_out_back(t)) * 90
    sx = max(0.02, math.cos(math.radians(ang)))
    place(c, TILE, 540, 430, scale=0.62 + 0.0 * ease_out_back(t), sx=sx)
    place(c, text('CHRISCO', fit('CHRISCO', BOLD, 900, 110), None, grad=True, phase=f * 0.01), 540, 730, alpha=ease_out(p(f, 6, 6)))
    place(c, text('Digital Academy', fit('Digital Academy', BOLD, 900, 80), None, grad=True, phase=f * 0.01 + 0.3), 540, 840, alpha=ease_out(p(f, 8, 6)))
    place(c, text('Wishing You a Blessed', fit('Wishing You a Blessed', SERIF, 900, 110), CREAM, path=SERIF, shadow=False), 540, 1000, alpha=ease_out(p(f, 12, 8)))
    place(c, text('Christmas', fit('Christmas', BOLD, 900, 190), WHITE), 540, 1130, alpha=ease_out(p(f, 14, 8)))
    place(c, text('JAN 2027 COHORT - Enroll Now', fit('JAN 2027 COHORT - Enroll Now', BOLD, 900, 64), None, grad=True, phase=f * 0.01), 540, 1270, alpha=ease_out(p(f, 18, 8)))
    phone_txt = '+254 112 272 061 | +256 763 393 021'
    pt = text(phone_txt, fit(phone_txt, BOLD, 820, 52), WHITE, shadow=False)
    pill = rr(pt.width + 90, 124, 62, RED + (255,), outline=GOLD + (255,), ow=6)
    pill.alpha_composite(pt, (45, (124 - pt.height) // 2))
    place(c, pill, 540, 1400, scale=ease_out_back(p(f, 22, 8)))
    place(c, text('Equipping Youth with Honor', fit('Equipping Youth with Honor', BOLD, 900, 56), WHITE), 540, 1560, alpha=ease_out(p(f, 26, 8)))
    return c

SPR = ASSETS.replace('/assets', '') + '/sprites/'
_sprite_cache = {}
def sprite(name, longest):
    key = (name, longest)
    if key in _sprite_cache: return _sprite_cache[key]
    im = Image.open(SPR + name + '.png').convert('RGBA')
    bb = im.getchannel('A').getbbox()
    if bb: im = im.crop(bb)
    k = longest / float(max(im.size))
    im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    _sprite_cache[key] = im
    return im
def laptop(): return sprite('laptop', 620)
def phone(): return sprite('phone', 520)
def tablet(): return sprite('tablet', 460)
def giftbox(): return sprite('giftbox', 240)
def mug(): return sprite('mug', 280)
def cap(): return sprite('cap', 560)
def coin(): return sprite('coin', 170)
def tree(): return sprite('tree', 760)
def wreath(): return sprite('wreath', 340)

SHOTS = [
    (0, 36, s1), (36, 84, s2), (84, 120, s3), (120, 156, s4), (156, 192, s5), (192, 216, s6),
    (216, 252, s7), (252, 288, s8), (288, 312, s9), (312, 360, s10), (360, 408, s11), (408, 444, s12),
    (444, 468, s13), (468, 504, s14),
    (504, 528, lambda f, n: hero(0, f, n)), (528, 540, lambda f, n: hero(1, f, n)),
    (540, 564, lambda f, n: hero(2, f, n)), (564, 576, lambda f, n: hero(3, f, n)),
    (576, 600, lambda f, n: hero(4, f, n)), (600, 612, lambda f, n: hero(5, f, n)),
    (612, 684, s16),
]
for a, b, _ in SHOTS:
    assert a % 12 == 0 and b % 12 == 0, ('cut not on beat', a, b)
assert SHOTS[-1][1] == N and all(SHOTS[i][1] == SHOTS[i + 1][0] for i in range(len(SHOTS) - 1))

# ---------- audio: 120 BPM, generated (no SFX; see notes) ----------
SR = 44100
def build_audio():
    T = 28.5; n = int(SR * T)
    buf = np.zeros((n, 2), dtype=np.float64)
    rng = np.random.default_rng(7)
    def add(sig, start, gain=1.0, pan=0.0):
        i = int(start * SR)
        if i < 0 or i >= n: return
        L = min(len(sig), n - i)
        buf[i:i + L, 0] += sig[:L] * gain * (1 - max(pan, 0))
        buf[i:i + L, 1] += sig[:L] * gain * (1 + min(pan, 0))
    def tt(d): return np.arange(int(d * SR)) / SR
    def kick():
        t_ = tt(0.35); fr = 45 + 90 * np.exp(-t_ * 28)
        return np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t_ * 9)
    def clap():
        t_ = tt(0.18); s = rng.standard_normal(len(t_)); s = np.diff(s, prepend=0)
        return s * np.exp(-t_ * 35) * 0.5
    def hat():
        t_ = tt(0.06); s = np.diff(rng.standard_normal(len(t_)), prepend=0)
        return s * np.exp(-t_ * 90) * 0.4
    def marimba(freq):
        t_ = tt(0.5)
        return (np.sin(2 * np.pi * freq * t_) + 0.25 * np.sin(2 * np.pi * 4 * freq * t_)) * np.exp(-t_ * 10)
    def sleigh():
        t_ = tt(0.25); s = np.diff(rng.standard_normal(len(t_)), prepend=0)
        return (s * 0.3 + np.sin(2 * np.pi * 3100 * t_) * 0.15 + np.sin(2 * np.pi * 4700 * t_) * 0.08) * np.exp(-t_ * 22)
    def bell(freq):
        t_ = tt(1.2)
        return (np.sin(2 * np.pi * freq * t_) + 0.5 * np.sin(2 * np.pi * 2.76 * freq * t_)) * np.exp(-t_ * 4) * 0.5
    def bass(freq, d=0.22):
        t_ = tt(d)
        return (np.sin(2 * np.pi * freq * t_) + 0.3 * np.sin(4 * np.pi * freq * t_)) * np.exp(-t_ * 7)
    def pad(freqs, d):
        t_ = tt(d); env = np.minimum(1, t_ / 0.6) * np.minimum(1, (d - t_) / 0.6)
        s = sum(np.sin(2 * np.pi * f_ * t_) for f_ in freqs) / len(freqs)
        return s * env
    def noise_riser(d):
        t_ = tt(d); s = rng.standard_normal(len(t_)) * (t_ / d) ** 2
        return s
    BPM_BEAT = 0.5
    chords = [[110.0, 130.8, 164.8], [87.3, 110.0, 130.8], [130.8, 164.8, 196.0], [98.0, 123.5, 146.8]]  # Am F C G
    # Tense intro 0-3.5s: low pad + heartbeat pulse + riser
    add(pad([55.0, 110.0], 3.5), 0.0, 0.18)
    for i, ch in enumerate(chords[:2]):
        add(pad(ch, 2.0), i * 2.0, 0.12)
    add(noise_riser(1.5), 2.0, 0.10)
    for k in range(7):
        add(kick(), k * BPM_BEAT, 0.22)
    add(bell(2093.0), 1.5, 0.12, 0.3)
    # Drop at 3.5s to 25.5s: groove with African-style marimba, sleigh bells
    drop_beats = range(7, 51)  # 3.5s .. 25.5s
    for k in drop_beats:
        t0 = k * BPM_BEAT
        bar = (k // 4) % 4
        add(kick(), t0, 0.85)
        if k % 4 in (1, 3): add(clap(), t0, 0.45)
        add(hat(), t0 + BPM_BEAT / 2, 0.22, 0.2)
        add(hat(), t0 + BPM_BEAT / 4, 0.12, -0.2)
        if k % 2 == 0:
            add(bass(chords[bar][0] / 2), t0, 0.35)
        for off, idx in [(0.0, 0), (0.375, 1), (0.75, 2)]:
            if (k % 4) == 0 or (k % 4) == 2:
                add(marimba(chords[bar][idx % 3] * 2), t0 + off, 0.22, 0.4 * (idx - 1))
        add(sleigh(), t0 + BPM_BEAT / 2, 0.16, -0.5)
    add(bell(2637.0), 3.5, 0.22, 0.3)
    # Resolve 25.5s - 28.5s: sustained Am, fade to silence at end
    add(pad([110.0, 130.8, 164.8, 220.0], 3.0), 25.5, 0.20)
    add(bell(1760.0), 25.5, 0.16, -0.3)
    m = buf.mean(axis=1)
    env = np.ones(n)
    fade = int(1.5 * SR)
    env[-fade:] = np.linspace(1, 0, fade) ** 2
    buf *= env[:, None]
    peak = np.max(np.abs(buf)) + 1e-9
    buf = np.tanh(buf / peak * 1.2) * 0.8  # soft-limit, peak stays below 0.8 (~-2 dBFS)
    pcm = (np.clip(buf, -1, 1) * 32767).astype('<i2')
    with wave.open(AUD, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    return AUD

def shot_fn(gf):
    for a, b, fn in SHOTS:
        if a <= gf < b:
            return a, b, fn
    raise ValueError(gf)

def main():
    build_audio()
    cmd = [FF, '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
           '-i', AUD, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
           '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', MP4]
    log = open(OUT + '/ffmpeg.log', 'w')
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
    thumbs = []
    for gf in range(N):
        a, b, fn = shot_fn(gf)
        f = gf - a; n = b - a
        frame = fn(f, n).convert('RGB')
        if f == n // 2:
            thumbs.append(frame.resize((216, 384), Image.LANCZOS))
        proc.stdin.write(frame.tobytes())
        if gf % 60 == 0: print('frame', gf, flush=True)
    proc.stdin.close(); proc.wait()
    sheet = Image.new('RGB', (216 * 7, 384 * 3), (20, 20, 20))
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % 7) * 216, (i // 7) * 384))
    sheet.save(OUT + '/preview_contact_sheet_midshot.jpg', quality=90)
    print('done', proc.returncode)

if __name__ == '__main__':
    main()
