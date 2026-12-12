"""Expressive pill/keycap mascot drawn with PIL (zero assets, supersampled)."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

TW, TH = 200, 240   # logical tile
SS = 2              # supersample factor

INK = (27, 32, 48, 255)
BODY_TOP = (255, 255, 255)
BODY_BOT = (198, 205, 224)
OUTLINE = (139, 146, 168, 255)
FOOT = (185, 192, 212, 255)
BLUSH = (255, 158, 178, 90)
SUN = (20, 24, 34, 255)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _spring(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c = 1.35
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def _blink(t: float) -> bool:
    period = 3.4
    p = t % period
    return 3.1 < p < 3.26 or (t % 7.3) < 0.12


def _tile(t: float, state: str) -> Image.Image:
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
    d.arc([52 * s, 36 * s + bounce, 148 * s, 196 * s + bounce], start=200, end=340, fill=(168, 176, 198, 90), width=2 * s)

    # blush
    d.ellipse([52 * s, 126 * s + bounce, 76 * s, 142 * s + bounce], fill=BLUSH)
    d.ellipse([124 * s, 126 * s + bounce, 148 * s, 142 * s + bounce], fill=BLUSH)

    eye_y = 104 * s + bounce
    blink = _blink(t)

    if state == "cool":
        # sunglasses
        for ex in (56, 102):
            d.rounded_rectangle([ex * s, 94 * s + bounce, (ex + 40) * s, 118 * s + bounce],
                                radius=7 * s, fill=SUN)
            d.line([(ex + 6) * s, 100 * s + bounce, (ex + 20) * s, 100 * s + bounce],
                   fill=(255, 255, 255, 120), width=2 * s)
        d.line([96 * s, 102 * s + bounce, 102 * s, 102 * s + bounce], fill=SUN, width=4 * s)
        d.line([56 * s, 100 * s + bounce, 44 * s, 96 * s + bounce], fill=SUN, width=3 * s)
        d.line([142 * s, 100 * s + bounce, 154 * s, 96 * s + bounce], fill=SUN, width=3 * s)
        # smirk
        d.arc([88 * s, 128 * s + bounce, 116 * s, 146 * s + bounce], start=20, end=140,
              fill=INK, width=3 * s)
    elif state == "panic":
        for ex in (78, 122):
            d.ellipse([(ex - 16) * s, eye_y - 16 * s, (ex + 16) * s, eye_y + 16 * s],
                      fill=(255, 255, 255, 255), outline=INK, width=2 * s)
            px = ex + math.sin(t * 22) * 5
            d.ellipse([(px - 4) * s, eye_y - 4 * s, (px + 4) * s, eye_y + 4 * s], fill=INK)
        # worried eyebrows
        d.line([62 * s, 78 * s + bounce, 86 * s, 84 * s + bounce], fill=INK, width=3 * s)
        d.line([114 * s, 84 * s + bounce, 138 * s, 78 * s + bounce], fill=INK, width=3 * s)
        # open mouth
        d.ellipse([90 * s, 130 * s + bounce, 110 * s, 152 * s + bounce], fill=(60, 30, 40, 255))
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
        d.arc([86 * s, 124 * s + bounce, 114 * s, 148 * s + bounce], start=20, end=160,
              fill=INK, width=4 * s)
        d.ellipse([92 * s, 134 * s + bounce, 108 * s, 144 * s + bounce], fill=(255, 120, 140, 200))
    else:
        for ex in (78, 122):
            if blink:
                d.line([(ex - 11) * s, eye_y, (ex + 11) * s, eye_y], fill=INK, width=3 * s)
                continue
            d.ellipse([(ex - 12) * s, eye_y - 14 * s, (ex + 12) * s, eye_y + 14 * s],
                      fill=(255, 255, 255, 255), outline=(210, 215, 230, 255), width=1 * s)
            look = math.sin(t * 0.9) * 2.5
            d.ellipse([(ex - 5 + look) * s, (eye_y - 5) * s, (ex + 5 + look) * s, (eye_y + 5) * s],
                      fill=INK)
            d.ellipse([(ex - 2 + look) * s, (eye_y - 4) * s, (ex + 1 + look) * s, (eye_y - 1) * s],
                      fill=(255, 255, 255, 220))
        d.arc([88 * s, 124 * s + bounce, 112 * s, 142 * s + bounce], start=10, end=170,
              fill=INK, width=3 * s)

    out = img.resize((TW, TH), Image.LANCZOS)
    if abs(squash) > 1e-4:
        out = out.resize((int(TW * (1 - squash)), int(TH * (1 + squash))), Image.LANCZOS)
    return out


def draw_mascot(frame: Image.Image, cx: int, feet_y: int, t: float, state: str = "idle") -> None:
    tile = _tile(t, state)
    x = int(cx - tile.width / 2)
    y = int(feet_y - tile.height)
    frame.paste(tile, (x, y), tile)


def _star_poly(cx, cy, outer, inner, points=12, rot=-math.pi / 2):
    pts = []
    for i in range(points * 2):
        ang = rot + i * math.pi / points
        r = outer if i % 2 == 0 else inner
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    return pts


def draw_star_badge(frame: Image.Image, cx: int, cy: int, t: float, scale: float = 1.0) -> None:
    size = 300
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    c = size / 2
    pulse = 1.0 + 0.04 * math.sin(t * 6)
    s = scale * pulse
    # glow
    for rr, aa in ((120, 16), (100, 26), (82, 40)):
        d.ellipse([c - rr * s, c - rr * s, c + rr * s, c + rr * s], fill=(64, 232, 140, aa))
    # star ring
    d.polygon(_star_poly(c, c, 78 * s, 58 * s), fill=(64, 220, 128, 255))
    d.ellipse([c - 54 * s, c - 54 * s, c + 54 * s, c + 54 * s],
              fill=(16, 24, 34, 255), outline=(190, 255, 220, 220), width=3)
    # check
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
