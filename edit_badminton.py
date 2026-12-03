#!/usr/bin/env python3
"""Kemaskan video badminton: warna lebih cantik + logo kecil di penjuru.

- Bunyi asal DIKEKALKAN (audio disalin terus, tidak diubah).
- Logo kecil di penjuru atas kanan (dinding), tidak menghalang pemain.
- Warna: kontras & warna sedikit naik, denoise ringan, tajam sedikit,
  vignette lembut, fade-in / fade-out pendek pada gambar sahaja.

Guna:
    python3 edit_badminton.py INPUT.mp4 OUTPUT.mp4 [--logo logo.png]
        [--pos top-right|top-left|bottom-right|bottom-left] [--size 0.17]
Perlu: ffmpeg, ffprobe, Pillow.
"""
import argparse
import json
import os
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))


def probe(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height:stream_side_data=rotation",
        "-of", "json", path])
    info = json.loads(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in info["streams"])
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = abs(int(sd["rotation"])) % 180
    if rot == 90:  # phone video recorded portrait
        w, h = h, w
    return w, h, float(info["format"]["duration"]), has_audio


def prepare_logo(src, dst):
    """Buang latar hitam DI LUAR perisai (isi hitam dalam logo dikekalkan)."""
    im = Image.open(src).convert("RGB")
    W, H = im.size
    # Mask: piksel hampir hitam = 255
    dark = im.convert("L").point(lambda p: 255 if p < 28 else 0)
    # Flood-fill dari tepi gambar -> kawasan latar luar jadi 128
    for x, y in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1),
                 (W // 2, 0), (W // 2, H - 1), (0, H // 2), (W - 1, H // 2)]:
        if dark.getpixel((x, y)) == 255:
            ImageDraw.floodfill(dark, (x, y), 128)
    alpha = dark.point(lambda p: 0 if p == 128 else 255)
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    logo = im.copy()
    logo.putalpha(alpha)
    logo = logo.crop(alpha.getbbox())

    # Bayang lembut supaya logo nampak jelas di atas dinding cerah/gelap
    pad = int(max(logo.size) * 0.06)
    canvas = Image.new("RGBA", (logo.width + pad * 2, logo.height + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sh_alpha = Image.new("L", canvas.size, 0)
    sh_alpha.paste(logo.getchannel("A"), (pad, pad + pad // 4))
    sh_alpha = sh_alpha.filter(ImageFilter.GaussianBlur(pad / 2)).point(lambda p: int(p * 0.55))
    shadow.putalpha(sh_alpha)
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.alpha_composite(logo, (pad, pad))
    canvas.save(dst)
    return dst


def build(args):
    w, h, dur, has_audio = probe(args.input)
    tmp = tempfile.mkdtemp()
    logo_png = prepare_logo(args.logo, os.path.join(tmp, "logo.png"))

    short = min(w, h)
    logo_h = int(short * args.size) // 2 * 2
    margin = int(short * 0.035)
    pos = {
        "top-right": (f"W-w-{margin}", f"{margin}"),
        "top-left": (f"{margin}", f"{margin}"),
        "bottom-right": (f"W-w-{margin}", f"H-h-{margin}"),
        "bottom-left": (f"{margin}", f"H-h-{margin}"),
    }[args.pos]

    fade_in, fade_out = 0.6, 0.8
    fo_start = max(0.0, dur - fade_out)
    look = (
        "hqdn3d=1.5:1.5:3:3,"                                   # buang noise ringan
        "eq=contrast=1.07:brightness=0.025:saturation=1.15:gamma=0.97,"
        "colorbalance=rs=-0.02:bs=0.03:rh=0.02,"                # sejuk bayang, hangat highlight
        "unsharp=5:5:0.55:5:5:0.0,"                             # tajam sedikit
        "vignette=angle=PI/8"
    )
    fades = f"fade=t=in:st=0:d={fade_in},fade=t=out:st={fo_start:.3f}:d={fade_out}"
    fc = (
        f"[0:v]{look},format=yuv420p[base];"
        f"[1:v]scale=-1:{logo_h}:flags=lanczos,format=rgba,"
        f"colorchannelmixer=aa={args.opacity},"
        f"fade=t=in:st=0.4:d=0.8:alpha=1[lg];"
        f"[base][lg]overlay={pos[0]}:{pos[1]}:format=auto,{fades},format=yuv420p[v]"
    )
    cmd = [
        "ffmpeg", "-y", "-i", args.input, "-loop", "1", "-i", logo_png,
        "-filter_complex", fc, "-map", "[v]",
    ]
    if has_audio:
        cmd += ["-map", "0:a:0", "-c:a", "copy"]          # bunyi asal kekal 100%
    cmd += [
        "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-map_metadata", "0", args.output,
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--logo", default=os.path.join(HERE, "assets", "logo_adik_beradik.png"))
    ap.add_argument("--pos", default="top-right",
                    choices=["top-right", "top-left", "bottom-right", "bottom-left"])
    ap.add_argument("--size", type=float, default=0.17, help="tinggi logo / sisi pendek video")
    ap.add_argument("--opacity", type=float, default=0.92)
    build(ap.parse_args())
