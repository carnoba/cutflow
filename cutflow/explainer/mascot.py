"""Expressive pill/keycap mascot drawn with PIL (zero assets, supersampled).

Supports audio-driven lip-sync (5 vector mouth shapes), head bob/tilt, presenter
arm poses and a soft spotlight. Coordinates are logical; the tile is supersampled.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

TW, TH = 200, 240   # logical tile
SS = 2              # supersample factor
BLINK_PERIOD = 2.8

MOUTH_SHAPES = ("closed_smile", "small_o", "mid_open", "wide_ah", "excited_grin")

INK = (27, 32, 48, 255)
BODY_TOP = (255, 255, 255)
BODY_BOT = (198, 205, 224)
OUTLINE = (139, 146, 168, 255)
FOOT = (185, 192, 212, 255)
BLUSH = (255, 158, 178, 90)
SUN = (20, 24, 34, 255)
MOUTH_DARK = (62, 28, 40, 255)
TONGUE = (235, 110, 130, 230)


def mouth_shape(level: float) -> str:
    """Map a 0..1 lip-sync level to one of the five vector mouth shapes."""
    level = max(0.0, min(1.0, float(level)))
    if level < 0.10:
        return "closed_smile"
    if level < 0.30:
        return "small_o"
    if level < 0.55:
        return "mid_open"
    if level < 0.80:
        return "wide_ah"
    return "excited_grin"


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _spring(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c = 1.35
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def _blink(t: float, period: float = BLINK_PERIOD) -> bool:
    p = t % period
    return period - 0.18 < p < period - 0.02


def _mouth(d: ImageDraw.ImageDraw, s: int, cy: float, level: float, state: str) -> None:
    cx = 100.0
    shape = mouth_shape(level)
    if level <= 0.08:
        if state == "happy":
            d.arc([86 * s, (cy - 8) * s, 114 * s, (cy + 12) * s], start=20, end=160,
                  fill=INK, width=4 * s)
        elif state == "panic":
            d.ellipse([90 * s, (cy - 4) * s, 110 * s, (cy + 12) * s], fill=MOUTH_DARK)
        elif state == "cool":
            d.arc([88 * s, (cy - 8) * s, 116 * s, (cy + 8) * s], start=20, end=140,
                  fill=INK, width=3 * s)
        else:
            shape = "closed_smile"
    if shape == "closed_smile" and level > 0.08:
        shape = "small_o"
    if shape == "closed_smile":
        if level <= 0.08 and state not in ("happy", "panic", "cool"):
            d.arc([cx - 13 * s, (cy - 6) * s, cx + 13 * s, (cy + 8) * s], start=10, end=170,
                  fill=INK, width=3 * s)
        return
    if shape == "small_o":
        r = (4 + 2 * level) * s
        d.ellipse([cx * s - r, cy * s - r, cx * s + r, cy * s + r], fill=MOUTH_DARK)
    elif shape == "mid_open":
        h = (7 + 5 * level) * s
        d.ellipse([(cx - 8) * s, cy * s - h, (cx + 8) * s, cy * s + h], fill=MOUTH_DARK)
        d.ellipse([(cx - 4) * s, (cy + 2) * s, (cx + 4) * s, cy * s + h - 1], fill=TONGUE)
    elif shape == "wide_ah":
        h = (10 + 5 * level) * s
        d.ellipse([(cx - 11) * s, cy * s - h, (cx + 11) * s, cy * s + h], fill=MOUTH_DARK)
        d.ellipse([(cx - 6) * s, (cy + 3) * s, (cx + 6) * s, cy * s + h - 1], fill=TONGUE)
    else:  # excited_grin
        d.rounded_rectangle([(cx - 16) * s, (cy - 8) * s, (cx + 16) * s, (cy + 10) * s],
                            radius=6 * s, fill=MOUTH_DARK)
        d.rectangle([(cx - 13) * s, (cy - 6) * s, (cx + 13) * s, (cy - 1) * s],
                    fill=(255, 255, 255, 235))
        d.ellipse([(cx - 7) * s, (cy + 3) * s, (cx + 7) * s, (cy + 9) * s], fill=TONGUE)


def _tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
          blink_period: float = BLINK_PERIOD) -> Image.Image:
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    bounce = -abs(math.sin(t * 3.0)) * 9 * s
    squash = math.sin(t * 6.0) * 0.02
    if state == "panic":
        bounce = -abs(math.sin(t * 9.0)) * 5 * s
        squash = math.sin(t * 18.0) * 0.035
    if state == "happy":
        bounce = -abs(math.sin(t * 4.2)) * 15 * s
    if state == "cool":
        bounce = -abs(math.sin(t * 2.2)) * 4 * s
    if state == "point":
        bounce = -abs(math.sin(t * 2.6)) * 6 * s
    if state == "amazed":
        bounce = -abs(math.sin(t * 5.5)) * 7 * s
    if state == "proud":
        bounce = -abs(math.sin(t * 1.8)) * 4 * s

    def P(x, y):
        return (x * s, y * s + bounce)

    # ground shadow
    d.ellipse([50 * s, 214 * s, 150 * s, 234 * s], fill=(10, 12, 20, 70))

    # feet
    for fx in (66, 108):
        d.ellipse([fx * s, 200 * s, (fx + 26) * s, 224 * s], fill=FOOT, outline=OUTLINE, width=2 * s)

    # arms (behind body)
    if state == "happy":
        d.line([P(48, 132), P(26, 78), P(18, 52)], fill=OUTLINE, width=11 * s, joint="curve")
        d.line([P(152, 132), P(174, 78), P(182, 52)], fill=OUTLINE, width=11 * s, joint="curve")
        d.ellipse([8 * s, 40 * s + bounce, 30 * s, 62 * s + bounce], fill=BODY_TOP, outline=OUTLINE, width=2 * s)
        d.ellipse([170 * s, 40 * s + bounce, 192 * s, 62 * s + bounce], fill=BODY_TOP, outline=OUTLINE, width=2 * s)
    elif state == "panic":
        d.line([P(46, 130), P(22, 108), P(14, 86)], fill=OUTLINE, width=10 * s, joint="curve")
        d.line([P(154, 130), P(178, 108), P(186, 86)], fill=OUTLINE, width=10 * s, joint="curve")
    elif state == "point":
        # left hand on hip, right arm pointing up at the terminal
        d.line([P(46, 138), P(26, 148), P(30, 168)], fill=OUTLINE, width=10 * s, joint="curve")
        d.line([P(154, 134), P(176, 104), P(184, 70)], fill=OUTLINE, width=10 * s, joint="curve")
        d.ellipse([176 * s, 58 * s + bounce, 194 * s, 76 * s + bounce],
                  fill=BODY_TOP, outline=OUTLINE, width=2 * s)
        d.line([P(186, 66), P(190, 46)], fill=OUTLINE, width=7 * s)
    elif state == "amazed":
        # both hands up beside the cheeks
        d.line([P(46, 134), P(24, 112), P(16, 92)], fill=OUTLINE, width=10 * s, joint="curve")
        d.line([P(154, 134), P(176, 112), P(184, 92)], fill=OUTLINE, width=10 * s, joint="curve")
        d.ellipse([6 * s, 82 * s + bounce, 26 * s, 102 * s + bounce], fill=BODY_TOP, outline=OUTLINE, width=2 * s)
        d.ellipse([174 * s, 82 * s + bounce, 194 * s, 102 * s + bounce], fill=BODY_TOP, outline=OUTLINE, width=2 * s)
    elif state == "proud":
        # hands on hips
        d.line([P(46, 138), P(28, 150), P(32, 168)], fill=OUTLINE, width=10 * s, joint="curve")
        d.line([P(154, 138), P(172, 150), P(168, 168)], fill=OUTLINE, width=10 * s, joint="curve")
    else:
        d.line([P(46, 138), P(28, 122)], fill=OUTLINE, width=11 * s, joint="curve")
        d.line([P(154, 138), P(172, 122)], fill=OUTLINE, width=11 * s, joint="curve")

    # body capsule with vertical gradient
    x0, y0, x1, y1, r = 40 * s, 24 * s, 160 * s, 208 * s, 60 * s
    y0 += bounce
    y1 += bounce
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x1, y1], radius=r, fill=255)
    grad = Image.new("RGBA", (W, H))
    gd = ImageDraw.Draw(grad)
    for y in range(int(y0), int(y1)):
        tt = (y - y0) / max(1.0, (y1 - y0))
        gd.line([(0, y), (W, y)], fill=_lerp(BODY_TOP, BODY_BOT, tt) + (255,))
    img.paste(grad, (0, 0), mask)
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, outline=OUTLINE, width=2 * s)

    # glossy top highlight
    d.ellipse([58 * s, 34 * s + bounce, 112 * s, 72 * s + bounce], fill=(255, 255, 255, 150))
    # keycap inset line
    d.arc([52 * s, 36 * s + bounce, 148 * s, 196 * s + bounce], start=200, end=340,
          fill=(168, 176, 198, 90), width=2 * s)

    # blush
    d.ellipse([52 * s, 126 * s + bounce, 76 * s, 142 * s + bounce], fill=BLUSH)
    d.ellipse([124 * s, 126 * s + bounce, 148 * s, 142 * s + bounce], fill=BLUSH)

    hd = head_dy * s
    eye_y = 104 * s + bounce + hd
    blink = _blink(t, blink_period)

    if state == "cool":
        # sunglasses + confident nod
        for ex in (56, 102):
            d.rounded_rectangle([ex * s, 94 * s + bounce + hd, (ex + 40) * s, 118 * s + bounce + hd],
                                radius=7 * s, fill=SUN)
            d.line([(ex + 6) * s, 100 * s + bounce + hd, (ex + 20) * s, 100 * s + bounce + hd],
                   fill=(255, 255, 255, 120), width=2 * s)
        d.line([96 * s, 102 * s + bounce + hd, 102 * s, 102 * s + bounce + hd], fill=SUN, width=4 * s)
        d.line([56 * s, 100 * s + bounce + hd, 44 * s, 96 * s + bounce + hd], fill=SUN, width=3 * s)
        d.line([142 * s, 100 * s + bounce + hd, 154 * s, 96 * s + bounce + hd], fill=SUN, width=3 * s)
    elif state == "panic":
        for ex in (78, 122):
            d.ellipse([(ex - 16) * s, eye_y - 16 * s, (ex + 16) * s, eye_y + 16 * s],
                      fill=(255, 255, 255, 255), outline=INK, width=2 * s)
            px = ex + math.sin(t * 22) * 5
            d.ellipse([(px - 4) * s, eye_y - 4 * s, (px + 4) * s, eye_y + 4 * s], fill=INK)
        d.line([62 * s, 78 * s + bounce, 86 * s, 84 * s + bounce], fill=INK, width=3 * s)
        d.line([114 * s, 84 * s + bounce, 138 * s, 78 * s + bounce], fill=INK, width=3 * s)
        # sweat drop
        sx = 152 * s + math.sin(t * 12) * 4 * s
        sy = 78 * s + bounce + math.sin(t * 9) * 3 * s
        d.ellipse([sx, sy, sx + 16 * s, sy + 22 * s], fill=(92, 200, 255, 235))
        d.polygon([(sx + 8 * s, sy - 10 * s), (sx + 1 * s, sy + 6 * s), (sx + 15 * s, sy + 6 * s)],
                  fill=(92, 200, 255, 235))
        d.ellipse([sx + 4 * s, sy + 6 * s, sx + 8 * s, sy + 11 * s], fill=(255, 255, 255, 200))
    elif state == "happy":
        for ex in (78, 122):
            d.arc([(ex - 14) * s, eye_y - 10 * s, (ex + 14) * s, eye_y + 12 * s],
                  start=200, end=340, fill=INK, width=4 * s)
    elif state == "amazed":
        for ex in (78, 122):
            d.ellipse([(ex - 17) * s, eye_y - 18 * s, (ex + 17) * s, eye_y + 18 * s],
                      fill=(255, 255, 255, 255), outline=INK, width=2 * s)
            d.ellipse([(ex - 5) * s, eye_y - 5 * s, (ex + 5) * s, eye_y + 5 * s], fill=INK)
            d.ellipse([(ex - 2) * s, eye_y - 4 * s, (ex + 1) * s, eye_y - 1 * s],
                      fill=(255, 255, 255, 230))
        d.line([62 * s, 80 * s + bounce, 86 * s, 86 * s + bounce], fill=INK, width=3 * s)
        d.line([114 * s, 86 * s + bounce, 138 * s, 80 * s + bounce], fill=INK, width=3 * s)
        for (sx, sy, ph) in ((176, 66, 0.0), (26, 76, 1.6)):
            a = 140 + int(90 * (0.5 + 0.5 * math.sin(t * 5 + ph)))
            r = (7 + 2 * math.sin(t * 5 + ph)) * s
            cx, cy = sx * s, sy * s + bounce
            d.polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
                       (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
                       (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
                       (cx - r * 0.28, cy - r * 0.28)], fill=(246, 211, 101, a))
    elif state == "proud":
        for ex in (78, 122):
            d.arc([(ex - 13) * s, eye_y - 8 * s, (ex + 13) * s, eye_y + 10 * s],
                  start=200, end=340, fill=INK, width=4 * s)
        d.line([60 * s, 76 * s + bounce, 84 * s, 72 * s + bounce], fill=INK, width=3 * s)
        d.line([116 * s, 72 * s + bounce, 140 * s, 76 * s + bounce], fill=INK, width=3 * s)
    else:
        for ex in (78, 122):
            if blink:
                d.line([(ex - 11) * s, eye_y, (ex + 11) * s, eye_y], fill=INK, width=3 * s)
                continue
            d.ellipse([(ex - 12) * s, eye_y - 14 * s, (ex + 12) * s, eye_y + 14 * s],
                      fill=(255, 255, 255, 255), outline=(210, 215, 230, 255), width=1 * s)
            look = math.sin(t * 0.9) * 2.5
            d.ellipse([(ex - 5 + look) * s, eye_y - 5 * s, (ex + 5 + look) * s, eye_y + 5 * s],
                      fill=INK)
            d.ellipse([(ex - 2 + look) * s, eye_y - 4 * s, (ex + 1 + look) * s, eye_y - 1 * s],
                      fill=(255, 255, 255, 220))
        if state == "point":
            d.line([62 * s, 78 * s + bounce, 86 * s, 74 * s + bounce], fill=INK, width=3 * s)
            d.line([114 * s, 74 * s + bounce, 138 * s, 78 * s + bounce], fill=INK, width=3 * s)

    _mouth(d, s, 136 + head_dy, mouth, state)

    out = img.resize((TW, TH), Image.LANCZOS)
    if abs(squash) > 1e-4:
        out = out.resize((max(1, int(TW * (1 - squash))), max(1, int(TH * (1 + squash)))), Image.LANCZOS)
    return out


# ---------------------------------------------------------------- director_bot
TITAN_TOP = (246, 248, 252)
TITAN_BOT = (150, 159, 175)
TITAN_EDGE = (104, 113, 131)
COBALT = (37, 99, 235)
LED_CYAN = (56, 189, 248)
CORAL = (249, 115, 22)
VISOR = (13, 20, 36)


def _titan(img: Image.Image, box, radius: float) -> None:
    s = SS
    x0, y0, x1, y1 = [int(v * s) for v in box]
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x1, y1], radius=int(radius * s), fill=255)
    grad = Image.new("RGBA", img.size)
    gd = ImageDraw.Draw(grad)
    for yy in range(y0, y1):
        tt = (yy - y0) / max(1, y1 - y0)
        gd.line([(0, yy), (img.width, yy)], fill=_lerp(TITAN_TOP, TITAN_BOT, tt) + (255,))
    img.paste(grad, (0, 0), mask)


def _led_eye(d: ImageDraw.ImageDraw, s: int, ex: float, ey: float, col, state: str,
             blink: bool, t: float) -> None:
    if state in ("happy", "proud"):
        d.arc([(ex - 13) * s, (ey - 9) * s, (ex + 13) * s, (ey + 9) * s], 200, 340,
              fill=col + (255,), width=3 * s)
        return
    if state == "cool":
        d.rounded_rectangle([(ex - 13) * s, (ey - 4) * s, (ex + 13) * s, (ey + 2) * s],
                            radius=3 * s, fill=col + (255,))
        return
    if blink:
        d.line([(ex - 11) * s, ey * s, (ex + 11) * s, ey * s], fill=col + (255,), width=3 * s)
        return
    r = 11 if state == "panic" else 9
    d.ellipse([(ex - r - 6) * s, (ey - r - 6) * s, (ex + r + 6) * s, (ey + r + 6) * s],
              fill=col + (40,))
    d.ellipse([(ex - r) * s, (ey - r) * s, (ex + r) * s, (ey + r) * s], fill=col + (255,))
    look = math.sin(t * 0.9) * 2.0
    if state == "panic":
        d.ellipse([(ex - 4) * s, (ey - 4) * s, (ex + 4) * s, (ey + 4) * s], fill=(10, 14, 24, 255))
    else:
        d.ellipse([(ex - 2 + look) * s, (ey - 3) * s, (ex + 2 + look) * s, (ey + 1) * s],
                  fill=(255, 255, 255, 235))


def _led_mouth(d: ImageDraw.ImageDraw, s: int, cx: float, cy: float, level: float, col) -> None:
    shape = mouth_shape(level)
    if shape == "closed_smile":
        d.arc([(cx - 12) * s, (cy - 6) * s, (cx + 12) * s, (cy + 8) * s], 10, 170,
              fill=col + (255,), width=3 * s)
    elif shape == "small_o":
        r = (3 + 2 * level) * s
        d.ellipse([cx * s - r, cy * s - r, cx * s + r, cy * s + r], fill=col + (255,))
    elif shape == "mid_open":
        h = (6 + 4 * level) * s
        d.ellipse([(cx - 7) * s, cy * s - h, (cx + 7) * s, cy * s + h], fill=col + (255,))
        d.ellipse([(cx - 3) * s, (cy + 2) * s, (cx + 3) * s, cy * s + h - 1], fill=(10, 14, 24, 255))
    elif shape == "wide_ah":
        h = (9 + 4 * level) * s
        d.ellipse([(cx - 10) * s, cy * s - h, (cx + 10) * s, cy * s + h], fill=col + (255,))
        d.ellipse([(cx - 5) * s, (cy + 2) * s, (cx + 5) * s, cy * s + h - 1], fill=(10, 14, 24, 255))
    else:
        d.rounded_rectangle([(cx - 14) * s, (cy - 7) * s, (cx + 14) * s, (cy + 9) * s],
                            radius=5 * s, fill=col + (255,))
        d.rectangle([(cx - 11) * s, (cy - 5) * s, (cx + 11) * s, (cy - 1) * s],
                    fill=(255, 255, 255, 235))


def _clapper_crest(d: ImageDraw.ImageDraw, s: int, bounce: float, hd: float,
                   open_amt: float) -> None:
    base_y = 34 * s + bounce + hd
    # top bar (hinged left, tilts open)
    ang = -0.10 - 0.22 * open_amt
    cx0, cy0 = 46 * s, base_y
    ln, ht = 108 * s, 15 * s
    dx, dy = math.cos(ang) * ln, math.sin(ang) * ln
    d.polygon([(cx0, cy0), (cx0 + dx, cy0 + dy), (cx0 + dx, cy0 + dy + ht), (cx0, cy0 + ht)],
              fill=(30, 38, 52, 255))
    for i in range(4):
        f0 = (i + 0.15) / 4.2
        f1 = (i + 0.55) / 4.2
        p0 = (cx0 + dx * f0, cy0 + dy * f0)
        p1 = (cx0 + dx * f1, cy0 + dy * f1)
        d.polygon([p0, p1, (p1[0], p1[1] + ht), (p0[0], p0[1] + ht)], fill=(240, 242, 246, 255))
    # bottom bar
    d.rounded_rectangle([44 * s, (base_y / s + 15) * s, 156 * s, (base_y / s + 30) * s],
                        radius=3 * s, fill=(30, 38, 52, 255))
    for i in range(4):
        x0 = (52 + i * 26) * s
        d.polygon([(x0, base_y + 15 * s), (x0 + 12 * s, base_y + 15 * s),
                   (x0 + 6 * s, base_y + 30 * s), (x0 - 6 * s, base_y + 30 * s)],
                  fill=(240, 242, 246, 255))


def _director_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
                   blink_period: float = BLINK_PERIOD) -> Image.Image:
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    bounce = -abs(math.sin(t * 2.6)) * 5 * s
    if state == "happy":
        bounce = -abs(math.sin(t * 4.0)) * 13 * s
    if state == "panic":
        bounce = -abs(math.sin(t * 8.0)) * 4 * s
    if state == "amazed":
        bounce = -abs(math.sin(t * 4.6)) * 7 * s
    if state == "proud":
        bounce = -abs(math.sin(t * 1.7)) * 3 * s
    hd = head_dy * s
    blink = _blink(t, blink_period)

    # studio shadow
    d.ellipse([46 * s, 210 * s, 154 * s, 232 * s], fill=(10, 12, 20, 80))
    # feet
    for fx in (72, 104):
        _titan(img, (fx, 196, fx + 26, 222), 10)
        d.rounded_rectangle([fx * s, 196 * s, (fx + 26) * s, 222 * s], radius=10 * s,
                            outline=TITAN_EDGE + (255,), width=2 * s)
        d.rounded_rectangle([(fx + 6) * s, 214 * s, (fx + 20) * s, 219 * s], radius=2 * s,
                            fill=COBALT + (200,))

    # arms behind torso
    def arm(pts, wdt=9):
        d.line(pts, fill=TITAN_BOT + (255,), width=wdt * s, joint="curve")
        d.line(pts, fill=TITAN_TOP + (200,), width=(wdt - 4) * s, joint="curve")
        hx, hy = pts[-1]
        d.ellipse([hx - 6 * s, hy - 6 * s, hx + 6 * s, hy + 6 * s], fill=TITAN_TOP + (255,),
                  outline=TITAN_EDGE + (255,), width=2 * s)

    if state == "happy":
        arm([(64, 150), (40, 110), (30, 84)])
        arm([(136, 150), (160, 110), (170, 84)])
    elif state == "panic":
        arm([(64, 148), (40, 128), (30, 108)])
        arm([(136, 148), (160, 128), (170, 108)])
    elif state == "amazed":
        arm([(64, 148), (44, 126), (36, 108)])
        arm([(136, 148), (156, 126), (164, 108)])
    elif state == "point":
        arm([(64, 150), (42, 160), (46, 176)])
        arm([(136, 146), (158, 118), (166, 88)])
    elif state == "proud":
        arm([(64, 150), (44, 158), (46, 176)])
        arm([(136, 150), (156, 158), (154, 176)])
    else:
        arm([(64, 150), (44, 134)])
        arm([(136, 150), (156, 134)])

    # torso
    _titan(img, (62, 120, 138, 204), 20)
    d.rounded_rectangle([62 * s, 120 * s, 138 * s, 204 * s], radius=20 * s,
                        outline=TITAN_EDGE + (255,), width=2 * s)
    d.rounded_rectangle([70 * s, 128 * s, 130 * s, 134 * s], radius=3 * s, fill=COBALT + (220,))
    for i in range(3):
        d.rounded_rectangle([74 * s, (148 + i * 10) * s, 126 * s, (152 + i * 10) * s], radius=2 * s,
                            fill=TITAN_EDGE + (110,))
    d.ellipse([92 * s, 182 * s, 108 * s, 198 * s], fill=COBALT + (230,),
              outline=(255, 255, 255, 120), width=2 * s)

    # neck
    _titan(img, (92, 108, 108, 128), 6)
    # head bezel + visor
    _titan(img, (46, 50, 154, 116), 22)
    d.rounded_rectangle([46 * s, 50 * s, 154 * s, 116 * s], radius=22 * s,
                        outline=TITAN_EDGE + (255,), width=2 * s)
    d.rounded_rectangle([52 * s, (56 + head_dy) * s, 148 * s, (110 + head_dy) * s], radius=16 * s,
                        fill=VISOR + (255,), outline=(40, 52, 74, 255), width=2 * s)
    # bezel rim highlight
    d.arc([48 * s, 52 * s, 152 * s, 114 * s], 200, 340, fill=(255, 255, 255, 110), width=2 * s)

    # clapper crest
    open_amt = 1.0 if state == "happy" else 0.0
    _clapper_crest(d, s, bounce, hd, open_amt)
    # antenna
    ax = 168 * s
    d.line([(156 * s, (58 + head_dy) * s), (ax, (36 + head_dy) * s + bounce)],
           fill=TITAN_EDGE + (255,), width=3 * s)
    pr = (4 + 1.5 * math.sin(t * 6)) * s
    d.ellipse([ax - pr, (36 + head_dy) * s + bounce - pr, ax + pr, (36 + head_dy) * s + bounce + pr],
              fill=CORAL + (240,))

    # LED eyes + mouth (inside visor)
    ey = 82 + head_dy
    for ex in (78, 122):
        _led_eye(d, s, ex, ey, LED_CYAN, state, blink, t)
    col = CORAL if state in ("panic", "happy") else LED_CYAN
    _led_mouth(d, s, 100, 100 + head_dy, mouth, col)

    if state == "panic":
        sx = 158 * s + math.sin(t * 12) * 3 * s
        sy = 74 * s + bounce
        d.ellipse([sx, sy, sx + 13 * s, sy + 18 * s], fill=(92, 200, 255, 235))
        d.polygon([(sx + 6 * s, sy - 8 * s), (sx + 1 * s, sy + 5 * s), (sx + 12 * s, sy + 5 * s)],
                  fill=(92, 200, 255, 235))
    if state == "amazed":
        for (sx, sy, ph) in ((172, 60, 0.0), (28, 70, 1.6)):
            a = 140 + int(90 * (0.5 + 0.5 * math.sin(t * 5 + ph)))
            r = (6 + 2 * math.sin(t * 5 + ph)) * s
            cx, cy = sx * s, sy * s + bounce
            d.polygon([(cx, cy - r), (cx + r * 0.3, cy - r * 0.3), (cx + r, cy),
                       (cx + r * 0.3, cy + r * 0.3), (cx, cy + r),
                       (cx - r * 0.3, cy + r * 0.3), (cx - r, cy),
                       (cx - r * 0.3, cy - r * 0.3)], fill=(250, 204, 21, a))

    return img.resize((TW, TH), Image.LANCZOS)


# ---------------------------------------------------------------- other presets
def _orb_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
              blink_period: float = BLINK_PERIOD) -> Image.Image:
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    bounce = -abs(math.sin(t * 2.4)) * 6 * s
    cy = 120 * s + bounce
    r = 58 * s
    for k, a in ((26, 26), (14, 40)):
        d.ellipse([100 * s - r - k * s, cy - r - k * s, 100 * s + r + k * s, cy + r + k * s],
                  fill=(56, 189, 248, a))
    for yy in range(-int(r), int(r)):
        f = (yy + r) / (2 * r)
        col = _lerp((96, 165, 250), (30, 64, 175), f)
        hw = int(math.sqrt(max(0, r * r - yy * yy)))
        d.line([(100 * s - hw, cy + yy), (100 * s + hw, cy + yy)], fill=col + (255,))
    d.ellipse([(100 - r) * s, cy - r, (100 + r) * s, cy + r], outline=(186, 230, 253, 200), width=2 * s)
    d.arc([(100 - r - 12) * s, cy - 30 * s, (100 + r + 12) * s, cy + 30 * s], 190, 350,
          fill=(255, 255, 255, 120), width=3 * s)
    blink = _blink(t, blink_period)
    for ex in (80, 120):
        if blink:
            d.line([(ex - 8) * s, cy - 10 * s, (ex + 8) * s, cy - 10 * s], fill=(8, 15, 30, 255), width=3 * s)
        else:
            d.ellipse([(ex - 8) * s, cy - 18 * s, (ex + 8) * s, cy - 2 * s], fill=(240, 249, 255, 255))
            d.ellipse([(ex - 3) * s, cy - 13 * s, (ex + 3) * s, cy - 7 * s], fill=(12, 22, 44, 255))
    _led_mouth(d, s, 100, 128, mouth, (125, 211, 252))
    return img.resize((TW, TH), Image.LANCZOS)


def _fox_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
              blink_period: float = BLINK_PERIOD) -> Image.Image:
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    if state == "happy":
        bounce = -abs(math.sin(t * 4.6)) * 16 * s
    elif state == "panic":
        bounce = -abs(math.sin(t * 6.0)) * 4 * s
    else:
        bounce = -abs(math.sin(t * 3.2)) * 8 * s
    shake = math.sin(t * 46.0) * 2.2 * s if state == "panic" else 0.0
    ox = 40 * s + shake
    oy = 110 * s + bounce + head_dy * s
    cell = 10 * s
    fur_top, fur_bot = (255, 154, 84), (176, 82, 32)
    dark, cream, pink = (120, 52, 20), (255, 236, 210), (255, 130, 160)
    mint = (52, 211, 153)

    def fur(gy: float) -> tuple:
        f = max(0.0, min(1.0, gy / 9.0))
        return _lerp(fur_top, fur_bot, f)

    def px(gs, gx, gy, col):
        d.rectangle([ox + gx * cell, oy + gy * cell, ox + (gx + gs) * cell, oy + (gy + gs) * cell],
                    fill=tuple(col) + (255,))

    # soft mint rim-glow behind the character
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k, a in ((10, 20), (5, 32)):
        hd.ellipse([ox - 3 * cell - k, oy - 2 * cell - k, ox + 14 * cell + k, oy + 11 * cell + k],
                   fill=mint + (a,))
    img.alpha_composite(halo)

    droop = state in ("panic", "amazed")
    # ears
    for ex in (1, 9):
        if droop:
            px(3, ex, 1.8, fur(2))
            px(2, ex + 0.5, 3.0, dark)
        else:
            px(3, ex, 0.2, fur(0))
            px(2, ex + 0.5, 1.6, dark)
    # head
    for gy in (3, 4):
        px(12, 0, gy, fur(gy))
    for gy in (5, 6):
        px(10, 1, gy, fur(gy))
    for gy in (7, 8):
        px(8, 2, gy, fur(gy))
    # muzzle
    px(8, 2, 6, cream)
    px(6, 3, 7.5, cream)
    px(2, 5, 8, dark)
    # eyes
    blink = _blink(t, blink_period)
    if state == "cool":
        # sunglasses + confident half-lidded band
        d.rectangle([ox + 2.2 * cell, oy + 4.4 * cell, ox + 10.8 * cell, oy + 5.7 * cell],
                    fill=(17, 19, 26, 255))
        d.rectangle([ox + 3.1 * cell, oy + 4.6 * cell, ox + 4.6 * cell, oy + 5.1 * cell],
                    fill=(240, 246, 255, 190))
        d.rectangle([ox + 8.2 * cell, oy + 4.8 * cell, ox + 9.2 * cell, oy + 5.2 * cell],
                    fill=(240, 246, 255, 120))
    elif blink:
        for ex in (3, 8):
            px(2, ex, 5, dark)
    elif droop:
        for ex in (3, 8):
            px(2, ex - 0.2, 4.1, (255, 255, 255))
            px(0.8, ex + 0.4, 4.5, (20, 20, 28))
    else:
        for ex in (3, 8):
            px(2, ex, 4.6, (20, 20, 28))
            px(0.6, ex + 0.2, 4.7, (255, 255, 255))
    # mouth: five shapes driven by the shared lip-sync level
    shape = mouth_shape(mouth)
    if shape == "closed_smile":
        px(3, 4, 7, dark)
    elif shape == "small_o":
        px(1, 5, 7, dark)
    elif shape == "mid_open":
        px(2, 4.8, 7, dark)
        px(1, 5.2, 7.6, pink)
    elif shape == "wide_ah":
        px(3, 4, 7, dark)
        px(2, 4.5, 7.8, pink)
    else:
        px(4, 3.8, 7, dark)
        px(3, 4.3, 7, (255, 255, 255))
        px(3, 4.3, 7.9, pink)
    # arms
    if state == "happy":
        for ax in (-1.0, 10.8):
            px(2, ax, 4.6, fur(6))
            px(2, ax, 3.2, fur(4))
    elif state == "point":
        px(4, -2.6, 6.0, fur(6))
        px(2, -3.6, 5.8, cream)
    elif state == "proud":
        px(2, -0.6, 5.6, fur(5))
        px(2, 10.6, 5.6, fur(5))
    else:
        px(2, -0.4, 6.6, fur(6))
        px(2, 10.4, 6.6, fur(6))
    # tail
    px(3, 10.2, 7.6, fur(8))
    px(2, 11.2, 8.4, cream)
    return img.resize((TW, TH), Image.LANCZOS)


def _raccoon_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
                  blink_period: float = BLINK_PERIOD, pose: str = "") -> Image.Image:
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    if state in ("happy", "hype"):
        bounce = -abs(math.sin(t * 4.6)) * 14 * s
    else:
        bounce = -abs(math.sin(t * 3.4)) * 7 * s
    ox, oy = 40 * s, 112 * s + bounce + head_dy * s
    cell = 10 * s
    fur_top, fur_bot = (228, 234, 244), (126, 138, 160)
    dark = (40, 46, 64)
    cream = (252, 246, 232)
    hood = (24, 32, 52)
    hood_hi = (38, 50, 78)
    cyan = (0, 245, 212)
    pink = (255, 130, 160)

    def fur(gy: float) -> tuple:
        return _lerp(fur_top, fur_bot, max(0.0, min(1.0, gy / 9.0)))

    def px(gs, gx, gy, col):
        d.rectangle([ox + gx * cell, oy + gy * cell, ox + (gx + gs) * cell,
                     oy + (gy + gs) * cell], fill=tuple(col) + (255,))

    # studio rim-glow
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k, a in ((10, 20), (5, 32)):
        hd.ellipse([ox - 4 * cell - k, oy - 2 * cell - k, ox + 15 * cell + k, oy + 11 * cell + k],
                   fill=cyan + (a,))
    img.alpha_composite(halo)

    # hoodie behind the head
    for gy in (2.6, 4.0, 6.0, 8.0):
        px(14, -1.0, gy, hood)
    px(12, 0.0, 9.0, hood)
    px(10, 1.0, 10.0, hood)
    # cyan hood trim
    px(14, -1.0, 2.6, cyan)
    px(1, -1.0, 2.6, cyan)
    px(1, 12.0, 2.6, cyan)
    px(14, -1.0, 8.6, cyan)
    if state == "hacker_shades":
        px(12, 0.0, 2.2, hood_hi)   # hood up over the head
        px(10, 1.0, 1.6, hood_hi)

    # ears
    for ex in (2, 9):
        px(2.4, ex, 0.2, fur(1))
        px(1.4, ex + 0.5, 1.2, dark)

    # head
    for gy in (3, 4):
        px(12, 0, gy, fur(gy))
    for gy in (5, 6):
        px(10, 1, gy, fur(gy))
    for gy in (7, 8):
        px(8, 2, gy, fur(gy))

    # bandit mask + eye patches
    for ex in (2.6, 7.6):
        px(3.0, ex, 4.3, dark)
        px(2.2, ex + 0.4, 4.5, (250, 250, 255))
    px(2.2, 5.2, 4.6, fur(5))  # nose bridge gap

    blink = _blink(t, blink_period)
    if state == "hacker_shades":
        d.rectangle([ox + 2.4 * cell, oy + 4.4 * cell, ox + 10.6 * cell, oy + 5.7 * cell],
                    fill=(14, 18, 28, 255))
        d.rectangle([ox + 3.0 * cell, oy + 4.6 * cell, ox + 5.2 * cell, oy + 5.2 * cell],
                    fill=cyan + (150,))
        d.rectangle([ox + 7.8 * cell, oy + 4.6 * cell, ox + 9.6 * cell, oy + 5.2 * cell],
                    fill=cyan + (110,))
    elif blink:
        for ex in (3.0, 8.0):
            px(1.4, ex, 5.0, dark)
    elif state == "amazed":
        for ex in (3.0, 8.0):
            px(1.8, ex - 0.2, 4.4, (12, 14, 22))
            px(0.8, ex + 0.1, 4.7, (255, 255, 255))
    elif state == "cool":
        for ex in (3.0, 8.0):
            px(1.6, ex, 4.8, (20, 22, 30))   # half-lidded smug
            px(0.5, ex + 0.2, 4.8, (255, 255, 255))
    else:
        for ex in (3.0, 8.0):
            px(1.6, ex, 4.6, (20, 22, 30))
            px(0.5, ex + 0.2, 4.7, (255, 255, 255))

    # muzzle + nose
    px(8, 2, 6, cream)
    px(6, 3, 7.4, cream)
    px(2, 5, 7.8, dark)

    # mouth: five shapes from the shared lip-sync level
    shape = mouth_shape(mouth)
    if shape == "closed_smile":
        px(3, 4, 6.9, dark)
    elif shape == "small_o":
        px(1, 5, 6.9, dark)
    elif shape == "mid_open":
        px(2, 4.8, 6.9, dark)
        px(1, 5.2, 7.5, pink)
    elif shape == "wide_ah":
        px(3, 4, 6.9, dark)
        px(2, 4.5, 7.7, pink)
    else:
        px(4, 3.8, 6.9, dark)
        px(3, 4.3, 6.9, (255, 255, 255))
        px(3, 4.3, 7.8, pink)

    # hoodie zipper trim + drawstrings
    px(6, 3.0, 9.0, hood_hi)
    px(0.6, 4.6, 9.4, cyan)
    px(0.6, 6.2, 9.4, cyan)

    # arms
    if pose in ("pointing", "pointing_r"):
        if pose == "pointing":
            px(4.0, -3.0, 5.4, fur(5))
            px(2.0, -4.2, 5.2, cream)
        else:
            px(4.0, 9.0, 5.4, fur(5))
            px(2.0, 11.2, 5.2, cream)
    elif state in ("happy", "hype"):
        for ax in (-1.0, 10.8):
            px(2, ax, 4.6, fur(6))
            px(2, ax, 3.2, fur(4))
    elif state == "cool":
        px(2, -0.6, 6.2, fur(6))
        px(1.2, -1.2, 6.0, (255, 215, 120))   # coin in paw
        px(2, 10.4, 6.6, fur(6))
    else:
        px(2, -0.4, 6.6, fur(6))
        px(2, 10.4, 6.6, fur(6))

    # ringed tail
    for i, col in enumerate(((218, 224, 236), dark, (218, 224, 236), dark)):
        px(2.4, 10.2 + i * 0.9, 7.6 + i * 0.35, col)
    return img.resize((TW, TH), Image.LANCZOS)


def _drone_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
                blink_period: float = BLINK_PERIOD, pose: str = "") -> Image.Image:
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    hover = math.sin(t * 2.6) * 7 * s
    ox, oy = 40 * s, 118 * s + hover + head_dy * s
    cell = 10 * s
    body = (30, 38, 52)
    body_hi = (56, 68, 88)
    edge = (128, 142, 166)
    crimson = (207, 110, 110)
    mint = (110, 184, 168)
    visor = crimson if state in ("alert", "shocked") else mint
    if state == "smirk":
        visor = (216, 166, 94)

    cx, cy = ox + 6 * cell, oy + 5.0 * cell

    # studio rim glow
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k, a in ((12, 18), (6, 30)):
        hd.ellipse([cx - 8 * cell - k, cy - 6 * cell - k, cx + 8 * cell + k, cy + 6 * cell + k],
                   fill=visor + (a,))
    img.alpha_composite(halo)

    # dual hovering fins
    fin_y = oy + 2.6 * cell
    scan = (math.sin(t * 5.0) * 0.5 + 0.5) if state == "scanning" else 0.3
    for fx, flip in ((-1.6, 1), (11.6, -1)):
        d.rounded_rectangle([ox + fx * cell, fin_y, ox + (fx + 2.0) * cell, fin_y + 2.2 * cell],
                            radius=int(0.8 * cell), fill=body_hi + (255,),
                            outline=edge + (255,), width=2)
        d.ellipse([ox + (fx + 0.5) * cell, fin_y + 2.6 * cell,
                   ox + (fx + 1.5) * cell, fin_y + 3.6 * cell],
                  fill=visor + (int(120 + 120 * scan),))

    # rounded-hex tactical body
    r = 4.4 * cell
    pts = [(cx + r * math.cos(math.radians(30 + 60 * i)),
            cy + r * math.sin(math.radians(30 + 60 * i))) for i in range(6)]
    d.polygon(pts, fill=body + (255,))
    d.line(pts + [pts[0]], fill=edge + (255,), width=4)
    d.line([(pts[1][0], pts[1][1]), (pts[2][0], pts[2][1])], fill=body_hi + (255,), width=6)

    # visor lens
    vx0, vy0, vx1, vy1 = ox + 2.2 * cell, oy + 3.6 * cell, ox + 9.8 * cell, oy + 5.8 * cell
    d.rounded_rectangle([vx0, vy0, vx1, vy1], radius=int(1.0 * cell), fill=(10, 14, 20, 255),
                        outline=edge + (255,), width=2)
    pad = 0.35 * cell
    if state == "shocked":
        d.rounded_rectangle([vx0 + pad, vy0 + pad, vx1 - pad, vy1 - pad], radius=int(0.8 * cell),
                            fill=visor + (235,))
    elif state == "smirk":
        d.rounded_rectangle([vx0 + pad, vy0 + pad, vx1 - 2.2 * cell, vy1 - pad],
                            radius=int(0.8 * cell), fill=visor + (235,))
    else:
        d.rounded_rectangle([vx0 + pad, vy0 + pad, vx1 - pad, vy1 - pad], radius=int(0.8 * cell),
                            fill=visor + (220,))
    # iris + scan sweep
    blink = _blink(t, blink_period)
    ex = (vx0 + vx1) / 2 + (math.sin(t * 1.7) * 0.6 * cell if state == "scanning" else 0)
    ey = (vy0 + vy1) / 2
    if blink:
        d.line([(ex - 0.7 * cell, ey), (ex + 0.7 * cell, ey)], fill=(12, 16, 24, 255), width=4)
    else:
        d.ellipse([ex - 0.55 * cell, ey - 0.55 * cell, ex + 0.55 * cell, ey + 0.55 * cell],
                  fill=(12, 16, 24, 255))
        d.ellipse([ex - 0.2 * cell, ey - 0.3 * cell, ex + 0.15 * cell, ey - 0.0 * cell],
                  fill=(255, 255, 255, 230))
    sweep = (t * 1.4) % 1.0
    d.line([(vx0 + pad + sweep * (vx1 - vx0 - 2 * pad), vy0 + pad),
            (vx0 + pad + sweep * (vx1 - vx0 - 2 * pad), vy1 - pad)],
           fill=(255, 255, 255, 70), width=3)

    # five-shape lip-sync mouth bar
    shape = mouth_shape(mouth)
    my = oy + 7.4 * cell
    mx = cx
    if shape == "closed_smile":
        d.line([(mx - 14, my), (mx + 14, my)], fill=visor + (255,), width=4)
    elif shape == "small_o":
        d.ellipse([mx - 6, my - 6, mx + 6, my + 6], outline=visor + (255,), width=4)
    elif shape == "mid_open":
        d.ellipse([mx - 10, my - 8, mx + 10, my + 8], outline=visor + (255,), width=4)
    elif shape == "wide_ah":
        d.ellipse([mx - 14, my - 9, mx + 14, my + 9], fill=visor + (200,))
    else:
        d.rounded_rectangle([mx - 16, my - 8, mx + 16, my + 8], radius=8, fill=visor + (220,))

    # antenna
    d.line([(cx, cy - r), (cx, cy - r - 1.6 * cell)], fill=edge + (255,), width=3)
    d.ellipse([cx - 4, cy - r - 2.0 * cell, cx + 4, cy - r - 1.2 * cell],
              fill=(crimson if state == "alert" else mint) + (255,))

    # pointing laser beam
    if pose in ("pointing", "pointing_r"):
        bx = cx - 8 * cell if pose == "pointing" else cx + 8 * cell
        by = cy + 1.0 * cell
        puls = 0.6 + 0.4 * math.sin(t * 9.0)
        d.line([(bx, by), (bx + (-3.4 if pose == "pointing" else 3.4) * cell, by - 0.6 * cell)],
               fill=crimson + (int(150 * puls),), width=3)
        d.ellipse([bx + (-3.4 if pose == "pointing" else 3.0) * cell,
                   by - 1.0 * cell,
                   bx + (-2.4 if pose == "pointing" else 4.0) * cell,
                   by - 0.0 * cell], fill=crimson + (200,))
    return img.resize((TW, TH), Image.LANCZOS)


def _wafer_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
                blink_period: float = BLINK_PERIOD, pose: str = "") -> Image.Image:
    """wafer_bot: microchip die, gold bonding pins, cyan visor, four moods."""
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    st = state if state in ("curious", "scanning", "alert", "proud") else {
        "happy": "proud", "hype": "proud", "cool": "scanning", "smug": "scanning",
        "amazed": "alert", "panic": "alert", "shocked": "alert", "point": "curious",
    }.get(state, "curious")
    hover = -abs(math.sin(t * 2.4)) * 4.0
    dy = hover + head_dy
    cx = 100.0
    top, bot = 62.0 + dy, 186.0 + dy
    left, right = 46.0, 154.0

    die, die_lo = (24, 32, 43), (14, 20, 28)
    edge, copper = (58, 74, 92), (200, 138, 75)
    cyan, sage, coral = (94, 198, 216), (79, 181, 138), (217, 107, 107)
    visor_col = coral if st == "alert" else (sage if st == "proud" else cyan)

    d.ellipse([62 * s, 206 * s, 138 * s, 222 * s], fill=(0, 0, 0, 60))
    if st == "alert":
        pulse = 0.5 + 0.5 * math.sin(t * 8.0)
        for k, a in ((18, int(20 + 34 * pulse)), (9, int(34 + 44 * pulse))):
            d.rounded_rectangle([(left - k) * s, (top - k) * s, (right + k) * s, (bot + k) * s],
                                radius=int((18 + k) * s), fill=coral + (a,))

    for i in range(5):
        py = top + 16 + i * 20
        d.rounded_rectangle([(left - 12) * s, py * s, left * s, (py + 7) * s],
                            radius=2 * s, fill=copper + (255,))
        d.rounded_rectangle([right * s, py * s, (right + 12) * s, (py + 7) * s],
                            radius=2 * s, fill=copper + (255,))
    for i in range(3):
        px = cx - 30 + i * 30
        d.rounded_rectangle([px * s, (top - 12) * s, (px + 7) * s, top * s],
                            radius=2 * s, fill=copper + (255,))
        d.rounded_rectangle([px * s, bot * s, (px + 7) * s, (bot + 12) * s],
                            radius=2 * s, fill=copper + (255,))

    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([left * s, top * s, right * s, bot * s],
                                          radius=18 * s, fill=255)
    grad = Image.new("RGBA", img.size)
    gd = ImageDraw.Draw(grad)
    for yy in range(int(top * s), int(bot * s)):
        tt = (yy - top * s) / max(1, (bot - top) * s)
        gd.line([(0, yy), (img.width, yy)], fill=_lerp(die, die_lo, tt) + (255,))
    img.paste(grad, (0, 0), mask)
    d.rounded_rectangle([left * s, top * s, right * s, bot * s], radius=18 * s,
                        outline=edge + (255,), width=2 * s)
    d.line([(left + 20) * s, (top + 3) * s, (right - 20) * s, (top + 3) * s],
           fill=(84, 102, 122, 255), width=2 * s)
    d.pieslice([(cx - 7) * s, (top - 4) * s, (cx + 7) * s, (top + 8) * s], 0, 180,
               fill=(10, 14, 20, 255))
    for gx in (left + 10, right - 16):
        for gy in (bot - 18, bot - 34):
            d.rectangle([gx * s, gy * s, (gx + 6) * s, (gy + 6) * s], fill=copper + (140,))

    vx0, vy0, vx1, vy1 = cx - 40, top + 22, cx + 40, top + 62
    d.rounded_rectangle([vx0 * s, vy0 * s, vx1 * s, vy1 * s], radius=9 * s,
                        fill=(5, 9, 13, 255), outline=visor_col + (255,), width=2 * s)
    blink = _blink(t, blink_period)
    ey = (vy0 + vy1) / 2
    for ex in (cx - 15, cx + 15):
        if blink:
            d.line([(ex - 7) * s, ey * s, (ex + 7) * s, ey * s],
                   fill=visor_col + (255,), width=3 * s)
        elif st == "proud":
            d.arc([(ex - 8) * s, (ey - 2) * s, (ex + 8) * s, (ey + 10) * s], 200, 340,
                  fill=visor_col + (255,), width=3 * s)
        elif st == "scanning":
            d.rounded_rectangle([(ex - 8) * s, (ey - 2) * s, (ex + 8) * s, (ey + 2) * s],
                                radius=2 * s, fill=visor_col + (255,))
        else:
            rr = 7 if st == "alert" else 6
            lift = 2 if (st == "curious" and ex > cx) else 0
            d.ellipse([(ex - rr) * s, (ey - rr - lift) * s, (ex + rr) * s, (ey + rr - lift) * s],
                      fill=visor_col + (255,))
            d.ellipse([(ex - 1.5) * s, (ey - 2 - lift) * s, (ex + 1.5) * s, (ey + 1 - lift) * s],
                      fill=(8, 12, 18, 255))
    if st == "scanning":
        sx = cx - 34 + ((t * 42) % 68)
        d.line([sx * s, (vy0 + 4) * s, sx * s, (vy1 - 4) * s], fill=(255, 255, 255, 90), width=2 * s)

    _led_mouth(d, s, cx, vy1 + 16, mouth, visor_col)

    if st == "proud":
        p = 0.7 + 0.3 * math.sin(t * 5.0)
        d.ellipse([(cx + 42) * s, (bot - 34) * s, (cx + 58) * s, (bot - 18) * s],
                  fill=sage + (int(120 * p),))
        d.line([(cx + 46) * s, (bot - 26) * s, (cx + 50) * s, (bot - 22) * s,
                (cx + 55) * s, (bot - 30) * s], fill=(255, 255, 255, 255), width=2 * s)
    d.line([cx * s, (top - 12) * s, cx * s, (top - 24) * s], fill=edge + (255,), width=2 * s)
    d.ellipse([(cx - 4) * s, (top - 30) * s, (cx + 4) * s, (top - 22) * s],
              fill=(coral if st == "alert" else (sage if st == "proud" else cyan)) + (255,))
    if pose in ("pointing", "pointing_r"):
        side = -1 if pose == "pointing" else 1
        bx = left if side < 0 else right
        by = bot - 34
        ex, ey = bx + side * 22, by + 16
        d.line([(bx, by), (ex, ey)], fill=copper + (255,), width=5)
        d.polygon([(ex, ey - 6), (ex + side * 10, ey + 2), (ex, ey + 10)], fill=cyan + (255,))
        for k in range(3):
            gx = ex + side * (12 + k * 8)
            d.line([(gx, ey - 6 + k), (gx + side * 5, ey)], fill=cyan + (170 - k * 45,), width=2)
    return img.resize((TW, TH), Image.LANCZOS)


def _mochi_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
                blink_period: float = BLINK_PERIOD, pose: str = "") -> Image.Image:
    """mochi_bot: white sticker marshmallow with an ink outline, blush and a visor-less face."""
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    st = state if state in ("curious", "happy", "shocked", "proud") else {
        "idle": "curious", "scanning": "curious", "alert": "shocked", "amazed": "shocked",
        "cool": "proud", "smug": "proud", "hype": "happy", "point": "curious",
    }.get(state, "curious")
    hover = -abs(math.sin(t * 2.2)) * 5.0
    dy = hover + head_dy
    cx, top, bot = 100.0, 64.0 + dy, 196.0 + dy
    left, right = 44.0, 156.0
    ink = (30, 41, 59)
    slate = (51, 65, 85)
    blue = (29, 116, 216)
    ice = (234, 240, 247)

    d.ellipse([62 * s, 208 * s, 138 * s, 224 * s], fill=(15, 23, 42, 30))
    # antenna
    d.line([cx * s, top * s, cx * s, (top - 16) * s], fill=ink + (255,), width=3 * s)
    d.ellipse([(cx - 6) * s, (top - 26) * s, (cx + 6) * s, (top - 14) * s], fill=blue + (255,))

    # marshmallow body with pale ice-blue lower shading
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([left * s, top * s, right * s, bot * s],
                                          radius=46 * s, fill=255)
    grad = Image.new("RGBA", img.size)
    gd = ImageDraw.Draw(grad)
    for yy in range(int(top * s), int(bot * s)):
        tt = (yy - top * s) / max(1, (bot - top) * s)
        gd.line([(0, yy), (img.width, yy)], fill=_lerp((255, 255, 255), ice, min(1.0, tt * 1.4)) + (255,))
    img.paste(grad, (0, 0), mask)
    d.rounded_rectangle([left * s, top * s, right * s, bot * s], radius=46 * s,
                        outline=ink + (255,), width=3 * s)
    # ear nubs
    for ex in (left, right):
        d.ellipse([(ex - 8) * s, (top + 34) * s, (ex + 8) * s, (top + 50) * s],
                  fill=(255, 255, 255, 255), outline=ink + (255,), width=3 * s)

    # cheeks
    d.ellipse([60 * s, 134 * s, 78 * s, 144 * s], fill=(251, 213, 192, 170))
    d.ellipse([122 * s, 134 * s, 140 * s, 144 * s], fill=(207, 230, 250, 170))

    blink = _blink(t, blink_period)
    for ex in (cx - 22, cx + 22):
        if blink:
            d.line([(ex - 6) * s, 114 * s, (ex + 6) * s, 114 * s], fill=slate + (255,), width=3 * s)
        elif st in ("happy", "proud"):
            d.arc([(ex - 8) * s, 106 * s, (ex + 8) * s, 120 * s], 200, 340, fill=slate + (255,), width=3 * s)
        elif st == "shocked":
            d.ellipse([(ex - 9) * s, 103 * s, (ex + 9) * s, 123 * s], fill=(255, 255, 255, 255),
                      outline=slate + (255,), width=3 * s)
            d.ellipse([(ex - 3) * s, 109 * s, (ex + 3) * s, 118 * s], fill=slate + (255,))
        else:
            lift = 2 if (st == "curious" and ex > cx) else 0
            d.rounded_rectangle([(ex - 5) * s, (108 - lift) * s, (ex + 5) * s, (124 - lift) * s],
                                radius=5 * s, fill=slate + (255,))

    # 5-shape lip-sync mouth
    shape = mouth_shape(mouth)
    my = 150.0
    if st == "shocked" and mouth < 0.2:
        shape = "wide_ah"
    if shape == "closed_smile":
        d.arc([(cx - 12) * s, (my - 4) * s, (cx + 12) * s, (my + 10) * s], 10, 170,
              fill=ink + (255,), width=3 * s)
    elif shape == "small_o":
        d.ellipse([(cx - 4) * s, (my - 4) * s, (cx + 4) * s, (my + 4) * s], fill=ink + (255,))
    elif shape == "mid_open":
        d.ellipse([(cx - 7) * s, (my - 6) * s, (cx + 7) * s, (my + 6) * s], fill=ink + (255,))
    elif shape == "wide_ah":
        d.ellipse([(cx - 9) * s, (my - 8) * s, (cx + 9) * s, (my + 8) * s], fill=ink + (255,))
        d.ellipse([(cx - 4) * s, (my + 1) * s, (cx + 4) * s, (my + 7) * s], fill=(235, 110, 130, 230))
    else:
        d.rounded_rectangle([(cx - 13) * s, (my - 7) * s, (cx + 13) * s, (my + 8) * s],
                            radius=6 * s, fill=ink + (255,))

    # waving / pointing side hand
    wave = math.sin(t * 5.0) * 5.0
    hx, hy = right + 6, 150 + wave
    d.ellipse([(hx - 7) * s, (hy - 7) * s, (hx + 7) * s, (hy + 7) * s],
              fill=(255, 255, 255, 255), outline=ink + (255,), width=3 * s)
    if pose in ("pointing", "pointing_r"):
        side = -1 if pose == "pointing" else 1
        d.line([(hx + side * 8) * s, hy * s, (hx + side * 24) * s, (hy - 4) * s],
               fill=ink + (255,), width=3 * s)
    if st == "proud":
        d.ellipse([(cx + 34) * s, (bot - 34) * s, (cx + 48) * s, (bot - 20) * s], fill=blue + (120,))
    return img.resize((TW, TH), Image.LANCZOS)


def _kumo_tile(t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
               blink_period: float = BLINK_PERIOD, pose: str = "") -> Image.Image:
    """kumo_bot: white cloud-squircle shell, dark visor face, teal tuft, floating pill hands."""
    W, H = TW * SS, TH * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = SS
    st = state if state in ("curious", "happy", "shocked", "proud") else {
        "idle": "curious", "scanning": "curious", "alert": "shocked", "amazed": "shocked",
        "cool": "proud", "smug": "proud", "hype": "happy", "point": "curious",
    }.get(state, "curious")
    hover = -abs(math.sin(t * 2.0)) * 5.0
    dy = hover + head_dy
    ink = (30, 41, 59)
    visor = (15, 23, 42)
    mint = (45, 212, 191)
    teal = (13, 148, 136)
    ice = (230, 244, 241)
    top, bot = 74.0 + dy, 198.0 + dy
    left, right = 46.0, 154.0
    bumps = ((74.0, top + 10, 20.0), (100.0, top - 2, 24.0), (126.0, top + 10, 20.0))

    d.ellipse([64 * s, 206 * s, 136 * s, 220 * s], fill=(15, 23, 42, 26))

    def cloud_shape(inset: float, fill):
        d.rounded_rectangle([(left + inset) * s, (top + 18 + inset) * s,
                             (right - inset) * s, (bot - inset) * s],
                            radius=int(38 * s), fill=fill)
        for bx, by, br in bumps:
            rr = br - inset
            d.ellipse([(bx - rr) * s, (by - rr + 18) * s, (bx + rr) * s, (by + rr + 18) * s], fill=fill)

    cloud_shape(0.0, ink + (255,))
    cloud_shape(3.0, (255, 255, 255, 255))
    # pale mint-ice shading on the lower half
    mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([left * s, (top + 18) * s, right * s, bot * s], radius=int(38 * s), fill=255)
    for bx, by, br in bumps:
        md.ellipse([(bx - br) * s, (by - br + 18) * s, (bx + br) * s, (by + br + 18) * s], fill=255)
    shade = Image.new("RGBA", img.size)
    sd = ImageDraw.Draw(shade)
    for yy in range(int(top * s), int(bot * s)):
        tt = (yy - top * s) / max(1, (bot - top) * s)
        sd.line([(0, yy), (img.width, yy)], fill=_lerp((255, 255, 255), ice, min(1.0, max(0.0, tt - 0.35) * 2.2)) + (255,))
    img.paste(shade, (0, 0), mask)

    # ear nubs
    for ex in (left, right):
        d.ellipse([(ex - 9) * s, 118 * s, (ex + 9) * s, 136 * s],
                  fill=(255, 255, 255, 255), outline=ink + (255,), width=3 * s)
    # teal leaf / bolt tuft, rooted flush into the head outline
    ty = top + 6
    d.line([(100 * s, ty * s), (100 * s, (ty - 22) * s)], fill=teal + (255,), width=8 * s)
    d.polygon([(100 * s, (ty - 18) * s), (113 * s, (ty - 31) * s), (109 * s, (ty - 13) * s),
               (120 * s, (ty - 17) * s), (107 * s, (ty - 2) * s)],
              fill=teal + (255,), outline=ink + (255,))

    # visor
    vx0, vy0, vx1, vy1 = 64.0, 112.0, 136.0, 152.0
    d.rounded_rectangle([vx0 * s, vy0 * s, vx1 * s, vy1 * s], radius=16 * s,
                        fill=visor + (255,), outline=ink + (255,), width=3 * s)
    blink = _blink(t, blink_period)
    ey = 128.0
    for ex in (84.0, 116.0):
        if blink:
            d.line([(ex - 6) * s, ey * s, (ex + 6) * s, ey * s], fill=mint + (255,), width=3 * s)
        elif st in ("happy", "proud"):
            d.arc([(ex - 7) * s, (ey - 2) * s, (ex + 7) * s, (ey + 9) * s], 200, 340,
                  fill=mint + (255,), width=3 * s)
        elif st == "shocked":
            d.ellipse([(ex - 7) * s, (ey - 7) * s, (ex + 7) * s, (ey + 7) * s],
                      fill=(255, 255, 255, 255))
            d.ellipse([(ex - 2) * s, (ey - 3) * s, (ex + 2) * s, (ey + 3) * s], fill=visor + (255,))
        else:
            lift = 2 if (st == "curious" and ex > 100) else 0
            d.rounded_rectangle([(ex - 4) * s, (ey - 8 - lift) * s, (ex + 4) * s, (ey + 8 - lift) * s],
                                radius=4 * s, fill=mint + (255,))
    _led_mouth(d, s, 100.0, 146.0, mouth, mint)

    # floating pill hands
    wave = math.sin(t * 5.0) * 4.0
    for side, hx in ((-1, 22.0), (1, 178.0)):
        hy = 148.0 + wave * side + (8 if (pose.startswith("point") and side > 0) else 0)
        d.rounded_rectangle([(hx - 8) * s, (hy - 14) * s, (hx + 8) * s, (hy + 14) * s],
                            radius=8 * s, fill=(255, 255, 255, 255), outline=ink + (255,),
                            width=3 * s)
        d.line([(hx - side * 6) * s, (hy - 4) * s, (hx - side * 6) * s, (hy + 4) * s],
               fill=mint + (255,), width=2 * s)
    if st == "proud":
        d.ellipse([(cx := 152) * s - 8, 92 * s - 8, cx * s + 8, 92 * s + 8], fill=teal + (110,))
    return img.resize((TW, TH), Image.LANCZOS)


MASCOT_STYLES = ("director_bot", "cyber_orb", "pixel_fox", "keycap_classic", "cyber_raccoon",
                 "cipher_drone", "wafer_bot", "mochi_bot", "kumo_bot")


_GLOW: Image.Image | None = None


def _spotlight() -> Image.Image:
    global _GLOW
    if _GLOW is None:
        w, h = 460, 380
        yy, xx = np.mgrid[0:h, 0:w].astype("float32")
        r = (((xx - w / 2) / (w * 0.42)) ** 2 + ((yy - h * 0.48) / (h * 0.42)) ** 2) ** 0.5
        a = (np.clip(1 - r, 0, 1) ** 2 * 52).astype("uint8")
        tile = Image.new("RGBA", (w, h), (120, 170, 255, 0))
        tile.putalpha(Image.fromarray(a, "L"))
        _GLOW = tile
    return _GLOW


def draw_spotlight(frame: Image.Image, cx: int, cy: int) -> None:
    g = _spotlight()
    frame.paste(g, (int(cx - g.width / 2), int(cy - g.height / 2)), g)


def mascot_tile(style: str, t: float, state: str, mouth: float = 0.0, head_dy: float = 0.0,
                blink_period: float = BLINK_PERIOD, pose: str = "") -> Image.Image:
    style = (style or "keycap_classic").lower()
    if style == "director_bot":
        return _director_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period)
    if style == "cyber_orb":
        return _orb_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period)
    if style == "pixel_fox":
        return _fox_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period)
    if style == "cyber_raccoon":
        return _raccoon_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period,
                             pose=pose)
    if style == "cipher_drone":
        return _drone_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period,
                           pose=pose)
    if style == "wafer_bot":
        return _wafer_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period,
                           pose=pose)
    if style == "mochi_bot":
        return _mochi_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period,
                           pose=pose)
    if style == "kumo_bot":
        return _kumo_tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period,
                          pose=pose)
    return _tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period)


def draw_mascot(frame: Image.Image, cx: int, feet_y: int, t: float, state: str = "idle",
                mouth: float = 0.0, scale: float = 1.0, tilt: float = 0.0,
                head_dy: float = 0.0, blink_period: float = BLINK_PERIOD,
                style: str = "keycap_classic", pose: str = "") -> None:
    tile = mascot_tile(style, t, state, mouth=mouth, head_dy=head_dy,
                       blink_period=blink_period, pose=pose)
    if abs(scale - 1.0) > 1e-3:
        tile = tile.resize((max(1, int(tile.width * scale)), max(1, int(tile.height * scale))),
                           Image.LANCZOS)
    if abs(tilt) > 0.05:
        tile = tile.rotate(tilt, resample=Image.BICUBIC, expand=False)
    x = int(cx - tile.width / 2)
    y = int(feet_y - tile.height)
    frame.paste(tile, (x, y), tile)


def draw_star_badge(frame: Image.Image, cx: int, cy: int, t: float, scale: float = 1.0,
                    color: tuple | None = None) -> None:
    size = 300
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    c = size / 2
    pulse = 1.0 + 0.04 * math.sin(t * 6)
    s = scale * pulse
    base = color or (64, 232, 140)
    for rr, aa in ((120, 16), (100, 26), (82, 40)):
        d.ellipse([c - rr * s, c - rr * s, c + rr * s, c + rr * s], fill=base + (aa,))
    pts = []
    for i in range(24):
        ang = -math.pi / 2 + i * math.pi / 12
        rr = 82 if i % 2 == 0 else 56
        pts.append((c + math.cos(ang) * rr * s, c + math.sin(ang) * rr * s))
    d.polygon(pts, fill=base + (255,))
    d.ellipse([c - 54 * s, c - 54 * s, c + 54 * s, c + 54 * s],
              fill=(16, 24, 34, 255), outline=(190, 255, 220, 220), width=3)
    d.line([c - 26 * s, c + 2 * s, c - 8 * s, c + 22 * s, c + 32 * s, c - 24 * s],
           fill=(230, 255, 240, 255), width=10, joint="curve")
    frame.paste(tile, (int(cx - c), int(cy - c)), tile)


def draw_check_badge(frame: Image.Image, cx: int, cy: int, t: float) -> None:
    size = 120
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    p = _spring(min(1.0, t / 0.35))
    r = 34 * p
    if r > 1:
        d.ellipse([size / 2 - r - 8, size / 2 - r - 8, size / 2 + r + 8, size / 2 + r + 8],
                  fill=(64, 220, 128, 45))
        d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], fill=(46, 190, 110, 255))
        d.line([size / 2 - r * 0.45, size / 2 + r * 0.02, size / 2 - r * 0.1, size / 2 + r * 0.36,
                size / 2 + r * 0.5, size / 2 - r * 0.34],
               fill=(255, 255, 255, 255), width=6, joint="curve")
    frame.paste(tile, (int(cx - size / 2), int(cy - size / 2)), tile)
