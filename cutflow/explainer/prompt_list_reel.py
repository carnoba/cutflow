"""
Fresh 9:16 prompt-list explainer reel (pure white canvas, 12 prompts + hook + outro).
No reuse of Freefall/Blender/Nexly/RSCode card templates.
"""
from __future__ import annotations

import asyncio
import json
import math
import random
import os
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from cutflow.utils import ffmpeg

W, H, FPS = 1080, 1920, 60
WHITE = (250, 251, 253)
INK = (17, 24, 39)
MUTED = (107, 114, 128)
GRID = (242, 244, 247, 255)  # faint dot grid on white

CHAPTERS = [
    {"name": "LOOK HUMAN", "accent": (37, 99, 235), "tint": (239, 246, 255)},
    {"name": "FEEL ALIVE", "accent": (234, 88, 12), "tint": (255, 247, 237)},
    {"name": "HANDLE ERRORS", "accent": (5, 150, 105), "tint": (236, 253, 245)},
    {"name": "STAY POLISHED", "accent": (124, 58, 237), "tint": (245, 243, 255)},
]
OUTRO_ACCENT = (217, 119, 6)
OUTRO_TINT = (255, 251, 235)

# (chapter_idx, idx_in_chapter 1-3, title, terminal_cmd, terminal_payoff, spoken)
PROMPTS = [
    (0, 1, "FIX TYPOGRAPHY", "> Fix my font hierarchy", "so it reads like a real product",
     "One: fix font hierarchy, so it reads like a real product."),
    (0, 2, "REAL COPY TONE", "> Rewrite cheesy AI copy", "so it sounds like a real human",
     "Two: rewrite cheesy AI copy, so it sounds like a real human."),
    (0, 3, "SPACING & GRID", "> Add generous spacing", "so nothing feels cramped",
     "Three: add generous spacing, so nothing feels cramped."),
    (1, 1, "LOADING SKELETONS", "> Add skeleton loaders", "so pages never feel frozen",
     "Four: add skeleton loaders, so pages never feel frozen."),
    (1, 2, "EMPTY STATES", "> Design friendly empty states", "so blank screens guide users",
     "Five: design friendly empty states, so blank screens guide users."),
    (1, 3, "MICRO-MOTION", "> Add subtle micro-animations", "so clicks feel smooth and real",
     "Six: add subtle micro-animations, so clicks feel smooth and real."),
    (2, 1, "SAFE DELETE CONFIRM", "> Add delete confirmations", "so users never wipe data",
     "Seven: add delete confirmations, so users never wipe data by mistake."),
    (2, 2, "CUSTOM 404 PAGE", "> Build a custom 404 page", "so lost users don't bounce",
     "Eight: build a custom 404 page, so lost users don't bounce."),
    (2, 3, "OFFLINE FALLBACK", "> Handle offline mode", "so bad Wi-Fi doesn't break it",
     "Nine: handle offline mode, so bad Wi-Fi doesn't break it."),
    (3, 1, "MOBILE BREAKPOINTS", "> Fix mobile layouts", "so phones never scroll sideways",
     "Ten: fix mobile layouts, so phones never scroll sideways."),
    (3, 2, "KEYBOARD SHORTCUTS", "> Add keyboard shortcuts", "so power users move faster",
     "Eleven: add keyboard shortcuts, so power users move faster."),
    (3, 3, "SHARE PREVIEW & ICON", "> Add favicon and share card", "so shared links look pro",
     "Twelve: add a favicon and share card, so shared links actually look pro."),
]

HOOK = {
    "title": "FIX \"AI-MADE\" UI",
    "top": "12 PROMPTS TO",
    "cmd": "> Stop making it look AI-made",
    "payoff": "12 quick fixes to save",
    "spoken": "Twelve quick prompts so your app stops looking AI-made.",
    "badge": "PART 1",
}
OUTRO = {
    "title": "SAVE THIS REEL",
    "cmd": "> Follow for Part 2",
    "payoff": "save this so you don't lose it",
    "spoken": "Save this for your next build, and follow for part two!",
}


def _font(size: int, bold: bool = False):
    cands = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
        "C:/Windows/Fonts/DejaVuSans-Bold.ttf" if bold else "C:/Windows/Fonts/DejaVuSans.ttf",
    ]
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _mono(size: int, bold: bool = False):
    cands = [
        "C:/Windows/Fonts/consolab.ttf" if bold else "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/courbd.ttf" if bold else "C:/Windows/Fonts/cour.ttf",
    ]
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    return _font(size, bold)


def F():
    return {
        "tiny": _font(22), "small": _font(26), "smallb": _font(26, True),
        "body": _font(30), "bodyb": _font(30, True), "mid": _font(36, True),
        "title": _font(62, True), "title2": _font(54, True), "big": _font(74, True),
        "mono": _mono(30), "monob": _mono(30, True), "monos": _mono(24),
        "pill": _font(24, True), "num": _font(30, True),
    }


def clamp01(x): return max(0.0, min(1.0, x))
def ease_out(t): t = clamp01(t); return 1 - (1 - t) * (1 - t)
def ease_back(t):
    t = clamp01(t); c1 = 1.70158; c3 = c1 + 1; return 1 + c3 * pow(t - 1, 3) + c1 * pow(t - 1, 2)
def lerp(a, b, t): return a + (b - a) * t


def rr(d, box, r, fill=None, outline=None, width=1):
    x0,y0,x1,y1 = box
    if x1 < x0: x0,x1 = x1,x0
    if y1 < y0: y0,y1 = y1,y0
    if x1-x0 < 1 or y1-y0 < 1: return
    d.rounded_rectangle([x0,y0,x1,y1], radius=r, fill=fill, outline=outline, width=width)


def shadow_box(img: Image.Image, box, r=24, fill=(255,255,255,255), outline=None, width=1, shadow=(0,0,0,28), off=(0,8), blur=8):
    x0,y0,x1,y1 = [int(v) for v in box]
    pad = 30
    layer = Image.new("RGBA", (x1-x0+pad*2, y1-y0+pad*2+30), (0,0,0,0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([pad+off[0], pad+off[1], pad+off[0]+(x1-x0), pad+off[1]+(y1-y0)], radius=r, fill=shadow)
    layer = layer.filter(__import__("PIL.ImageFilter", fromlist=["GaussianBlur"]).GaussianBlur(blur))
    img.alpha_composite(layer, (x0-pad, y0-pad))
    d = ImageDraw.Draw(img, "RGBA")
    rr(d, [x0,y0,x1,y1], r, fill=fill, outline=outline, width=width)
    return d


def text_center(d, text, y, font, fill, w=W):
    bb = d.textbbox((0,0), text, font=font)
    x = (w - (bb[2]-bb[0])) / 2
    d.text((x,y), text, font=font, fill=fill)
    return x


def dashed_hline(d, x0, x1, y, color, width=2, dash=16, gap=10):
    x = x0
    while x < x1:
        d.line([(x, y), (min(x1, x+dash), y)], fill=color, width=width)
        x += dash + gap


def make_canvas() -> Image.Image:
    img = Image.new("RGBA", (W,H), WHITE+(255,))
    d = ImageDraw.Draw(img, "RGBA")
    # faint dot grid (spec)
    for y in range(0, H, 44):
        for x in range(0, W, 44):
            d.rectangle([x, y, x+1, y+1], fill=GRID)
    dashed_hline(d, 70, W-70, 1295, (148,163,184,140), width=2, dash=16, gap=10)
    d.text((68, 78), "@carnoba_dev", font=_font(22, False), fill=(156,163,175,190))
    # flatten so RGBA draws don't become opaque-dark when alpha is dropped
    flat = Image.new("RGBA",(W,H),WHITE+(255,))
    flat.alpha_composite(img)
    return flat

def draw_progress(d, seg_idx: int, seg_prog: float, accent):
    # 4 segments total
    x0 = 68
    total_w = W - 136
    gap = 10
    seg_w = (total_w - gap*3) / 4
    for i in range(4):
        x = x0 + i*(seg_w+gap)
        rr(d, [x, 115, x+seg_w, 128], 7, fill=(229,231,235,255))
        fill = 0.0
        if i < seg_idx: fill = 1.0
        elif i == seg_idx: fill = clamp01(seg_prog)
        if fill > 0:
            rr(d, [x, 115, x+seg_w*fill, 128], 7, fill=accent+(255,))


def draw_chapter_row(d, fnt, chapter_name: str, idx_in_ch: int, accent):
    pill_text = chapter_name
    bb = d.textbbox((0,0), pill_text, font=fnt["pill"])
    pw = bb[2]-bb[0] + 34
    rr(d, [68, 142, 68+pw, 180], 19, fill=accent+(255,))
    d.text((85, 148), pill_text, font=fnt["pill"], fill=(255,255,255,255))
    counter = f"{idx_in_ch} of 3"
    bb2 = d.textbbox((0,0), counter, font=fnt["mid"])
    d.text((W-68-(bb2[2]-bb2[0]), 142), counter, font=fnt["mid"], fill=INK+(255,))


def draw_title(d, fnt, top_line: str | None, title: str, accent):
    y = 200
    if top_line:
        text_center(d, top_line, 196, fnt["title2"], INK+(255,))
        y = 258
    text_center(d, title, y, fnt["title"], INK+(255,))
    bb = d.textbbox((0,0), title, font=fnt["title"])
    tw = bb[2]-bb[0]
    x = (W-tw)/2
    uy = y + (bb[3]-bb[1]) + 10
    rr(d, [x, uy, x+min(tw, 420), uy+6], 3, fill=accent+(255,))


def draw_terminal(img: Image.Image, fnt, cmd: str, payoff: str, accent, local_t: float):
    x0,y0,x1,y1 = 68, 1345, W-68, 1545
    d = shadow_box(img, [x0,y0,x1,y1], r=24, fill=(17,24,39,255), outline=accent+(255,), width=4, shadow=(0,0,0,25), off=(0,4), blur=6)
    full = cmd
    chars = max(0, int(local_t / 0.035))
    shown = full[:chars]
    cursor_on = int(local_t * 8) % 2 == 0
    d.text((x0+28, y0+34), shown, font=fnt["monob"], fill=(255,255,255,255))
    if cursor_on and chars <= len(full)+2:
        bb = d.textbbox((0,0), shown, font=fnt["monob"])
        cx = x0+28 + (bb[2]-bb[0])
        d.rectangle([cx+2, y0+36, cx+14, y0+72], fill=accent+(255,))
    p_alpha = int(255 * clamp01((local_t - 0.6) / 0.25))
    p_col = tuple(min(255, int(c*0.7 + 255*0.3)) for c in accent)
    d.text((x0+28, y0+102), payoff, font=fnt["mono"], fill=p_col+(p_alpha,))


def draw_mascot(img: Image.Image, fnt, t: float, mood: str = "happy"):
    cx, cy = 150, 1245
    bob = math.sin(t*3.2) * 5
    cy += bob
    d = ImageDraw.Draw(img, "RGBA")
    # contact shadow
    d.ellipse([cx-44, 1288, cx+44, 1308], fill=(17,24,39,35))
    # legs
    d.line([(cx-14, cy+46), (cx-14, 1288)], fill=(17,24,39,255), width=5)
    d.line([(cx+14, cy+46), (cx+14, 1288)], fill=(17,24,39,255), width=5)
    rr(d, [cx-52, cy-48, cx+52, cy+52], 20, fill=(255,255,255,255), outline=(17,24,39,255), width=4)
    rr(d, [cx-38, cy-28, cx+38, cy+18], 12, fill=(243,244,246,255), outline=(17,24,39,255), width=2)
    # eyes
    if mood == "surprised":
        for ex in (-16, 16):
            d.ellipse([cx+ex-8, cy-16, cx+ex+8, cy], fill=(255,255,255,255), outline=(17,24,39,255), width=2)
            d.ellipse([cx+ex-3, cy-10, cx+ex+3, cy-4], fill=(17,24,39,255))
    elif mood == "proud":
        d.arc([cx-26, cy-18, cx-8, cy+2], 200, 340, fill=(17,24,39,255), width=3)
        d.arc([cx+8, cy-18, cx+26, cy+2], 200, 340, fill=(17,24,39,255), width=3)
    else:
        for ex in (-16, 16):
            d.ellipse([cx+ex-6, cy-14, cx+ex+6, cy-2], fill=(17,24,39,255))
            d.ellipse([cx+ex-3, cy-12, cx+ex+1, cy-8], fill=(255,255,255,255))
    # mouth
    if mood == "surprised":
        d.ellipse([cx-6, cy+4, cx+6, cy+14], outline=(17,24,39,255), width=2)
    else:
        d.arc([cx-10, cy-2, cx+10, cy+14], 20, 160, fill=(17,24,39,255), width=2)
    # antenna
    d.line([(cx, cy-48), (cx, cy-72)], fill=(17,24,39,255), width=3)
    d.ellipse([cx-6, cy-80, cx+6, cy-68], fill=(251,191,36,255), outline=(17,24,39,255), width=2)
    # arms
    arm_wave = math.sin(t*3.2) * 10
    d.line([(cx-52, cy+5), (cx-78, cy-10+arm_wave)], fill=(17,24,39,255), width=4)
    d.line([(cx+52, cy+5), (cx+78, cy-10-arm_wave*0.3)], fill=(17,24,39,255), width=4)


# ---------- scene metaphors ----------

def scene_hook(img, d, fnt, local, accent):
    # bland purple AI card cracked, clean checklist bursts through
    cx, cy = W//2, 760
    # bland card
    shadow_box(img, [cx-260, cy-220, cx+260, cy+220], r=28, fill=(237,233,254,255), outline=(196,181,253,255), width=3)
    d = ImageDraw.Draw(img, "RGBA")
    # generic lines
    for i in range(5):
        yy = cy-140 + i*60
        rr(d, [cx-180, yy, cx+180, yy+22], 8, fill=(216,180,254,255))
    d.text((cx-90, cy-20), "AI UI", font=fnt["big"], fill=(147,51,234,255))
    # crack
    p = ease_out(local/0.8)
    if p > 0.2:
        d.line([(cx-20, cy-230), (cx+10, cy-40), (cx-10, cy+40), (cx+30, cy+240)], fill=(255,255,255,255), width=10)
        d.line([(cx-20, cy-230), (cx+10, cy-40), (cx-10, cy+40), (cx+30, cy+240)], fill=(17,24,39,255), width=3)
    # clean card bursting in
    s = ease_back(clamp01((local-0.5)/0.6))
    if s > 0.01:
        bw, bh = 240*s, 280*s
        bx, by = cx+120 - bw/2, cy-60 - bh/2
        shadow_box(img, [bx,by,bx+bw,by+bh], r=22, fill=(255,255,255,255), outline=(37,99,235,255), width=4)
        d = ImageDraw.Draw(img, "RGBA")
        # checklist
        for i in range(4):
            yy = by + 45 + i*52*s
            rr(d, [bx+30, yy, bx+56, yy+26], 6, outline=(37,99,235,255), width=2)
            # check
            d.line([(bx+35, yy+13), (bx+41, yy+20), (bx+52, yy+6)], fill=(37,99,235,255), width=3)
            rr(d, [bx+68, yy+4, bx+bw-30, yy+18], 5, fill=(229,231,235,255))
        # sparkle
        for ang in [0,60,120,180,240,300]:
            a = math.radians(ang + local*40)
            r1,r2 = 18*s, 8*s
            sx, sy = bx+bw-10, by+10
            d.line([(sx+math.cos(a)*r2, sy+math.sin(a)*r2),(sx+math.cos(a)*r1, sy+math.sin(a)*r1)], fill=(251,191,36,255), width=3)


def scene_typography(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    p = ease_out(clamp01((local-0.3)/0.8))
    shadow_box(img, [cx-300, cy-260, cx+300, cy+260], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # before: 5 identical grey lines
    if p < 0.5:
        for i in range(5):
            yy = cy-150 + i*62
            rr(d, [cx-220, yy, cx+220, yy+24], 6, fill=(209,213,219,255))
    # after: hierarchy
    a = clamp01((p-0.2)/0.6)
    if a > 0:
        # H1
        d.text((cx-220, cy-170), "H1 Headline", font=fnt["big"], fill=INK+(int(255*a),))
        rr(d, [cx-220, cy-85, cx+40, cy-52], 6, fill=(107,114,128,int(200*a)))
        # body lines
        for i in range(2):
            rr(d, [cx-220, cy+10+i*42, cx+180-i*30, cy+30+i*42], 6, fill=(209,213,219,int(220*a)))
        # accent pill
        rr(d, [cx+140, cy-170, cx+230, cy-126], 18, fill=accent+(int(255*a),))
        d.text((cx+165, cy-164), "PRO", font=fnt["smallb"], fill=(255,255,255,int(255*a)))
        # label
        d.text((cx-220, cy+150), "Clear hierarchy", font=fnt["bodyb"], fill=accent+(int(220*a),))


def scene_copy(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    # cheesy bubbles pop away then clean button appears
    bubbles = [("Supercharge!", cx-180, cy-160, (253,230,138,255)), ("Unleash!", cx+160, cy-60, (252,165,165,255)), ("Synergy!", cx-120, cy+120, (196,181,253,255))]
    for i,(txt,bx,by,col) in enumerate(bubbles):
        t0 = 0.15 + i*0.18
        p = clamp01((local-t0)/0.25)
        scale = 1.0 - ease_out(p)
        if scale > 0.05:
            bw = 170*scale; bh=64*scale
            rr(d, [bx-bw/2, by-bh/2, bx+bw/2, by+bh/2], 32, fill=col, outline=(234,179,8,255), width=2)
            if scale > 0.5:
                bb = d.textbbox((0,0), txt, font=fnt["bodyb"])
                d.text((bx-(bb[2]-bb[0])/2, by-14), txt, font=fnt["bodyb"], fill=(120,53,15,255))
        elif p > 0.3 and p < 0.7:
            # pop lines
            for ang in range(0,360,60):
                a=math.radians(ang)
                r1=20+p*30; r2=r1+18
                d.line([(bx+math.cos(a)*r1, by+math.sin(a)*r1),(bx+math.cos(a)*r2, by+math.sin(a)*r2)], fill=accent+(180,), width=3)
    # clean button
    bp = ease_back(clamp01((local-1.1)/0.5))
    if bp > 0.01:
        bw,bh = 320*bp, 86*bp
        shadow_box(img, [cx-bw/2, cy-30-bh/2, cx+bw/2, cy-30+bh/2], r=18, fill=accent+(255,), outline=None)
        d = ImageDraw.Draw(img, "RGBA")
        if bp > 0.6:
            txt="Start free trial"
            bb=d.textbbox((0,0),txt,font=fnt["mid"])
            d.text((cx-(bb[2]-bb[0])/2, cy-46), txt, font=fnt["mid"], fill=(255,255,255,255))
            d.text((cx-90, cy+90), "Clear. Human. Real.", font=fnt["bodyb"], fill=INK+(220,))


def scene_spacing(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    p = ease_out(clamp01((local-0.25)/0.9))
    shadow_box(img, [cx-320, cy-260, cx+320, cy+260], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # cramped -> spaced 2x2 boxes
    cramped = [(-80,-80,80,0), (-80,10,80,90), (10,-80,170,0), (10,10,170,90)]
    spaced  = [(-240,-190,-10,-10), (-240,30,-10,210), (10,-190,240,-10), (10,30,240,210)]
    for i,(cbox,sbox) in enumerate(zip(cramped,spaced)):
        b = [lerp(cbox[j]+cx, sbox[j]+cx if j%2==0 else sbox[j]+cy, p) for j in range(4)] # wrong mix
    # simpler: draw 4 boxes manually
    boxes_c = [(cx-110,cy-110,cx-5,cy-5),(cx+5,cy-110,cx+110,cy-5),(cx-110,cy+5,cx-5,cy+110),(cx+5,cy+5,cx+110,cy+110)]
    boxes_s = [(cx-250,cy-190,cx-20,cy-10),(cx+20,cy-190,cx+250,cy-10),(cx-250,cy+30,cx-20,cy+210),(cx+20,cy+30,cx+250,cy+210)]
    cols = [(219,234,254,255),(254,243,199,255),(220,252,231,255),(243,232,255,255)]
    for i,(bc,bs) in enumerate(zip(boxes_c,boxes_s)):
        box = [lerp(bc[k], bs[k], p) for k in range(4)]
        rr(d, box, 14, fill=cols[i], outline=accent+(200,), width=2)
        # inner line
        rr(d, [box[0]+18, box[1]+20, box[2]-18, box[1]+38], 6, fill=(203,213,225,255))
    # grid lines when spaced
    if p > 0.5:
        a = int(160*clamp01((p-0.5)/0.4))
        for gx in [cx-250,cx-20,cx+20,cx+250]:
            d.line([(gx, cy-210),(gx, cy+230)], fill=accent+(a,), width=1)
        for gy in [cy-190,cy-10,cy+30,cy+210]:
            d.line([(cx-270, gy),(cx+270, gy)], fill=accent+(a,), width=1)
        # 24px badge
        badge_a = int(255*clamp01((p-0.7)/0.3))
        rr(d, [cx-28, cy-12, cx+28, cy+18], 10, fill=accent+(badge_a,))
        d.text((cx-18, cy-9), "24", font=fnt["smallb"], fill=(255,255,255,badge_a))
    # red squeeze arrows when cramped
    if p < 0.4:
        a = int(220*(1-p/0.4))
        d.line([(cx-5, cy-130),(cx+5, cy-130)], fill=(239,68,68,a), width=3)
        d.polygon([(cx-12,cy-130),(cx-2,cy-138),(cx-2,cy-122)], fill=(239,68,68,a))
        d.polygon([(cx+12,cy-130),(cx+2,cy-138),(cx+2,cy-122)], fill=(239,68,68,a))


def scene_skeletons(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    shadow_box(img, [cx-260, cy-340, cx+260, cy+340], r=36, fill=(255,255,255,255), outline=(229,231,235,255), width=3)
    d = ImageDraw.Draw(img, "RGBA")
    # phone notch
    rr(d, [cx-60, cy-340, cx+60, cy-315], 12, fill=(229,231,235,255))
    p = clamp01((local-0.6)/0.9)
    if p < 0.35:
        # spinner
        ang = local * 360
        for i in range(8):
            a = math.radians(ang + i*45)
            alpha = 60 + i*24
            x1,y1 = cx+math.cos(a)*30, cy-40+math.sin(a)*30
            x2,y2 = cx+math.cos(a)*56, cy-40+math.sin(a)*56
            d.line([(x1,y1),(x2,y2)], fill=accent+(alpha,), width=6)
        d.text((cx-70, cy+60), "Loading...", font=fnt["bodyb"], fill=(156,163,175,255))
    else:
        # skeleton then content
        shimmer = (math.sin(local*6)+1)/2
        s = clamp01((p-0.35)/0.25)
        # skeleton bars
        for i,(yy,hh,ww) in enumerate([(cy-220,110,420),(cy-80,22,320),(cy-44,22,260),(cy+10,90,420),(cy+130,90,420)]):
            col = (229,231,235,255)
            if s < 1:
                # shimmer
                x = cx-ww/2
                rr(d, [x,yy,x+ww,yy+hh], 10, fill=col)
                sx = x + shimmer*(ww-80)
                rr(d, [sx,yy,min(x+ww,sx+80),yy+hh], 10, fill=(243,244,246,255))
        if s > 0.2:
            a = int(255*clamp01((s-0.2)/0.5))
            # morph to content
            rr(d, [cx-210, cy-220, cx+210, cy-110], 14, fill=(219,234,254,a), outline=accent+(a,), width=2)
            rr(d, [cx-190, cy-200, cx-90, cy-130], 10, fill=(147,197,253,a))
            rr(d, [cx-70, cy-190, cx+150, cy-170], 6, fill=(96,165,250,a))
            rr(d, [cx-70, cy-158, cx+100, cy-142], 6, fill=(191,219,254,a))
            rr(d, [cx-210, cy+10, cx+210, cy+100], 14, fill=(254,243,199,a), outline=(245,158,11,a), width=2)
            rr(d, [cx-210, cy+130, cx+210, cy+220], 14, fill=(220,252,231,a), outline=(34,197,94,a), width=2)


def scene_empty(img, d, fnt, local, accent):
    cx, cy = W//2, 770
    p = clamp01((local-0.5)/0.7)
    shadow_box(img, [cx-300, cy-260, cx+300, cy+260], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    if p < 0.3:
        # sad blank
        d.text((cx-70, cy-60), "No items.", font=fnt["mid"], fill=(156,163,175,255))
        d.line([(cx-30,cy+40),(cx-10,cy+30)], fill=(156,163,175,255), width=3)
        d.line([(cx+10,cy+30),(cx+30,cy+40)], fill=(156,163,175,255), width=3)
        d.arc([cx-25, cy+60, cx+25, cy+100], 200, 340, fill=(156,163,175,255), width=3)
    else:
        s = ease_back(clamp01((p-0.3)/0.5))
        # open box icon
        by = cy-100
        d.line([(cx-70,by),(cx-40,by-50),(cx+40,by-50),(cx+70,by)], fill=INK+(255,), width=3)
        rr(d, [cx-70, by, cx+70, by+80], 8, fill=(255,247,237,255), outline=INK+(255,), width=3)
        d.line([(cx,by-50),(cx,by+80)], fill=INK+(255,), width=2)
        # sparkles
        for sx,sy in [(cx-100,by-60),(cx+100,by-40),(cx,by-90)]:
            d.line([(sx-8,sy),(sx+8,sy)], fill=accent+(200,), width=2)
            d.line([(sx,sy-8),(sx,sy+8)], fill=accent+(200,), width=2)
        d.text((cx-72, cy+20), "Nothing yet", font=fnt["mid"], fill=INK+(255,))
        # CTA button
        bw,bh = 240*s, 68*s
        shadow_box(img, [cx-bw/2, cy+110-bh/2, cx+bw/2, cy+110+bh/2], r=16, fill=accent+(255,))
        d = ImageDraw.Draw(img, "RGBA")
        if s > 0.6:
            txt = "+ Create first"
            bb=d.textbbox((0,0),txt,font=fnt["bodyb"])
            d.text((cx-(bb[2]-bb[0])/2, cy+94), txt, font=fnt["bodyb"], fill=(255,255,255,255))


def scene_micro_motion(img, d, fnt, local, accent):
    cx, cy = W//2, 780
    shadow_box(img, [cx-320, cy-240, cx+320, cy+240], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # button
    pressed = 0.8 < local < 1.2
    pop = ease_out(clamp01((local-1.0)/0.3)) - ease_out(clamp01((local-1.4)/0.4))
    by = cy - 20 - pop*12
    bw,bh = 240, 80
    shadow_box(img, [cx-bw/2, by-bh/2 + (6 if pressed else 0), cx+bw/2, by+bh/2 + (6 if pressed else 0)], r=18,
               fill=accent+(255,), shadow=(0,0,0,20), off=(0,4 if pressed else 8))
    d = ImageDraw.Draw(img, "RGBA")
    txt="Click"
    bb=d.textbbox((0,0),txt,font=fnt["mid"])
    d.text((cx-(bb[2]-bb[0])/2, by-18 + (6 if pressed else 0)), txt, font=fnt["mid"], fill=(255,255,255,255))
    # cursor
    cur_t = clamp01((local-0.2)/0.6)
    cux = lerp(cx+180, cx+30, ease_out(cur_t))
    cuy = lerp(cy-160, by-10, ease_out(cur_t))
    cursor = [(cux,cuy),(cux,cuy+34),(cux+10,cuy+26),(cux+16,cuy+38),(cux+22,cuy+36),(cux+15,cuy+24),(cux+28,cuy+24)]
    d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
    # ripple/check on click
    if local > 0.9:
        rp = clamp01((local-0.9)/0.6)
        r = 30 + rp*90
        d.ellipse([cx-r, by-r, cx+r, by+r], outline=accent+(int(180*(1-rp)),), width=3)
    if local > 1.2:
        a = int(255*clamp01((local-1.2)/0.2))
        # checkmark
        d.line([(cx+150, cy-120),(cx+165, cy-100),(cx+200, cy-145)], fill=(5,150,105,a), width=5)
    # label
    d.text((cx-150, cy+150), "Press -> ripple -> bounce", font=fnt["bodyb"], fill=(107,114,128,220))
print('ok')


def scene_delete_confirm(img, d, fnt, local, accent):
    cx, cy = W//2, 780
    shadow_box(img, [cx-320, cy-260, cx+320, cy+260], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # big delete button
    rr(d, [cx-170, cy-150, cx+170, cy-70], 16, fill=(254,226,226,255), outline=(239,68,68,255), width=3)
    d.text((cx-95, cy-128), "DELETE ALL", font=fnt["mid"], fill=(220,38,38,255))
    # cursor moving toward it
    p = clamp01((local-0.1)/0.8)
    cux = lerp(cx+220, cx+20, ease_out(p))
    cuy = lerp(cy+180, cy-90, ease_out(p))
    # modal appears
    mp = ease_back(clamp01((local-0.9)/0.4))
    if mp > 0.01:
        mw,mh = 420*mp, 260*mp
        shadow_box(img, [cx-mw/2, cy-10-mh/2, cx+mw/2, cy-10+mh/2], r=22, fill=(255,255,255,255), outline=accent+(255,), width=3, shadow=(0,0,0,40))
        d = ImageDraw.Draw(img, "RGBA")
        if mp > 0.7:
            # shield icon
            sx,sy = cx, cy-90
            d.polygon([(sx,sy-28),(sx+28,sy-14),(sx+28,sy+10),(sx,sy+34),(sx-28,sy+10),(sx-28,sy-14)], outline=accent+(255,), fill=(236,253,245,255))
            d.line([(sx-10,sy+2),(sx-2,sy+12),(sx+14,sy-10)], fill=accent+(255,), width=4)
            t="Are you sure?"
            bb=d.textbbox((0,0),t,font=fnt["bodyb"])
            d.text((cx-(bb[2]-bb[0])/2, cy-20), t, font=fnt["bodyb"], fill=INK+(255,))
            # buttons
            rr(d, [cx-160, cy+50, cx-20, cy+96], 12, fill=(243,244,246,255), outline=(209,213,219,255), width=2)
            rr(d, [cx+20, cy+50, cx+160, cy+96], 12, fill=(254,226,226,255), outline=(239,68,68,255), width=2)
            d.text((cx-122, cy+60), "Cancel", font=fnt["bodyb"], fill=INK+(255,))
            d.text((cx+60, cy+60), "Delete", font=fnt["bodyb"], fill=(220,38,38,255,))
    # draw cursor on top
    cursor = [(cux,cuy),(cux,cuy+34),(cux+10,cuy+26),(cux+16,cuy+38),(cux+22,cuy+36),(cux+15,cuy+24),(cux+28,cuy+24)]
    d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))


def scene_404(img, d, fnt, local, accent):
    cx, cy = W//2, 770
    p = clamp01((local-0.4)/0.8)
    # ugly 404 page tears away
    if p < 0.6:
        offset = p*120
        shadow_box(img, [cx-300-offset*0.2, cy-240, cx+300-offset*0.2, cy+240], r=10, fill=(243,244,246,255), outline=(209,213,219,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        d.text((cx-110-offset*0.2, cy-120), "404", font=_font(100, True), fill=(107,114,128,255))
        d.text((cx-120-offset*0.2, cy+10), "Not Found", font=fnt["mid"], fill=(107,114,128,255))
        # tear line
        if p > 0.1:
            tx = cx + 200 - p*500
            d.line([(tx, cy-260),(tx+40, cy-100),(tx-20, cy+60),(tx+30, cy+260)], fill=(255,255,255,255), width=12)
            d.line([(tx, cy-260),(tx+40, cy-100),(tx-20, cy+60),(tx+30, cy+260)], fill=(239,68,68,180), width=2)
    # nice page revealed
    np = ease_back(clamp01((p-0.3)/0.5))
    if np > 0.01:
        shadow_box(img, [cx-280, cy-220, cx+280, cy+260], r=28, fill=(255,255,255,255), outline=accent+(255,), width=3)
        d = ImageDraw.Draw(img, "RGBA")
        # compass/map icon
        d.ellipse([cx-44, cy-150, cx+44, cy-62], outline=accent+(255,), width=3)
        d.ellipse([cx-6, cy-112, cx+6, cy-100], fill=accent+(255,))
        d.polygon([(cx,cy-170),(cx+14,cy-140),(cx,cy-130),(cx-14,cy-140)], fill=(239,68,68,255))
        d.line([(cx,cy-130),(cx,cy-150)], fill=accent+(255,), width=2)
        d.text((cx-110, cy-30), "Page not found", font=fnt["mid"], fill=INK+(255,))
        t2="Let's get you back on track."
        bb=d.textbbox((0,0),t2,font=fnt["small"])
        d.text((cx-(bb[2]-bb[0])/2, cy+18), t2, font=fnt["small"], fill=(107,114,128,255))
        rr(d, [cx-110, cy+80, cx+110, cy+136], 16, fill=accent+(255,))
        t3="Back home"
        bb=d.textbbox((0,0),t3,font=fnt["bodyb"])
        d.text((cx-(bb[2]-bb[0])/2, cy+94), t3, font=fnt["bodyb"], fill=(255,255,255,255))


def scene_offline(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    shadow_box(img, [cx-300, cy-260, cx+300, cy+260], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # wifi icon
    wx, wy = cx, cy-120
    for r,alpha in [(60,200),(42,200),(24,200)]:
        d.arc([wx-r, wy-r, wx+r, wy+r], 225, 315, fill=(156,163,175,alpha) if local < 0.7 else (239,68,68,alpha), width=4)
    d.ellipse([wx-6, wy-2, wx+6, wy+10], fill=(156,163,175,255) if local < 0.7 else (239,68,68,255))
    if local > 0.7:
        d.line([(wx-60, wy-60),(wx+60, wy+20)], fill=(239,68,68,255), width=5)
    # content stays intact
    for i,yy in enumerate([cy-20, cy+30, cy+80, cy+130]):
        rr(d, [cx-200, yy, cx+200- i*20, yy+26], 8, fill=(229,231,235,255))
    # slide down pill
    p = ease_out(clamp01((local-0.9)/0.4))
    if p > 0:
        py = lerp(cy-330, cy-250, p)
        rr(d, [cx-210, py, cx+210, py+56], 28, fill=(254,242,242,255), outline=(239,68,68,255), width=2)
        # wifi small
        d.arc([cx-190, py+14, cx-160, py+44], 225, 315, fill=(239,68,68,255), width=2)
        d.line([(cx-190, py+14),(cx-160, py+44)], fill=(239,68,68,255), width=2)
        d.text((cx-145, py+14), "No internet - Retrying", font=fnt["smallb"], fill=(185,28,28,255))
        # pulsing dots
        for i in range(3):
            a = int(120 + 135*((math.sin(local*6 - i*0.8)+1)/2))
            d.ellipse([cx+140+i*18, py+24, cx+150+i*18, py+34], fill=accent+(a,))


def scene_mobile(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    p = ease_out(clamp01((local-0.3)/0.9))
    # wide desktop shrinks to mobile
    dw = lerp(560, 240, p)
    dh = lerp(260, 420, p)
    shadow_box(img, [cx-dw/2, cy-dh/2, cx+dw/2, cy+dh/2], r=24, fill=(255,255,255,255), outline=INK+(255,), width=3)
    d = ImageDraw.Draw(img, "RGBA")
    # screen content
    if p < 0.5:
        # horizontal overflow
        rr(d, [cx-dw/2+20, cy-dh/2+20, cx+dw/2+120, cy-dh/2+70], 10, fill=(219,234,254,255))
        rr(d, [cx-dw/2+20, cy-dh/2+90, cx+dw/2+80, cy-dh/2+140], 10, fill=(254,243,199,255))
        # overflow red indicator
        d.text((cx+dw/2-10, cy-20), "->", font=fnt["mid"], fill=(239,68,68,220))
    else:
        # stacked mobile
        pad = 20
        iw = dw - pad*2
        rr(d, [cx-iw/2, cy-dh/2+30, cx+iw/2, cy-dh/2+90], 10, fill=(219,234,254,255))
        rr(d, [cx-iw/2, cy-dh/2+105, cx+iw/2, cy-dh/2+165], 10, fill=(254,243,199,255))
        rr(d, [cx-iw/2, cy-dh/2+180, cx+iw/2, cy-dh/2+240], 10, fill=(220,252,231,255))
        rr(d, [cx-iw/2, cy-dh/2+255, cx+iw/2, cy-dh/2+315], 10, fill=(243,232,255,255))
    # pinch arrows
    if p < 0.8:
        a = int(220*(1-p))
        ax1, ax2 = cx-dw/2-40, cx+dw/2+40
        d.line([(ax1, cy),(ax1+40, cy)], fill=accent+(a,), width=4)
        d.line([(ax2, cy),(ax2-40, cy)], fill=accent+(a,), width=4)
        d.polygon([(ax1+35,cy-8),(ax1+45,cy),(ax1+35,cy+8)], fill=accent+(a,))
        d.polygon([(ax2-35,cy-8),(ax2-45,cy),(ax2-35,cy+8)], fill=accent+(a,))
    # phone notch when mobile
    if p > 0.7:
        rr(d, [cx-30, cy-dh/2+6, cx+30, cy-dh/2+18], 6, fill=(229,231,235,255))
print('ok')


def scene_shortcuts(img, d, fnt, local, accent):
    cx, cy = W//2, 780
    shadow_box(img, [cx-340, cy-260, cx+340, cy+260], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # sluggish mouse path
    p = clamp01((local-0.2)/0.7)
    path = [(cx-220,cy-120),(cx-120,cy-180),(cx-40,cy-60),(cx+80,cy-160),(cx+160,cy-40)]
    if p < 0.8:
        # dotted path
        for i in range(len(path)-1):
            x1,y1=path[i]; x2,y2=path[i+1]
            steps=20
            for s in range(steps):
                t0=s/steps; t1=(s+0.5)/steps
                if t0 > p: break
                xa,ya = lerp(x1,x2,t0), lerp(y1,y2,t0)
                xb,yb = lerp(x1,x2,min(p,t1)), lerp(y1,y2,min(p,t1))
                d.line([(xa,ya),(xb,yb)], fill=(156,163,175,160), width=2)
        # mouse cursor at end of path
        idx = min(len(path)-2, int(p*(len(path)-1)))
        tlocal = (p*(len(path)-1)) - idx
        mx = lerp(path[idx][0], path[idx+1][0], clamp01(tlocal))
        my = lerp(path[idx][1], path[idx+1][1], clamp01(tlocal))
        cursor=[(mx,my),(mx,my+28),(mx+8,my+22),(mx+14,my+32),(mx+18,my+30),(mx+12,my+20),(mx+22,my+20)]
        d.polygon(cursor, fill=(156,163,175,220), outline=(255,255,255,255))
    # keycaps slam
    kp = ease_back(clamp01((local-1.0)/0.35))
    if kp > 0.01:
        for kx, label in [(cx-90, "Ctrl"), (cx+30, "K")]:
            ky = lerp(cy-40, cy+30, kp)
            shadow_box(img, [kx, ky, kx+80, ky+74], r=14, fill=(255,255,255,255), outline=INK+(255,), width=3, off=(0,6))
            d = ImageDraw.Draw(img, "RGBA")
            bb=d.textbbox((0,0),label,font=fnt["bodyb"])
            d.text((kx+40-(bb[2]-bb[0])/2, ky+20), label, font=fnt["bodyb"], fill=INK+(255,))
        # plus sign
        if kp > 0.8:
            d.text((cx-2, cy+46), "+", font=fnt["mid"], fill=(107,114,128,255))
    # search bar opens
    sp = ease_back(clamp01((local-1.4)/0.4))
    if sp > 0.01:
        sw, sh = 420*sp, 64*sp
        shadow_box(img, [cx-sw/2, cy+140-sh/2, cx+sw/2, cy+140+sh/2], r=16, fill=(255,255,255,255), outline=accent+(255,), width=3)
        d = ImageDraw.Draw(img, "RGBA")
        if sp > 0.7:
            d.text((cx-sw/2+20, cy+124), "Jump to...", font=fnt["body"], fill=(156,163,175,255))


def scene_share_preview(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    p = clamp01((local-0.4)/0.8)
    # before: ugly bare url
    if p < 0.4:
        shadow_box(img, [cx-340, cy-120, cx+340, cy-40], r=10, fill=(255,255,255,255), outline=(209,213,219,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        # blank globe
        d.ellipse([cx-320, cy-100, cx-280, cy-60], outline=(156,163,175,255), width=2)
        d.line([(cx-300,cy-100),(cx-300,cy-60)], fill=(156,163,175,255), width=1)
        d.line([(cx-320,cy-80),(cx-280,cy-80)], fill=(156,163,175,255), width=1)
        d.text((cx-260, cy-96), "https://myapp.com/page?id=123", font=fnt["small"], fill=(107,114,128,255))
    # after: favicon + social card
    sp = ease_back(clamp01((p-0.2)/0.5))
    if sp > 0.01:
        # browser tab
        shadow_box(img, [cx-260, cy-260, cx+260, cy-190], r=12, fill=(249,250,251,255), outline=(229,231,235,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        # favicon
        rr(d, [cx-240, cy-242, cx-208, cy-210], 6, fill=accent+(255,))
        d.text((cx-232, cy-240), "A", font=fnt["smallb"], fill=(255,255,255,255))
        d.text((cx-196, cy-240), "My App", font=fnt["smallb"], fill=INK+(255,))
        # social preview card
        shadow_box(img, [cx-280, cy-150, cx+280, cy+220], r=20, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        # thumbnail
        rr(d, [cx-280, cy-150, cx+280, cy+20], 20, fill=(219,234,254,255))
        rr(d, [cx-280, cy-10, cx+280, cy+20], 0, fill=(219,234,254,255))
        # mini art in thumb
        d.ellipse([cx-40, cy-100, cx+40, cy-20], fill=(147,197,253,255))
        rr(d, [cx-120, cy-70, cx-60, cy-40], 8, fill=(96,165,250,255))
        # title/domain
        d.text((cx-240, cy+40), "My App - Build faster", font=fnt["bodyb"], fill=INK+(255,))
        d.text((cx-240, cy+86), "myapp.com", font=fnt["small"], fill=(107,114,128,255))
        # share icon
        rr(d, [cx+200, cy+120, cx+250, cy+170], 12, fill=(243,244,246,255), outline=(209,213,219,255), width=2)
        d.line([(cx+225,cy+155),(cx+225,cy+130)], fill=accent+(255,), width=2)
        d.line([(cx+215,cy+140),(cx+225,cy+130),(cx+235,cy+140)], fill=accent+(255,), width=2)
        d.line([(cx+212,cy+150),(cx+212,cy+160),(cx+238,cy+160),(cx+238,cy+150)], fill=accent+(255,), width=2)


def scene_outro(img, d, fnt, local, accent):
    cx, cy = W//2, 720
    # confetti
    rng = random.Random(42)
    cols = [(37,99,235),(234,88,12),(5,150,105),(124,58,237),(217,119,6),(236,72,153)]
    for i in range(60):
        x = rng.randint(80, W-80)
        y0 = rng.randint(300, 1200)
        yy = y0 + (local*120 + i*20) % 900
        if yy > 1250: yy -= 900
        col = cols[i % len(cols)]
        sz = rng.randint(6,14)
        rot = (local*90 + i*40) % 360
        if i % 3 == 0:
            d.ellipse([x-sz, yy-sz, x+sz, yy+sz], fill=col+(200,))
        else:
            d.rectangle([x-sz, yy-sz//2, x+sz, yy+sz//2], fill=col+(200,))
    # SAVE ribbon
    s = ease_back(clamp01(local/0.5))
    bx,by = cx-140, cy-180
    bw,bh = 280*s, 120*s
    shadow_box(img, [bx,by,bx+bw,by+bh], r=18, fill=(254,240,138,255), outline=(217,119,6,255), width=4)
    d = ImageDraw.Draw(img, "RGBA")
    if s > 0.5:
        # bookmark icon
        d.rectangle([bx+26, by+28, bx+56, by+82], outline=(180,83,9,255), width=3)
        d.line([(bx+26,by+82),(bx+41,by+68),(bx+56,by+82)], fill=(254,240,138,255), width=1)
        d.text((bx+74, by+38), "SAVE", font=fnt["big"], fill=(120,53,15,255))
    # PART 2 pill
    p2 = ease_back(clamp01((local-0.3)/0.4))
    if p2>0:
        rr(d, [cx+170, cy-150, cx+320, cy-100], 25, fill=(124,58,237,255))
        d.text((cx+196, cy-142), "PART 2", font=fnt["bodyb"], fill=(255,255,255,255))
    # FOLLOW button
    fp = ease_back(clamp01((local-0.6)/0.4))
    if fp>0:
        bw2=300*fp; bh2=78*fp
        fx,fy = cx-bw2/2, cy+70-bh2/2
        clicked = local > 2.0
        shadow_box(img, [fx,fy,fx+bw2,fy+bh2], r=18, fill=((5,150,105,255) if clicked else (17,24,39,255)))
        d = ImageDraw.Draw(img, "RGBA")
        if fp>0.7:
            label = "FOLLOWING" if clicked else "FOLLOW"
            bb=d.textbbox((0,0),label,font=fnt["mid"])
            tx = cx-(bb[2]-bb[0])/2 - (16 if clicked else 0)
            d.text((tx, cy+52), label, font=fnt["mid"], fill=(255,255,255,255))
            if clicked:
                # vector checkmark
                cxk = tx + (bb[2]-bb[0]) + 24
                d.line([(cxk-10, cy+70),(cxk-2, cy+82),(cxk+14, cy+56)], fill=(255,255,255,255), width=4)
    # cursor clicking follow
    if local > 1.2:
        t0 = clamp01((local-1.2)/0.5)
        cux = lerp(cx+200, cx+40, ease_out(min(1,t0*1.5)))
        cuy = lerp(cy+220, cy+90, ease_out(min(1,t0*1.5)))
        if local > 2.0: cux, cuy = cx+60, cy+110
        cursor=[(cux,cuy),(cux,cuy+34),(cux+10,cuy+26),(cux+16,cuy+38),(cux+22,cuy+36),(cux+15,cuy+24),(cux+28,cuy+24)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
    # mini note
    d.text((cx-200, cy+200), "Launch-ready prompts in Part 2", font=fnt["bodyb"], fill=(107,114,128,220))


SCENE_FUNCS = [
    scene_typography, scene_copy, scene_spacing,
    scene_skeletons, scene_empty, scene_micro_motion,
    scene_delete_confirm, scene_404, scene_offline,
    scene_mobile, scene_shortcuts, scene_share_preview,
]
print('ok')


# ---------- TTS + audio ----------

async def _synth_one(text: str, out_mp3: Path, voice: str, rate: str, pitch: str):
    import edge_tts
    comm = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def synth_segments(segments: list[dict], voice_dir: Path) -> list[dict]:
    voice_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for i, seg in enumerate(segments):
        mp3 = voice_dir / f"seg_{i:02d}.mp3"
        wav = mp3.with_suffix(".wav")
        if not wav.exists():
            if not mp3.exists() or mp3.stat().st_size < 1000:
                last = None
                for attempt in range(4):
                    try:
                        asyncio.run(_synth_one(seg["spoken"], mp3, "en-US-AndrewMultilingualNeural", "+12%", "+0Hz"))
                        if mp3.exists() and mp3.stat().st_size > 1000:
                            break
                    except Exception as e:
                        last = e
                        import time as _t; _t.sleep(2 + attempt)
                if not mp3.exists() or mp3.stat().st_size < 1000:
                    raise RuntimeError(f"TTS failed for segment {i}: {last}")
            subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(mp3),
                            "-af", "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03:stop_periods=1:stop_threshold=-48dB:stop_silence=0.03",
                            "-ar", "48000", "-ac", "2", str(wav)], check=True)
        dur = wav_duration(wav)
        out.append({**seg, "mp3": str(mp3), "wav": str(wav), "tts_dur": dur})
    return out


def wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / float(wf.getframerate())
    except Exception:
        r = subprocess.run(["ffprobe", "-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1", str(path)],
                           capture_output=True, text=True)
        return float(r.stdout.strip() or 0)


def make_sfx_wav(path: Path, events: list[tuple[float,str]], duration: float, sr=48000):
    # simple synth sfx
    n = int(duration*sr)+sr
    audio = np.zeros((n,2), dtype=np.float32)
    def add_tone(t, freq, dur, vol=0.2, kind="sine"):
        i0=int(t*sr); i1=min(n, i0+int(dur*sr))
        if i1<=i0: return
        tt=np.arange(i1-i0)/sr
        if kind=="noise":
            sig=np.random.uniform(-1,1,size=len(tt))
        else:
            sig=np.sin(2*np.pi*freq*tt)
        env=np.exp(-tt*max(8, 1/max(dur,0.01)))
        audio[i0:i1,0]+=sig*env*vol
        audio[i0:i1,1]+=sig*env*vol
    for t,kind in events:
        if kind=="pop": add_tone(t, 520, 0.08, 0.18)
        elif kind=="type": add_tone(t, 1800, 0.02, 0.05, "noise")
        elif kind=="boing": add_tone(t, 420, 0.12, 0.16)
        elif kind=="snap": add_tone(t, 900, 0.06, 0.14)
        elif kind=="chime":
            add_tone(t, 880, 0.18, 0.12); add_tone(t+0.05, 1320, 0.18, 0.10)
        elif kind=="shield": add_tone(t, 660, 0.18, 0.12); add_tone(t+0.06, 990, 0.16, 0.09)
        elif kind=="switch": add_tone(t, 1200, 0.05, 0.1, "noise")
        elif kind=="celebrate":
            for j,fq in enumerate([660,880,1100,1320]): add_tone(t+j*0.06,fq,0.14,0.1)
    audio = np.clip(audio, -1, 1)
    pcm = (audio*32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())


def make_bed_wav(path: Path, duration: float, sr=48000):
    n=int(duration*sr)+sr
    t=np.arange(n)/sr
    # light marimba/tech-pop pulse
    sig=np.zeros(n, dtype=np.float32)
    bpm=118
    beat=60/bpm
    for i in range(int(duration/beat)+2):
        bt=i*beat
        bi=int(bt*sr)
        duri=int(0.09*sr)
        if bi+duri>=n: break
        tt=np.arange(duri)/sr
        freq = 440 if i%4 in (0,2) else 554.37
        note = np.sin(2*np.pi*freq*tt)*np.exp(-tt*18)
        sig[bi:bi+duri]+=note*0.12
        # soft bass pulse on 1 and 3
        if i%4==0:
            durb=int(0.18*sr)
            if bi+durb<n:
                tt2=np.arange(durb)/sr
                bass=np.sin(2*np.pi*110*tt2)*np.exp(-tt2*10)
                sig[bi:bi+durb]+=bass*0.10
    # hat ticks
    for i in range(int(duration/(beat/2))+2):
        bt=i*beat/2
        bi=int(bt*sr); duri=int(0.02*sr)
        if bi+duri>=n: break
        tt=np.arange(duri)/sr
        sig[bi:bi+duri]+=np.random.uniform(-1,1,size=duri)*np.exp(-tt*120)*0.02
    # gentle pad
    sig += 0.01*np.sin(2*np.pi*220*t) * (0.6+0.4*np.sin(2*np.pi*0.25*t))
    sig = np.clip(sig, -1, 1)
    stereo = np.stack([sig, sig], axis=1)
    pcm=(stereo*32767).astype(np.int16)
    with wave.open(str(path),'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())


def mix_audio(seg_wavs: list[tuple[str,float]], bed_wav: Path, sfx_wav: Path, out_mp3: Path, total_dur: float):
    # build ffmpeg mix
    sr=48000
    inputs = []
    filters = []
    # bed
    inputs += ["-i", str(bed_wav)]
    filters.append("[0:a]volume=-22dB[bed]")
    # sfx
    inputs += ["-i", str(sfx_wav)]
    filters.append("[1:a]volume=-10dB[sfx]")
    # voices
    mix_inputs = ["[bed]","[sfx]"]
    for i,(wav,start) in enumerate(seg_wavs):
        inputs += ["-i", wav]
        delay_ms = int(start*1000)
        filters.append(f"[{i+2}:a]adelay={delay_ms}|{delay_ms},volume=0dB[v{i}]")
        mix_inputs.append(f"[v{i}]")
    filters.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=longest:normalize=0[mix]")
    filters.append("[mix]alimiter=limit=0.95:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    cmd = [ffmpeg(), "-nostdin", "-v","error","-y", *inputs, "-filter_complex", ";".join(filters),
           "-map","[out]","-ar",str(sr),"-ac","2","-b:a","192k", str(out_mp3)]
    subprocess.run(cmd, check=True)
print('ok')


# ---------- timeline + render ----------

def build_segments() -> list[dict]:
    segs = []
    segs.append({"kind":"hook","title":HOOK["title"],"top":HOOK["top"],"cmd":HOOK["cmd"],"payoff":HOOK["payoff"],"spoken":HOOK["spoken"],"chapter":0,"idx_in_ch":1,"badge":HOOK["badge"]})
    for i,(ch,idx_in_ch,title,cmd,payoff,spoken) in enumerate(PROMPTS):
        segs.append({"kind":"prompt","i":i,"title":title,"cmd":cmd,"payoff":payoff,"spoken":spoken,"chapter":ch,"idx_in_ch":idx_in_ch})
    segs.append({"kind":"outro","title":OUTRO["title"],"cmd":OUTRO["cmd"],"payoff":OUTRO["payoff"],"spoken":OUTRO["spoken"],"chapter":3,"idx_in_ch":3})
    return segs


def plan_timeline(meta: list[dict]) -> list[dict]:
    # returns segments with start/dur
    t = 0.0
    planned = []
    for i,m in enumerate(meta):
        if m["kind"]=="hook":
            dur = max(2.2, m["tts_dur"] + 0.25)
        elif m["kind"]=="outro":
            dur = max(3.5, m["tts_dur"] + 0.35)
        else:
            dur = max(2.6, min(3.0, m["tts_dur"] + 0.40))
        planned.append({**m, "start": t, "dur": dur})
        t += dur
        # micro-breath gap except after last
        if i < len(meta)-1:
            t += 0.16
    return planned, t


def draw_segment_frame(seg: dict, local: float, global_t: float, fnt) -> Image.Image:
    img = make_canvas()
    d = ImageDraw.Draw(img, "RGBA")
    kind = seg["kind"]
    # stage panel for visual density / readability
    accent_panel = CHAPTERS[seg.get("chapter",0)]["accent"] if kind!="outro" else OUTRO_ACCENT
    tint = tuple(int(250*0.55 + c*0.45) for c in accent_panel)
    tint2 = tuple(int(250*0.82 + c*0.18) for c in accent_panel)
    rr(d,[90,340,W-90,1280],32,fill=tint+(255,),outline=(200,208,220,255),width=2)
    # two-tone for std
    rr(d,[90,900,W-90,1280],0,fill=tint2+(255,))
    rr(d,[90,1248,W-90,1280],32,fill=tint2+(255,))
    d.rectangle([90,900,W-90,1248], fill=tint2+(255,))
    # accent header strip inside stage
    rr(d,[90,340,W-90,390],32,fill=accent_panel+(40,))
    d.rectangle([90,372,W-90,390], fill=accent_panel+(40,))
    # soft accent blobs + contrast shapes for std/non-bg
    bx,by = W//2, 780
    for r_blob,alpha in [(300,35),(200,55),(120,45)]:
        d.ellipse([bx-r_blob, by-r_blob+20, bx+r_blob, by+r_blob+20], fill=accent_panel+(alpha,))
    # contrast blocks
    rr(d,[110,1100,W-110,1260],20,fill=(255,255,255,180),outline=accent_panel+(60,),width=2)
    rr(d,[130,1120,260,1240],12,fill=accent_panel+(35,))
    # decorative contrast corners
    d.line([(120,420),(120,470)], fill=accent_panel+(90,), width=4)
    d.line([(120,420),(170,420)], fill=accent_panel+(90,), width=4)
    d.line([(W-120,1200),(W-120,1150)], fill=accent_panel+(90,), width=4)
    d.line([(W-120,1200),(W-170,1200)], fill=accent_panel+(90,), width=4)
    # small floating chips
    for i,(cx0,cy0,cw0,ch0) in enumerate([(760,420,90,34),(820,1180,70,28),(160,1160,80,30)]):
        rr(d,[cx0,cy0,cx0+cw0,cy0+ch0],10,fill=accent_panel+(35,),outline=accent_panel+(70,),width=1)
    # big watermark for std + inter-segment distinction
    wm = "12" if kind=="hook" else ("GO" if kind=="outro" else f"{seg.get('i',0)+1:02d}")
    # vary position per segment for MAD
    wx = W-380 + (seg.get('i',0) % 3)*30
    wy = 920 + (seg.get('i',0) % 4)*25
    d.text((wx, wy), wm, font=_font(260, True), fill=accent_panel+(70,))
    # extra contrast bar
    rr(d,[110,420,W-110,430],4,fill=accent_panel+(55,))
    # contrast block to guarantee std
    rr(d,[W-340,430,W-120,560],16,fill=(17,24,39,220),outline=accent_panel+(120,),width=2)
    for ly,yy in enumerate([450,475,500,525]):
        ww = [160,120,140,90][ly]
        rr(d,[W-320,yy,W-320+ww,yy+10],4,fill=(accent_panel[0],accent_panel[1],accent_panel[2],160))
    # subtle texture dots to lift std (deterministic)
    rng = random.Random(seg.get('i',0) + (100 if kind=='hook' else 200 if kind=='outro' else 0))
    for _ in range(520):
        x = rng.randint(110, W-110)
        y = rng.randint(400, 1260)
        c = accent_panel + (rng.randint(30,90),)
        r = rng.choice([2,3,3])
        d.ellipse([x-r,y-r,x+r,y+r], fill=c)
    if kind == "hook":
        accent = CHAPTERS[0]["accent"]
        seg_idx = 0; seg_prog = 0.0
        draw_progress(d, seg_idx, seg_prog, accent)
        # hook badge row
        rr(d, [68, 142, 170, 180], 19, fill=accent+(255,))
        d.text((90, 148), "PART 1", font=fnt["pill"], fill=(255,255,255,255))
        d.text((W-68-d.textbbox((0,0),"12 PROMPTS",font=fnt["mid"])[2], 142), "12 PROMPTS", font=fnt["mid"], fill=INK+(255,))
        draw_title(d, fnt, HOOK["top"], HOOK["title"], accent)
        scene_hook(img, ImageDraw.Draw(img,"RGBA"), fnt, local, accent)
        draw_mascot(img, fnt, global_t, mood="happy")
        draw_terminal(img, fnt, seg["cmd"], seg["payoff"], accent, local)
        flat = Image.new("RGBA",(W,H),WHITE+(255,))
        flat.alpha_composite(img)
        return flat

    if kind == "outro":
        accent = OUTRO_ACCENT
        draw_progress(d, 4, 1.0, accent)
        # chapter row style for outro
        rr(d, [68, 142, 260, 180], 19, fill=accent+(255,))
        d.text((85, 148), "ALL 12 DONE", font=fnt["pill"], fill=(255,255,255,255))
        d.text((W-68-d.textbbox((0,0),"SAVE + SHARE",font=fnt["mid"])[2], 142), "SAVE + SHARE", font=fnt["mid"], fill=INK+(255,))
        draw_title(d, fnt, None, seg["title"], accent)
        scene_outro(img, ImageDraw.Draw(img,"RGBA"), fnt, local, accent)
        draw_mascot(img, fnt, global_t, mood="proud")
        draw_terminal(img, fnt, seg["cmd"], seg["payoff"], accent, local)
        flat = Image.new("RGBA",(W,H),WHITE+(255,))
        flat.alpha_composite(img)
        return flat

    # prompt
    i = seg["i"]
    ch = seg["chapter"]
    accent = CHAPTERS[ch]["accent"]
    idx_in_ch = seg["idx_in_ch"]
    # progress: which chapter and how far within
    # chapter 0 covers prompts 0-2, chapter 1 3-5 etc
    chapter_prog = (idx_in_ch - 1 + clamp01(local / max(seg["dur"]-0.1,0.1))) / 3.0
    draw_progress(d, ch, chapter_prog, accent)
    draw_chapter_row(d, fnt, CHAPTERS[ch]["name"], idx_in_ch, accent)
    draw_title(d, fnt, None, seg["title"], accent)
    SCENE_FUNCS[i](img, ImageDraw.Draw(img,"RGBA"), fnt, local, accent)
    mood = "surprised" if ch==2 and idx_in_ch==1 else ("happy")
    draw_mascot(img, fnt, global_t, mood=mood)
    draw_terminal(img, fnt, seg["cmd"], seg["payoff"], accent, local)
    flat = Image.new("RGBA",(W,H),WHITE+(255,))
    flat.alpha_composite(img)
    return flat


def render(out_path: str | Path, work_dir: str | Path | None = None) -> dict:
    out = Path(out_path)
    work = Path(work_dir) if work_dir else out.parent / "ai_app_12_prompts_work"
    frames_dir = work / "frames"
    voice_dir = work / "voice"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    voice_dir.mkdir(parents=True, exist_ok=True)

    segs = build_segments()
    meta = synth_segments(segs, voice_dir)
    planned, total_dur = plan_timeline(meta)
    total_dur = round(total_dur + 0.35, 3)  # small tail

    # SFX
    sfx_events = []
    for seg in planned:
        st = seg["start"]
        sfx_events.append((st, "pop"))
        # type ticks
        cmd_len = len(seg["cmd"])
        for k in range(0, min(cmd_len, 28), 4):
            sfx_events.append((st + 0.05 + k*0.035, "type"))
        if seg["kind"]=="prompt":
            sfx_events.append((st+0.8, "snap"))
            if seg["i"] in (5,6): sfx_events.append((st+1.0, "shield" if seg["i"]==6 else "boing"))
            if seg["i"] == 9: sfx_events.append((st+0.5, "switch"))
        if seg["kind"]=="outro":
            sfx_events.append((st+0.5, "chime"))
            sfx_events.append((st+2.0, "celebrate"))
    sfx_wav = work / "sfx.wav"
    bed_wav = work / "bed.wav"
    make_sfx_wav(sfx_wav, sfx_events, total_dur)
    make_bed_wav(bed_wav, total_dur)

    # voice offsets
    seg_wavs = [(seg["wav"], seg["start"]) for seg in planned]
    mix_mp3 = work / "mix.mp3"
    mix_audio(seg_wavs, bed_wav, sfx_wav, mix_mp3, total_dur)

    # render frames via ffmpeg raw pipe
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y",
           "-f","rawvideo","-vcodec","rawvideo","-s",f"{W}x{H}","-pix_fmt","rgba","-r",str(FPS),"-i","-",
           "-i", str(mix_mp3),
           "-analyzeduration","100M","-probesize","100M",
           "-map","0:v:0","-map","1:a:0",
           "-c:v","libx264","-preset","medium","-crf","20","-pix_fmt","yuv420p",
           "-c:a","aac","-b:a","192k","-ar","48000","-ac","2",
           "-t", str(total_dur),
           "-movflags","+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    fnt = F()
    total_frames = int(total_dur * FPS)
    # build lookup
    # for each frame, find segment
    for fi in range(total_frames):
        t = fi / FPS
        # find segment
        seg = planned[-1]
        local = max(0.0, t - seg["start"])
        for s in planned:
            if s["start"] <= t < s["start"] + s["dur"] + 0.12:
                seg = s
                local = max(0.0, t - s["start"])
                break
        frame = draw_segment_frame(seg, local, t, fnt)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg render failed rc={rc}")

    return {"out": str(out), "duration": total_dur, "frames": total_frames, "segments": len(planned)}


def main():
    out = Path(r"F:\agentic-videos\exports\ai_app_12_prompts_part1_white.mp4")
    work = Path(r"F:\agentic-videos\exports\ai_app_12_prompts_assets\work")
    report = render(out, work)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
print('ok')
