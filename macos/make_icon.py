#!/usr/bin/env python3
"""Generates the macOS app icon for FLAC Verifier (macOS port).

Output (next to this script): AppIcon_1024.png and AppIcon.icns
Needs only Pillow. Run:  python3 macos/make_icon.py
Design: macOS icon grid (824 px squircle on a 1024 px canvas, soft shadow),
graphite gradient, five rounded "waveform" pills and the project's teal check.
"""
import math, os
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
S = 4                       # supersampling factor
C = 1024 * S                # canvas
BODY = 824 * S              # macOS icon body size
OFF = (C - BODY) // 2

def squircle_mask(size, n=4.6):
    """Superellipse (|x|^n + |y|^n = 1): close to Apple's continuous corners."""
    m = Image.new("L", (size, size), 0)
    px = m.load()
    r = size / 2
    # draw by scanlines for speed
    d = ImageDraw.Draw(m)
    for y in range(size):
        t = (y + 0.5 - r) / r
        if abs(t) >= 1:
            continue
        w = (1 - abs(t) ** n) ** (1 / n) * r
        d.line([(r - w, y), (r + w, y)], fill=255)
    return m

def vgrad(size, top, bottom):
    g = Image.new("RGB", (1, size))
    for y in range(size):
        k = y / (size - 1)
        g.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))
    return g.resize((size, size))

canvas = Image.new("RGBA", (C, C), (0, 0, 0, 0))

mask = squircle_mask(BODY)

# soft drop shadow
shadow = Image.new("RGBA", (C, C), (0, 0, 0, 0))
sh = Image.new("RGBA", (BODY, BODY), (0, 0, 0, 120))
shadow.paste(sh, (OFF, OFF + 12 * S), mask)
shadow = shadow.filter(ImageFilter.GaussianBlur(14 * S))
canvas = Image.alpha_composite(canvas, shadow)

# body: graphite gradient
body = vgrad(BODY, (46, 52, 58), (11, 13, 15)).convert("RGBA")
bd = ImageDraw.Draw(body)

# waveform pills (centered vertically), white with a faint vertical gradient
heights = [0.20, 0.36, 0.52, 0.31, 0.43]
pw = int(BODY * 0.085)
gap = int(BODY * 0.052)
total = len(heights) * pw + (len(heights) - 1) * gap
x0 = (BODY - total) // 2
cy = int(BODY * 0.385)
pills = Image.new("RGBA", (BODY, BODY), (0, 0, 0, 0))
pd = ImageDraw.Draw(pills)
for i, h in enumerate(heights):
    ph = int(BODY * h)
    x = x0 + i * (pw + gap)
    pd.rounded_rectangle([x, cy - ph // 2, x + pw, cy + ph // 2], radius=pw // 2, fill=(255, 255, 255, 255))
pill_grad = vgrad(BODY, (255, 255, 255), (206, 214, 220)).convert("RGBA")
pill_grad.putalpha(pills.split()[3])
body = Image.alpha_composite(body, pill_grad)

# teal check badge, bottom-right
TEAL = (82, 160, 178)
badge = Image.new("RGBA", (BODY, BODY), (0, 0, 0, 0))
b = ImageDraw.Draw(badge)
bcx, bcy, br = int(BODY * 0.5), int(BODY * 0.765), int(BODY * 0.092)
b.ellipse([bcx - br, bcy - br, bcx + br, bcy + br], fill=TEAL + (255,))
lw = int(br * 0.26)
pts = [(bcx - br * 0.42, bcy + br * 0.02), (bcx - br * 0.10, bcy + br * 0.34), (bcx + br * 0.46, bcy - br * 0.30)]
b.line(pts, fill=(255, 255, 255, 255), width=lw, joint="curve")
for p in (pts[0], pts[2]):
    b.ellipse([p[0] - lw / 2, p[1] - lw / 2, p[0] + lw / 2, p[1] + lw / 2], fill=(255, 255, 255, 255))
body = Image.alpha_composite(body, badge)

canvas.paste(body, (OFF, OFF), mask)
master = canvas.resize((1024, 1024), Image.LANCZOS)
master.save(os.path.join(HERE, "AppIcon_1024.png"))

# .icns with every standard size (Pillow writes PNG-compressed entries)
sizes = [16, 32, 64, 128, 256, 512, 1024]
imgs = [master.resize((s, s), Image.LANCZOS) for s in sizes]
imgs[-1].save(os.path.join(HERE, "AppIcon.icns"), format="ICNS", append_images=imgs[:-1])
print("OK: AppIcon_1024.png, AppIcon.icns")
