#!/usr/bin/env python3
"""Generate GitHub-safe README art (GIF + static SVG). Dark blueprint / Control Center palette."""
from __future__ import annotations

import math
import os
import random
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
W = 1200

BG = (11, 13, 18, 255)
BG_RGB = (11, 13, 18)
PANEL = (22, 26, 34, 255)
PANEL2 = (16, 18, 24, 255)
LINE = (35, 42, 56, 255)
TEAL = (45, 212, 191, 255)
TEAL_D = (20, 110, 100, 255)
TEXT = (232, 234, 237, 255)
MUTED = (139, 147, 167, 255)
DIM = (90, 98, 114, 255)
GREEN = (74, 222, 128, 255)
AMBER = (251, 191, 36, 255)
BLUE = (96, 165, 250, 255)
VIOLET = (167, 139, 250, 255)
ROSE = (251, 113, 133, 255)
WHITE = (255, 255, 255, 255)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONTM = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONTMB = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def F(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def new(h: int) -> Image.Image:
    return Image.new("RGBA", (W, h), BG)


def grid(img: Image.Image, step: int = 28, major: int = 140) -> None:
    d = ImageDraw.Draw(img)
    w, h = img.size
    for x in range(0, w, step):
        c = (24, 30, 42, 70) if x % major else (32, 42, 58, 110)
        d.line([(x, 0), (x, h)], fill=c, width=1)
    for y in range(0, h, step):
        c = (24, 30, 42, 70) if y % major else (32, 42, 58, 110)
        d.line([(0, y), (w, y)], fill=c, width=1)


def corners(img: Image.Image, m: int = 18, s: int = 22) -> None:
    d = ImageDraw.Draw(img)
    w, h = img.size
    c = TEAL_D
    pts = [
        [(m, m + s), (m, m), (m + s, m)],
        [(w - m - s, m), (w - m, m), (w - m, m + s)],
        [(m, h - m - s), (m, h - m), (m + s, h - m)],
        [(w - m - s, h - m), (w - m, h - m), (w - m, h - m - s)],
    ]
    for p in pts:
        d.line(p, fill=c, width=2)


def rr(d: ImageDraw.ImageDraw, box, r: int, fill=None, outline=None, width: int = 1) -> None:
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def tsize(d: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    b = d.textbbox((0, 0), text, font=font)
    return b[2] - b[0], b[3] - b[1]


def glow_text(base: Image.Image, xy, text, font, fill, glow=TEAL, radius=10, glow_a=90) -> None:
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.text(xy, text, font=font, fill=(glow[0], glow[1], glow[2], glow_a))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius))
    base.alpha_composite(overlay)
    ImageDraw.Draw(base).text(xy, text, font=font, fill=fill)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(lerp(c1[i], c2[i], t)) for i in range(min(len(c1), len(c2)))) + ((255,) if len(c1) == 4 else ())


def save_gif(frames: list[Image.Image], path: str, fps: int = 12) -> None:
    rgb = [f.convert("RGB") for f in frames]
    duration = int(1000 / fps)
    tmp = path + ".tmp.gif"
    rgb[0].save(
        tmp,
        save_all=True,
        append_images=rgb[1:],
        duration=duration,
        loop=0,
        optimize=False,
        disposal=2,
    )
    try:
        subprocess.run(
            ["magick", tmp, "-layers", "optimize", "-fuzz", "4%", path],
            check=True,
            capture_output=True,
        )
        os.remove(tmp)
    except Exception:
        os.replace(tmp, path)
    kb = os.path.getsize(path) / 1024
    print(f"  wrote {os.path.basename(path):22s}  {len(frames):3d}f  {kb:7.1f} KB")


# ---------------------------------------------------------------------------
# Logo mark — radar + spider-web hand (product identity)
# ---------------------------------------------------------------------------
def draw_mark(img: Image.Image, cx: int, cy: int, r: int, t: float) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    for i, rad in enumerate((r, int(r * 0.68), int(r * 0.38))):
        a = 50 + i * 20
        d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=(45, 212, 191, a), width=2)
    # five spokes (fingers)
    for k in range(5):
        ang = -math.pi * 0.55 + k * (math.pi * 1.1 / 4)
        x2 = cx + int(math.cos(ang) * r * 0.92)
        y2 = cy + int(math.sin(ang) * r * 0.92)
        d.line((cx, cy, x2, y2), fill=(45, 212, 191, 140), width=2)
        d.ellipse((x2 - 4, y2 - 4, x2 + 4, y2 + 4), fill=TEAL)
    # sweep
    ang = t * math.tau
    x2 = cx + int(math.cos(ang) * r)
    y2 = cy + int(math.sin(ang) * r)
    d.line((cx, cy, x2, y2), fill=(45, 212, 191, 200), width=2)
    d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=TEAL)


def particles(img: Image.Image, rng: random.Random, n: int, t: float, h: int) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(n):
        rng.seed(i * 97 + 13)
        x0 = rng.random() * W
        y0 = rng.random() * h
        vx = 8 + rng.random() * 28
        vy = (rng.random() - 0.5) * 6
        x = (x0 + vx * t) % W
        y = (y0 + vy * t) % h
        a = 40 + int(50 * (0.5 + 0.5 * math.sin(t * 4 + i)))
        s = 1 if rng.random() < 0.7 else 2
        d.ellipse((x, y, x + s, y + s), fill=(45, 212, 191, a))


# ---------------------------------------------------------------------------
# 1. Hero
# ---------------------------------------------------------------------------
def make_hero() -> None:
    print("hero")
    H = 360
    n = 24
    frames = []
    title = "WEBCAM DETECT"
    sub = "Unified Windows automation  ·  computer vision, audio, wireless pad, Plug and Play"
    chips = ["DETECTION ONLY", "ONE MAPPING ENGINE", "DIRECTML / RTX", "NO MEDIAPIPE"]
    ft = F(FONTB, 54)
    fs = F(FONT, 16)
    fc = F(FONTM, 11)
    for i in range(n):
        t = i / n
        img = new(H)
        grid(img)
        corners(img)
        particles(img, random.Random(1), 70, t * 2.2, H)
        # scanline
        y = int((t * 1.15 % 1.0) * H)
        scan = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scan)
        for k in range(14):
            a = max(0, 70 - k * 5)
            sd.line([(0, y - k), (W, y - k)], fill=(45, 212, 191, a))
        img.alpha_composite(scan)
        draw_mark(img, 150, H // 2, 78, t)
        d = ImageDraw.Draw(img)
        tw, th = tsize(d, title, ft)
        tx, ty = 270, 118
        glow_text(img, (tx, ty), title, ft, WHITE, TEAL, 12, 70)
        d = ImageDraw.Draw(img)
        d.text((tx, ty + 72), sub, font=fs, fill=MUTED)
        x = tx
        for j, chip in enumerate(chips):
            cw, ch = tsize(d, chip, fc)
            box = (x, ty + 112, x + cw + 18, ty + 112 + 22)
            col = TEAL if j == int(t * 8) % 4 else (30, 38, 50, 255)
            ink = (6, 32, 27, 255) if j == int(t * 8) % 4 else MUTED
            rr(d, box, 4, fill=col if j == int(t * 8) % 4 else PANEL, outline=TEAL_D, width=1)
            d.text((x + 9, ty + 116), chip, font=fc, fill=ink if j != int(t * 8) % 4 else (6, 32, 27, 255))
            x += cw + 28
        d.text((tx, H - 36), "v1.0.0   ·   Windows 10 / 11   ·   Python 3.9+", font=fc, fill=DIM)
        frames.append(img)
    save_gif(frames, os.path.join(ROOT, "hero.gif"), fps=12)


# ---------------------------------------------------------------------------
# 2. Tagline typing
# ---------------------------------------------------------------------------
def make_tagline() -> None:
    print("tagline")
    H = 78
    text = "COMPUTER VISION  →  AUDIO  →  SIGNALS  →  MAPPING  →  WINDOWS"
    fm = F(FONTMB, 18)
    # type 2 chars / frame, then hold
    chars = list(range(0, len(text) + 1, 2))
    if chars[-1] != len(text):
        chars.append(len(text))
    hold = [len(text)] * 14
    seq = chars + hold
    frames = []
    for i, n in enumerate(seq):
        img = new(H)
        grid(img, 24, 120)
        d = ImageDraw.Draw(img)
        shown = text[:n]
        full_w, full_h = tsize(d, text, fm)
        tw, _ = tsize(d, shown if shown else " ", fm)
        if not shown:
            tw = 0
        x = (W - full_w) // 2
        y = (H - full_h) // 2 - 4
        if shown:
            glow_text(img, (x, y), shown, fm, TEAL, TEAL, 8, 60)
        d = ImageDraw.Draw(img)
        if n < len(text) or (i % 4 < 2):
            cx = x + tw + 4
            d.rectangle((cx, y + 2, cx + 9, y + max(full_h, 16)), fill=TEAL)
        frames.append(img)
    save_gif(frames, os.path.join(ROOT, "tagline.gif"), fps=14)


# ---------------------------------------------------------------------------
# 3. Architecture — signals flowing into one engine
# ---------------------------------------------------------------------------
def node(d, box, title, sub, fill, accent, font, font2, lit=False):
    rr(d, box, 10, fill=fill, outline=accent if lit else LINE, width=2)
    x0, y0, x1, y1 = box
    d.text((x0 + 14, y0 + 12), title, font=font, fill=TEAL if lit else TEXT)
    d.text((x0 + 14, y0 + 34), sub, font=font2, fill=MUTED)


def bezier_pts(p0, p1, n=40):
    # horizontal cubic
    x0, y0 = p0
    x1, y1 = p1
    c1 = (lerp(x0, x1, 0.45), y0)
    c2 = (lerp(x0, x1, 0.55), y1)
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * x0 + 3 * u**2 * t * c1[0] + 3 * u * t**2 * c2[0] + t**3 * x1
        y = u**3 * y0 + 3 * u**2 * t * c1[1] + 3 * u * t**2 * c2[1] + t**3 * y1
        out.append((x, y))
    return out


def stroke_pts(d, pts, color, width=2):
    d.line(pts, fill=color, width=width)


def pulse_along(d, pts, t, color, r=4):
    i = int(t * (len(pts) - 1)) % len(pts)
    x, y = pts[i]
    d.ellipse((x - r, y - r, x + r, y + r), fill=color)
    d.ellipse((x - r - 3, y - r - 3, x + r + 3, y + r + 3), outline=color)


def make_architecture() -> None:
    print("architecture")
    H = 420
    n = 32
    fb = F(FONTB, 13)
    fs = F(FONT, 11)
    fm = F(FONTM, 10)
    sources = [
        ("WEBCAM", "RTMW / RTMPose", TEAL, 70),
        ("AUDIO", "energy · not ASR", BLUE, 142),
        ("PHONE", "LAN touch pad", VIOLET, 214),
        ("PnP", "WM_DEVICECHANGE", AMBER, 286),
    ]
    frames = []
    for i in range(n):
        t = i / n
        img = new(H)
        grid(img)
        corners(img)
        d = ImageDraw.Draw(img)
        d.text((40, 18), "UNIFIED PIPELINE", font=F(FONTMB, 12), fill=TEAL)
        d.text((40, 38), "Four input planes  →  one signal bus  →  one mapping engine  →  Windows adapters", font=fs, fill=MUTED)

        src_boxes = []
        for name, sub, col, y in sources:
            box = (40, y, 250, y + 58)
            src_boxes.append((box, col))
            lit = (int(t * 8) % 4) == sources.index((name, sub, col, y))
            node(d, box, name, sub, PANEL, col, fb, fs, lit=lit)

        eng = (430, 160, 690, 250)
        mp = (760, 160, 960, 250)
        win = (1030, 160, 1160, 250)
        node(d, eng, "SIGNAL ENGINE", "normalized bus  ·  CV.* AUD.* REMOTE.* PNP.*", PANEL, TEAL, fb, fs, lit=True)
        node(d, mp, "MAPPING", "graph  ·  logic  ·  timing", PANEL, TEAL, fb, fs, lit=True)
        node(d, win, "WINDOWS", "SendInput · UIA", PANEL, GREEN, fb, fs, lit=True)

        paths = []
        for box, col in src_boxes:
            p0 = (box[2], (box[1] + box[3]) / 2)
            p1 = (eng[0], (eng[1] + eng[3]) / 2)
            paths.append((bezier_pts(p0, p1), col))
        paths.append((bezier_pts((eng[2], (eng[1] + eng[3]) / 2), (mp[0], (mp[1] + mp[3]) / 2)), TEAL))
        paths.append((bezier_pts((mp[2], (mp[1] + mp[3]) / 2), (win[0], (win[1] + win[3]) / 2)), GREEN))

        for pts, col in paths:
            stroke_pts(d, pts, (col[0], col[1], col[2], 90), 2)

        # staggered pulses
        for pi, (pts, col) in enumerate(paths):
            tt = (t + pi * 0.12) % 1.0
            pulse_along(d, pts, tt, col, 5)
            pulse_along(d, pts, (tt + 0.45) % 1.0, (col[0], col[1], col[2], 160), 3)

        d.text((40, H - 28), "Detection never hardcodes Hand → Mouse. Packages are JSON instructions, not code.", font=fm, fill=DIM)
        frames.append(img)
    save_gif(frames, os.path.join(ROOT, "architecture.gif"), fps=12)


# ---------------------------------------------------------------------------
# 4. Mapping example
# ---------------------------------------------------------------------------
def make_mapping() -> None:
    print("mapping")
    H = 240
    n = 28
    fb = F(FONTB, 13)
    fs = F(FONT, 11)
    labels = [
        ("INPUT", "Hand Movement", TEAL, 40),
        ("LOGIC", "Threshold", AMBER, 330),
        ("LOGIC", "Scale", BLUE, 620),
        ("OUTPUT", "Move Mouse", GREEN, 910),
    ]
    frames = []
    for i in range(n):
        t = i / n
        img = new(H)
        grid(img)
        corners(img)
        d = ImageDraw.Draw(img)
        d.text((40, 16), "MAPPING GRAPH  ·  human names on the canvas, technical IDs underneath", font=F(FONTM, 11), fill=MUTED)
        boxes = []
        for kind, title, col, x in labels:
            box = (x, 78, x + 230, 168)
            boxes.append(box)
            stage = int(t * 4.0)
            idx = labels.index((kind, title, col, x))
            lit = idx <= stage
            rr(d, box, 10, fill=PANEL, outline=col if lit else LINE, width=2)
            d.text((x + 16, 90), kind, font=F(FONTM, 10), fill=col)
            d.text((x + 16, 112), title, font=fb, fill=TEXT if lit else MUTED)
            # ports
            d.ellipse((x - 5, 118, x + 7, 130), fill=col if idx > 0 else PANEL, outline=col)
            d.ellipse((x + 218, 118, x + 230, 130), fill=col, outline=col)
        paths = []
        for a, b in zip(boxes, boxes[1:]):
            p0 = (a[2], (a[1] + a[3]) / 2)
            p1 = (b[0], (b[1] + b[3]) / 2)
            paths.append(bezier_pts(p0, p1, 32))
        for pts in paths:
            stroke_pts(d, pts, (45, 212, 191, 80), 2)
            pulse_along(d, pts, t, TEAL, 5)
            pulse_along(d, pts, (t + 0.5) % 1.0, GREEN, 3)
        d.text((40, H - 28), "Right Hand Movement  →  Threshold  →  Scale  →  Move Mouse     ·     not  hand.right.velocity_vector", font=F(FONTM, 11), fill=DIM)
        frames.append(img)
    save_gif(frames, os.path.join(ROOT, "mapping.gif"), fps=12)


# ---------------------------------------------------------------------------
# 5. Demo — Control Center illustration
# ---------------------------------------------------------------------------
def stick_person(d, ox, oy, t, scale=1.0):
    def p(x, y):
        return (ox + x * scale, oy + y * scale)

    sway = math.sin(t * math.tau) * 6
    head = p(80, 46)
    neck = p(80, 70)
    hip = p(80, 150)
    l_sh, r_sh = p(50, 80), p(110, 80)
    l_el = p(30 + sway * 0.3, 118)
    r_el = p(148 + sway, 100)
    l_wr = p(22, 150)
    r_wr = p(168 + sway * 1.4, 70)  # raised right hand
    # body
    col = TEAL
    d.ellipse((head[0] - 16, head[1] - 16, head[0] + 16, head[1] + 16), outline=col, width=2)
    d.line([l_sh, r_sh, neck], fill=col, width=2)
    d.line([neck, hip], fill=col, width=2)
    d.line([l_sh, l_el, l_wr], fill=col, width=2)
    d.line([r_sh, r_el, r_wr], fill=GREEN, width=2)
    # spider-web hand
    hx, hy = r_wr
    for k in range(5):
        ang = -2.4 + k * 0.55
        d.line([(hx, hy), (hx + math.cos(ang) * 16, hy + math.sin(ang) * 16)], fill=GREEN, width=1)
    d.ellipse((hx - 4, hy - 4, hx + 4, hy + 4), fill=GREEN)
    # legs
    d.line([hip, p(60, 210), p(54, 250)], fill=col, width=2)
    d.line([hip, p(100, 210), p(108, 250)], fill=col, width=2)


def make_demo() -> None:
    print("demo")
    H = 560
    n = 36
    ft = F(FONTB, 13)
    fs = F(FONT, 12)
    fm = F(FONTM, 11)
    frames = []
    for i in range(n):
        t = i / n
        img = new(H)
        grid(img, 32, 160)
        d = ImageDraw.Draw(img)
        # window chrome
        win = (40, 28, 1160, 532)
        rr(d, win, 14, fill=PANEL2, outline=LINE, width=1)
        d.rectangle((40, 28, 1160, 68), fill=(22, 26, 34, 255))
        d.text((58, 40), "Webcam Detect  —  Control Center", font=ft, fill=TEXT)
        # traffic
        for j, c in enumerate(((239, 68, 68, 255), (251, 191, 36, 255), (74, 222, 128, 255))):
            d.ellipse((1108 + j * 16, 42, 1118 + j * 16, 52), fill=c)

        tab = 0 if t < 0.52 else 1
        # tabs
        for name, idx, x in (("Detection", 0, 58), ("Mapping", 1, 178)):
            sel = idx == tab
            box = (x, 78, x + 108, 108)
            rr(d, box, 6, fill=TEAL if sel else (28, 34, 46, 255))
            d.text((x + 16, 86), name, font=fs, fill=(6, 32, 27, 255) if sel else MUTED)

        if tab == 0:
            # preview
            prev = (58, 124, 760, 500)
            rr(d, prev, 10, fill=(7, 8, 12, 255), outline=LINE, width=1)
            stick_person(d, 280, 180, t * 2, 1.15)
            d.text((74, 138), "preview  ·  mirrored display only", font=fm, fill=DIM)
            d.text((74, 470), "directml  |  NVIDIA GeForce RTX 2050  |  1280×720  |  MSMF", font=fm, fill=TEAL)
            # toggles
            cats = [
                ("Head", True),
                ("Face", True),
                ("Eyes", True),
                ("Eyebrows", False),
                ("Arms", True),
                ("Hands", True),
                ("Fingers", True),
                ("Outlines", True),
                ("Status", True),
                ("Microphone", t > 0.18),
                ("Phone pad", t > 0.28),
                ("Windows PnP", t > 0.38),
            ]
            y = 124
            for name, on in cats:
                box = (784, y, 1140, y + 28)
                rr(d, box, 6, fill=(22, 26, 34, 255), outline=LINE)
                d.text((800, y + 6), name, font=fs, fill=TEXT)
                kn = (1088, y + 6, 1124, y + 22)
                rr(d, kn, 8, fill=TEAL if on else (42, 49, 64, 255))
                y += 31
        else:
            # mapping canvas
            canvas = (58, 124, 1140, 500)
            rr(d, canvas, 10, fill=(7, 8, 12, 255), outline=LINE)
            nodes = [
                (90, 200, 300, 270, "Right pinch", TEAL),
                (380, 200, 610, 270, "Just happened", AMBER),
                (690, 200, 920, 270, "Left click", GREEN),
                (90, 340, 300, 410, "Right hand position", TEAL),
                (380, 340, 610, 410, "Smooth", BLUE),
                (690, 340, 920, 410, "Move mouse", GREEN),
            ]
            pulse = int((t - 0.52) / 0.48 * 6)
            for idx, (x0, y0, x1, y1, title, col) in enumerate(nodes):
                lit = idx <= pulse
                rr(d, (x0, y0, x1, y1), 10, fill=PANEL, outline=col if lit else LINE, width=2)
                d.ellipse((x0 - 5, (y0 + y1) / 2 - 5, x0 + 5, (y0 + y1) / 2 + 5), fill=col)
                d.ellipse((x1 - 5, (y0 + y1) / 2 - 5, x1 + 5, (y0 + y1) / 2 + 5), fill=col)
                d.text((x0 + 16, y0 + 24), title, font=ft, fill=TEXT if lit else MUTED)
            # wires
            pairs = [((300, 235), (380, 235)), ((610, 235), (690, 235)), ((300, 375), (380, 375)), ((610, 375), (690, 375))]
            for p0, p1 in pairs:
                pts = bezier_pts(p0, p1, 24)
                stroke_pts(d, pts, (45, 212, 191, 100), 2)
                pulse_along(d, pts, (t * 2) % 1.0, TEAL, 4)
            d.text((90, 150), "Test only   ·   path lights, Windows does not act", font=fm, fill=AMBER)
            d.text((90, 468), "Mapping on executes registered adapters only. Packages are JSON.", font=fm, fill=DIM)
        frames.append(img)
    save_gif(frames, os.path.join(ROOT, "demo.gif"), fps=10)


# ---------------------------------------------------------------------------
# 6. Footer wave
# ---------------------------------------------------------------------------
def make_footer() -> None:
    print("footer")
    H = 72
    n = 24
    frames = []
    for i in range(n):
        t = i / n
        img = new(H)
        d = ImageDraw.Draw(img)
        pts1, pts2 = [], []
        for x in range(0, W, 4):
            y1 = 36 + 10 * math.sin((x / 90) + t * math.tau)
            y2 = 36 + 6 * math.sin((x / 55) - t * math.tau * 1.3)
            pts1.append((x, y1))
            pts2.append((x, y2))
        d.line(pts2, fill=(20, 110, 100, 120), width=2)
        d.line(pts1, fill=TEAL, width=2)
        d.text((40, 8), "WEBCAM DETECT", font=F(FONTMB, 10), fill=DIM)
        d.text((W - 280, 8), "detection  →  mapping  →  windows", font=F(FONTM, 10), fill=DIM)
        frames.append(img)
    save_gif(frames, os.path.join(ROOT, "footer.gif"), fps=12)


# ---------------------------------------------------------------------------
# Static SVGs (always crisp; no SMIL — GitHub README freezes it)
# ---------------------------------------------------------------------------
def write_svg_capabilities() -> None:
    stages = [
        ("INPUTS", "CV · AUD · REMOTE · PnP"),
        ("DETECTION", "YOLOX · RTMW · RTMPose"),
        ("SIGNALS", "named bus, camera space"),
        ("LOGIC", "graph · timing · state"),
        ("COMMANDS", "visual builder"),
        ("WINDOWS", "SendInput · UIA · shell"),
    ]
    gap = 16
    box_w = 170
    x0 = 24
    y = 36
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="150" viewBox="0 0 1200 150" role="img" aria-label="Capability stack">',
        '<rect width="1200" height="150" fill="#0b0d12"/>',
        '<rect x="1" y="1" width="1198" height="148" fill="none" stroke="#232a38"/>',
        '<text x="24" y="22" fill="#2dd4bf" font-family="DejaVu Sans Mono, ui-monospace, monospace" font-size="11">CAPABILITY STACK</text>',
    ]
    for i, (title, sub) in enumerate(stages):
        x = x0 + i * (box_w + gap)
        parts.append(
            f'<rect x="{x}" y="{y}" width="{box_w}" height="86" rx="10" fill="#161a22" stroke="#2dd4bf" stroke-opacity="0.45"/>'
        )
        parts.append(
            f'<text x="{x + 14}" y="{y + 32}" fill="#e8eaed" font-family="DejaVu Sans, Segoe UI, sans-serif" font-size="15" font-weight="700">{title}</text>'
        )
        parts.append(
            f'<text x="{x + 14}" y="{y + 56}" fill="#8b93a7" font-family="DejaVu Sans, Segoe UI, sans-serif" font-size="11">{sub}</text>'
        )
        if i < len(stages) - 1:
            ax = x + box_w + 3
            parts.append(
                f'<path d="M{ax} {y + 43} L{ax + gap - 6} {y + 43}" stroke="#2dd4bf" stroke-width="2"/>'
            )
            parts.append(
                f'<path d="M{ax + gap - 10} {y + 38} L{ax + gap - 4} {y + 43} L{ax + gap - 10} {y + 48}" fill="none" stroke="#2dd4bf" stroke-width="2"/>'
            )
    parts.append("</svg>")
    path = os.path.join(ROOT, "capabilities.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print(f"  wrote capabilities.svg")


def write_svg_tech() -> None:
    items = [
        "Python 3.9+",
        "Windows 10/11",
        "ONNX Runtime",
        "DirectML",
        "RTMW / RTMPose",
        "YOLOX-s",
        "PySide6",
        "SendInput",
    ]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="72" viewBox="0 0 1200 72" role="img" aria-label="Technology">',
        '<rect width="1200" height="72" fill="#0b0d12"/>',
        '<text x="24" y="22" fill="#8b93a7" font-family="DejaVu Sans Mono, ui-monospace, monospace" font-size="11">STACK</text>',
    ]
    x = 24
    for it in items:
        w = 18 + 8 * len(it)
        parts.append(f'<rect x="{x}" y="32" width="{w}" height="26" rx="4" fill="#161a22" stroke="#232a38"/>')
        parts.append(
            f'<text x="{x + 10}" y="50" fill="#e8eaed" font-family="DejaVu Sans, Segoe UI, sans-serif" font-size="12">{it}</text>'
        )
        x += w + 10
    parts.append("</svg>")
    path = os.path.join(ROOT, "tech.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print(f"  wrote tech.svg")


def main() -> None:
    make_hero()
    make_tagline()
    make_architecture()
    make_mapping()
    make_demo()
    make_footer()
    write_svg_capabilities()
    write_svg_tech()
    print("done")


if __name__ == "__main__":
    main()
