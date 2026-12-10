#!/usr/bin/env python3
"""Product edit: clean nails/hand, AI background replacement (studio backdrop),
animated effects (shine sweep, sparkles, bokeh, kinetic titles, feature chips,
outro card) and a soft soundtrack.

Usage: python3 edit_keychain.py INPUT.mp4 OUTPUT.mp4
Needs: ffmpeg, numpy, Pillow, opencv-python-headless, onnxruntime.
The ISNet segmentation model is downloaded on first run (~170 MB).
"""
import math
import os
import random
import subprocess
import sys
import tempfile
import urllib.request
import wave

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SRC, DST = sys.argv[1], sys.argv[2]
W, H = 1080, 1920
FPS = 30
SR = 44100
OUTRO = 2.0
FONT_DIR = "/usr/share/fonts/opentype/inter/"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
MODEL = os.path.expanduser("~/.cache/edit_keychain/isnet-general-use.onnx")

ACCENT = (255, 196, 46)      # warm gold
ACCENT2 = (94, 200, 255)     # cool cyan


def font(name, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)


F_BLACK = lambda s: font("InterDisplay-Black.otf", s)
F_XBOLD = lambda s: font("InterDisplay-ExtraBold.otf", s)
F_BOLD = lambda s: font("Inter-Bold.otf", s)
F_SEMI = lambda s: font("Inter-SemiBold.otf", s)


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out_cubic(t):
    return 1 - (1 - clamp(t)) ** 3


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out_back(t, s=1.9):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def prog(t, start, dur):
    return clamp((t - start) / dur)


# ---------------------------------------------------------------- input
def read_frames():
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", SRC, "-vf",
        f"scale={W}:{H}:flags=lanczos,fps={FPS}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"])
    n = len(raw) // (W * H * 3)
    return np.frombuffer(raw, np.uint8)[: n * W * H * 3].reshape(n, H, W, 3)


# ---------------------------------------------------------------- segmentation
def get_model():
    if not os.path.exists(MODEL):
        os.makedirs(os.path.dirname(MODEL), exist_ok=True)
        print("Downloading segmentation model...")
        urllib.request.urlretrieve(MODEL_URL, MODEL + ".part")
        os.replace(MODEL + ".part", MODEL)
    return ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])


def warmth(ycc):
    return (ycc[..., 1] - 128) - (ycc[..., 2] - 128) * 0.6


def skin_mask(bgr):
    """Background is a cool grey pegboard, skin is warm: chroma key works great."""
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    return np.clip((warmth(ycc) - 2) / 14, 0, 1)


def guided(I, p, r=8, eps=1e-3):
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))
    mI, mp = box(I), box(p)
    a = (box(I * p) - mI * mp) / (box(I * I) - mI * mI + eps)
    b = mp - a * mI
    return box(a) * I + box(b)


def segment(sess, bgr):
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    x = cv2.resize(rgb, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 - 0.5
    o = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
    o = (o - o.min()) / max(1e-6, o.max() - o.min())
    obj = cv2.resize(o, (W, H), interpolation=cv2.INTER_LINEAR)
    sk = skin_mask(bgr)
    sk = cv2.morphologyEx(sk, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    m = np.maximum(obj, sk)
    m = np.clip((m - 0.25) / 0.5, 0, 1)
    # refine edges against the image
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    m = np.clip(guided(g, m.astype(np.float32), 6, 2e-3), 0, 1)
    prod = np.clip(obj - sk * 1.2, 0, 1)          # the white shuttlecock only
    return m, prod


# ---------------------------------------------------------------- nail / hand cleaning
def clean_pass(bgr, sm, ks, thr, rc):
    f = bgr.astype(np.float32)
    core = (sm > 0.6).astype(np.float32)
    # extend skin colour outward so the morphology never pulls in white plastic / dark bg
    w = cv2.GaussianBlur(core, (0, 0), 12) + 1e-4
    ext = cv2.GaussianBlur(f * core[..., None], (0, 0), 12) / w[..., None]
    fill = f * core[..., None] + ext * (1 - core[..., None])
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ks, ks))
    closed = cv2.morphologyEx(np.clip(fill, 0, 255).astype(np.uint8), cv2.MORPH_CLOSE, k)
    closed = cv2.GaussianBlur(closed, (0, 0), 2.5).astype(np.float32)
    lum, lc = f.mean(2), closed.mean(2)
    dark = (lc - lum) / np.maximum(lc, 1)                       # darker than surrounding skin
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    ycl = cv2.cvtColor(np.clip(closed, 0, 255).astype(np.uint8), cv2.COLOR_BGR2YCrCb).astype(np.float32)
    grime = np.clip((warmth(ycl) - warmth(ycc) - 3) / 10, 0, 1)  # greyish = dirt, not skin
    m = np.maximum(np.clip((dark - thr) / 0.14, 0, 1), grime * np.clip(dark / 0.05, 0, 1))
    reg = cv2.dilate((sm > 0.45).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    if rc > 1:
        reg = cv2.morphologyEx(reg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (rc, rc)))
    notwhite = np.clip((235 - lum) / 30, 0, 1) * np.clip((lum - 25) / 25, 0, 1)
    m = cv2.GaussianBlur(m, (0, 0), 1.6)
    m = np.clip(m * 1.8, 0, 1) * cv2.GaussianBlur(reg.astype(np.float32), (0, 0), 2) * notwhite
    hf = f - cv2.GaussianBlur(f, (0, 0), 1.2)
    out = f * (1 - m[..., None]) + (closed + hf * 0.3) * m[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def clean_hand(bgr):
    sm = skin_mask(bgr)
    o = clean_pass(bgr, sm, 19, 0.08, 31)     # specks, grime in creases, nail rim
    o = clean_pass(o, sm, 31, 0.10, 1)        # wider dirt under / around the nail
    # gentle skin retouch: smooth + slight brighten, only on skin
    f = o.astype(np.float32)
    smooth = cv2.bilateralFilter(o, 9, 28, 7).astype(np.float32)
    s = cv2.GaussianBlur(sm, (0, 0), 3)[..., None]
    f = f * (1 - 0.45 * s) + smooth * 0.45 * s
    f = f + s * 8
    return np.clip(f, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- backdrop
def make_backdrop():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    # deep navy studio sweep with a soft key light behind the product
    t = y / H
    top = np.array([46, 24, 14], np.float32)      # BGR
    bot = np.array([20, 10, 6], np.float32)
    bg = top * (1 - t[..., None]) + bot * t[..., None]
    d = np.sqrt(((x - W * 0.55) / (W * 0.62)) ** 2 + ((y - H * 0.47) / (H * 0.36)) ** 2)
    glow = np.exp(-d ** 2 * 1.6)[..., None]
    bg = bg + glow * np.array([150, 108, 62], np.float32) * 0.85
    d2 = np.sqrt(((x - W * 0.5) / (W * 0.75)) ** 2 + ((y - H * 0.5) / (H * 0.62)) ** 2)
    bg *= (1 - 0.55 * np.clip(d2 - 0.55, 0, 1) ** 1.3)[..., None]
    # faint diagonal studio light streaks
    streak = np.sin((x * 0.6 + y) / 210.0) * 0.5 + 0.5
    bg += (streak ** 8 * 10)[..., None] * glow
    rng = np.random.default_rng(7)
    bg += rng.normal(0, 1.2, bg.shape).astype(np.float32)   # anti-banding grain
    return np.clip(bg, 0, 255)


class Bokeh:
    def __init__(self, n=26):
        r = random.Random(11)
        self.p = [dict(x=r.uniform(0, W), y=r.uniform(0, H), rad=r.uniform(14, 60),
                       vy=r.uniform(-26, -8), vx=r.uniform(-6, 6), a=r.uniform(0.10, 0.32),
                       ph=r.uniform(0, 6.28), warm=r.random() < 0.35) for _ in range(n)]

    def layer(self, t):
        s = 4
        lay = np.zeros((H // s, W // s, 3), np.float32)
        for q in self.p:
            x = (q["x"] + q["vx"] * t) % W
            y = (q["y"] + q["vy"] * t) % H
            a = q["a"] * (0.65 + 0.35 * math.sin(t * 1.7 + q["ph"]))
            col = (90, 200, 255) if q["warm"] else (255, 200, 120)  # BGR
            cv2.circle(lay, (int(x / s), int(y / s)), max(2, int(q["rad"] / s)),
                       tuple(c * a for c in col), -1, cv2.LINE_AA)
        lay = cv2.GaussianBlur(lay, (0, 0), 1.6)
        return cv2.resize(lay, (W, H), interpolation=cv2.INTER_LINEAR)


# ---------------------------------------------------------------- effects
def star_sprite(size=96):
    y, x = np.mgrid[-size:size + 1, -size:size + 1].astype(np.float32) / size
    r = np.sqrt(x * x + y * y) + 1e-6
    core = np.exp(-r ** 2 * 60)
    glow = np.exp(-r ** 2 * 9) * 0.35
    rays = (np.exp(-np.abs(x) * 70) * np.exp(-np.abs(y) * 3.2)
            + np.exp(-np.abs(y) * 70) * np.exp(-np.abs(x) * 3.2))
    diag = (np.exp(-np.abs(x - y) * 60) + np.exp(-np.abs(x + y) * 60)) * np.exp(-r * 7) * 0.35
    return np.clip(core + glow + rays * 0.9 + diag, 0, 1.5)


STAR = star_sprite()


def add_sprite(img, cx, cy, scale, inten, tint=(1.0, 0.97, 0.9)):
    if inten <= 0.01 or scale < 0.05:
        return
    sz = max(5, int(STAR.shape[0] * scale) | 1)
    sp = cv2.resize(STAR, (sz, sz), interpolation=cv2.INTER_LINEAR)
    h = sz // 2
    x0, y0 = int(cx) - h, int(cy) - h
    xs0, ys0 = max(0, x0), max(0, y0)
    xs1, ys1 = min(W, x0 + sz), min(H, y0 + sz)
    if xs1 <= xs0 or ys1 <= ys0:
        return
    s = sp[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0][..., None]
    img[ys0:ys1, xs0:xs1] += s * inten * 255 * np.array(tint[::-1], np.float32)


class Sparkles:
    def __init__(self, n=14):
        r = random.Random(5)
        self.s = [dict(u=r.uniform(0.15, 0.85), v=r.uniform(0.1, 0.75), t0=r.uniform(0.6, 4.6),
                       life=r.uniform(0.45, 0.8), sc=r.uniform(0.35, 0.7)) for _ in range(n)]

    def draw(self, img, t, prod):
        ys, xs = np.nonzero(prod[::8, ::8] > 0.5)
        if len(xs) < 20:
            return
        x0, x1, y0, y1 = xs.min() * 8, xs.max() * 8, ys.min() * 8, ys.max() * 8
        for q in self.s:
            p = (t - q["t0"]) / q["life"]
            if not 0 <= p <= 1:
                continue
            cx, cy = x0 + q["u"] * (x1 - x0), y0 + q["v"] * (y1 - y0)
            iy, ix = int(min(H - 1, cy)), int(min(W - 1, cx))
            if prod[iy, ix] < 0.4:
                continue
            k = math.sin(math.pi * p)
            add_sprite(img, cx, cy, q["sc"] * (0.4 + 0.6 * k), k * 0.95)


def shine(img, t, prod, at, dur=0.75):
    p = prog(t, at, dur)
    if p <= 0 or p >= 1:
        return
    y, x = np.mgrid[0:H:2, 0:W:2].astype(np.float32)
    pos = -500 + ease_in_out(p) * (W + H * 0.6 + 1000)
    d = (x + y * 0.6 - pos) / 70.0
    band = np.exp(-d * d) + 0.35 * np.exp(-((x + y * 0.6 - pos + 150) / 25.0) ** 2)
    band = cv2.resize(band, (W, H), interpolation=cv2.INTER_LINEAR)
    img += (band * prod * 120 * math.sin(math.pi * p))[..., None]


# ---------------------------------------------------------------- text overlays (RGBA, screen space)
def tw(d, s, f):
    bb = d.textbbox((0, 0), s, font=f)
    return bb[2] - bb[0], bb[3] - bb[1], bb


def spaced(s, n=1):
    return (" " * n).join(s)


def text_layer(t, fade):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if fade <= 0:
        return img
    d = ImageDraw.Draw(img)
    cx = W // 2

    # --- kicker
    p = ease_out_cubic(prog(t, 0.35, 0.6))
    if p > 0:
        f = F_SEMI(34)
        s = spaced("AKSESORI BADMINTON")
        w_, h_, bb = tw(d, s, f)
        y = 150 + (1 - p) * 30
        a = int(255 * p * fade)
        lw = int((w_ + 40) * ease_out_cubic(prog(t, 0.35, 0.8)))
        d.rounded_rectangle([cx - lw // 2, y - 14, cx + lw // 2, y + h_ + 22], 28,
                            outline=ACCENT + (a,), width=3)
        d.text((cx - w_ / 2 - bb[0], y - bb[1] + 4), s, font=f, fill=(255, 235, 190, a))

    # --- title: letters drop in one by one
    f = F_BLACK(118)
    title = "MINI SHUTTLECOCK"
    w_, h_, bb = tw(d, title, f)
    if w_ > W - 80:
        f = F_BLACK(int(118 * (W - 80) / w_))
        w_, h_, bb = tw(d, title, f)
    x = cx - w_ / 2 - bb[0]
    y0 = 250 - bb[1]
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for i, ch in enumerate(title):
        adv = d.textlength(title[:i], font=f)
        p = prog(t, 0.55 + i * 0.035, 0.45)
        if p <= 0:
            continue
        e = ease_out_back(p)
        a = int(255 * clamp(p * 2) * fade)
        yy = y0 - (1 - e) * 70
        sd.text((x + adv + 4, yy + 8), ch, font=f, fill=(0, 0, 0, int(a * 0.55)))
        d.text((x + adv, yy), ch, font=f, fill=(255, 255, 255, a))
    img = Image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8)), img)
    d = ImageDraw.Draw(img)

    # --- subtitle with growing underline
    p = ease_out_cubic(prog(t, 1.25, 0.6))
    if p > 0:
        f2 = F_XBOLD(76)
        s = "KEYCHAIN"
        w2, h2, bb2 = tw(d, s, f2)
        y = 400 + (1 - p) * 40
        a = int(255 * p * fade)
        d.text((cx - w2 / 2 - bb2[0], y - bb2[1]), s, font=f2, fill=ACCENT + (a,))
        ul = int((w2 + 120) * ease_out_cubic(prog(t, 1.45, 0.6)))
        d.rounded_rectangle([cx - ul // 2, y + h2 + 22, cx + ul // 2, y + h2 + 30], 4,
                            fill=(255, 255, 255, int(a * 0.85)))

    # --- feature chips (pop in, bottom)
    chips = [("Comel & Ringan", 2.0), ("Sesuai Untuk Hadiah", 2.3), ("Gantung Di Beg / Kunci", 2.6)]
    fc = F_BOLD(38)
    for i, (s, at) in enumerate(chips):
        p = prog(t, at, 0.5)
        if p <= 0:
            continue
        e = ease_out_back(p, 2.4)
        a = int(255 * clamp(p * 2.5) * fade)
        w_, h_, bb = tw(d, s, fc)
        bw, bh = w_ + 120, 84
        y = 1540 + i * 108
        chip = Image.new("RGBA", (bw + 40, bh + 40), (0, 0, 0, 0))
        cd = ImageDraw.Draw(chip)
        cd.rounded_rectangle([20, 20, 20 + bw, 20 + bh], 42, fill=(10, 18, 40, int(a * 0.78)),
                             outline=(255, 255, 255, int(a * 0.35)), width=2)
        cd.ellipse([40, 20 + bh / 2 - 20, 80, 20 + bh / 2 + 20], fill=ACCENT + (a,))
        cd.line([(50, 20 + bh / 2), (58, 20 + bh / 2 + 9), (71, 20 + bh / 2 - 9)],
                fill=(20, 20, 30, a), width=6, joint="curve")
        cd.text((100 - bb[0], 20 + (bh - h_) / 2 - bb[1]), s, font=fc, fill=(255, 255, 255, a))
        sc = max(0.05, e)
        chip = chip.resize((max(1, int(chip.width * sc)), max(1, int(chip.height * sc))), Image.BICUBIC)
        img.alpha_composite(chip, (int(cx - chip.width / 2), int(y + (bh + 40) / 2 - chip.height / 2)))
    return img


def outro_layer(t):
    """t: seconds since outro start."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = W // 2
    p = ease_out_cubic(prog(t, 0.15, 0.6))
    f = F_SEMI(36)
    s = spaced("UNTUK PEMINAT BADMINTON")
    w_, h_, bb = tw(d, s, f)
    d.text((cx - w_ / 2 - bb[0], 1270 + (1 - p) * 30 - bb[1]), s, font=f, fill=(255, 235, 190, int(255 * p)))

    p = ease_out_back(prog(t, 0.3, 0.6))
    f = F_BLACK(96)
    for k, (s, col) in enumerate([("MINI SHUTTLECOCK", (255, 255, 255)), ("KEYCHAIN", ACCENT)]):
        ff = f if k == 0 else F_XBOLD(84)
        w_, h_, bb = tw(d, s, ff)
        if w_ > W - 80:
            ff = F_BLACK(int(96 * (W - 80) / w_))
            w_, h_, bb = tw(d, s, ff)
        y = 1340 + k * 118 + (1 - p) * 60
        a = int(255 * clamp(prog(t, 0.3 + k * 0.1, 0.3)))
        d.text((cx - w_ / 2 - bb[0] + 4, y - bb[1] + 6), s, font=ff, fill=(0, 0, 0, int(a * 0.4)))
        d.text((cx - w_ / 2 - bb[0], y - bb[1]), s, font=ff, fill=col + (a,))

    # CTA pill with pulse
    p = ease_out_back(prog(t, 0.7, 0.55), 2.2)
    if p > 0:
        pulse = 1 + 0.04 * math.sin(max(0, t - 1.2) * 9)
        sc = p * pulse
        s = "ORDER SEKARANG  →"
        fcta = F_BLACK(52)
        w_, h_, bb = tw(d, s, fcta)
        bw, bh = w_ + 110, 112
        pill = Image.new("RGBA", (bw + 80, bh + 80), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pill)
        pd.rounded_rectangle([40, 40, 40 + bw, 40 + bh], 56, fill=ACCENT + (140,))
        pill = pill.filter(ImageFilter.GaussianBlur(18))
        pd = ImageDraw.Draw(pill)
        pd.rounded_rectangle([40, 40, 40 + bw, 40 + bh], 56, fill=ACCENT + (255,))
        pd.text((40 + (bw - w_) / 2 - bb[0], 40 + (bh - h_) / 2 - bb[1]), s, font=fcta, fill=(20, 22, 34, 255))
        # glint sweeping across the pill
        g = prog(t, 1.15, 0.5)
        if 0 < g < 1:
            gl = Image.new("L", pill.size, 0)
            gx = 40 + g * (bw + 120) - 60
            ImageDraw.Draw(gl).polygon([(gx, 40), (gx + 40, 40), (gx - 10, 40 + bh), (gx - 50, 40 + bh)], fill=150)
            mask = Image.new("L", pill.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([40, 40, 40 + bw, 40 + bh], 56, fill=255)
            gl = Image.fromarray((np.asarray(gl, np.float32) * np.asarray(mask, np.float32) / 255).astype(np.uint8))
            white = Image.new("RGBA", pill.size, (255, 255, 255, 255))
            white.putalpha(gl.filter(ImageFilter.GaussianBlur(3)))
            pill.alpha_composite(white)
        pill = pill.resize((max(1, int(pill.width * sc)), max(1, int(pill.height * sc))), Image.BICUBIC)
        img.alpha_composite(pill, (int(cx - pill.width / 2), int(1640 + (bh + 80) / 2 - pill.height / 2)))
    return img


# ---------------------------------------------------------------- render
def zoom(img, z, cx=W / 2, cy=H / 2, dx=0.0, dy=0.0):
    M = np.float32([[z, 0, (1 - z) * cx + dx], [0, z, (1 - z) * cy + dy]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def grade_fg(f):
    # mild S-curve, a touch of warmth and pop
    x = f / 255.0
    x = x * 0.75 + (x * x * (3 - 2 * x)) * 0.25
    x = np.clip(x * 1.04 + 0.01, 0, 1)
    g = x.mean(2, keepdims=True)
    x = g + (x - g) * 1.08
    return np.clip(x, 0, 1) * 255


def render(frames, masks, prods, vpath):
    n = len(frames)
    dur = n / FPS
    nout = int(OUTRO * FPS)
    back = make_backdrop()
    bokeh = Bokeh()
    sparkles = Sparkles()
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
        "-pix_fmt", "yuv420p", vpath], stdin=subprocess.PIPE)
    last = None
    for i in range(n + nout):
        t = i / FPS
        if i < n:
            fr = clean_hand(frames[i])
            m = masks[i][..., None]
            prod = prods[i]
            fg = grade_fg(cv2.addWeighted(fr, 1.35, cv2.GaussianBlur(fr, (0, 0), 1.4), -0.35, 0).astype(np.float32))
            bg = back + bokeh.layer(t)
            # soft contact shadow on the backdrop
            sh = cv2.GaussianBlur(masks[i], (0, 0), 26)
            sh = np.roll(np.roll(sh, 40, 0), 26, 1)
            bg = bg * (1 - 0.5 * sh)[..., None]
            # light wrap: let the backdrop's light bleed into the subject's edge
            edge = (m[..., 0] * (1 - cv2.GaussianBlur(masks[i], (0, 0), 5)))[..., None]
            fg = fg + (cv2.GaussianBlur(bg, (0, 0), 10) * 1.6 - fg) * np.clip(edge * 1.4, 0, 0.45)
            comp = fg * m + bg * (1 - m)
            shine(comp, t, prod, 1.05)
            shine(comp, t, prod, 3.6)
            sparkles.draw(comp, t, prod)
            # camera: intro punch-in + slow push
            z = 1.0 + 0.035 * (t / dur) + 0.12 * (1 - ease_out_cubic(prog(t, 0.0, 1.0)))
            comp = zoom(comp, z, dy=-10 * (1 - ease_out_cubic(prog(t, 0, 1.0))))
            # vignette-ish fade from black
            comp *= ease_out_cubic(prog(t, 0, 0.45))
            last = comp.copy()
            tf = 1 - ease_in_out(prog(t, dur - 0.45, 0.4))
            ov = text_layer(t, tf)
        else:
            to = t - dur
            # outro: last frame, slow zoom + blur + darken, flash in
            zb = zoom(last, 1.0 + 0.05 * ease_out_cubic(prog(to, 0, OUTRO)))
            bl = cv2.GaussianBlur(zb, (0, 0), 1 + 14 * ease_out_cubic(prog(to, 0, 0.5)))
            comp = bl * (1 - 0.45 * ease_out_cubic(prog(to, 0, 0.5)))
            fl = 1 - prog(to, 0, 0.35)
            comp = comp + (255 - comp) * fl * 0.55 * (to < 0.35)
            ov = outro_layer(to)
            comp *= 1 - prog(t, dur + OUTRO - 0.35, 0.35)
        out = np.clip(comp, 0, 255).astype(np.uint8)
        a = np.asarray(ov, np.float32)
        if a[..., 3].any():
            al = a[..., 3:4] / 255
            rgb = a[..., 2::-1]
            fade = 1.0 if i < n else 1 - prog(t, dur + OUTRO - 0.35, 0.35)
            out = np.clip(out * (1 - al * fade) + rgb * al * fade, 0, 255).astype(np.uint8)
        enc.stdin.write(out.tobytes())
        if i % 15 == 0:
            print(f"  frame {i}/{n + nout}", flush=True)
    enc.stdin.close()
    enc.wait()
    return dur + OUTRO


# ---------------------------------------------------------------- audio
def build_music(path, dur, chips_at=(2.0, 2.3, 2.6)):
    n = int((dur + 0.3) * SR)
    t = np.arange(n) / SR
    mix = np.zeros((n, 2), np.float32)
    note = lambda m: 440 * 2 ** ((m - 69) / 12)
    bpm = 112
    beat = 60 / bpm

    def put(s0, w, pan=0.5):
        s0 = int(s0 * SR)
        if s0 >= n:
            return
        w = w[: n - s0]
        mix[s0:s0 + len(w), 0] += w * (1 - pan) * 2
        mix[s0:s0 + len(w), 1] += w * pan * 2

    def pluck(m, ln=0.5, amp=0.08, bright=1.0):
        tt = np.arange(int(ln * SR)) / SR
        f = note(m)
        w = (np.sin(2 * np.pi * f * tt) + 0.4 * bright * np.sin(4 * np.pi * f * tt)
             + 0.15 * bright * np.sin(6 * np.pi * f * tt)) * np.exp(-tt * 7)
        return w * np.minimum(1, tt / 0.003) * amp

    # chords C - G - Am - F, soft pad + arpeggio
    chords = [[60, 64, 67, 72], [55, 59, 62, 67], [57, 60, 64, 69], [53, 57, 60, 65]]
    bar = beat * 4
    k = 0
    while k * bar < dur:
        ch = chords[k % 4]
        s0, s1 = int(k * bar * SR), int(min(n, ((k + 1) * bar + 0.6) * SR))
        tt = t[s0:s1] - t[s0]
        env = np.minimum(1, tt / 0.3) * np.clip((bar + 0.6 - tt) / 0.6, 0, 1)
        for m in ch:
            f = note(m - 12)
            w = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * 2.003 * f * tt)) * env * 0.022
            mix[s0:s1, 0] += w
            mix[s0:s1, 1] += w
        # bass
        put(k * bar, pluck(ch[0] - 24, bar, 0.12, 0.3))
        put(k * bar + beat * 2.5, pluck(ch[0] - 24, beat * 1.5, 0.08, 0.3))
        # arpeggio (8ths)
        pat = [0, 1, 2, 3, 2, 1, 2, 3]
        for j, pi in enumerate(pat):
            put(k * bar + j * beat / 2, pluck(ch[pi] + 12, 0.45, 0.045), 0.35 + 0.3 * (j % 2))
        k += 1

    rng = np.random.default_rng(3)
    # soft kick + shaker for groove
    for b in range(int(dur / beat) + 1):
        tt = np.arange(int(0.25 * SR)) / SR
        kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14) * 0.16
        if b % 2 == 0:
            put(b * beat, kick)
        sh = rng.standard_normal(int(0.06 * SR)).astype(np.float32)
        sh = np.diff(sh, prepend=0) * np.exp(-np.arange(len(sh)) / SR * 60) * 0.018
        put(b * beat + beat / 2, sh, 0.6)

    def whoosh(at, ln=0.55, amp=0.12):
        nz = rng.standard_normal(int(ln * SR)).astype(np.float32)
        kern = np.exp(-np.linspace(-3, 3, 13) ** 2)
        nz = np.convolve(nz, kern / kern.sum(), mode="same")
        env = np.sin(np.pi * np.linspace(0, 1, len(nz))) ** 2
        put(at, nz * env * amp)

    def chime(at, m, amp=0.06, pan=0.5):
        tt = np.arange(int(1.6 * SR)) / SR
        f = note(m)
        w = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2.76 * tt)) * np.exp(-tt * 4)
        put(at, w * amp * np.minimum(1, tt / 0.002), pan)

    def pop(at, amp=0.09):
        tt = np.arange(int(0.12 * SR)) / SR
        w = np.sin(2 * np.pi * (500 + 900 * np.exp(-tt * 40)) * tt) * np.exp(-tt * 35) * amp
        put(at, w)

    whoosh(0.0, 0.7, 0.10)
    whoosh(0.5, 0.6, 0.08)
    for k2, at in enumerate((1.05, 3.6)):           # product shines
        chime(at + 0.25, 88 + k2 * 3, 0.05, 0.6)
        chime(at + 0.35, 95, 0.035, 0.4)
    for at in chips_at:
        pop(at + 0.05)
    out0 = dur - OUTRO
    whoosh(out0 - 0.2, 0.5, 0.12)
    for m, d0 in [(72, 0.3), (76, 0.38), (79, 0.46), (84, 0.54)]:
        chime(out0 + d0, m, 0.05)

    fade = np.ones(n, np.float32)
    fl = int(0.6 * SR)
    fade[-fl:] = np.linspace(1, 0, fl)
    mix *= fade[:, None]
    mix *= 0.85 / max(1e-6, np.abs(mix).max())
    with wave.open(path, "wb") as wv:
        wv.setnchannels(2)
        wv.setsampwidth(2)
        wv.setframerate(SR)
        wv.writeframes((mix * 32767).astype(np.int16).tobytes())


def make_cover(video, path, at):
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", video, "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    Image.frombytes("RGB", (W, H), raw).save(path, quality=93)


# ---------------------------------------------------------------- main
def main():
    print("Reading frames...")
    frames = read_frames()
    sess = get_model()
    print(f"Segmenting {len(frames)} frames...")
    masks, prods = [], []
    for i, fr in enumerate(frames):
        m, p = segment(sess, fr)
        masks.append(m.astype(np.float16))
        prods.append(p.astype(np.float16))
        if i % 30 == 0:
            print(f"  mask {i}/{len(frames)}", flush=True)
    # light temporal smoothing of the mattes (reduces edge shimmer)
    sm_m, sm_p = [], []
    for i in range(len(frames)):
        a, b = max(0, i - 1), min(len(frames) - 1, i + 1)
        sm_m.append((0.25 * masks[a].astype(np.float32) + 0.5 * masks[i] + 0.25 * masks[b]).astype(np.float32))
        sm_p.append((0.25 * prods[a].astype(np.float32) + 0.5 * prods[i] + 0.25 * prods[b]).astype(np.float32))
    del masks, prods
    with tempfile.TemporaryDirectory() as td:
        vtmp, atmp = os.path.join(td, "v.mp4"), os.path.join(td, "a.wav")
        print("Rendering...")
        total = render(frames, sm_m, sm_p, vtmp)
        print("Soundtrack...")
        build_music(atmp, total)
        subprocess.check_call([
            "ffmpeg", "-v", "error", "-y", "-i", vtmp, "-i", atmp, "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", DST])
    cover = os.path.splitext(DST)[0] + "_cover.jpg"
    make_cover(DST, cover, total - 0.5)
    print("Done ->", DST, "+", cover)


if __name__ == "__main__":
    main()
