#!/usr/bin/env python3
"""Edit video: "UI world" overlay + animations + soft sound + STORM headline.

Usage: python3 edit_video.py INPUT.mp4 OUTPUT.mp4
Needs: ffmpeg, numpy, Pillow.
"""
import math
import os
import random
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SRC, DST = sys.argv[1], sys.argv[2]
W, H = 720, 1344
FPS = 30
SR = 44100
FONT_DIR = "/usr/share/fonts/opentype/inter/"


def font(name, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)


F_BLACK = lambda s: font("InterDisplay-Black.otf", s)
F_BOLD = lambda s: font("Inter-Bold.otf", s)
F_SEMI = lambda s: font("Inter-SemiBold.otf", s)
F_MED = lambda s: font("Inter-Medium.otf", s)

# ---------------------------------------------------------------- helpers
def probe_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", path]).decode().strip()
    return float(out)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out_cubic(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_out_back(t, s=1.70158):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def prog(t, start, dur):
    return clamp((t - start) / dur)


DUR = probe_duration(SRC)
NFRAMES = int(round(DUR * FPS))

# ---------------------------------------------------------------- static assets
def vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    v = 1 - 0.38 * np.clip((d - 0.55) / 0.85, 0, 1) ** 1.6
    return v[..., None]


VIG = vignette()

# warm, soft grade: lift shadows, slight warm tint
LUT = np.arange(256, dtype=np.float32) / 255.0
LUT = 0.04 + 0.96 * (LUT - 0.5 * LUT * (1 - LUT) * 0.25)  # gentle contrast + lift
GRADE = np.array([1.04, 1.0, 0.95], np.float32)


def heart_poly(cx, cy, size, n=48):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x = 16 * math.sin(a) ** 3
        y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((cx + x * size / 34, cy + y * size / 34))
    return pts


def rounded(draw, box, r, **kw):
    draw.rounded_rectangle(box, r, **kw)


def text_w(draw, s, f):
    b = draw.textbbox((0, 0), s, font=f)
    return b[2] - b[0], b[3] - b[1], b


# floating hearts / sparkles (pre-randomised)
random.seed(7)
HEARTS = []
for i in range(26):
    HEARTS.append(dict(
        t0=1.2 + i * 0.36 + random.uniform(-0.1, 0.1),
        x=W - 70 + random.uniform(-18, 18),
        drift=random.uniform(-90, 30),
        size=random.uniform(22, 38),
        life=random.uniform(1.8, 2.6),
        col=random.choice([(255, 77, 109), (255, 120, 160), (255, 190, 210), (255, 255, 255)]),
    ))
SPARKS = [dict(x=random.uniform(0, W), y=random.uniform(0, H), ph=random.uniform(0, 6.28),
               sp=random.uniform(1.5, 3.5), r=random.uniform(1.5, 3.5)) for _ in range(40)]
RAIN = [dict(x=random.uniform(-200, W), y=random.uniform(-H, H), v=random.uniform(1700, 2400),
             l=random.uniform(30, 70)) for _ in range(140)]
LIGHTNING_T = [0.55, 0.72, 1.9]

TICKER = "  •  MOMEN SPESIAL  •  BUNGA UNTUK TERSAYANG  •  BAHAGIA SELALU  •  #STORM  "


def lightning_flash(t):
    v = 0.0
    for lt in LIGHTNING_T:
        dt = t - lt
        if 0 <= dt < 0.35:
            v = max(v, math.exp(-dt * 14) * (1.0 if lt < 1 else 0.6))
    return v


def bolt_points(seed, x0, y0, x1, y1):
    rnd = random.Random(seed)
    pts = [(x0, y0)]
    n = 12
    for i in range(1, n):
        f = i / n
        pts.append((x0 + (x1 - x0) * f + rnd.uniform(-38, 38), y0 + (y1 - y0) * f))
    pts.append((x1, y1))
    return pts


# ---------------------------------------------------------------- overlay
def draw_overlay(t, base):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    ui_in = ease_out_cubic(prog(t, 0.9, 0.7))  # UI slides in after the headline hit

    # --- storm rain (first ~3.2s, fading)
    rain_a = (1 - prog(t, 2.4, 0.8)) * 0.55
    if rain_a > 0.01:
        for r in RAIN:
            y = (r["y"] + r["v"] * t) % (H + 200) - 100
            x = r["x"] + (y + 100) * 0.18
            d.line([(x, y), (x + r["l"] * 0.18, y + r["l"])],
                   fill=(220, 230, 255, int(150 * rain_a)), width=2)

    # --- lightning bolts
    for k, lt in enumerate(LIGHTNING_T):
        dt = t - lt
        if 0 <= dt < 0.16:
            a = int(255 * (1 - dt / 0.16))
            pts = bolt_points(k, 140 + k * 220, 0, 220 + k * 160, 520)
            glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.line(pts, fill=(150, 180, 255, a), width=18)
            glow = glow.filter(ImageFilter.GaussianBlur(10))
            ov.alpha_composite(glow)
            d.line(pts, fill=(255, 255, 255, a), width=4)

    # --- soft sparkles (after storm)
    sp_a = prog(t, 2.6, 1.0)
    if sp_a > 0:
        for s in SPARKS:
            tw = 0.5 + 0.5 * math.sin(s["ph"] + t * s["sp"])
            a = int(170 * sp_a * tw ** 3)
            if a > 4:
                x, y, r = s["x"], (s["y"] - t * 12) % H, s["r"]
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 245, 225, a))
                d.line([(x - r * 3, y), (x + r * 3, y)], fill=(255, 245, 225, a // 2), width=1)
                d.line([(x, y - r * 3), (x, y + r * 3)], fill=(255, 245, 225, a // 2), width=1)

    # --- viewfinder corner brackets
    if ui_in > 0:
        m = 26 + (1 - ui_in) * 40
        L = 46
        c = (255, 255, 255, int(200 * ui_in))
        for (cx, cy, sx, sy) in [(m, 130, 1, 1), (W - m, 130, -1, 1),
                                 (m, H - 190, 1, -1), (W - m, H - 190, -1, -1)]:
            d.line([(cx, cy), (cx + sx * L, cy)], fill=c, width=4)
            d.line([(cx, cy), (cx, cy + sy * L)], fill=c, width=4)

    # --- status bar (phone UI)
    sb_y = -60 * (1 - ui_in) + 22
    if ui_in > 0:
        a = int(255 * ui_in)
        f = F_SEMI(26)
        d.text((36, sb_y), "19:30", font=f, fill=(255, 255, 255, a))
        # signal bars
        bx = W - 190
        for i in range(4):
            h = 8 + i * 5
            d.rounded_rectangle([bx + i * 9, sb_y + 26 - h, bx + i * 9 + 6, sb_y + 26], 2,
                                fill=(255, 255, 255, a))
        # wifi
        wx, wy = W - 132, sb_y + 26
        for i, rr in enumerate([20, 13, 6]):
            d.arc([wx - rr, wy - rr, wx + rr, wy + rr], 225, 315, fill=(255, 255, 255, a), width=4)
        # battery
        bx2 = W - 96
        d.rounded_rectangle([bx2, sb_y + 6, bx2 + 50, sb_y + 28], 6, outline=(255, 255, 255, a), width=3)
        d.rectangle([bx2 + 52, sb_y + 12, bx2 + 55, sb_y + 22], fill=(255, 255, 255, a))
        d.rounded_rectangle([bx2 + 5, sb_y + 11, bx2 + 5 + 33, sb_y + 23], 3, fill=(120, 230, 140, a))

    # --- app header: LIVE pill + viewer count
    if ui_in > 0:
        hx = 36 - 300 * (1 - ui_in)
        hy = 78
        pulse = 0.6 + 0.4 * math.sin(t * 6)
        rounded(d, [hx, hy, hx + 116, hy + 44], 22, fill=(255, 45, 85, int(235 * ui_in)))
        d.ellipse([hx + 16, hy + 15, hx + 30, hy + 29], fill=(255, 255, 255, int(255 * pulse * ui_in)))
        d.text((hx + 40, hy + 7), "LIVE", font=F_BOLD(25), fill=(255, 255, 255, int(255 * ui_in)))
        viewers = int(1200 + 3400 * ease_in_out(prog(t, 1.2, DUR - 1.5)))
        vtxt = f"{viewers / 1000:.1f}K"
        rounded(d, [hx + 126, hy, hx + 126 + 120, hy + 44], 22, fill=(0, 0, 0, int(110 * ui_in)))
        # eye icon
        ex, ey = hx + 152, hy + 22
        d.ellipse([ex - 13, ey - 8, ex + 13, ey + 8], outline=(255, 255, 255, int(255 * ui_in)), width=3)
        d.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=(255, 255, 255, int(255 * ui_in)))
        d.text((hx + 174, hy + 8), vtxt, font=F_SEMI(23), fill=(255, 255, 255, int(255 * ui_in)))

    # --- right action rail (heart / comment / share) with counters
    rail_in = ease_out_back(prog(t, 1.3, 0.6))
    if rail_in > 0:
        rx = W - 70 + 140 * (1 - clamp(rail_in, 0, 1.2))
        a = int(255 * clamp(rail_in))
        likes = int(800 + 9200 * ease_in_out(prog(t, 1.3, DUR - 1.6)))
        items = [("heart", f"{likes / 1000:.1f}K"), ("chat", "248"), ("share", "Kirim")]
        for i, (kind, label) in enumerate(items):
            cy = H - 620 + i * 120
            beat = 1 + 0.12 * max(0, math.sin(t * 7)) ** 8 if kind == "heart" else 1
            d.ellipse([rx - 34, cy - 34, rx + 34, cy + 34], fill=(0, 0, 0, int(90 * clamp(rail_in))))
            if kind == "heart":
                d.polygon(heart_poly(rx, cy + 2, 40 * beat), fill=(255, 60, 100, a))
            elif kind == "chat":
                d.rounded_rectangle([rx - 20, cy - 16, rx + 20, cy + 12], 10, fill=(255, 255, 255, a))
                d.polygon([(rx - 10, cy + 10), (rx - 16, cy + 22), (rx + 2, cy + 11)], fill=(255, 255, 255, a))
            else:
                d.polygon([(rx - 18, cy + 14), (rx + 20, cy - 2), (rx - 18, cy - 18), (rx - 12, cy - 2)],
                          fill=(255, 255, 255, a))
            tw_, _, _ = text_w(d, label, F_SEMI(20))
            d.text((rx - tw_ / 2, cy + 38), label, font=F_SEMI(20), fill=(255, 255, 255, a))

    # --- floating hearts
    for hrt in HEARTS:
        p = (t - hrt["t0"]) / hrt["life"]
        if 0 <= p <= 1:
            e = ease_out_cubic(p)
            x = hrt["x"] + hrt["drift"] * e + 14 * math.sin(p * 9)
            y = H - 640 - 420 * e
            sc = hrt["size"] * (0.4 + 0.6 * ease_out_back(min(1, p * 4)))
            a = int(230 * (1 - p) ** 1.2)
            d.polygon(heart_poly(x, y, sc), fill=hrt["col"] + (a,))

    # --- comment bubbles (soft UI chat)
    comments = [(3.4, "nadia_", "MasyaAllah cantiknya 🌸"), (5.2, "rizky.p", "So sweet bang!"),
                (7.0, "ayu_lestari", "Barakallah 🤍")]
    for k, (ct, user, msg) in enumerate(comments):
        p = prog(t, ct, 0.5)
        if p <= 0:
            continue
        age = t - ct
        fade = 1 - prog(age, 3.2, 0.6)
        if fade <= 0:
            continue
        # move up as newer ones appear
        newer = sum(1 for c2 in comments if t >= c2[0] and c2[0] > ct)
        y = H - 390 - newer * 78 + 40 * (1 - ease_out_cubic(p))
        a = clamp(ease_out_cubic(p) * fade)
        msg_clean = msg.replace(" 🌸", "").replace(" 🤍", "")
        f1, f2 = F_BOLD(20), F_MED(22)
        mw = max(text_w(d, user, f1)[0], text_w(d, msg_clean, f2)[0])
        x0 = 36
        rounded(d, [x0, y, x0 + mw + 86, y + 64], 20, fill=(0, 0, 0, int(105 * a)))
        d.ellipse([x0 + 10, y + 12, x0 + 50, y + 52], fill=(255, 140 - k * 30, 170, int(255 * a)))
        d.text((x0 + 22, y + 18), user[0].upper(), font=F_BOLD(22), fill=(255, 255, 255, int(255 * a)))
        d.text((x0 + 62, y + 8), user, font=f1, fill=(255, 215, 225, int(255 * a)))
        d.text((x0 + 62, y + 32), msg_clean, font=f2, fill=(255, 255, 255, int(255 * a)))

    # --- STORM headline lower-third + ticker (docked)
    lt_in = ease_out_cubic(prog(t, 2.3, 0.6))
    if lt_in > 0:
        y0 = H - 250 + 120 * (1 - lt_in)
        a = int(255 * lt_in)
        # tag
        rounded(d, [32, y0, 32 + 178, y0 + 50], 10, fill=(255, 196, 0, a))
        d.text((48, y0 + 8), "HEADLINE", font=F_BLACK(28), fill=(20, 20, 30, a))
        # title bar
        rounded(d, [32, y0 + 56, W - 32, y0 + 124], 12, fill=(16, 22, 48, int(225 * lt_in)))
        d.rectangle([32, y0 + 56, 42, y0 + 124], fill=(80, 150, 255, a))
        d.text((60, y0 + 64), "STORM", font=F_BLACK(46), fill=(255, 255, 255, a))
        sw = text_w(d, "STORM", F_BLACK(46))[0]
        d.text((60 + sw + 18, y0 + 80), "— momen penuh cinta", font=F_MED(26),
               fill=(190, 210, 255, a))
        # ticker
        ty = y0 + 130
        d.rectangle([32, ty, W - 32, ty + 40], fill=(255, 255, 255, int(220 * lt_in)))
        tf = F_BOLD(22)
        tw_ = text_w(d, TICKER, tf)[0]
        off = -((t - 2.3) * 110) % tw_
        tick = Image.new("RGBA", (W - 64, 40), (0, 0, 0, 0))
        td = ImageDraw.Draw(tick)
        x = off - tw_
        while x < W:
            td.text((x, 7), TICKER, font=tf, fill=(16, 22, 48, a))
            x += tw_
        ov.alpha_composite(tick, (32, int(ty)))

    # --- progress bar
    if ui_in > 0:
        py = H - 34
        d.rounded_rectangle([32, py, W - 32, py + 6], 3, fill=(255, 255, 255, int(80 * ui_in)))
        px = 32 + (W - 64) * (t / DUR)
        d.rounded_rectangle([32, py, px, py + 6], 3, fill=(255, 60, 100, int(255 * ui_in)))
        d.ellipse([px - 9, py - 6, px + 9, py + 12], fill=(255, 255, 255, int(255 * ui_in)))

    # --- big STORM headline intro (0 .. ~2.4s)
    big = storm_title(t)
    if big is not None:
        ov.alpha_composite(big)

    # --- ending card
    end_p = ease_out_cubic(prog(t, DUR - 1.6, 0.8))
    if end_p > 0:
        f = F_BLACK(54)
        s1 = "Bahagia Selalu"
        tw_, th_, _ = text_w(d, s1, f)
        y = H * 0.21 + 30 * (1 - end_p)
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        gd.text(((W - tw_) / 2, y), s1, font=f, fill=(255, 120, 160, int(220 * end_p)))
        g = g.filter(ImageFilter.GaussianBlur(14))
        ov.alpha_composite(g)
        d.text(((W - tw_) / 2, y), s1, font=f, fill=(255, 255, 255, int(255 * end_p)))
        d.polygon(heart_poly(W / 2, y - 40, 44 * ease_out_back(prog(t, DUR - 1.3, 0.5))),
                  fill=(255, 60, 100, int(255 * end_p)))
    return ov


def storm_title(t):
    if t > 2.6:
        return None
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    appear = ease_out_back(prog(t, 0.45, 0.35), 2.2)
    leave = ease_in_out(prog(t, 2.0, 0.5))
    if appear <= 0:
        return None
    alpha = clamp(prog(t, 0.45, 0.15)) * (1 - leave)
    size = int(150 * (0.6 + 0.4 * appear) * (1 - 0.35 * leave))
    f = F_BLACK(max(10, size))
    d = ImageDraw.Draw(img)
    txt = "STORM"
    tw_, th_, bb = text_w(d, txt, f)
    shake = 0
    if 0.45 < t < 1.0:
        shake = (1 - prog(t, 0.45, 0.55)) * 14
    jx = random.Random(int(t * 60)).uniform(-shake, shake)
    jy = random.Random(int(t * 60) + 1).uniform(-shake, shake)
    cx = (W - tw_) / 2 - bb[0] + jx
    cy = H * 0.36 - th_ / 2 - bb[1] + jy - 40 * leave
    a = int(255 * alpha)
    # glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((cx, cy), txt, font=f, fill=(90, 150, 255, int(a * 0.9)))
    glow = glow.filter(ImageFilter.GaussianBlur(22))
    img.alpha_composite(glow)
    # RGB split (glitch) strongest at impact & flashes
    split = 3 + 16 * lightning_flash(t) + 10 * (1 - prog(t, 0.45, 0.4))
    d.text((cx - split, cy), txt, font=f, fill=(255, 40, 90, int(a * 0.7)))
    d.text((cx + split, cy), txt, font=f, fill=(40, 200, 255, int(a * 0.7)))
    d.text((cx, cy), txt, font=f, fill=(255, 255, 255, a), stroke_width=2, stroke_fill=(20, 30, 70, a))
    # subtitle
    sub_p = ease_out_cubic(prog(t, 0.85, 0.4)) * (1 - ease_in_out(prog(t, 1.9, 0.35)))
    if sub_p > 0:
        sf = F_SEMI(30)
        s = "B R E A K I N G   M O M E N T"
        sw, _, _ = text_w(d, s, sf)
        sy = cy + bb[3] + 26
        d.rectangle([(W - sw) / 2 - 20, sy - 6, (W - sw) / 2 - 20 + (sw + 40) * sub_p, sy + 42],
                    fill=(255, 196, 0, int(235 * sub_p)))
        if sub_p > 0.6:
            d.text(((W - sw) / 2, sy), s, font=sf, fill=(20, 20, 30, int(255 * prog(sub_p, 0.6, 0.4))))
    return img


# ---------------------------------------------------------------- video pass
def process_video(tmp_video):
    dec = subprocess.Popen([
        "ffmpeg", "-v", "error", "-i", SRC, "-vf", f"scale={W}:{H}:flags=lanczos,fps={FPS}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", tmp_video], stdin=subprocess.PIPE)
    fsize = W * H * 3
    i = 0
    while True:
        buf = dec.stdout.read(fsize)
        if len(buf) < fsize:
            break
        t = i / FPS
        fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3)

        # slow Ken Burns push-in + intro punch zoom
        z = 1.0 + 0.06 * (t / DUR) + 0.10 * (1 - ease_out_cubic(prog(t, 0.0, 0.9)))
        sh = lightning_flash(t)
        img = Image.fromarray(fr)
        if z > 1.001:
            cw, ch = W / z, H / z
            ox = min(W - cw, max(0.0, (W - cw) / 2 + sh * 8))
            oy = (H - ch) / 2
            img = img.resize((W, H), Image.BICUBIC, box=(ox, oy, ox + cw, oy + ch))
        a = np.asarray(img).astype(np.float32) / 255.0

        # grade
        a = np.interp(a, np.linspace(0, 1, 256), LUT) * GRADE
        # storm mood: cooler/darker during intro, warming up
        storm = 1 - ease_in_out(prog(t, 1.8, 1.4))
        if storm > 0:
            grey = a.mean(axis=2, keepdims=True)
            cool = (a * 0.55 + grey * 0.45) * np.array([0.82, 0.9, 1.12], np.float32) * 0.78
            a = a * (1 - storm) + cool * storm
        a *= VIG
        # lightning flash
        if sh > 0:
            a = a + (1 - a) * sh * 0.75
        # fade in / out
        a *= ease_out_cubic(prog(t, 0, 0.45)) * (1 - prog(t, DUR - 0.5, 0.5))
        base = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert("RGBA")

        base.alpha_composite(draw_overlay(t, base))
        enc.stdin.write(base.convert("RGB").tobytes())
        i += 1
        if i % 30 == 0:
            print(f"  frame {i}/{NFRAMES}", flush=True)
    enc.stdin.close()
    enc.wait()
    dec.wait()


# ---------------------------------------------------------------- audio pass
def adsr(n, a, r):
    env = np.ones(n, np.float32)
    na, nr = int(a * SR), int(r * SR)
    env[:na] = np.linspace(0, 1, na)
    if nr:
        env[-nr:] *= np.linspace(1, 0, nr)
    return env


def onepole_lp(x, cutoff):
    # vectorised-ish one-pole low-pass via cumulative trick in chunks
    a = math.exp(-2 * math.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def build_music(path):
    n = int((DUR + 0.5) * SR)
    t = np.arange(n) / SR
    mix = np.zeros((n, 2), np.float32)

    def note(f):
        return 440 * 2 ** ((f - 69) / 12)

    # soft pad: Cmaj9 -> Am9 -> Fmaj9 -> Gsus (warm, slow)
    chords = [[48, 55, 64, 67, 74], [45, 52, 60, 64, 71], [41, 48, 57, 64, 67], [43, 50, 59, 62, 69]]
    seg = DUR / len(chords)
    for ci, ch in enumerate(chords):
        s0, s1 = int(ci * seg * SR), int(min(n, ((ci + 1) * seg + 1.2) * SR))
        tt = t[s0:s1] - t[s0]
        env = adsr(s1 - s0, 1.0, 1.4)
        for k, m in enumerate(ch):
            f = note(m)
            for det, pan in [(-0.12, 0.3), (0.12, 0.7)]:
                w = np.sin(2 * np.pi * (f + det) * tt) + 0.25 * np.sin(2 * np.pi * 2 * (f + det) * tt)
                w *= env * (0.05 if k == 0 else 0.03)
                mix[s0:s1, 0] += w * (1 - pan)
                mix[s0:s1, 1] += w * pan

    # gentle music-box / chime notes (pentatonic), synced to UI events
    def chime(at, midi, amp=0.11, pan=0.5):
        s0 = int(at * SR)
        ln = int(2.2 * SR)
        if s0 >= n:
            return
        ln = min(ln, n - s0)
        tt = np.arange(ln) / SR
        f = note(midi)
        w = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * f * 2.01 * tt)
             + 0.12 * np.sin(2 * np.pi * f * 3.98 * tt)) * np.exp(-tt * 3.2)
        w *= np.minimum(1, tt / 0.004) * amp
        mix[s0:s0 + ln, 0] += w * (1 - pan)
        mix[s0:s0 + ln, 1] += w * pan

    melody = [76, 79, 81, 84, 81, 79, 76, 74, 76, 79, 84, 88]
    rnd = random.Random(3)
    for i, m in enumerate(melody):
        at = 2.6 + i * (DUR - 3.6) / len(melody)
        chime(at, m, 0.07, rnd.uniform(0.3, 0.7))
    for at in (1.0, 1.35):               # UI slide-in pings
        chime(at, 84 if at < 1.2 else 88, 0.06, 0.5)
    for ct in (3.4, 5.2, 7.0):           # comment pops
        chime(ct, 91, 0.045, 0.3)
    chime(DUR - 1.6, 72, 0.08, 0.5)      # ending
    chime(DUR - 1.6, 76, 0.07, 0.4)
    chime(DUR - 1.6, 79, 0.07, 0.6)

    rng = np.random.default_rng(1)
    # soft whoosh into headline
    s0, ln = int(0.15 * SR), int(0.6 * SR)
    noise = rng.standard_normal(ln).astype(np.float32)
    sweep = np.linspace(0, 1, ln)
    env = np.sin(np.pi * sweep) ** 2
    nz = onepole_lp(noise, 1800) * env * 0.35
    mix[s0:s0 + ln, 0] += nz
    mix[s0:s0 + ln, 1] += nz
    # soft distant thunder (low rumble) under lightning
    for lt, amp in [(0.55, 0.55), (1.9, 0.35)]:
        s0, ln = int(lt * SR), int(2.0 * SR)
        noise = rng.standard_normal(ln).astype(np.float32)
        rumble = onepole_lp(onepole_lp(noise, 140), 140)
        tt = np.arange(ln) / SR
        env = np.minimum(1, tt / 0.05) * np.exp(-tt * 1.8)
        rumble = rumble * env * amp * 2.5
        mix[s0:s0 + ln, 0] += rumble
        mix[s0:s0 + ln, 1] += rumble
    # light rain hiss during storm intro
    ln = int(3.2 * SR)
    hiss = rng.standard_normal(ln).astype(np.float32)
    hiss = hiss - onepole_lp(hiss, 2500)
    tt = np.arange(ln) / SR
    env = np.minimum(1, tt / 0.4) * (1 - np.clip((tt - 2.2) / 1.0, 0, 1))
    mix[:ln, 0] += hiss * env * 0.025
    mix[:ln, 1] += hiss * env * 0.025

    mix *= 0.9 / max(1e-6, np.abs(mix).max())
    pcm = (mix * 32767).astype(np.int16)
    with wave.open(path, "wb") as wv:
        wv.setnchannels(2)
        wv.setsampwidth(2)
        wv.setframerate(SR)
        wv.writeframes(pcm.tobytes())



# ---------------------------------------------------------------- cover
def make_cover(video, path, at=6.0):
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-ss", str(at), "-i", video, "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    img = Image.frombytes("RGB", (W, H), raw).convert("RGBA")
    # darken top for the title
    grad = np.zeros((H, W, 4), np.uint8)
    a = np.clip(1 - np.arange(H) / (H * 0.45), 0, 1) ** 1.5 * 190
    grad[..., 3] = a[:, None].astype(np.uint8)
    img.alpha_composite(Image.fromarray(grad, "RGBA"))
    d = ImageDraw.Draw(img)
    f = F_BLACK(170)
    tw_, th_, bb = text_w(d, "STORM", f)
    x, y = (W - tw_) / 2 - bb[0], 150 - bb[1]
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((x, y), "STORM", font=f, fill=(90, 150, 255, 230))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(26)))
    d.text((x - 6, y), "STORM", font=f, fill=(255, 40, 90, 170))
    d.text((x + 6, y), "STORM", font=f, fill=(40, 200, 255, 170))
    d.text((x, y), "STORM", font=f, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(20, 30, 70, 255))
    sf = F_SEMI(32)
    s = "M O M E N   P E N U H   C I N T A"
    sw = text_w(d, s, sf)[0]
    sy = y + bb[3] + 30
    d.rectangle([(W - sw) / 2 - 22, sy - 6, (W + sw) / 2 + 22, sy + 44], fill=(255, 196, 0, 240))
    d.text(((W - sw) / 2, sy), s, font=sf, fill=(20, 20, 30, 255))
    img.convert("RGB").save(path, quality=92)

# ---------------------------------------------------------------- main
def main():
    with tempfile.TemporaryDirectory() as td:
        vtmp = os.path.join(td, "v.mp4")
        mtmp = os.path.join(td, "music.wav")
        print("Building soft soundtrack...")
        build_music(mtmp)
        print("Rendering video frames...")
        process_video(vtmp)
        print("Mixing audio & muxing...")
        # original audio kept clear; soft music sits underneath (ducked), gentle reverb
        fc = (
            "[1:a]aresample=44100,asplit=2[orig][sc];"
            "[2:a]aecho=0.8:0.7:60|140:0.25|0.15,volume=0.55[mus];"
            "[mus][sc]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=400[duck];"
            "[duck][orig]amix=inputs=2:duration=first:normalize=0,"
            f"afade=t=in:d=0.4,afade=t=out:st={DUR - 0.8:.2f}:d=0.8,"
            "alimiter=limit=0.89[a]"
        )
        subprocess.check_call([
            "ffmpeg", "-v", "error", "-y", "-i", vtmp, "-i", SRC, "-i", mtmp,
            "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            "-movflags", "+faststart", DST])
    cover = os.path.splitext(DST)[0] + "_cover.jpg"
    make_cover(DST, cover)
    print("Done ->", DST, "+", cover)


if __name__ == "__main__":
    main()
