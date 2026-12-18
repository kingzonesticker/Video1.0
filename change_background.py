#!/usr/bin/env python3
"""Replace the green cutting-mat background with a pretty pastel surface.

Usage: python3 change_background.py INPUT.mp4 OUTPUT.mp4 [MASK_DIR]

MASK_DIR holds per-frame AI masks (m0000.png, ...) from rembg's
"birefnet-general-lite" model; missing ones are computed on the fly.
The final matte combines that AI mask (good for key rings / chains) with a
colour key (pink / blue letters + their thick white backing), so the name
tags never drop out even when the AI misses them.

The new background is tracked to the camera motion (estimated from the mat),
so it moves like a real surface under the keychains, and gets a soft drop
shadow + gentle vignette.

Needs: ffmpeg, numpy, Pillow, opencv-python-headless, rembg (for masks).
"""
import math
import os
import random
import subprocess
import sys

import cv2
import numpy as np

SRC, DST = sys.argv[1], sys.argv[2]
MASK_DIR = sys.argv[3] if len(sys.argv) > 3 else None


def probe(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,r_frame_rate:stream_side_data=rotation",
        "-of", "default=nw=1", path]).decode()
    d = dict(l.split("=", 1) for l in out.split() if "=" in l)
    w, h = int(d["width"]), int(d["height"])
    if abs(int(float(d.get("rotation", 0)))) in (90, 270):
        w, h = h, w
    return w, h, d["r_frame_rate"]


W, H, RATE = probe(SRC)


def frames(path):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    n = W * H * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    p.wait()


# ---------------------------------------------------------------- matte
_session = None


def ai_mask(i, frame):
    global _session
    fn = os.path.join(MASK_DIR, f"m{i:04d}.png") if MASK_DIR else None
    if fn and os.path.exists(fn):
        return cv2.imread(fn, cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255
    from PIL import Image
    from rembg import new_session, remove
    if _session is None:
        _session = new_session("birefnet-general-lite")
    m = remove(Image.fromarray(frame[..., ::-1]), session=_session, only_mask=True)
    m = np.asarray(m)
    if fn:
        os.makedirs(MASK_DIR, exist_ok=True)
        cv2.imwrite(fn, m)
    return m.astype(np.float32) / 255


def disk(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def fill_holes(m):
    """Fill enclosed holes of a binary uint8 mask (0/255)."""
    h, w = m.shape
    ff = np.zeros((h + 4, w + 4), np.uint8)
    inv = cv2.copyMakeBorder(255 - m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=255)
    cv2.floodFill(inv, ff, (0, 0), 0)
    return m | inv[1:-1, 1:-1]


def classes(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, s, v = [hsv[..., k].astype(np.int16) for k in range(3)]
    green = (h >= 35) & (h <= 100) & (s > 45)
    colour = (s > 70) & ~((h >= 30) & (h <= 100)) & (v > 90)      # pink / blue
    bright = ~green & (v > 105)                                     # white backing, metal, grid lines
    return green, colour, bright


def matte(frame, ai):
    green, colour, bright = classes(frame)
    col8 = colour.astype(np.uint8) * 255
    col8 = cv2.morphologyEx(col8, cv2.MORPH_OPEN, disk(3))        # drop stray red ink dots
    # thick light areas only (thin grid lines vanish under the opening)
    thick = cv2.morphologyEx((bright | colour).astype(np.uint8) * 255, cv2.MORPH_OPEN, disk(9))
    near = cv2.dilate(col8, disk(95))
    body = thick & near
    body = cv2.morphologyEx(body, cv2.MORPH_CLOSE, disk(7))
    body = fill_holes(body)
    body = cv2.morphologyEx(body, cv2.MORPH_OPEN, disk(5))
    body = cv2.erode(body, disk(1))

    # "is this pixel NOT mat?" soft gate: not green-tinted and not dark
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
    g = frame.astype(np.float32)
    greenness = g[..., 1] - np.maximum(g[..., 0], g[..., 2])        # G - max(B, R)
    gate = np.clip(1 - (greenness - 12) / 22, 0, 1) * np.clip((hsv[..., 2] - 60) / 40, 0, 1)
    gate = cv2.GaussianBlur(gate, (0, 0), 1.2)

    body_f = body.astype(np.float32) / 255
    # pixels added by closing / hole filling (key holes, gaps between tags):
    # let the mat test decide, so the new background shows through them
    added = (body > 0) & ~(thick > 0)
    body_f = np.where(added, body_f * gate, body_f)
    body_f = cv2.GaussianBlur(body_f, (0, 0), 1.6)

    # AI mask for rings / chains, but never on clearly green mat pixels
    ai_f = np.clip((ai - 0.25) / 0.5, 0, 1) * gate
    # keep only AI pieces connected to a name tag (rings + chains); drops mat
    # print such as numbers / triangles that the AI sometimes grabs
    link = cv2.dilate(((ai_f > 0.3) * 255).astype(np.uint8), disk(4)) | body
    nlab, lab = cv2.connectedComponents(link, connectivity=8)
    keep = np.zeros(nlab, bool)
    keep[np.unique(lab[body > 0])] = True
    keep[0] = False
    ai_f *= keep[lab]
    a = np.maximum(body_f, ai_f)
    return np.clip(a, 0, 1)


_x = np.arange(256, dtype=np.float32) / 255
FG_LUT = np.clip(255 * (1 - (1 - _x) ** 1.45) * 1.04, 0, 255).astype(np.uint8)   # brighten, keep whites clean


def despill(frame):
    """Remove green spill from the mat, then brighten to match the pastel set."""
    f = frame.astype(np.float32)
    b, g, r = f[..., 0], f[..., 1], f[..., 2]
    g2 = np.minimum(g, np.maximum(r, b) + 2)
    f = np.stack([b, g2, r], -1).astype(np.uint8)
    f = cv2.LUT(f, FG_LUT)
    hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.12, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)


# ---------------------------------------------------------------- camera tracking
def track(prev_g, cur_g, bgmask):
    pts = cv2.goodFeaturesToTrack(prev_g, 400, 0.01, 12, mask=bgmask)
    if pts is None or len(pts) < 12:
        return np.eye(3)
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_g, cur_g, pts, None, winSize=(31, 31), maxLevel=4)
    ok = st.ravel() == 1
    if ok.sum() < 12:
        return np.eye(3)
    A, inl = cv2.estimateAffinePartial2D(pts[ok], nxt[ok], method=cv2.RANSAC,
                                         ransacReprojThreshold=2.0)
    if A is None:
        return np.eye(3)
    return np.vstack([A, [0, 0, 1]])


# ---------------------------------------------------------------- background art
PAD = 1.0                    # canvas is (1 + 2*PAD) times the frame in each axis
CW, CH = int(W * (1 + 2 * PAD)), int(H * (1 + 2 * PAD))
OX, OY = W * PAD, H * PAD    # frame origin inside canvas


def hex2bgr(h):
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], np.float32)


def heart(cx, cy, size, n=40):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x = 16 * math.sin(a) ** 3
        y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((cx + x * size / 34, cy + y * size / 34))
    return np.array(pts, np.int32)


def star4(cx, cy, r):
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return np.array(pts, np.int32)


def build_canvas():
    sc = 0.5                                         # render at half res, upscale (soft look)
    w, h = int(CW * sc), int(CH * sc)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    # pastel diagonal gradient that repeats smoothly: blush -> lavender -> baby blue
    cols = [hex2bgr(c) for c in ("#FFDCEB", "#F6E3FF", "#DDEBFF", "#FFE9DC")]
    t = (x * 0.55 + y * 0.85) / (H * sc * 1.35)
    t = (np.sin(t * math.pi) * 0.5 + 0.5) * 0.999 * (len(cols) - 1)
    i0 = np.floor(t).astype(int)
    f = (t - i0)[..., None]
    f = f * f * (3 - 2 * f)
    pal = np.stack(cols)
    img = pal[i0] * (1 - f) + pal[np.minimum(i0 + 1, len(cols) - 1)] * f

    rnd = random.Random(11)
    # big soft bokeh blobs
    blobs = np.zeros((h, w, 3), np.float32)
    for _ in range(int(w * h / 90000)):
        c = rnd.choice([(255, 255, 255), (230, 190, 255), (210, 170, 255), (255, 215, 190)])
        cv2.circle(blobs, (rnd.randrange(w), rnd.randrange(h)), rnd.randrange(60, 180),
                   tuple(float(v) for v in c), -1, cv2.LINE_AA)
    blobs = cv2.GaussianBlur(blobs, (0, 0), 45)
    lum = blobs.max(-1, keepdims=True) / 255
    img = img * (1 - 0.35 * lum) + blobs * 0.35

    # polka dots on a staggered grid
    layer = img.copy()
    step = 52
    for j, yy in enumerate(range(0, h + step, step)):
        for xx in range(-step, w + step, step):
            cx = xx + (step // 2 if j % 2 else 0)
            cv2.circle(layer, (cx, yy), 5, (255, 255, 255), -1, cv2.LINE_AA)
    img = img * 0.55 + layer * 0.45

    # scattered hearts and sparkles
    layer = img.copy()
    for _ in range(int(w * h / 26000)):
        cx, cy = rnd.randrange(w), rnd.randrange(h)
        if rnd.random() < 0.55:
            col = rnd.choice([(203, 182, 255), (193, 160, 255), (240, 200, 255), (255, 220, 190)])
            p = heart(cx, cy, rnd.uniform(16, 30))
            ang = rnd.uniform(-25, 25)
            M = cv2.getRotationMatrix2D((cx, cy), ang, 1.0)
            p = cv2.transform(p[None].astype(np.float32), M)[0].astype(np.int32)
            cv2.fillPoly(layer, [p], col, cv2.LINE_AA)
        else:
            col = rnd.choice([(255, 255, 255), (170, 230, 255), (255, 235, 245)])
            cv2.fillPoly(layer, [star4(cx, cy, rnd.uniform(7, 14))], col, cv2.LINE_AA)
    img = img * 0.25 + layer * 0.75

    img = cv2.resize(np.clip(img, 0, 255).astype(np.uint8), (CW, CH),
                     interpolation=cv2.INTER_CUBIC)
    return img                                       # uint8 to keep memory low


def vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    return (1 - 0.22 * np.clip((d - 0.6) / 0.8, 0, 1) ** 1.5)[..., None]


# ---------------------------------------------------------------- main
def main():
    print(f"{W}x{H} @ {RATE}", flush=True)
    print("pass 1: tracking camera motion", flush=True)
    Ms = [np.eye(3)]
    prev = None
    small = 0.5
    for i, fr in enumerate(frames(SRC)):
        g = cv2.cvtColor(cv2.resize(fr, None, fx=small, fy=small), cv2.COLOR_BGR2GRAY)
        if prev is not None:
            green, _, _ = classes(cv2.resize(prev_fr, None, fx=small, fy=small))
            bgm = cv2.erode(green.astype(np.uint8) * 255, disk(2))
            # mat grid features: allow the thin lines next to green
            bgm = cv2.dilate(bgm, disk(3))
            A = track(prev, g, bgm)
            S = np.diag([small, small, 1.0])
            A = np.linalg.inv(S) @ A @ S                      # back to full-res coords
            Ms.append(A @ Ms[-1])
        prev, prev_fr = g, fr
    n = len(Ms)
    print(f"  {n} frames", flush=True)

    # light temporal smoothing of the trajectory (removes tracking jitter)
    P = np.array([[m[0, 0], m[0, 1], m[0, 2], m[1, 2]] for m in Ms])
    k = np.array([1, 4, 6, 4, 1], np.float32)
    k /= k.sum()
    Pp = np.pad(P, ((2, 2), (0, 0)), mode="edge")
    P = np.stack([np.convolve(Pp[:, c], k, mode="valid") for c in range(4)], 1)

    print("pass 2: building background", flush=True)
    canvas = build_canvas()
    VIG = vignette()
    T0 = np.array([[1, 0, -OX], [0, 1, -OY], [0, 0, 1]], np.float64)   # canvas -> world

    enc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}", "-r", RATE, "-i", "-", "-i", SRC,
        "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", DST],
        stdin=subprocess.PIPE)

    print("pass 3: compositing", flush=True)
    for i, fr in enumerate(frames(SRC)):
        a_, b_, tx, ty = P[min(i, n - 1)]
        M = np.array([[a_, b_, tx], [-b_, a_, ty], [0, 0, 1]]) @ T0    # canvas -> frame
        bg = cv2.warpAffine(canvas, M[:2], (W, H), flags=cv2.INTER_LINEAR,
                            borderMode=cv2.BORDER_REFLECT).astype(np.float32)
        alpha = matte(fr, ai_mask(i, fr))
        # soft drop shadow (light from top-left), scaled with camera zoom
        zoom = math.hypot(a_, b_)
        sh = cv2.GaussianBlur(alpha, (0, 0), 14 * zoom)
        Ms_ = np.float32([[1, 0, 10 * zoom], [0, 1, 16 * zoom]])
        sh = cv2.warpAffine(sh, Ms_, (W, H))
        bg = bg * (1 - 0.30 * sh[..., None]) + np.array([120, 60, 110], np.float32) * 0.30 * sh[..., None] * 0.25
        fg = despill(fr)
        a3 = alpha[..., None]
        out = fg * a3 + bg * (1 - a3)
        out = out * VIG
        enc.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())
        if i % 30 == 0:
            print(f"  frame {i}/{n}", flush=True)
    enc.stdin.close()
    enc.wait()
    print("done ->", DST)


if __name__ == "__main__":
    main()
