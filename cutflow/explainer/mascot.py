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


def draw_mascot(frame: Image.Image, cx: int, feet_y: int, t: float, state: str = "idle",
                mouth: float = 0.0, scale: float = 1.0, tilt: float = 0.0,
                head_dy: float = 0.0, blink_period: float = BLINK_PERIOD) -> None:
    tile = _tile(t, state, mouth=mouth, head_dy=head_dy, blink_period=blink_period)
    if abs(scale - 1.0) > 1e-3:
        tile = tile.resize((max(1, int(tile.width * scale)), max(1, int(tile.height * scale))),
                           Image.LANCZOS)
    if abs(tilt) > 0.05:
        tile = tile.rotate(tilt, resample=Image.BICUBIC, expand=False)
    x = int(cx - tile.width / 2)
    y = int(feet_y - tile.height)
    frame.paste(tile, (x, y), tile)


def draw_star_badge(frame: Image.Image, cx: int, cy: int, t: float, scale: float = 1.0) -> None:
    size = 300
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    c = size / 2
    pulse = 1.0 + 0.04 * math.sin(t * 6)
    s = scale * pulse
    for rr, aa in ((120, 16), (100, 26), (82, 40)):
        d.ellipse([c - rr * s, c - rr * s, c + rr * s, c + rr * s], fill=(64, 232, 140, aa))
    pts = []
    for i in range(24):
        ang = -math.pi / 2 + i * math.pi / 12
        rr = 82 if i % 2 == 0 else 56
        pts.append((c + math.cos(ang) * rr * s, c + math.sin(ang) * rr * s))
    d.polygon(pts, fill=(64, 220, 128, 255))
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
