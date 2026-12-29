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
import shutil, sys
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

# ---------- PART 2 ----------
CHAPTERS_P2 = [
    {"name": "LOCK IT DOWN",  "accent": (220, 38, 38)},
    {"name": "PROTECT DATA",  "accent": (13, 148, 136)},
    {"name": "SHIP PROPERLY", "accent": (79, 70, 229)},
    {"name": "STAY READY",    "accent": (217, 119, 6)},
]
HOOK_P2 = {
    "top": "12 PROMPTS BEFORE",
    "title": "YOU LAUNCH",
    "cmd": "> Make my app launch ready",
    "payoff": "12 checks to save before deploy",
    "spoken": "Twelve quick prompts before you launch your AI app.",
    "badge": "PART 2",
}
PROMPTS_P2 = [
    (0,1,"HIDE API KEYS","> Move API keys to server","so nobody steals your bill","One, move API keys to your server, so nobody steals your bill."),
    (0,2,"RATE LIMITING","> Add API rate limiting","so bots can't drain you","Two, add API rate limiting, so bots can't crash or drain you."),
    (0,3,"SPAM GUARD","> Block spam signups","so real users stay clean","Three, block spam signups, so real users stay clean."),
    (1,1,"AUTO BACKUPS","> Set up auto backups","so one mistake isn't over","Four, set up auto backups, so one mistake isn't game over."),
    (1,2,"INPUT VALIDATION","> Validate inputs on server","so hacked requests bounce","Five, validate inputs on the server, so hacked requests bounce."),
    (1,3,"SAFE UPLOADS","> Check file upload types","so malware can't sneak in","Six, check file upload types, so malware can't sneak in."),
    (2,1,"INBOX EMAILS","> Fix email deliverability","so emails don't hit spam","Seven, fix email deliverability, so emails don't hit spam."),
    (2,2,"SEO & SITEMAP","> Add SEO tags and sitemap","so Google actually finds you","Eight, add SEO tags and sitemap, so Google actually finds you."),
    (2,3,"EVENT TRACKING","> Track key user events","so you see what really works","Nine, track key user events, so you see what really works."),
    (3,1,"LEGAL PAGES","> Add legal and policy pages","so payments approve you","Ten, add legal and policy pages, so payment apps approve you."),
    (3,2,"NO DOUBLE CHARGE","> Guard against double charges","so users never pay twice","Eleven, guard against double charges, so users never pay twice."),
    (3,3,"INSTANT ROLLBACK","> Add one-click rollback","so bad deploys undo fast","Twelve, add one-click rollback, so bad deploys undo fast."),
]
OUTRO_P2 = {
    "title": "SAVE BEFORE LAUNCH",
    "cmd": "> Save this for launch day",
    "payoff": "comment HACK for the next one",
    "spoken": "Save this for launch day, and follow for more!",
}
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
def ease_in_out_cubic(t):
    t = clamp01(t)
    return 4*t*t*t if t < 0.5 else 1 - pow(-2*t + 2, 3) / 2
def ease_out_expo(t):
    t = clamp01(t)
    return 1 if t >= 1 else 1 - pow(2, -10 * t)
def ease_out_back(t, s=1.65):
    t = clamp01(t) - 1
    return 1 + (s + 1) * t * t * t + s * t * t
def spring(t, stiffness=180.0, damping=14.0, mass=1.0):
    """Underdamped spring 0->1 with overshoot+settle."""
    t = max(0.0, float(t))
    w0 = math.sqrt(max(stiffness, 0.01) / max(mass, 0.01))
    z = damping / (2 * math.sqrt(max(stiffness*mass, 0.01)))
    if z >= 1:
        return 1 - math.exp(-w0 * t)
    wd = w0 * math.sqrt(1 - z*z)
    return 1 - math.exp(-z*w0*t) * (math.cos(wd*t) + (z*w0/wd)*math.sin(wd*t))
def anticipation_scale(local, impact_t=0.35, pre=0.08):
    """Returns (sx,sy) squash/stretch around impact."""
    if local < impact_t - pre:
        return 1.0, 1.0
    if local < impact_t:
        p = (local - (impact_t-pre)) / max(pre,1e-6)
        return 1.0 + 0.10*p, 1.0 - 0.12*p  # anticipation squash
    p = local - impact_t
    s = spring(p, stiffness=220, damping=16)
    # launch stretch then settle
    sx = 1.0 + 0.10*math.exp(-p*10) - 0.04*math.exp(-p*6)*math.sin(p*18)
    sy = 1.0 - 0.10*math.exp(-p*10) + 0.04*math.exp(-p*6)*math.sin(p*18)
    return sx, sy
def cam_shake(local, impact_t, dur=0.18, mag=6.0):
    dt = local - impact_t
    if dt < 0 or dt > dur: return 0.0, 0.0
    k = 1 - dt/dur
    return math.sin(dt*90)*mag*k, math.cos(dt*110)*mag*0.6*k
def lerp(a, b, t): return a + (b - a) * t
def sheen_x(local, start=0.8, dur=0.9, w=W):
    p = clamp01((local-start)/max(dur,1e-6))
    return int(lerp(-w*0.2, w*1.2, ease_in_out_cubic(p)))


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
    # ultra-faint studio dot grid (#111827 at ~3% opacity)
    dot = (17, 24, 39, 8)
    for y in range(0, H, 44):
        for x in range(0, W, 44):
            d.rectangle([x, y, x+1, y+1], fill=dot)
    # crisp dashed horizontal ground line
    dashed_hline(d, 70, W-70, 1295, (17,24,39,45), width=2, dash=16, gap=10)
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
    # draw title and compute bbox from actual draw position
    # text_center draws at (cx - tw/2, y)
    bb = d.textbbox((0,0), title, font=fnt["title"])
    tw = bb[2]-bb[0]
    tx = (W-tw)/2
    d.text((tx, y), title, font=fnt["title"], fill=INK+(255,))
    # underline sits BELOW title bbox (never through text)
    actual = d.textbbox((tx, y), title, font=fnt["title"])
    uy = actual[3] + 14
    uw = min(tw, 520)
    ux = (W-uw)/2
    rr(d, [ux, uy, ux+uw, uy+6], 3, fill=accent+(255,))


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


def draw_mascot(img: Image.Image, fnt, t: float, mood: str = "happy", amp: float = 0.0, local: float = 0.0):
    cx, cy = 150, 1245
    bob = math.sin(t*2.6) * 4
    hop = abs(math.sin(t*2.6)) * 6 * (0.3 + 0.7*amp)
    # reactive jump on beat impact
    impact = math.exp(-max(0.0, local-0.25)*6) * (1-clamp01(local/0.25)) * 0
    impact_hop = 10 * math.exp(-abs(local-0.35)*8) if local < 1.2 else 0
    hop += impact_hop
    cy += bob - hop
    d = ImageDraw.Draw(img, "RGBA")
    # contact shadow
    shw = 44 + hop*0.8
    sha = max(15, int(35 - hop*1.5))
    d.ellipse([cx-shw, 1288, cx+shw, 1308], fill=(17,24,39,sha))
    # legs
    leg_spread = 2*math.sin(t*2.6)
    d.line([(cx-14-leg_spread, cy+46), (cx-14, 1288)], fill=(17,24,39,255), width=5)
    d.line([(cx+14+leg_spread, cy+46), (cx+14, 1288)], fill=(17,24,39,255), width=5)
    # arm wave (continuous, never frozen)
    wave = math.sin(t*4.2) * 10
    d.line([(cx+52, cy+8), (cx+82, cy-18+wave)], fill=(17,24,39,255), width=5)
    d.ellipse([cx+78, cy-24+wave, cx+92, cy-10+wave], fill=(255,255,255,255), outline=(17,24,39,255), width=3)
    rr(d, [cx-52, cy-48, cx+52, cy+52], 20, fill=(255,255,255,255), outline=(17,24,39,255), width=4)
    rr(d, [cx-38, cy-28, cx+38, cy+18], 12, fill=(243,244,246,255), outline=(17,24,39,255), width=2)
    # eyes (mood reactions) - pupils track up toward action
    look = -3 + 1.5*math.sin(t*1.6)
    if mood == "surprised":
        for ex in (-16, 16):
            d.ellipse([cx+ex-8, cy-16, cx+ex+8, cy], fill=(255,255,255,255), outline=(17,24,39,255), width=2)
            d.ellipse([cx+ex-3, cy-12+look, cx+ex+3, cy-6+look], fill=(17,24,39,255))
    elif mood in ("proud","happy"):
        d.arc([cx-26, cy-18, cx-8, cy+2], 200, 340, fill=(17,24,39,255), width=3)
        d.arc([cx+8, cy-18, cx+26, cy+2], 200, 340, fill=(17,24,39,255), width=3)
    else:
        # natural both-eyes blinking dots (no wink)
        blink = (int(t*2.2) % 7) == 0
        if blink:
            d.line([(cx-22,cy-8),(cx-10,cy-8)], fill=(17,24,39,255), width=3)
            d.line([(cx+10,cy-8),(cx+22,cy-8)], fill=(17,24,39,255), width=3)
        else:
            for ex in (-16, 16):
                d.ellipse([cx+ex-6, cy-14, cx+ex+6, cy-2], fill=(17,24,39,255))
                d.ellipse([cx+ex-3+1, cy-12+look, cx+ex+1+1, cy-8+look], fill=(255,255,255,255))
    # mouth: 5-shape RMS lip-sync
    # shapes: 0 closed smile,1 small open,2 medium open,3 wide open,4 round O
    a = float(clamp01(amp))
    if mood == "proud" and a < 0.15:
        d.arc([cx-10, cy-2, cx+10, cy+14], 20, 160, fill=(17,24,39,255), width=2)
    elif a < 0.12:
        d.arc([cx-10, cy-2, cx+10, cy+14], 20, 160, fill=(17,24,39,255), width=2)
    elif a < 0.28:
        d.rounded_rectangle([cx-8, cy+2, cx+8, cy+10], radius=3, outline=(17,24,39,255), width=2)
    elif a < 0.48:
        d.rounded_rectangle([cx-10, cy+1, cx+10, cy+13], radius=4, fill=(17,24,39,255))
        d.rectangle([cx-7, cy+2, cx+7, cy+6], fill=(255,255,255,255))
    elif a < 0.72:
        d.rounded_rectangle([cx-12, cy+0, cx+12, cy+15], radius=5, fill=(17,24,39,255))
        d.rectangle([cx-8, cy+1, cx+8, cy+6], fill=(255,255,255,255))
        d.rectangle([cx-6, cy+10, cx+6, cy+13], fill=(239,68,68,180))
    else:
        d.ellipse([cx-9, cy+0, cx+9, cy+16], fill=(17,24,39,255))
        d.ellipse([cx-6, cy+3, cx+6, cy+12], fill=(255,120,120,220))
    # antenna
    d.line([(cx, cy-48), (cx, cy-72)], fill=(17,24,39,255), width=3)
    d.ellipse([cx-6, cy-80, cx+6, cy-68], fill=(251,191,36,255), outline=(17,24,39,255), width=2)
    # arms (more lively)
    arm_wave = math.sin(t*4.2) * (8 + 10*a)
    d.line([(cx-52, cy+5), (cx-82, cy-14+arm_wave)], fill=(17,24,39,255), width=4)
    d.line([(cx+52, cy+5), (cx+80, cy-18-arm_wave*0.4)], fill=(17,24,39,255), width=4)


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
    p = ease_out(clamp01((local-0.2)/0.9))
    shadow_box(img, [cx-320, cy-280, cx+320, cy+280], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    floaty = math.sin(local*2.2) * 3
    # before: 5 identical grey lines
    if p < 0.45:
        for i in range(5):
            yy = cy-150 + i*62 + int(floaty*0.3)
            rr(d, [cx-230, yy, cx+230, yy+24], 6, fill=(209,213,219,255))
        d.text((cx-90, cy+200), "All same = no hierarchy", font=fnt["small"], fill=(156,163,175,220))
    # after: hierarchy (animated in)
    a = clamp01((p-0.15)/0.55)
    if a > 0:
        # H1
        d.text((cx-230, cy-170), "H1 Headline", font=fnt["big"], fill=INK+(int(255*a),))
        # subhead
        rr(d, [cx-230, cy-78, cx+20, cy-44], 7, fill=(107,114,128,int(210*a)))
        # body lines
        for i in range(3):
            rr(d, [cx-230, cy+10+i*44, cx+190-i*35, cy+30+i*44], 6, fill=(209,213,219,int(220*a)))
        # PRO badge at TOP-RIGHT CORNER of card (never overlaps H1)
        pulse = 1.0 + 0.03*math.sin(local*3.0)
        bx0,by0,bx1,by1 = cx+190, cy-252, cx+292, cy-206
        # expand slightly with pulse
        mx,my = (bx0+bx1)/2,(by0+by1)/2
        bw2,bh2 = (bx1-bx0)*pulse, (by1-by0)*pulse
        rr(d, [mx-bw2/2, my-bh2/2, mx+bw2/2, my+bh2/2], 18, fill=accent+(int(255*a),))
        d.text((mx-22, my-14), "PRO", font=fnt["smallb"], fill=(255,255,255,int(255*a)))
        # label
        d.text((cx-230, cy+182), "Clear hierarchy", font=fnt["bodyb"], fill=accent+(int(230*a),))
        # small check
        if a > 0.8:
            d.line([(cx+180, cy+194),(cx+194, cy+210),(cx+224, cy+176)], fill=accent+(220,), width=4)


def scene_copy(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    bubbles = [
        ("Supercharge!", cx-170, cy-150, (254,243,199,255), (245,158,11,255)),
        ("Unleash!",     cx+170, cy-10,  (254,226,226,255), (239,68,68,255)),
        ("Synergy!",     cx-90,  cy+150, (237,233,254,255), (139,92,246,255)),
    ]
    # show all 3, then pop in sequence
    for i,(txt,bx,by,col,edge) in enumerate(bubbles):
        appear = clamp01((local - i*0.08)/0.2)
        shake_phase = (local > 0.35 + i*0.45) and (local < 0.75 + i*0.45)
        pop_t = clamp01((local - (0.75 + i*0.45))/0.22)
        if appear <= 0: 
            continue
        if pop_t >= 1.0:
            # pop lines linger briefly
            fade = 1.0 - clamp01((local - (0.97 + i*0.45))/0.25)
            if fade > 0:
                for ang in range(0,360,45):
                    a=math.radians(ang)
                    r1=18+20*(1-fade); r2=r1+16
                    d.line([(bx+math.cos(a)*r1, by+math.sin(a)*r1),(bx+math.cos(a)*r2, by+math.sin(a)*r2)], fill=edge[:3]+(int(180*fade),), width=3)
            continue
        sx = math.sin(local*28 + i)*4 if shake_phase else 0
        sy = math.cos(local*24 + i)*2 if shake_phase else 0
        scale = appear * (1.0 - 0.15*pop_t)
        bw = 190*scale; bh=68*scale
        x0,y0,x1,y1 = bx-bw/2+sx, by-bh/2+sy, bx+bw/2+sx, by+bh/2+sy
        rr(d, [x0,y0,x1,y1], 34, fill=col, outline=edge, width=3)
        if scale > 0.55:
            bb = d.textbbox((0,0), txt, font=fnt["bodyb"])
            d.text((bx-(bb[2]-bb[0])/2+sx, by-14+sy), txt, font=fnt["bodyb"], fill=(80,40,20,255))
        # little "X" warning mark
        if scale > 0.7 and not shake_phase:
            d.line([(x1-26,y0+10),(x1-12,y0+24)], fill=edge[:3]+(200,), width=2)
            d.line([(x1-12,y0+10),(x1-26,y0+24)], fill=edge[:3]+(200,), width=2)

    # clean button appears after pops
    bp = ease_back(clamp01((local-2.2)/0.45))
    if bp > 0.01:
        bw,bh = 340*bp, 92*bp
        shadow_box(img, [cx-bw/2, cy-20-bh/2, cx+bw/2, cy-20+bh/2], r=20, fill=accent+(255,), outline=None)
        d = ImageDraw.Draw(img, "RGBA")
        if bp > 0.6:
            txt="Start free trial"
            bb=d.textbbox((0,0),txt,font=fnt["mid"])
            d.text((cx-(bb[2]-bb[0])/2, cy-38), txt, font=fnt["mid"], fill=(255,255,255,255))
            sub = "Clear. Human. Real."
            bb2=d.textbbox((0,0),sub,font=fnt["bodyb"])
            d.text((cx-(bb2[2]-bb2[0])/2, cy+100), sub, font=fnt["bodyb"], fill=INK+(230,))
            # gentle pulse underline
            pulse = (math.sin(local*3)+1)/2
            uw = 180 + pulse*30
            d.line([(cx-uw/2, cy+145),(cx+uw/2, cy+145)], fill=accent+(160,), width=3)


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
            # morph to content with gentle ambient float
            floaty = math.sin(local*2.0) * 3
            rr(d, [cx-210, cy-220+floaty, cx+210, cy-110+floaty], 14, fill=(219,234,254,a), outline=accent+(a,), width=2)
            rr(d, [cx-190, cy-200+floaty, cx-90, cy-130+floaty], 10, fill=(147,197,253,a))
            rr(d, [cx-70, cy-190+floaty, cx+150, cy-170+floaty], 6, fill=(96,165,250,a))
            rr(d, [cx-70, cy-158+floaty, cx+100, cy-142+floaty], 6, fill=(191,219,254,a))
            rr(d, [cx-210, cy+10+floaty, cx+210, cy+100+floaty], 14, fill=(254,243,199,a), outline=(245,158,11,a), width=2)
            rr(d, [cx-210, cy+130+floaty, cx+210, cy+220+floaty], 14, fill=(220,252,231,a), outline=(34,197,94,a), width=2)
            # shimmer bar
            sx = cx-210 + ((local*120) % 420)
            d.line([(sx,cy-220+floaty),(sx+30,cy-110+floaty)], fill=(255,255,255,int(80*a)), width=3)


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
    # cursor (points to button edge, not over "Click" text)
    cur_t = clamp01((local-0.2)/0.6)
    cux = lerp(cx+180, cx+95, ease_out(cur_t))
    cuy = lerp(cy-160, by+10, ease_out(cur_t))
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
    shadow_box(img, [cx-340, cy-280, cx+340, cy+280], r=28, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")
    # big delete button (red)
    pulse = 1.0 + 0.02*math.sin(local*4)
    bw0,bh0 = 190*pulse, 44*pulse
    rr(d, [cx-bw0, cy-160-bh0, cx+bw0, cy-160+bh0], 18, fill=(254,226,226,255), outline=(239,68,68,255), width=3)
    t="DELETE ALL"
    bb=d.textbbox((0,0),t,font=fnt["mid"])
    d.text((cx-(bb[2]-bb[0])/2, cy-178), t, font=fnt["mid"], fill=(220,38,38,255))

    # cursor moves toward button then moves aside when modal appears
    p = clamp01((local-0.1)/0.7)
    cux = lerp(cx+240, cx+10, ease_out(p))
    cuy = lerp(cy+200, cy-120, ease_out(p))
    # after modal appears, move cursor to Cancel button area (away from shield)
    mp_cursor = clamp01((local-1.1)/0.4)
    if mp_cursor > 0:
        cux = lerp(cux, cx-120, ease_out(mp_cursor))
        cuy = lerp(cuy, cy+120, ease_out(mp_cursor))

    # modal appears
    mp = ease_back(clamp01((local-0.9)/0.35))
    if mp > 0.01:
        mw,mh = 460*mp, 320*mp
        mx0,my0 = cx-mw/2, cy-10-mh/2
        shadow_box(img, [mx0,my0,mx0+mw,my0+mh], r=24, fill=(255,255,255,255), outline=accent+(255,), width=3, shadow=(0,0,0,40))
        d = ImageDraw.Draw(img, "RGBA")
        if mp > 0.7:
            # green shield icon centered cleanly INSIDE modal header
            sx,sy = cx, my0+72
            d.polygon([(sx,sy-30),(sx+30,sy-14),(sx+30,sy+14),(sx,sy+38),(sx-30,sy+14),(sx-30,sy-14)],
                      outline=accent+(255,), fill=(236,253,245,255))
            d.line([(sx-10,sy+4),(sx-2,sy+14),(sx+14,sy-8)], fill=accent+(255,), width=4)
            t="Are you sure?"
            bb=d.textbbox((0,0),t,font=fnt["bodyb"])
            d.text((cx-(bb[2]-bb[0])/2, my0+130), t, font=fnt["bodyb"], fill=INK+(255,))
            sub="This action cannot be undone."
            bb2=d.textbbox((0,0),sub,font=fnt["small"])
            d.text((cx-(bb2[2]-bb2[0])/2, my0+168), sub, font=fnt["small"], fill=(107,114,128,255))
            # buttons
            rr(d, [cx-170, my0+230, cx-20, my0+282], 14, fill=(243,244,246,255), outline=(209,213,219,255), width=2)
            rr(d, [cx+20, my0+230, cx+170, my0+282], 14, fill=(254,226,226,255), outline=(239,68,68,255), width=2)
            d.text((cx-128, my0+242), "Cancel", font=fnt["bodyb"], fill=INK+(255,))
            d.text((cx+66, my0+242), "Delete", font=fnt["bodyb"], fill=(220,38,38,255,))
    # draw cursor on top (kept away from shield)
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
    cx, cy = W//2, 760
    # stage card (taller to fit rows)
    shadow_box(img, [cx-420, cy-340, cx+420, cy+380], r=30, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
    d = ImageDraw.Draw(img, "RGBA")

    # Phase 1: crisp animated dotted mouse path (fades away) - no broken diagonal lines
    path_t = clamp01(local/0.9)
    fade = 1.0 - clamp01((local-0.9)/0.35)
    path = [(cx-260,cy-180),(cx-140,cy-120),(cx-40,cy-200),(cx+90,cy-110),(cx+180,cy-170)]
    if fade > 0:
        # draw dotted path progressively
        total = 0
        seglens=[]
        for i in range(len(path)-1):
            x1,y1=path[i]; x2,y2=path[i+1]
            L=math.hypot(x2-x1,y2-y1); seglens.append(L); total+=L
        drawn = total*path_t
        acc=0
        for i in range(len(path)-1):
            x1,y1=path[i]; x2,y2=path[i+1]; L=seglens[i]
            seg_end = acc+L
            if drawn <= acc: break
            frac = min(1.0, (drawn-acc)/max(L,1e-6))
            # dotted
            steps = max(8, int(L/18))
            for s in range(steps+1):
                t0 = s/steps
                if t0 > frac: break
                x = lerp(x1,x2,t0); y = lerp(y1,y2,t0)
                a = int(170*fade)
                d.ellipse([x-4,y-4,x+4,y+4], fill=(156,163,175,a))
            acc = seg_end
        # cursor at path head
        # compute position at drawn
        acc=0; mx,my = path[0]
        for i in range(len(path)-1):
            x1,y1=path[i]; x2,y2=path[i+1]; L=seglens[i]
            if drawn <= acc+L:
                t0 = (drawn-acc)/max(L,1e-6)
                mx,my = lerp(x1,x2,t0), lerp(y1,y2,t0)
                break
            acc+=L
            mx,my = path[i+1]
        ca = int(230*fade)
        cursor=[(mx,my),(mx,my+30),(mx+9,my+23),(mx+15,my+36),(mx+21,my+33),(mx+14,my+21),(mx+24,my+21)]
        d.polygon(cursor, fill=(107,114,128,ca), outline=(255,255,255,ca))

    # Phase 2: large tactile 3D keycaps slam down
    kp = ease_back(clamp01((local-1.2)/0.32))
    if kp > 0.01:
        labels = [("Ctrl", cx-190, 160), ("K", cx+50, 110)]
        for label,kx,kw in labels:
            kh = 96  # >= 88px tall
            ky = lerp(cy-140, cy-60, kp)
            # keycap shadow/depth
            shadow_box(img, [kx, ky+8, kx+kw, ky+kh+8], r=18, fill=(209,213,219,255), outline=None, shadow=(0,0,0,20), off=(0,4), blur=6)
            # top face
            shadow_box(img, [kx, ky, kx+kw, ky+kh], r=18, fill=(255,255,255,255), outline=INK+(255,), width=3, shadow=(0,0,0,0), off=(0,0), blur=0)
            d = ImageDraw.Draw(img, "RGBA")
            bb=d.textbbox((0,0),label,font=fnt["big"])
            d.text((kx+kw/2-(bb[2]-bb[0])/2, ky+kh/2-(bb[3]-bb[1])/2-4), label, font=fnt["big"], fill=INK+(255,))
        # plus sign
        if kp > 0.7:
            d.text((cx-18, cy-28), "+", font=fnt["big"], fill=(107,114,128,255))

    # Phase 3: sleek search bar opens + mock rows
    sp = ease_back(clamp01((local-1.75)/0.4))
    if sp > 0.01:
        sw, sh = 700*sp, 78
        sx0, sy0 = cx-sw/2, cy+110
        shadow_box(img, [sx0, sy0, sx0+sw, sy0+sh], r=20, fill=(255,255,255,255), outline=accent+(255,), width=3)
        d = ImageDraw.Draw(img, "RGBA")
        if sp > 0.6:
            # magnifier icon
            mx,my = sx0+34, sy0+39
            d.ellipse([mx-12,my-12,mx+12,my+12], outline=(156,163,175,255), width=2)
            d.line([(mx+9,my+9),(mx+18,my+18)], fill=(156,163,175,255), width=2)
            d.text((sx0+70, sy0+22), "Jump to...", font=fnt["body"], fill=(156,163,175,255))
            # quick rows
            rows = ["Home", "Settings", "Create project"]
            rp = clamp01((local-2.1)/0.4)
            for ri,row in enumerate(rows):
                ry = sy0+sh + 10 + ri*52
                rw = sw * clamp01((rp - ri*0.08)/0.5)
                if rw > 40:
                    rr(d,[sx0 + (sw-rw)/2, ry, sx0 + (sw+rw)/2, ry+44], 12, fill=(249,250,251,255), outline=(229,231,235,255), width=1)
                    if rw > sw*0.7:
                        d.text((sx0+24, ry+10), row, font=fnt["small"], fill=(75,85,99,255))


def scene_share_preview(img, d, fnt, local, accent):
    cx, cy = W//2, 760
    p = clamp01((local-0.2)/0.7)
    # before: ugly bare url
    if p < 0.35:
        shadow_box(img, [cx-360, cy-120, cx+360, cy-40], r=12, fill=(255,255,255,255), outline=(209,213,219,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        # blank globe
        d.ellipse([cx-330, cy-100, cx-290, cy-60], outline=(156,163,175,255), width=2)
        d.line([(cx-310,cy-100),(cx-310,cy-60)], fill=(156,163,175,255), width=1)
        d.line([(cx-330,cy-80),(cx-290,cy-80)], fill=(156,163,175,255), width=1)
        d.text((cx-270, cy-96), "https://myapp.com/page?id=123", font=fnt["small"], fill=(107,114,128,255))
        # red X
        d.line([(cx+300,cy-105),(cx+330,cy-75)], fill=(239,68,68,200), width=3)
        d.line([(cx+330,cy-105),(cx+300,cy-75)], fill=(239,68,68,200), width=3)

    # after: favicon + social card
    sp = ease_back(clamp01((p-0.25)/0.55))
    if sp > 0.01:
        # browser tab
        tab_y = cy-300
        shadow_box(img, [cx-300, tab_y, cx+300, tab_y+64], r=14, fill=(249,250,251,255), outline=(229,231,235,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        # favicon (vector)
        rr(d, [cx-276, tab_y+16, cx-244, tab_y+48], 7, fill=accent+(255,))
        d.text((cx-268, tab_y+18), "A", font=fnt["smallb"], fill=(255,255,255,255))
        d.text((cx-232, tab_y+18), "My App", font=fnt["smallb"], fill=INK+(255,))

        # social preview card
        card_top = cy-190
        shadow_box(img, [cx-320, card_top, cx+320, card_top+420], r=24, fill=(255,255,255,255), outline=(229,231,235,255), width=2)
        d = ImageDraw.Draw(img, "RGBA")
        # crisp thumbnail rectangle (landscape/chart vector art) - no loose circle
        th = [cx-320, card_top, cx+320, card_top+210]
        rr(d, th, 24, fill=(219,234,254,255))
        # clip-like bottom fill
        d.rectangle([cx-320, card_top+170, cx+320, card_top+210], fill=(219,234,254,255))
        # mini landscape/chart art
        # sky gradient bars
        for i,yy in enumerate(range(card_top+20, card_top+120, 18)):
            shade = 235 - i*8
            rr(d, [cx-280, yy, cx+280, yy+12], 4, fill=(shade, 242, 255, 255))
        # mountains
        d.polygon([(cx-280,card_top+170),(cx-140,card_top+70),(cx-10,card_top+150),(cx+80,card_top+90),(cx+280,card_top+170)], fill=(147,197,253,255))
        d.polygon([(cx-120,card_top+170),(cx+20,card_top+95),(cx+160,card_top+170)], fill=(96,165,250,255))
        # sun
        d.ellipse([cx+170, card_top+40, cx+230, card_top+100], fill=(253,224,71,255))
        # chart bars overlay
        for i,h in enumerate([50,80,60,110,75]):
            bx = cx-240 + i*46
            d.rectangle([bx, card_top+170-h, bx+28, card_top+170], fill=(37,99,235,180))

        # title/domain
        d.text((cx-270, card_top+240), "My App - Build faster", font=fnt["bodyb"], fill=INK+(255,))
        d.text((cx-270, card_top+290), "myapp.com", font=fnt["small"], fill=(107,114,128,255))
        # share icon
        rr(d, [cx+220, card_top+320, cx+286, card_top+386], 14, fill=(243,244,246,255), outline=(209,213,219,255), width=2)
        sx,sy = cx+253, card_top+353
        d.line([(sx,sy+18),(sx,sy-10)], fill=accent+(255,), width=3)
        d.line([(sx-12,sy+2),(sx,sy-10),(sx+12,sy+2)], fill=accent+(255,), width=3)
        d.line([(sx-18,sy+12),(sx-18,sy+24),(sx+18,sy+24),(sx+18,sy+12)], fill=accent+(255,), width=3)


def scene_outro(img, d, fnt, local, accent):
    cx, cy = W//2, 720
    # confetti (OUTRO ONLY)
    rng = random.Random(42)
    cols = [(37,99,235),(234,88,12),(5,150,105),(124,58,237),(217,119,6),(236,72,153)]
    for i in range(70):
        x = rng.randint(80, W-80)
        y0 = rng.randint(300, 1250)
        yy = y0 + (local*140 + i*18) % 980
        if yy > 1280: yy -= 980
        col = cols[i % len(cols)]
        sz = rng.randint(6,14)
        if i % 3 == 0:
            d.ellipse([x-sz, yy-sz, x+sz, yy+sz], fill=col+(210,))
        elif i % 3 == 1:
            d.rectangle([x-sz, yy-sz//2, x+sz, yy+sz//2], fill=col+(210,))
        else:
            d.polygon([(x,yy-sz),(x+sz,yy+sz),(x-sz,yy+sz)], fill=col+(200,))

    # SAVE ribbon (with vector bookmark icon, no tofu glyphs)
    s = ease_back(clamp01(local/0.5))
    bx,by = cx-210, cy-190
    bw,bh = 300*s, 118*s
    shadow_box(img, [bx,by,bx+bw,by+bh], r=20, fill=(254,240,138,255), outline=(217,119,6,255), width=4)
    d = ImageDraw.Draw(img, "RGBA")
    if s > 0.5:
        # vector bookmark icon (no unicode)
        ix,iy = bx+34, by+26
        pts = [(ix,iy),(ix,iy+58),(ix+15,iy+42),(ix+30,iy+58),(ix+30,iy)]
        d.line(pts + [pts[0]], fill=(180,83,9,255), width=4)
        d.line([(ix,iy),(ix+30,iy)], fill=(180,83,9,255), width=4)
        d.text((bx+84, by+36), "SAVE", font=fnt["big"], fill=(120,53,15,255))

    # PART 2 pill (clean spacing, no overlap)
    p2 = ease_back(clamp01((local-0.25)/0.35))
    if p2>0:
        px,py = cx+130, cy-168
        pw,ph = 150, 52
        rr(d, [px, py, px+pw, py+ph], 26, fill=(124,58,237,255))
        t="PART 2"
        bb=d.textbbox((0,0),t,font=fnt["bodyb"])
        d.text((px + (pw-(bb[2]-bb[0]))/2, py+10), t, font=fnt["bodyb"], fill=(255,255,255,255))

    # FOLLOW button
    fp = ease_back(clamp01((local-0.6)/0.4))
    if fp>0:
        bw2=320*fp; bh2=84*fp
        fx,fy = cx-bw2/2, cy+70-bh2/2
        clicked = local > 2.0
        shadow_box(img, [fx,fy,fx+bw2,fy+bh2], r=20, fill=((5,150,105,255) if clicked else (17,24,39,255)))
        d = ImageDraw.Draw(img, "RGBA")
        if fp>0.7:
            label = "FOLLOWING" if clicked else "FOLLOW"
            bb=d.textbbox((0,0),label,font=fnt["mid"])
            tx = cx-(bb[2]-bb[0])/2 - (18 if clicked else 0)
            d.text((tx, cy+50), label, font=fnt["mid"], fill=(255,255,255,255))
            if clicked:
                cxk = tx + (bb[2]-bb[0]) + 26
                d.line([(cxk-12, cy+72),(cxk-2, cy+84),(cxk+18, cy+54)], fill=(255,255,255,255), width=4)

    # cursor clicking follow
    if local > 1.2:
        t0 = clamp01((local-1.2)/0.5)
        cux = lerp(cx+220, cx+50, ease_out(min(1,t0*1.5)))
        cuy = lerp(cy+240, cy+95, ease_out(min(1,t0*1.5)))
        if local > 2.0:
            cux, cuy = cx+70, cy+118
        cursor=[(cux,cuy),(cux,cuy+34),(cux+10,cuy+26),(cux+16,cuy+38),(cux+22,cuy+36),(cux+15,cuy+24),(cux+28,cuy+24)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))

    # mini note
    note = "Launch-ready prompts in Part 2"
    bb=d.textbbox((0,0),note,font=fnt["bodyb"])
    d.text((cx-(bb[2]-bb[0])/2, cy+210), note, font=fnt["bodyb"], fill=(107,114,128,230))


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


def synth_segments(segments: list[dict], voice_dir: Path, rate: str = "+18%") -> list[dict]:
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
                        asyncio.run(_synth_one(seg["spoken"], mp3, "en-US-AndrewMultilingualNeural", rate, "+0Hz"))
                        if mp3.exists() and mp3.stat().st_size > 1000:
                            break
                    except Exception as e:
                        last = e
                        import time as _t; _t.sleep(2 + attempt)
                if not mp3.exists() or mp3.stat().st_size < 1000:
                    raise RuntimeError(f"TTS failed for segment {i}: {last}")
            af = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.02,"
                  "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse")
            subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(mp3),
                            "-af", af,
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


def wav_rms_envelope(path: Path, fps: int = FPS, sr: int = 48000) -> np.ndarray:
    """Return per-video-frame RMS (0..1) for lip-sync."""
    try:
        with wave.open(str(path), "rb") as wf:
            n = wf.getnframes()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            rate = wf.getframerate()
            data = wf.readframes(n)
        if sw == 2:
            a = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        else:
            a = np.frombuffer(data, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
        if ch > 1:
            a = a.reshape(-1, ch).mean(axis=1)
        # resample index mapping if needed
        hop = max(1, int(rate / fps))
        nframes = max(1, int(math.ceil(len(a) / hop)))
        rms = np.zeros(nframes, dtype=np.float32)
        for i in range(nframes):
            seg = a[i*hop:(i+1)*hop]
            if len(seg):
                rms[i] = float(np.sqrt(np.mean(seg*seg)))
        mx = float(rms.max()) if len(rms) else 0.0
        if mx > 1e-6:
            rms = rms / mx
        return rms
    except Exception:
        return np.zeros(1, dtype=np.float32)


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
        elif kind=="whoosh": add_tone(t, 260, 0.12, 0.10, "noise"); add_tone(t+0.02, 520, 0.08, 0.06)
        elif kind in ("lock","lock_click","click"): add_tone(t, 1400, 0.03, 0.12, "noise"); add_tone(t+0.03, 900, 0.05, 0.10)
        elif kind=="rewind": add_tone(t, 700, 0.08, 0.10); add_tone(t+0.05, 500, 0.08, 0.10); add_tone(t+0.10, 320, 0.10, 0.10)
        elif kind=="laser_scan": add_tone(t, 1800, 0.10, 0.06); add_tone(t+0.02, 1200, 0.12, 0.05)
        elif kind=="confetti_chime":
            for j,fq in enumerate([660,880,1100,1320]): add_tone(t+j*0.06,fq,0.14,0.1)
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
    # build ffmpeg mix (loudnorm baked in-code)
    sr=48000
    inputs = []
    filters = []
    # bed
    inputs += ["-i", str(bed_wav)]
    filters.append("[0:a]volume=-26dB[bed]")
    # sfx
    inputs += ["-i", str(sfx_wav)]
    filters.append("[1:a]volume=-14dB[sfx]")
    # voices
    mix_inputs = ["[bed]","[sfx]"]
    for i,(wav,start) in enumerate(seg_wavs):
        inputs += ["-i", wav]
        delay_ms = int(start*1000)
        filters.append(f"[{i+2}:a]adelay={delay_ms}|{delay_ms},volume=1.5dB[v{i}]")
        mix_inputs.append(f"[v{i}]")
    filters.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=longest:normalize=0[mix]")
    filters.append("[mix]alimiter=limit=0.95:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:print_format=summary[out]")
    cmd = [ffmpeg(), "-nostdin", "-v","error","-y", *inputs, "-filter_complex", ";".join(filters),
           "-map","[out]","-ar",str(sr),"-ac","2","-b:a","192k", str(out_mp3)]
    subprocess.run(cmd, check=True)
    # second pass normalization (inside code, not manual) to guarantee strict target
    norm_wav = out_mp3.with_suffix(".norm.wav")
    subprocess.run([ffmpeg(), "-nostdin", "-v","error","-y","-i",str(out_mp3),
                    "-af","loudnorm=I=-14:TP=-1.5:LRA=11","-ar",str(sr),"-ac","2",str(norm_wav)], check=True)
    subprocess.run([ffmpeg(), "-nostdin", "-v","error","-y","-i",str(norm_wav),
                    "-c:a","libmp3lame","-b:a","192k","-ar",str(sr),"-ac","2",str(out_mp3)], check=True)
    try: norm_wav.unlink()
    except Exception: pass


# ---------- timeline + render ----------

def build_segments() -> list[dict]:
    segs = []
    segs.append({"kind":"hook","title":HOOK["title"],"top":HOOK["top"],"cmd":HOOK["cmd"],"payoff":HOOK["payoff"],"spoken":HOOK["spoken"],"chapter":0,"idx_in_ch":1,"badge":HOOK["badge"]})
    for i,(ch,idx_in_ch,title,cmd,payoff,spoken) in enumerate(PROMPTS):
        segs.append({"kind":"prompt","i":i,"title":title,"cmd":cmd,"payoff":payoff,"spoken":spoken,"chapter":ch,"idx_in_ch":idx_in_ch})
    segs.append({"kind":"outro","title":OUTRO["title"],"cmd":OUTRO["cmd"],"payoff":OUTRO["payoff"],"spoken":OUTRO["spoken"],"chapter":3,"idx_in_ch":3})
    return segs


def build_segments_part2() -> list[dict]:
    segs = []
    segs.append({"kind":"hook","title":HOOK_P2["title"],"top":HOOK_P2["top"],"cmd":HOOK_P2["cmd"],"payoff":HOOK_P2["payoff"],"spoken":HOOK_P2["spoken"],"chapter":0,"idx_in_ch":1,"badge":HOOK_P2["badge"]})
    for i,(ch,idx_in_ch,title,cmd,payoff,spoken) in enumerate(PROMPTS_P2):
        segs.append({"kind":"prompt","i":i,"title":title,"cmd":cmd,"payoff":payoff,"spoken":spoken,"chapter":ch,"idx_in_ch":idx_in_ch})
    segs.append({"kind":"outro","title":OUTRO_P2["title"],"cmd":OUTRO_P2["cmd"],"payoff":OUTRO_P2["payoff"],"spoken":OUTRO_P2["spoken"],"chapter":3,"idx_in_ch":3})
    return segs


def plan_timeline(meta: list[dict], pad: float = 0.10, gap: float = 0.04, hook_min: float = 1.8, outro_min: float = 2.0, prompt_min: float = 1.6) -> list[dict]:
    # returns segments with start/dur
    t = 0.0
    planned = []
    for i,m in enumerate(meta):
        tts = float(m["tts_dur"])
        if m["kind"]=="hook":
            dur = max(hook_min, tts + pad)
        elif m["kind"]=="outro":
            dur = max(outro_min, tts + pad)
        else:
            dur = max(prompt_min, tts + pad)
        planned.append({**m, "start": t, "dur": dur, "tts_sec": round(tts, 3), "beat_sec": round(dur, 3)})
        t += dur
        # micro-breath gap except after last
        if i < len(meta)-1:
            t += gap
    return planned, t


def draw_segment_frame(seg: dict, local: float, global_t: float, fnt, amp: float = 0.0, part2: bool=False) -> Image.Image:
    img = make_canvas()
    d = ImageDraw.Draw(img, "RGBA")
    kind = seg["kind"]
    chapters = CHAPTERS_P2 if part2 else CHAPTERS
    hook = HOOK_P2 if part2 else HOOK
    outro = OUTRO_P2 if part2 else OUTRO
    scene_funcs = SCENE_FUNCS_P2 if part2 else SCENE_FUNCS
    hook_scene = scene_p2_hook if part2 else scene_hook
    outro_scene = scene_p2_outro if part2 else scene_outro
    accent_panel = chapters[seg.get("chapter",0)]["accent"] if kind!="outro" else OUTRO_ACCENT
    # subtle accent corner badge/pill (no giant slab / no ghost watermark)
    if kind == "prompt":
        badge = f"{seg.get('i',0)+1:02d}"
        rr(d, [W-150, 148, W-68, 190], 21, fill=accent_panel+(18,), outline=accent_panel+(90,), width=2)
        bb = d.textbbox((0,0), badge, font=fnt["pill"])
        d.text((W-109 - (bb[2]-bb[0])/2, 154), badge, font=fnt["pill"], fill=accent_panel+(255,))
    elif kind == "outro":
        rr(d, [W-170, 148, W-68, 190], 21, fill=accent_panel+(18,), outline=accent_panel+(90,), width=2)
        bb = d.textbbox((0,0), "GO", font=fnt["pill"])
        d.text((W-119 - (bb[2]-bb[0])/2, 154), "GO", font=fnt["pill"], fill=accent_panel+(255,))

    # continuous motion particles/drift (full beat, no static holds)
    drift = math.sin(global_t*0.7) * 8
    drift2 = math.cos(global_t*0.9) * 6
    # floating accent rings
    for k in range(3):
        px = 180 + k*320 + math.sin(global_t*0.8 + k)*18
        py = 430 + k*220 + math.cos(global_t*0.6 + k*1.3)*14
        pr = 18 + 6*math.sin(global_t*1.5 + k)
        d.ellipse([px-pr, py-pr, px+pr, py+pr], outline=accent_panel+(55,), width=2)
    # drifting sparkles
    for k in range(5):
        sxp = 120 + (k*190 + global_t*22) % (W-240)
        syp = 360 + (k*140 + math.sin(global_t*1.2+k)*40) % 860
        d.line([(sxp-6,syp),(sxp+6,syp)], fill=accent_panel+(70,), width=2)
        d.line([(sxp,syp-6),(sxp,syp+6)], fill=accent_panel+(70,), width=2)
    # parallax accent bar at bottom of stage
    bx = 120 + (math.sin(global_t*1.1) * 40)
    rr(d, [bx, 1268, bx+220, 1276], 4, fill=accent_panel+(60,))

    # (kept clean: no giant faint background shapes)
    if kind == "hook":
        accent = chapters[0]["accent"]
        seg_idx = 0; seg_prog = 0.0
        draw_progress(d, seg_idx, seg_prog, accent)
        # hook badge row
        badge_txt = hook.get("badge","PART 1")
        bw = 150 if part2 else 120
        rr(d, [68, 142, 68+bw, 180], 19, fill=accent+(255,))
        d.text((86, 148), badge_txt, font=fnt["pill"], fill=(255,255,255,255))
        d.text((W-68-d.textbbox((0,0),"12 PROMPTS",font=fnt["mid"])[2], 142), "12 PROMPTS", font=fnt["mid"], fill=INK+(255,))
        draw_title(d, fnt, hook["top"], hook["title"], accent)
        hook_scene(img, ImageDraw.Draw(img,"RGBA"), fnt, local, accent)
        draw_mascot(img, fnt, global_t, mood="happy", amp=amp, local=local)
        draw_terminal(img, fnt, seg["cmd"], seg["payoff"], accent, local)
        pop = ease_back(clamp01(local/0.28))
        if pop < 0.999:
            sc = 0.96 + 0.04*pop
            nw,nh = int(W*sc), int(H*sc)
            small = img.resize((nw,nh), Image.LANCZOS)
            canvas = Image.new("RGBA",(W,H),(0,0,0,0))
            canvas.paste(small, ((W-nw)//2, (H-nh)//2))
            img = canvas
        flat = Image.new("RGBA",(W,H),WHITE+(255,))
        flat.alpha_composite(img)
        return flat

    if kind == "outro":
        accent = OUTRO_ACCENT
        draw_progress(d, 4, 1.0, accent)
        pill = "ALL 12 READY" if part2 else "ALL 12 DONE"
        right = "SAVE + LAUNCH" if part2 else "SAVE + SHARE"
        rr(d, [68, 142, 270, 180], 19, fill=accent+(255,))
        d.text((85, 148), pill, font=fnt["pill"], fill=(255,255,255,255))
        rw = d.textbbox((0,0), right, font=fnt["mid"])[2]
        d.text((W-68-rw, 142), right, font=fnt["mid"], fill=INK+(255,))
        draw_title(d, fnt, None, seg["title"], accent)
        outro_scene(img, ImageDraw.Draw(img,"RGBA"), fnt, local, accent)
        draw_mascot(img, fnt, global_t, mood="proud", amp=amp, local=local)
        draw_terminal(img, fnt, seg["cmd"], seg["payoff"], accent, local)
        pop = ease_back(clamp01(local/0.28))
        if pop < 0.999:
            sc = 0.96 + 0.04*pop
            nw,nh = int(W*sc), int(H*sc)
            small = img.resize((nw,nh), Image.LANCZOS)
            canvas = Image.new("RGBA",(W,H),(0,0,0,0))
            canvas.paste(small, ((W-nw)//2, (H-nh)//2))
            img = canvas
        flat = Image.new("RGBA",(W,H),WHITE+(255,))
        flat.alpha_composite(img)
        return flat

    # prompt
    i = seg["i"]
    ch = seg["chapter"]
    accent = chapters[ch]["accent"]
    idx_in_ch = seg["idx_in_ch"]
    # progress: which chapter and how far within
    # chapter 0 covers prompts 0-2, chapter 1 3-5 etc
    chapter_prog = (idx_in_ch - 1 + clamp01(local / max(seg["dur"]-0.1,0.1))) / 3.0
    draw_progress(d, ch, chapter_prog, accent)
    draw_chapter_row(d, fnt, chapters[ch]["name"], idx_in_ch, accent)
    draw_title(d, fnt, None, seg["title"], accent)
    scene_funcs[i](img, ImageDraw.Draw(img,"RGBA"), fnt, local, accent)
    # moods: surprised on threats early, happy on fixes/outro, else neutral blink (no wink)
    threat = (part2 and seg.get('i') in (0,1,2,4,5,10)) or ((not part2) and ch==2 and idx_in_ch==1)
    fixed = local > 1.2
    if kind == 'outro':
        mood = 'happy'
    elif threat and not fixed:
        mood = 'surprised'
    elif fixed:
        mood = 'happy'
    else:
        mood = 'neutral'
    draw_mascot(img, fnt, global_t, mood=mood, amp=amp, local=local)
    draw_terminal(img, fnt, seg["cmd"], seg["payoff"], accent, local)
    # snappy spring pop entrance (0-0.3s) then settle
    pop = ease_back(clamp01(local/0.28))
    if pop < 0.999:
        sc = 0.96 + 0.04*pop
        nw,nh = int(W*sc), int(H*sc)
        small = img.resize((nw,nh), Image.LANCZOS)
        canvas = Image.new("RGBA",(W,H),(0,0,0,0))
        canvas.paste(small, ((W-nw)//2, (H-nh)//2))
        img = canvas
    flat = Image.new("RGBA",(W,H),WHITE+(255,))
    flat.alpha_composite(img)
    return flat


def render(out_path: str | Path, work_dir: str | Path | None = None, part2: bool=False) -> dict:
    out = Path(out_path)
    work = Path(work_dir) if work_dir else out.parent / "ai_app_12_prompts_work"
    frames_dir = work / "frames"
    voice_dir = work / "voice"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    voice_dir.mkdir(parents=True, exist_ok=True)

    segs = build_segments_part2() if part2 else build_segments()
    rate = "+22%" if part2 else "+15%"
    meta = synth_segments(segs, voice_dir, rate=rate)
    if part2:
        planned, total_dur = plan_timeline(meta, pad=0.06, gap=0.02, hook_min=1.7, outro_min=1.9, prompt_min=1.5)
        total_dur = round(total_dur + 0.20, 3)  # small tail
    else:
        planned, total_dur = plan_timeline(meta)
        total_dur = round(total_dur + 0.35, 3)  # small tail

    # proof table
    print("BEAT TABLE (idx | kind | tts_sec | beat_sec | text)")
    for i,seg in enumerate(planned):
        txt = seg.get("spoken","")
        words = txt.split()
        head = " ".join(words[:4])
        tail = " ".join(words[-4:]) if len(words)>4 else ""
        print(f"{i:2d} | {seg['kind']:6s} | tts={seg['tts_dur']:.3f}s | beat={seg['dur']:.3f}s | {head} ... {tail}")

    # SFX (aligned to transitions/transformations)
    sfx_events = []
    for seg in planned:
        st = seg["start"]
        sfx_events.append((st, "pop"))  # entrance
        cmd_len = len(seg["cmd"])
        for k in range(0, min(cmd_len, 28), 4):
            sfx_events.append((st + 0.05 + k*0.035, "type"))
        if seg["kind"]=="prompt":
            sfx_events.append((st+0.35, "whoosh"))
            sfx_events.append((st+1.0, "snap"))
            if part2:
                # per-beat transformation sfx
                p2map = {0:"lock",1:"shield",2:"snap",3:"pop",4:"shield",5:"snap",6:"whoosh",7:"pop",8:"pop",9:"pop",10:"lock",11:"rewind"}
                sfx_events.append((st+1.2, p2map.get(seg["i"], "snap")))
            else:
                if seg["i"] in (5,6): sfx_events.append((st+1.0, "shield" if seg["i"]==6 else "boing"))
                if seg["i"] == 9: sfx_events.append((st+0.5, "switch"))
        if seg["kind"]=="outro":
            sfx_events.append((st+0.5, "chime"))
            sfx_events.append((st+1.2, "click"))
            sfx_events.append((st+2.0, "celebrate"))
    sfx_wav = work / "sfx.wav"
    bed_wav = work / "bed.wav"
    make_sfx_wav(sfx_wav, sfx_events, total_dur)
    make_bed_wav(bed_wav, total_dur)

    # voice offsets
    seg_wavs = [(seg["wav"], seg["start"]) for seg in planned]
    mix_mp3 = work / "mix.mp3"
    mix_audio(seg_wavs, bed_wav, sfx_wav, mix_mp3, total_dur)

    # RMS envelopes for lip-sync
    for seg in planned:
        seg["_rms"] = wav_rms_envelope(Path(seg["wav"]), FPS)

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
    prev_seg_idx = -1
    prev_frame = None
    last_frame_by_seg = {}
    for fi in range(total_frames):
        t = fi / FPS
        # find segment
        seg = planned[-1]
        seg_idx = len(planned)-1
        local = max(0.0, t - seg["start"])
        for si,s in enumerate(planned):
            if s["start"] <= t < s["start"] + s["dur"] + 0.12:
                seg = s
                seg_idx = si
                local = max(0.0, t - s["start"])
                break
        # lip-sync amplitude from voice RMS
        rms = seg.get("_rms")
        if rms is not None and len(rms) > 0:
            ri = min(len(rms)-1, int(local * FPS))
            amp = float(rms[ri])
        else:
            amp = 0.0
        frame = draw_segment_frame(seg, local, t, fnt, amp=amp, part2=part2)
        # whip-push transition (0.18-0.22s) between beats
        if seg_idx > 0 and local < 0.22 and prev_frame is not None:
            p = clamp01(local/0.20)
            e = ease_out_expo(p)
            canvas = Image.new("RGBA",(W,H),WHITE+(255,))
            # outgoing: slide left + scale down + slight fade
            out_sc = 1.0 - 0.12*e
            ow,oh = int(W*out_sc), int(H*out_sc)
            out_img = prev_frame.resize((ow,oh), Image.LANCZOS)
            ox = int(-W*0.35*e + (W-ow)//2)
            oy = (H-oh)//2
            # smear: draw a faint stretched copy
            if p < 0.7:
                smear = out_img.copy()
                sm = smear.resize((max(10,ow+int(40*(1-p))), oh), Image.LANCZOS)
                canvas.paste(sm, (ox-int(20*(1-p)), oy), sm)
            canvas.paste(out_img, (ox, oy), out_img)
            # incoming: whip in from right with spring overshoot
            in_x = int((1.0 - ease_out_back(p, s=1.25)) * (W*0.28))
            in_sc = 0.94 + 0.06*ease_out_expo(p)
            iw,ih = int(W*in_sc), int(H*in_sc)
            in_img = frame.resize((iw,ih), Image.LANCZOS)
            ixp = in_x + (W-iw)//2
            iyp = (H-ih)//2
            canvas.paste(in_img, (ixp,iyp), in_img)
            frame = canvas.convert("RGBA")
        prev_frame = frame.copy()
        prev_seg_idx = seg_idx
        proc.stdin.write(frame.convert("RGBA").tobytes())
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg render failed rc={rc}")

    return {"out": str(out), "duration": total_dur, "frames": total_frames, "segments": len(planned)}



# ---------- PART 2 scenes ----------

def scene_p2_hook(img, d, fnt, local, accent):
    cx,cy=W//2,760
    # launchpad
    shadow_box(img,[cx-320,cy+120,cx+320,cy+260],r=20,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d=ImageDraw.Draw(img,'RGBA')
    d.rectangle([cx-18,cy-40,cx+18,cy+170], fill=(229,231,235,255), outline=(17,24,39,255), width=3)
    # rocket
    shake = math.sin(local*18)*3 if local < 1.2 else 0
    ry = cy-40 - ease_out(clamp01((local-1.8)/0.8))*30
    # body
    d.rounded_rectangle([cx-50+shake,ry-140,cx+50+shake,ry+60], radius=24, fill=(255,255,255,255), outline=(17,24,39,255), width=3)
    d.polygon([(cx-50+shake,ry-100),(cx+shake,ry-190),(cx+50+shake,ry-100)], fill=accent+(255,), outline=(17,24,39,255))
    d.ellipse([cx-22+shake,ry-70,cx+22+shake,ry-26], fill=(219,234,254,255), outline=(17,24,39,255), width=2)
    # fins
    d.polygon([(cx-50+shake,ry+10),(cx-90+shake,ry+80),(cx-50+shake,ry+60)], fill=(254,215,170,255), outline=(17,24,39,255))
    d.polygon([(cx+50+shake,ry+10),(cx+90+shake,ry+80),(cx+50+shake,ry+60)], fill=(254,215,170,255), outline=(17,24,39,255))
    # flame
    if local > 0.3:
        flick = 10*math.sin(local*30)
        d.polygon([(cx-20+shake,ry+60),(cx+shake,ry+110+flick),(cx+20+shake,ry+60)], fill=(251,146,60,255))
        d.polygon([(cx-10+shake,ry+60),(cx+shake,ry+92+flick*0.6),(cx+10+shake,ry+60)], fill=(253,224,71,255))
    # warning tags
    tags=[("LEAK!",cx-260,cy-120,(254,226,226,255),(220,38,38,255)),("SPAM!",cx+150,cy-180,(254,243,199,255),(217,119,6,255)),("FAIL!",cx+170,cy+20,(254,226,226,255),(220,38,38,255))]
    for i,(txt,tx,ty,fill,edge) in enumerate(tags):
        t0 = 0.2+i*0.15
        show = local > t0
        gone = local > 1.4 + i*0.15
        if show and not gone:
            ox = math.sin(local*20+i)*4
            rr(d,[tx+ox,ty,tx+140+ox,ty+54],12,fill=fill,outline=edge,width=3)
            bb=d.textbbox((0,0),txt,font=fnt["bodyb"])
            d.text((tx+70-(bb[2]-bb[0])/2+ox,ty+12),txt,font=fnt["bodyb"],fill=edge)
        elif gone:
            # snap/check
            a=int(255*clamp01((local-(1.4+i*0.15))/0.2))
            d.line([(tx+40,ty+28),(tx+58,ty+46),(tx+100,ty+4)], fill=(5,150,105,a), width=5)
    # checklist shield
    sp=ease_back(clamp01((local-1.6)/0.4))
    if sp>0.01:
        sx,sy=cx-260,cy+10
        sw,sh=150*sp,180*sp
        shadow_box(img,[sx,sy,sx+sw,sy+sh],r=18,fill=(255,255,255,255),outline=(5,150,105,255),width=3)
        d=ImageDraw.Draw(img,'RGBA')
        if sp>0.6:
            for j in range(3):
                yy=sy+28+j*42
                d.rectangle([sx+18,yy,sx+38,yy+20], outline=(5,150,105,255), width=2)
                d.line([(sx+22,yy+10),(sx+28,yy+16),(sx+36,yy+4)], fill=(5,150,105,255), width=2)
                rr(d,[sx+48,yy+4,sx+sw-18,yy+16],4,fill=(229,231,235,255))


def scene_hide_api_keys(img,d,fnt,local,accent):
    cx,cy=W//2,770
    # code window (chunky)
    shadow_box(img,[cx-430,cy-240,cx+20,cy+240],r=24,fill=(17,24,39,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    rr(d,[cx-430,cy-240,cx+20,cy-188],24,fill=(31,41,55,255))
    d.ellipse([cx-400,cy-222,cx-384,cy-206], fill=(239,68,68,255))
    d.ellipse([cx-374,cy-222,cx-358,cy-206], fill=(245,158,11,255))
    d.ellipse([cx-348,cy-222,cx-332,cy-206], fill=(34,197,94,255))
    for i,line in enumerate(["const app = init()", "const key = ", "fetch('/api')"]):
        d.text((cx-400, cy-150+i*70), line, font=fnt["mono"], fill=(203,213,225,255))
    # vault (hero)
    vx,vy=cx+260,cy-20
    shadow_box(img,[vx-120,vy-140,vx+150,vy+180],r=26,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    rr(d,[vx-120,vy-140,vx+150,vy-80],26,fill=(236,253,245,255))
    # lock icon
    d.rectangle([vx-20,vy-10,vx+60,vy+60], outline=accent+(255,), width=4, fill=(240,253,250,255))
    d.arc([vx-12,vy-60,vx+52,vy+10], 180, 360, fill=accent+(255,), width=4)
    d.ellipse([vx+14,vy+18,vx+26,vy+30], fill=accent+(255,))
    d.text((vx-60, vy+96), "SERVER VAULT", font=fnt["bodyb"], fill=accent+(255,))
    # key animation: shrinks and slides into vault slot, then disappears (no stray 123)
    p = clamp01((local-0.4)/0.9)
    danger = local < 1.1
    if p < 0.82:
        kx = lerp(cx-230, vx-30, ease_out(p))
        ky = lerp(cy-80, vy+10, ease_out(p))
        kw = lerp(210, 60, ease_out(p))
        kh = 44
        col = (239,68,68,255) if danger else (5,150,105,255)
        glow = 28 + 10*math.sin(local*10)
        if danger:
            d.ellipse([kx+kw/2-glow, ky+kh/2-glow, kx+kw/2+glow, ky+kh/2+glow], outline=(239,68,68,70), width=3)
        rr(d,[kx, ky, kx+kw, ky+kh],12,fill=(31,41,55,255),outline=col,width=3)
        # never show "123" near shackle; shrink label early
        label = "sk_live_" if p < 0.35 else "???"
        bb = d.textbbox((0,0), label, font=fnt["mono"])
        if bb[2]-bb[0] < kw-16:
            d.text((kx+10, ky+8), label, font=fnt["mono"], fill=col)
    else:
        # landed: check inside vault + clunk settle
        d.line([(vx-10,vy+24),(vx+8,vy+44),(vx+44,vy+2)], fill=(5,150,105,255), width=5)
    # danger/safe badge
    badge = "EXPOSED" if danger else "SECURED"
    bcol = (239,68,68,255) if danger else (5,150,105,255)
    bfill = (254,226,226,255) if danger else (220,252,231,255)
    rr(d,[cx-420,cy+150,cx-220,cy+206],14,fill=bfill,outline=bcol,width=3)
    d.text((cx-390,cy+164), badge, font=fnt["bodyb"], fill=bcol)


def scene_rate_limit(img,d,fnt,local,accent):
    cx,cy=W//2,780
    shx,shy = cam_shake(local, 0.85, dur=0.18, mag=6)
    cx += int(shx); cy += int(shy)
    # endpoint box (hero)
    shadow_box(img,[cx+80,cy-180,cx+420,cy+180],r=24,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    rr(d,[cx+80,cy-180,cx+420,cy-110],24,fill=(238,242,255,255))
    d.text((cx+190, cy-80), "/api", font=fnt["big"], fill=INK+(255,))
    # gate drops fast with squash/stretch
    drop = clamp01((local-0.6)/0.25)
    gate_y = lerp(cy-240, cy-10, ease_out_expo(drop))
    sxg, syg = (1.10,0.88) if 0.55 < local < 0.7 else (1.0,1.0)
    gw,gh = int(50*sxg), int(160*syg)
    shadow_box(img,[cx+20, gate_y-gh//2, cx+20+gw, gate_y+gh//2],r=10,fill=accent+(255,),outline=(17,24,39,255),width=3,shadow=(17,24,39,30), off=(4,4))
    d=ImageDraw.Draw(img,'RGBA')
    # rolling counter 999/s -> 60/min
    count_p = ease_in_out_cubic(clamp01((local-0.4)/1.0))
    val = int(lerp(999, 60, count_p))
    label = f"{val}/min" if count_p > 0.5 else f"{val}/s"
    pulse = 1 + 0.05*math.sin(local*6)
    bw2,bh2=int(132*pulse),int(54*pulse)
    rr(d,[cx-30-bw2//2, gate_y-150-bh2//2, cx-30+bw2//2, gate_y-150+bh2//2],14,fill=(254,243,199,255),outline=(17,24,39,255),width=3)
    bb=d.textbbox((0,0),label,font=fnt["bodyb"])
    d.text((cx-30-(bb[2]-bb[0])/2, gate_y-164), label, font=fnt["bodyb"], fill=accent+(255,))
    # bot arrows
    for i in range(12):
        t = (local*1.2 + i*0.1) % 1.0
        x = lerp(cx-420, cx+20, t)
        y = cy-140 + (i%6)*56 + math.sin(local*3+i)*6
        is_bot = i%3==0
        blocked = x > cx+0 and local > 0.8 and is_bot
        col = (239,68,68,230) if is_bot else (5,150,105,230)
        if blocked:
            x = cx-10 + math.sin(local*10+i)*8
            d.line([(x-16,y-16),(x+16,y+16)], fill=col, width=5)
            d.line([(x+16,y-16),(x-16,y+16)], fill=col, width=5)
        else:
            d.line([(x-26,y),(x+16,y)], fill=col, width=5)
            d.polygon([(x+16,y-10),(x+34,y),(x+16,y+10)], fill=col)
    # clean stream after gate (BELOW /api label, never crossing)
    if local>0.9:
        for i in range(5):
            t=(local*0.8+i*0.2)%1.0
            x=lerp(cx+120,cx+380,t)
            y=cy+80+math.sin(local*2+i)*16
            d.ellipse([x-8,y-8,x+8,y+8], fill=(5,150,105,230))

def scene_spam_guard(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # gate/shield (hero)
    shadow_box(img,[cx-60,cy-250,cx+320,cy+250],r=28,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    rr(d,[cx-60,cy-250,cx+320,cy-170],28,fill=(240,253,250,255))
    d.text((cx+50, cy-30), "HONEYPOT", font=fnt["mid"], fill=accent+(255,))
    # shield icon
    sx,sy=cx+130,cy-130
    d.polygon([(sx,sy-42),(sx+44,sy-20),(sx+44,sy+22),(sx,sy+52),(sx-44,sy+22),(sx-44,sy-20)], outline=accent+(255,), fill=(240,253,250,255), width=4)
    d.line([(sx-14,sy+4),(sx-2,sy+18),(sx+22,sy-14)], fill=accent+(255,), width=5)
    # bot cards bouncing
    for i in range(4):
        t = (local*0.7 + i*0.22) % 1.0
        x = lerp(cx-420, cx-90, t)
        y = cy-150 + i*90
        bounced = x > cx-120
        if bounced:
            bx = cx-120 - (t-0.62)*300
            shadow_box(img,[bx-90,y-28,bx+90,y+28],r=12,fill=(254,226,226,255),outline=(239,68,68,255),width=3,shadow=(17,24,39,30), off=(4,4))
            d=ImageDraw.Draw(img,'RGBA')
            d.text((bx-58,y-12), "bot@spam", font=fnt["smallb"], fill=(220,38,38,255))
            d.line([(bx+96,y-14),(bx+120,y+14)], fill=(239,68,68,255), width=4)
            d.line([(bx+120,y-14),(bx+96,y+14)], fill=(239,68,68,255), width=4)
        else:
            shadow_box(img,[x-90,y-28,x+90,y+28],r=12,fill=(254,226,226,255),outline=(239,68,68,255),width=3,shadow=(17,24,39,30), off=(4,4))
            d=ImageDraw.Draw(img,'RGBA')
            d.text((x-58,y-12), "bot@spam", font=fnt["smallb"], fill=(220,38,38,255))
    # real user passes
    ut = clamp01((local-0.6)/1.2)
    ux = lerp(cx-360, cx+380, ut)
    uy = cy+160
    shadow_box(img,[ux-80,uy-30,ux+80,uy+30],r=14,fill=(236,253,245,255),outline=(5,150,105,255),width=3,shadow=(17,24,39,30), off=(4,4))
    d=ImageDraw.Draw(img,'RGBA')
    d.text((ux-48,uy-12), "real@you", font=fnt["smallb"], fill=(5,120,87,255))
    if ux > cx+280:
        d.line([(ux+90,uy-2),(ux+106,uy+14),(ux+134,uy-16)], fill=(5,150,105,255), width=5)


def scene_auto_backups(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # cracked db (chunky)
    dbx,dby=cx-240,cy
    shake = math.sin(local*18)*4 if local<0.8 else 0
    shadow_box(img,[dbx-110+shake,dby-120,dbx+110+shake,dby+130],r=18,fill=(254,242,242,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    d.ellipse([dbx-110+shake,dby-140,dbx+110+shake,dby-70], fill=(254,226,226,255), outline=(239,68,68,255), width=4)
    d.ellipse([dbx-110+shake,dby+70,dbx+110+shake,dby+140], fill=(254,226,226,255), outline=(239,68,68,255), width=4)
    d.line([(dbx-20,dby-130),(dbx+16,dby-20),(dbx-12,dby+10),(dbx+28,dby+120)], fill=(239,68,68,255), width=5)
    d.text((dbx-36,dby-18), "DB", font=fnt["big"], fill=(220,38,38,255))
    # clock arrow
    ang = local*2.5
    ax,ay=cx+40,cy-100
    shadow_box(img,[ax-60,ay-60,ax+60,ay+60],r=60,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,30), off=(4,4))
    d=ImageDraw.Draw(img,'RGBA')
    d.line([(ax,ay),(ax+34*math.cos(ang),ay+34*math.sin(ang))], fill=accent+(255,), width=5)
    d.ellipse([ax-6,ay-6,ax+6,ay+6], fill=accent+(255,))
    # snapshots
    labels=["Day 1","Day 2","Day 3"]
    for i,lab in enumerate(labels):
        p = clamp01((local-0.6-i*0.35)/0.35)
        if p<=0: continue
        x=cx+150+i*100
        y=lerp(cy+170,cy-60+i*80, ease_out(p))
        shadow_box(img,[x-70,y-34,x+70,y+34],r=14,fill=(240,253,250,255),outline=(17,24,39,255),width=3,shadow=(17,24,39,30), off=(4,4))
        d=ImageDraw.Draw(img,'RGBA')
        d.text((x-32,y-12), lab, font=fnt["smallb"], fill=accent+(255,))
        if p>0.8:
            d.line([(x+42,y-4),(x+52,y+8),(x+70,y-16)], fill=(5,150,105,255), width=4)


def scene_input_validation(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # filter sieve (chunky)
    shadow_box(img,[cx-160,cy-210,cx+220,cy+250],r=24,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    rr(d,[cx-160,cy-210,cx+220,cy-150],24,fill=(240,253,250,255))
    d.text((cx-30,cy-196), "FILTER", font=fnt["bodyb"], fill=accent+(255,))
    for i in range(-6,9):
        x1=cx-150+i*30; y1=cy-140
        x2=x1+170; y2=cy+240
        d.line([(max(cx-150,min(cx+210,x1)),max(cy-140,y1)),(max(cx-150,min(cx+210,x2)),min(cy+240,y2))], fill=accent+(60,), width=2)
    # bad inputs bounce
    bad=[("<script>", -260, cy-90, (254,226,226,255),(239,68,68,255)), ("-$50", -260, cy+40, (254,226,226,255),(239,68,68,255))]
    for i,(txt,x0,y0,fill,edge) in enumerate(bad):
        t=(local*0.6 + i*0.25)%1.0
        x=lerp(cx-400,cx-60,t)
        bounced = x>cx-160
        if bounced:
            bx = cx-170 - (t-0.48)*340
            by = y0 - (t-0.48)*120
            shadow_box(img,[bx-75,by-28,bx+75,by+28],r=12,fill=fill,outline=(17,24,39,255),width=3,shadow=(17,24,39,30), off=(4,4))
            d=ImageDraw.Draw(img,'RGBA')
            d.text((bx-42,by-12),txt,font=fnt["smallb"],fill=edge)
            d.line([(bx+82,by-12),(bx+106,by+12)], fill=edge, width=4)
            d.line([(bx+106,by-12),(bx+82,by+12)], fill=edge, width=4)
        else:
            shadow_box(img,[x-75,y0-28,x+75,y0+28],r=12,fill=fill,outline=(239,68,68,255),width=3,shadow=(17,24,39,30), off=(4,4))
            d=ImageDraw.Draw(img,'RGBA')
            d.text((x-42,y0-12),txt,font=fnt["smallb"],fill=edge)
    # clean passes
    t=(local*0.5)%1.0
    x=lerp(cx-380,cx+380,t)
    y=cy+150
    shadow_box(img,[x-60,y-28,x+60,y+28],r=12,fill=(236,253,245,255),outline=(5,150,105,255),width=3,shadow=(17,24,39,30), off=(4,4))
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x-22,y-12),"$49",font=fnt["smallb"],fill=(5,120,87,255))
    if x>cx+230:
        d.line([(x+70,y-2),(x+84,y+14),(x+112,y-18)], fill=(5,150,105,255), width=5)


def scene_safe_uploads(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # scanner (chunky)
    shadow_box(img,[cx-320,cy-260,cx+320,cy+260],r=28,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    rr(d,[cx-320,cy-260,cx+320,cy-200],28,fill=(240,253,250,255))
    d.text((cx-120,cy-246), "UPLOAD SCANNER", font=fnt["bodyb"], fill=accent+(255,))
    scan_x = cx-290 + ((local*280) % 580)
    d.rectangle([scan_x-20,cy-190,scan_x+4,cy+240], fill=accent+(22,))
    d.line([(scan_x,cy-190),(scan_x,cy+240)], fill=accent+(200,), width=4)
    # files
    files=[("cat.exe", cx-150, cy-20, False), ("photo.png", cx+150, cy+90, True)]
    for name,fx,fy,good in files:
        bob=math.sin(local*2.2 + fx*0.01)*6
        col = (220,252,231,255) if good else (254,226,226,255)
        edge = (5,150,105,255) if good else (239,68,68,255)
        rr(d,[fx-120,fy-42+bob,fx+130,fy+42+bob],16,fill=col,outline=(17,24,39,255),width=3)
        rr(d,[fx-118,fy-40+bob,fx+128,fy+40+bob],15,fill=col,outline=edge,width=2)
        # file icon
        d.rectangle([fx-96,fy-20+bob,fx-68,fy+20+bob], outline=edge, width=3)
        d.line([(fx-82,fy-20+bob),(fx-68,fy-6+bob),(fx-82,fy-6+bob)], fill=edge, width=2)
        d.text((fx-56,fy-12+bob), name, font=fnt["bodyb"], fill=edge)
        scanned = abs(scan_x - fx) < 70 or local>1.0
        if scanned:
            if good:
                # checkmark with padding (well right of filename, no overlap on g)
                d.line([(fx+96,fy+2+bob),(fx+110,fy+18+bob),(fx+140,fy-16+bob)], fill=(5,150,105,255), width=5)
            else:
                bxoff = 84
                d.line([(fx+bxoff,fy-16+bob),(fx+bxoff+28,fy+16+bob)], fill=(239,68,68,255), width=5)
                d.line([(fx+bxoff+28,fy-16+bob),(fx+bxoff,fy+16+bob)], fill=(239,68,68,255), width=5)
                if local>0.9:
                    rr(d,[fx+10,fy-78+bob,fx+140,fy-44+bob],10,fill=(254,226,226,255),outline=(239,68,68,255),width=2)
                    d.text((fx+22,fy-72+bob), "BLOCKED", font=fnt["smallb"], fill=(239,68,68,255))


def scene_inbox_emails(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # spam bin
    shadow_box(img,[cx+170,cy+70,cx+390,cy+240],r=20,fill=(254,242,242,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    d.text((cx+230,cy+130), "SPAM", font=fnt["mid"], fill=(239,68,68,255))
    # inbox
    shadow_box(img,[cx+170,cy-240,cx+390,cy-70],r=20,fill=(236,253,245,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    d.text((cx+225,cy-176), "INBOX", font=fnt["mid"], fill=(5,150,105,255))
    # shield SPF/DKIM
    p=ease_out(clamp01((local-0.5)/0.6))
    sx,sy=cx-10,cy-20
    shadow_box(img,[sx-70,sy-90,sx+70,sy+110],r=18,fill=(238,242,255,255),outline=(17,24,39,255),width=3,shadow=(17,24,39,35), off=(5,5))
    d=ImageDraw.Draw(img,'RGBA')
    d.polygon([(sx,sy-60),(sx+58,sy-28),(sx+58,sy+36),(sx,sy+82),(sx-58,sy+36),(sx-58,sy-28)], outline=accent+(255,), fill=(238,242,255,255), width=4)
    if p>0.4:
        d.text((sx-26,sy-14), "SPF", font=fnt["smallb"], fill=accent+(255,))
        d.text((sx-34,sy+18), "DKIM", font=fnt["smallb"], fill=accent+(255,))
    # paper plane: arc UNDER inbox area, never crossing through INBOX text
    t=clamp01((local-0.2)/1.2)
    if t<1.0:
        px=lerp(cx-360,cx+250, t)
        # arc goes down then up, staying below inbox box (inbox top is cy-240, text around -176)
        py = lerp(cy+40,cy-140, ease_out(t)) + math.sin(t*math.pi)*180
        # clamp so it doesn't cross inbox letters zone
        if px > cx+120 and py < cy-40:
            py = cy-40 + (cy-40-py)*0.1
        # trail
        for k in range(6):
            kt=max(0,t-k*0.03)
            kx=lerp(cx-360,cx+250, kt)
            ky=lerp(cy+40,cy-140, ease_out(kt)) + math.sin(kt*math.pi)*180
            if kx > cx+120 and ky < cy-40: ky = cy-40 + (cy-40-ky)*0.1
            d.ellipse([kx-3,ky-3,kx+3,ky+3], fill=accent+(120- k*18,))
        d.polygon([(px-34,py),(px+36,py-12),(px-10,py+24)], fill=(255,255,255,255), outline=(17,24,39,255))
        d.line([(px-34,py),(px-4,py+5),(px+36,py-12)], fill=(17,24,39,255), width=2)
    else:
        # landed beside inbox label (not over text)
        px,py=cx+280,cy-110
        bob=math.sin(local*2)*4
        d.polygon([(px-34,py+bob),(px+36,py-12+bob),(px-10,py+24+bob)], fill=(220,252,231,255), outline=(5,150,105,255))
        d.line([(px+20,py+10+bob),(px+34,py+26+bob),(px+60,py-6+bob)], fill=(5,150,105,255), width=4)


def scene_seo_sitemap(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # search bar
    shadow_box(img,[cx-360,cy-240,cx+360,cy-140],r=34,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    mx,my=cx-300,cy-190
    d.ellipse([mx-18,my-18,mx+18,my+18], outline=accent+(255,), width=4)
    d.line([(mx+12,my+12),(mx+30,my+30)], fill=accent+(255,), width=4)
    d.text((cx-250,cy-208), "your ai app", font=fnt["body"], fill=(107,114,128,255))
    # beam
    p=ease_out(clamp01((local-0.4)/0.8))
    if p>0:
        beam_h = 340*p
        d.polygon([(cx-140,cy-140),(cx+140,cy-140),(cx+300,cy-140+beam_h),(cx-300,cy-140+beam_h)], fill=accent+(22,))
    # snippet card rising
    sp=ease_back(clamp01((local-0.8)/0.6))
    bob = math.sin(local*2.2)*5 if sp>0.95 else 0
    if sp>0.01:
        sy = lerp(cy+200, cy-60, sp) + bob
        shadow_box(img,[cx-360,sy,cx+360,sy+240],r=24,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        d.text((cx-320,sy+22), "www.yourapp.com", font=fnt["small"], fill=(5,150,105,255))
        d.text((cx-320,sy+58), "Your AI App - Launch Faster", font=fnt["bodyb"], fill=(37,99,235,255))
        rr(d,[cx-320,sy+112,cx+140,sy+132],6,fill=(229,231,235,255))
        rr(d,[cx-320,sy+148,cx+80,sy+168],6,fill=(229,231,235,255))
        rr(d,[cx-320,sy+184,cx+20,sy+204],6,fill=(229,231,235,255))
        # #1 badge
        pulse = 1 + 0.04*math.sin(local*5)
        bx0,by0=cx+210,sy+20
        rr(d,[bx0,by0,bx0+120*pulse,by0+70*pulse],16,fill=(254,243,199,255),outline=(17,24,39,255),width=4)
        d=ImageDraw.Draw(img,'RGBA')
        d.text((bx0+28,by0+16), "#1", font=fnt["mid"], fill=(180,83,9,255))


def scene_event_tracking(img,d,fnt,local,accent):
    cx,cy=W//2,800
    p=ease_out(clamp01((local-0.4)/0.7))
    # before: flat ??? (fades out fully before funnel appears)
    if p < 0.25:
        fade = int(255 * (1 - p/0.25))
        d.line([(cx-300,cy+140),(cx+300,cy+140)], fill=(209,213,219,fade), width=5)
        d.text((cx-60,cy+20), "???", font=fnt["big"], fill=(156,163,175,fade))
    # funnel (only after ??? gone)
    if p>0.35:
        a=int(255*clamp01((p-0.35)/0.4))
        stages=[("Visit",300,(219,234,254,255)),("Signup",210,(199,210,254,255)),("Paid",130,(165,180,252,255))]
        base_y=cy-190
        for i,(lab,w,col) in enumerate(stages):
            y=base_y+i*140
            # chunky card with comic shadow
            shadow_box(img,[cx-w,y,cx+w,y+96],r=18,fill=col,outline=(17,24,39,a),width=4,shadow=(17,24,39,35), off=(6,6))
            d=ImageDraw.Draw(img,'RGBA')
            bb=d.textbbox((0,0),lab,font=fnt["bodyb"])
            d.text((cx-(bb[2]-bb[0])/2,y+30), lab, font=fnt["bodyb"], fill=INK+(a,))
        # flowing dots (continuous ambient motion)
        for i in range(8):
            t=((local*0.55)+i*0.125)%1.0
            y=lerp(cy-170,cy+250,t)
            x=cx + math.sin(local*2.2+i)* (90*(1-t)+18)
            d.ellipse([x-7,y-7,x+7,y+7], fill=accent+(220,))


def scene_legal_pages(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # warning
    if local < 1.0:
        shadow_box(img,[cx-260,cy-220,cx+260,cy-100],r=20,fill=(254,242,242,255),outline=(239,68,68,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        d.text((cx-170,cy-182), "Stripe blocked!", font=fnt["mid"], fill=(220,38,38,255))
    # cards fan out
    cards=[("Privacy",-290),("Terms",0),("Cookies",290)]
    for i,(lab,ox) in enumerate(cards):
        p=ease_back(clamp01((local-0.6-i*0.2)/0.45))
        if p<=0: continue
        bob = math.sin(local*2+i)*4 if p>0.95 else 0
        x=cx+ox*p - 120
        y=cy-60 + (1-p)*70 + bob
        shadow_box(img,[x,y,x+240,y+290],r=22,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        rr(d,[x+20,y+24,x+100,y+100],12,fill=(254,243,199,255),outline=(245,158,11,255),width=2)
        for j in range(4):
            rr(d,[x+20,y+130+j*32,x+210-j*18,y+146+j*32],6,fill=(229,231,235,255))
        d.text((x+44,y+236), lab, font=fnt["bodyb"], fill=INK+(255,))
        d.line([(x+170,y+246),(x+186,y+264),(x+216,y+228)], fill=(5,150,105,255), width=5)


def scene_no_double_charge(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # pay button
    shadow_box(img,[cx-170,cy-200,cx+170,cy-100],r=20,fill=(79,70,229,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    d.text((cx-36,cy-166), "PAY", font=fnt["mid"], fill=(255,255,255,255))
    # cursor mashing
    tap = (int(local*4) % 2) == 0
    cux, cuy = cx+80, cy-90 + (8 if tap else 0)
    cursor=[(cux,cuy),(cux,cuy+36),(cux+10,cuy+28),(cux+18,cuy+42),(cux+24,cuy+38),(cux+16,cuy+24),(cux+30,cuy+24)]
    d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
    # ghost double charge (separated clearly)
    p=clamp01((local-0.3)/0.5)
    if p>0 and local < 1.6:
        cards=[(-210, "2x $29"), (210, "2x $29")]
        for i,(ox,label) in enumerate(cards):
            yy = cy-10 + i*6
            shadow_box(img,[cx+ox-120,yy-45,cx+ox+120,yy+45],r=16,fill=(254,226,226,255),outline=(239,68,68,255),width=3,shadow=(17,24,39,30), off=(4,4))
            d=ImageDraw.Draw(img,'RGBA')
            d.text((cx+ox-52,yy-16), label, font=fnt["bodyb"], fill=(220,38,38,255))
        rr(d,[cx-90,cy+70,cx+90,cy+118],14,fill=(254,226,226,255),outline=(239,68,68,255),width=2)
        d.text((cx-62,cy+80), "DOUBLE!", font=fnt["smallb"], fill=(239,68,68,255))
    # merged to one
    mp=ease_back(clamp01((local-1.5)/0.5))
    if mp>0.01:
        shadow_box(img,[cx-200,cy+20,cx+200,cy+200],r=22,fill=(236,253,245,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        if mp>0.6:
            d.text((cx-130,cy+58), "$29 Paid", font=fnt["mid"], fill=(5,120,87,255))
            # checkmark with padding after text
            d.line([(cx+80,cy+78),(cx+98,cy+100),(cx+136,cy+56)], fill=(5,150,105,255), width=5)
            rr(d,[cx-110,cy+132,cx+110,cy+170],12,fill=(220,252,231,255),outline=(5,150,105,255),width=2)
            d.text((cx-78,cy+138), "1 charge only", font=fnt["smallb"], fill=(5,120,87,255))


def scene_rollback(img,d,fnt,local,accent):
    cx,cy=W//2,780
    # broken version
    ang = local*2.2
    if local < 1.4:
        yoff = math.sin(local*8)*8
        shadow_box(img,[cx-220,cy-190+yoff,cx+220,cy-60+yoff],r=24,fill=(254,226,226,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        d.text((cx-110,cy-148+yoff), "v1.3 ERROR", font=fnt["mid"], fill=(220,38,38,255))
        # spinning down icon
        ax,ay=cx,cy+50
        for r in [52,36]:
            a1=math.degrees(ang); a2=a1+260
            d.arc([ax-r,ay-r,ax+r,ay+r], a1,a2, fill=(239,68,68,200), width=5)
    # rewind button
    bp=ease_back(clamp01((local-0.8)/0.4))
    if bp>0:
        bx,by=cx-110,cy+140
        shadow_box(img,[bx,by,bx+220,by+96],r=20,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        # rewind icon (spins subtly)
        wob=math.sin(local*4)*3
        d.polygon([(cx-30+wob,by+48),(cx+10+wob,by+20),(cx+10+wob,by+76)], fill=accent+(255,))
        d.polygon([(cx+10+wob,by+48),(cx+50+wob,by+20),(cx+50+wob,by+76)], fill=accent+(255,))
    # restored
    rp=ease_back(clamp01((local-1.6)/0.5))
    if rp>0.01:
        shadow_box(img,[cx-220,cy-240,cx+220,cy-100],r=24,fill=(236,253,245,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        d.text((cx-90,cy-194), "v1.2 LIVE", font=fnt["mid"], fill=(5,120,87,255))
        d.line([(cx+100,cy-164),(cx+118,cy-144),(cx+156,cy-186)], fill=(5,150,105,255), width=6)


def scene_p2_outro(img,d,fnt,local,accent):
    cx,cy=W//2,700
    # confetti
    rng=random.Random(99)
    cols=[(37,99,235),(234,88,12),(5,150,105),(124,58,237),(217,119,6),(236,72,153)]
    for i in range(80):
        x=rng.randint(80,W-80)
        y0=rng.randint(280,1280)
        yy=y0+(local*150+i*18)%1000
        if yy>1280: yy-=1000
        col=cols[i%len(cols)]
        sz=rng.randint(6,14)
        if i%3==0: d.ellipse([x-sz,yy-sz,x+sz,yy+sz], fill=col+(210,))
        elif i%3==1: d.rectangle([x-sz,yy-sz//2,x+sz,yy+sz//2], fill=col+(210,))
        else: d.polygon([(x,yy-sz),(x+sz,yy+sz),(x-sz,yy+sz)], fill=col+(200,))

    # SAVE bookmark ribbon (top)
    s=ease_back(clamp01(local/0.45))
    bx,by=cx-170,cy-260
    bw,bh=340*s,120*s
    shadow_box(img,[bx,by,bx+bw,by+bh],r=22,fill=(254,240,138,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    if s>0.5:
        ix,iy=bx+40,by+28
        pts=[(ix,iy),(ix,iy+64),(ix+18,iy+46),(ix+36,iy+64),(ix+36,iy)]
        d.line(pts+[pts[0]], fill=(180,83,9,255), width=4)
        d.text((bx+100, by+38), "SAVE", font=fnt["big"], fill=(120,53,15,255))

    # COMMENT HACK pill (stacked below SAVE with >=32px gap)
    p2=ease_back(clamp01((local-0.25)/0.35))
    py_pill = by + 120 + 44  # 44px gap
    if p2>0:
        px=cx-180
        rr(d,[px,py_pill,px+360,py_pill+64],32,fill=(124,58,237,255),outline=(17,24,39,255),width=3)
        t='COMMENT "HACK"'
        bb=d.textbbox((0,0),t,font=fnt["bodyb"])
        d.text((px+(360-(bb[2]-bb[0]))/2, py_pill+16), t, font=fnt["bodyb"], fill=(255,255,255,255))

    # FOLLOW button
    fp=ease_back(clamp01((local-0.6)/0.4))
    fy = py_pill + 64 + 60
    if fp>0:
        bw2=340*fp; bh2=90*fp
        fx=cx-bw2/2
        clicked=local>1.8
        shadow_box(img,[fx,fy,fx+bw2,fy+bh2],r=22,fill=((5,150,105,255) if clicked else (17,24,39,255)),outline=(17,24,39,255),width=4,shadow=(17,24,39,35), off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        if fp>0.7:
            label="FOLLOWING" if clicked else "FOLLOW"
            bb=d.textbbox((0,0),label,font=fnt["mid"])
            tx=cx-(bb[2]-bb[0])/2 - (22 if clicked else 0)
            d.text((tx, fy+22), label, font=fnt["mid"], fill=(255,255,255,255))
            if clicked:
                cxk=tx+(bb[2]-bb[0])+30
                d.line([(cxk-14,fy+46),(cxk-2,fy+60),(cxk+22,fy+28)], fill=(255,255,255,255), width=5)
    # animated cursor clicking FOLLOW (bezier arc, not straight line)
    def _bez(p0,p1,p2,t):
        u=1-t
        return (u*u*p0[0]+2*u*t*p1[0]+t*t*p2[0], u*u*p0[1]+2*u*t*p1[1]+t*t*p2[1])
    # target: right of FOLLOWING G
    label_ref = "FOLLOWING"
    bb_ref=d.textbbox((0,0),label_ref,font=fnt["mid"])
    tx_ref = cx-(bb_ref[2]-bb_ref[0])/2 - 22
    g_right = tx_ref + (bb_ref[2]-bb_ref[0])  # right edge of text
    rest_x = g_right + 72  # >=36px right of G
    rest_y = fy + 150
    click_x, click_y = cx+30, fy+42
    tcur = local
    if tcur < 1.7:
        p = ease_out(clamp01((tcur-0.8)/0.7))
        cux,cuy = _bez((cx+280, fy+180), (cx+260, fy-40), (click_x,click_y), p)
        press = 0
    elif tcur < 2.0:
        cux, cuy = click_x, click_y + (4 if int(tcur*12)%2==0 else 0)
        press = 1
    else:
        p = ease_out(clamp01((tcur-2.0)/0.45))
        cux,cuy = _bez((click_x,click_y), (cx+180, fy-20), (rest_x,rest_y), p)
        press = 0
    if local > 0.7:
        cursor=[(cux,cuy),(cux,cuy+40),(cux+12,cuy+30),(cux+20,cuy+46),(cux+28,cuy+42),(cux+18,cuy+26),(cux+34,cuy+26)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
        if press:
            d.ellipse([cux-18,cuy-18,cux+18,cuy+18], outline=(124,58,237,180), width=3)
            d.ellipse([cux-28,cuy-28,cux+28,cuy+28], outline=(124,58,237,100), width=2)

SCENE_FUNCS_P2 = [
    scene_hide_api_keys, scene_rate_limit, scene_spam_guard,
    scene_auto_backups, scene_input_validation, scene_safe_uploads,
    scene_inbox_emails, scene_seo_sitemap, scene_event_tracking,
    scene_legal_pages, scene_no_double_charge, scene_rollback,
]


def main():
    part2 = "--part2" in sys.argv
    v2 = "--v2" in sys.argv
    v3 = "--v3" in sys.argv
    if part2:
        if v3:
            name, workname = "ai_app_12_prompts_part2_white_v3.mp4", "work_part2_v3"
        elif v2:
            name, workname = "ai_app_12_prompts_part2_white_v2.mp4", "work_part2_v2"
        else:
            name, workname = "ai_app_12_prompts_part2_white.mp4", "work_part2"
        out = Path(r"F:\agentic-videos\exports") / name
        work = Path(r"F:\agentic-videos\exports\ai_app_12_prompts_assets") / workname
        report = render(out, work, part2=True)
    else:
        out = Path(r"F:\agentic-videos\exports\ai_app_12_prompts_part1_white_v3.mp4")
        work = Path(r"F:\agentic-videos\exports\ai_app_12_prompts_assets\work_v3")
        report = render(out, work, part2=False)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
