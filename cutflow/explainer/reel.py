"""Animated terminal explainer reel: PIL stage -> ffmpeg, config driven.

Config JSON (see docs): width/height/fps/duration, scenes with captions,
mascot states, terminal events and optional voice/foley audio.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from cutflow.explainer import mascot
from cutflow.utils import ensure_dir, ffmpeg

# ---------------------------------------------------------------- palette
BG = (18, 20, 32)
BG_CENTER = (31, 35, 58)
TERM_BG = (26, 29, 46)
TERM_HEAD = (37, 42, 64)
TERM_EDGE = (48, 54, 80)
TEXT = (230, 234, 242)
DIM = (139, 147, 167)
PINK = (255, 46, 126)
GREEN = (126, 231, 135)
ANSI = {
    "white": TEXT, "dim": DIM, "green": GREEN, "cyan": (86, 212, 221),
    "amber": (242, 201, 76), "magenta": (255, 123, 213), "red": (255, 107, 107),
    "blue": (110, 168, 254), "pink": PINK,
}
SR = 44100
MAX_CHARS = 64

# ---------------------------------------------------------------- fonts
def _font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    for c in candidates:
        p = Path(c)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except Exception:
                continue
    return ImageFont.load_default()


def fonts(cfg: dict) -> dict:
    mont = cfg.get("caption_font", r"F:\amv-studio-team-repo\assets\fonts\Montserrat-Bold.ttf")
    mono = cfg.get("mono_font", r"C:\Windows\Fonts\consola.ttf")
    mono_b = cfg.get("mono_bold_font", r"C:\Windows\Fonts\consolab.ttf")
    return {
        "caption": _font([mont, r"C:\Windows\Fonts\arialbd.ttf"], 86),
        "mono": _font([mono, r"C:\Windows\Fonts\consola.ttf"], 24),
        "mono_b": _font([mono_b, mono], 24),
        "mono_s": _font([mono], 20),
        "mono_xs": _font([mono], 15),
        "title": _font([mono_b, mono], 22),
        "pill": _font([mont, r"C:\Windows\Fonts\arialbd.ttf"], 44),
        "card": _font([mont, r"C:\Windows\Fonts\arialbd.ttf"], 60),
        "card_s": _font([mont, r"C:\Windows\Fonts\arialbd.ttf"], 26),
    }


# ---------------------------------------------------------------- stage
def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _spring(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c = 1.6
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def palette(cfg: dict) -> dict:
    p = cfg.get("palette") or {}

    def hexc(name: str, dflt: str) -> tuple[int, int, int]:
        v = str(p.get(name, dflt)).lstrip("#")
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))

    return {
        "bg": hexc("bg", "#0B0F19"), "center": hexc("center", "#162038"),
        "gold": hexc("gold", "#F6D365"), "cyan": hexc("cyan", "#38BDF8"),
        "pink": hexc("pink", "#FF2E7E"),
    }


def _background(w: int, h: int, cfg: dict | None = None) -> Image.Image:
    pal = palette(cfg or {})
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2, h * 0.40
    r = np.sqrt(((xx - cx) / (w * 0.78)) ** 2 + ((yy - cy) / (h * 0.62)) ** 2)
    t = np.clip(1.0 - r, 0.0, 1.0)[..., None] ** 1.7
    base = np.array(pal["bg"], dtype=np.float32)
    cen = np.array(pal["center"], dtype=np.float32)
    arr = base + (cen - base) * t
    # ambient studio spotlight behind the terminal (and one behind the mascot)
    for (gx, gy, rx, ry, col, amp) in (
        (w * 0.50, 560, w * 0.52, 520, (56, 100, 160), 20),
        (w * 0.84, 1030, w * 0.22, 300, (255, 46, 126), 10),
    ):
        g = np.exp(-(((xx - gx) / rx) ** 2 + ((yy - gy) / ry) ** 2) * 2.2)[..., None]
        arr += g * np.array(col, dtype=np.float32) * (amp / 255.0)
    rng = np.random.default_rng(7)
    arr += rng.normal(0, 1.6, (h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _terminal_rect(cfg: dict) -> tuple[int, int, int, int]:
    t = cfg.get("terminal", {})
    return (int(t.get("x", 80)), int(t.get("y", 170)),
            int(t.get("w", 920)), int(t.get("h", 760)))


KB_ROWS = ("1234567890-=", "qwertyuiop[]", "asdfghjkl;'", "zxcvbnm,./")


def keyboard_keys(w: int, h: int) -> list[dict]:
    """Deterministic 2.5D key layout: char -> rounded rect (used for draw + glow)."""
    cx = w // 2
    top_y, bot_y = 930, 1200
    top_w, bot_w = 950, 1015
    keys: list[dict] = []
    for row, chars in enumerate(KB_ROWS):
        fr = row / 3
        ty = top_y + 24 + row * 58
        row_w = top_w - 34 + (bot_w - top_w + 24) * fr
        gap = 7
        kh = 38 + row * 3
        units = len(chars) + (2.4 if row == 3 else 0)
        unit = (row_w - gap * (units + 1)) / units
        x = cx - row_w / 2 + gap
        for ch in chars:
            keys.append({"char": ch, "rect": (x, ty, x + unit, ty + kh)})
            x += unit + gap
        if row == 3:
            keys.append({"char": " ", "rect": (x, ty, x + unit * 2.4, ty + kh)})
    return keys


def _draw_keyboard(d: ImageDraw.ImageDraw, w: int, h: int) -> None:
    cx = w // 2
    top_y, bot_y = 930, 1200
    top_w, bot_w = 950, 1015
    d.polygon([(cx - top_w / 2, top_y), (cx + top_w / 2, top_y),
               (cx + bot_w / 2, bot_y), (cx - bot_w / 2, bot_y)], fill=(23, 27, 43))
    d.line([(cx - top_w / 2, top_y), (cx - bot_w / 2, bot_y)], fill=(40, 46, 70), width=2)
    d.line([(cx + top_w / 2, top_y), (cx + bot_w / 2, bot_y)], fill=(40, 46, 70), width=2)
    # underglow
    for i, (col, a) in enumerate(((PINK, 40), ((86, 212, 221), 30))):
        off = (i - 0.5) * 300
        d.rounded_rectangle([cx + off - 220, bot_y - 8, cx + off + 220, bot_y + 2],
                            radius=6, fill=col + (a,))
    for k in keyboard_keys(w, h):
        x0, y0, x1, y1 = [int(v) for v in k["rect"]]
        d.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=(45, 51, 78),
                            outline=(58, 64, 96), width=1)
        d.rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 10], radius=4, fill=(62, 70, 106))
        if k["char"] in "fj":
            d.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=(120, 42, 78))
        if k["char"] == " ":
            d.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=(38, 44, 70))
    # front lip
    d.rounded_rectangle([cx - bot_w / 2, bot_y - 18, cx + bot_w / 2, bot_y + 4],
                        radius=10, fill=(30, 35, 55))


def typed_glow(cfg: dict, t: float) -> dict[str, float]:
    """Characters currently being typed -> glow intensity (1 = just typed)."""
    lit: dict[str, float] = {}
    for ev in _events(cfg):
        if ev.get("kind") != "cmd":
            continue
        elapsed = t - float(ev["t"])
        if elapsed < 0:
            continue
        text = str(ev.get("text", ""))
        cps = float(ev.get("cps", 14))
        n = min(len(text), int(elapsed * cps))
        if n <= 0:
            continue
        frac = elapsed * cps - n
        inten = max(0.0, 1.0 - frac)
        if inten <= 0:
            continue
        ch = text[n - 1].lower()
        lit[ch] = max(lit.get(ch, 0.0), inten)
        if n >= 2:
            ch2 = text[n - 2].lower()
            lit[ch2] = max(lit.get(ch2, 0.0), 0.45 * inten)
    return lit


def draw_key_glow(frame: Image.Image, cfg: dict, t: float) -> None:
    lit = typed_glow(cfg, t)
    if not lit:
        return
    pal = palette(cfg)
    d = ImageDraw.Draw(frame, "RGBA")
    for k in keyboard_keys(*frame.size):
        ch = k["char"].lower()
        if ch not in lit:
            continue
        inten = lit[ch]
        col = pal["pink"] if ch in "aeiou" else pal["cyan"]
        x0, y0, x1, y1 = [int(v) for v in k["rect"]]
        d.rounded_rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], radius=7,
                            fill=col + (int(50 + 110 * inten),))
        d.rounded_rectangle([x0, y0, x1, y1], radius=6,
                            outline=col + (int(120 + 130 * inten),), width=2)


def _draw_terminal_shell(d: ImageDraw.ImageDraw, rect: tuple[int, int, int, int], f: dict) -> None:
    x, y, w, h = rect
    # shadow
    sh = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([40, 50, w + 40, h + 40], radius=34, fill=(0, 0, 0, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(18))
    # caller composites; handled in make_stage
    d.rounded_rectangle([x, y, x + w, y + h], radius=28, fill=TERM_BG, outline=TERM_EDGE, width=2)
    d.rounded_rectangle([x, y, x + w, y + 52], radius=28, fill=TERM_HEAD)
    d.rectangle([x, y + 26, x + w, y + 52], fill=TERM_HEAD)
    d.line([(x, y + 52), (x + w, y + 52)], fill=(48, 54, 78), width=1)
    for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
        d.ellipse([x + 22 + i * 26, y + 19, x + 36 + i * 26, y + 33], fill=col)
    title = "zsh"
    tw = d.textlength(title, font=f["title"])
    d.text((x + w / 2 - tw / 2, y + 15), title, font=f["title"], fill=(160, 168, 190))
    # VIP accent: gold -> cyan hairline under the header
    for i in range(w):
        fr = i / max(1, w - 1)
        col = (int(246 + (56 - 246) * fr), int(211 + (189 - 211) * fr), int(101 + (248 - 101) * fr))
        d.line([(x + i, y + 52), (x + i, y + 53)], fill=col)


def make_stage(cfg: dict, f: dict) -> Image.Image:
    w, h = int(cfg.get("width", 1080)), int(cfg.get("height", 1920))
    stage = _background(w, h, cfg)
    d = ImageDraw.Draw(stage)
    _draw_keyboard(d, w, h)
    x, y, tw, th = _terminal_rect(cfg)
    sh = Image.new("RGBA", (tw + 120, th + 120), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([60, 70, tw + 60, th + 50], radius=34, fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    stage.paste(sh, (x - 60, y - 60), sh)
    _draw_terminal_shell(d, (x, y, tw, th), f)
    return stage


# ---------------------------------------------------------------- terminal state
def _events(cfg: dict) -> list[dict]:
    evs: list[dict] = []
    for sc in cfg.get("scenes", []):
        for ev in sc.get("events", []):
            e = dict(ev)
            e["t"] = float(sc.get("start", 0)) + float(ev.get("t", 0))
            evs.append(e)
    evs.sort(key=lambda e: e["t"])
    return evs


def _scene_at(cfg: dict, t: float) -> dict:
    scenes = cfg.get("scenes", [])
    cur = scenes[0] if scenes else {}
    for sc in scenes:
        if t >= float(sc.get("start", 0)) - 1e-6:
            cur = sc
    return cur


def replay(events: list[dict], t: float, max_lines: int) -> list[dict]:
    lines: list[dict] = []
    for ev in events:
        if ev["t"] > t + 1e-9:
            break
        k = ev.get("kind")
        if k == "clear":
            lines = []
        elif k == "cmd":
            lines.append({"kind": "cmd", "text": ev.get("text", ""), "t0": ev["t"],
                          "cps": float(ev.get("cps", 14))})
        elif k == "out":
            rate = float(ev.get("rate", 120))
            n = min(len(ev.get("lines", [])), int((t - ev["t"]) * rate) + 1)
            for item in ev.get("lines", [])[:n]:
                lines.append({"kind": "text", "text": str(item[0]),
                              "color": str(item[1]) if len(item) > 1 else "white"})
        elif k == "progress":
            lines.append({"kind": "progress", "prefix": ev.get("prefix", ""),
                          "a": float(ev.get("from", 0)), "b": float(ev.get("to", 100)),
                          "t0": ev["t"], "dur": float(ev.get("dur", 2.0))})
    return lines[-max_lines:]


def _progress_text(line: dict, t: float) -> tuple[float, str]:
    p = _ease((t - line["t0"]) / max(1e-3, line["dur"]))
    pct = line["a"] + (line["b"] - line["a"]) * p
    pct = max(0.0, min(100.0, pct))
    width = 22
    filled = int(round(pct / 100 * width))
    bar = "[" + "=" * max(0, filled - 1) + (">" if filled < width else "=") + " " * max(0, width - filled) + "]"
    return pct, line["prefix"] + bar


def draw_terminal(frame: Image.Image, cfg: dict, f: dict, events: list[dict], t: float) -> None:
    x, y, w, h = _terminal_rect(cfg)
    d = ImageDraw.Draw(frame)
    pad = 32
    line_h = 33
    max_lines = (h - 52 - 20 - 24) // line_h
    lines = replay(events, t, max_lines)
    tx, ty = x + pad, y + 52 + 18
    for i, ln in enumerate(lines):
        yy = ty + i * line_h
        if ln["kind"] == "cmd":
            typed = ln["text"][: int(max(0.0, (t - ln["t0"]) * ln["cps"]))]
            d.text((tx, yy), "$", font=f["mono_b"], fill=GREEN)
            d.text((tx + 17, yy), typed, font=f["mono_b"], fill=TEXT)
            if (t - ln["t0"]) * ln["cps"] < len(ln["text"]) + 14:
                cx = tx + 17 + d.textlength(typed, font=f["mono_b"]) + 3
                if int(t * 3) % 2 == 0:
                    d.rectangle([cx, yy + 2, cx + 11, yy + 23], fill=(255, 123, 213))
        elif ln["kind"] == "progress":
            pct, bar = _progress_text(ln, t)
            pre = ln["prefix"]
            d.text((tx, yy), pre, font=f["mono"], fill=DIM)
            ox = tx + d.textlength(pre, font=f["mono"])
            d.text((ox, yy), bar, font=f["mono"], fill=(86, 212, 221))
            d.text((ox + d.textlength(bar, font=f["mono"]) + 8, yy), f"{int(pct):3d}%",
                   font=f["mono"], fill=(242, 201, 76))
        else:
            text = ln["text"][:MAX_CHARS]
            has_check = text.rstrip().endswith("✓")
            if has_check:
                text = text.rstrip()[:-1].rstrip()
            d.text((tx, yy), text, font=f["mono"], fill=ANSI.get(ln.get("color", "white"), TEXT))
            if has_check:
                xx = tx + d.textlength(text, font=f["mono"]) + 8
                d.line([xx, yy + 14, xx + 5, yy + 19, xx + 13, yy + 5],
                       fill=(126, 231, 135), width=3)


# ---------------------------------------------------------------- overlays
def _badges(cfg: dict, f: dict, t: float) -> list[dict]:
    out = []
    for sc in cfg.get("scenes", []):
        for ev in sc.get("events", []):
            if ev.get("kind") in {"check", "star", "speed_pill", "browser", "preview_card", "checklist",
                                  "caption_preview", "qa_card", "github_card", "punch_badge"}:
                tt = float(sc.get("start", 0)) + float(ev.get("t", 0))
                if tt <= t <= tt + float(ev.get("dur", 2.0)):
                    out.append({**ev, "abs_t": tt, "local": t - tt})
    return out


def _glass_card(td: ImageDraw.ImageDraw, box, radius: int = 24,
                border: tuple | None = None, shadow: bool = True) -> None:
    x0, y0, x1, y1 = [int(v) for v in box]
    if shadow:
        td.rounded_rectangle([x0 + 8, y0 + 12, x1 + 8, y1 + 12], radius=radius, fill=(0, 0, 0, 120))
    for yy in range(y0, y1):
        fr = (yy - y0) / max(1, y1 - y0)
        col = (int(18 + (27 - 18) * fr), int(23 + (35 - 23) * fr), int(36 + (54 - 36) * fr), 244)
        td.line([(x0, yy), (x1, yy)], fill=col)
    td.rounded_rectangle([x0, y0, x1, y1], radius=radius,
                         outline=border or (90, 104, 150, 200), width=2)


_FRAME_CACHE: dict[str, list[Image.Image]] = {}


def _load_frames(folder: str) -> list[Image.Image]:
    if folder not in _FRAME_CACHE:
        files = sorted(Path(folder).glob("*.png"))
        _FRAME_CACHE[folder] = [Image.open(p).convert("RGB") for p in files]
    return _FRAME_CACHE[folder]


def draw_overlays(frame: Image.Image, cfg: dict, f: dict, t: float) -> None:
    w, h = frame.size
    x, y, tw, th = _terminal_rect(cfg)
    pal = palette(cfg)
    d = ImageDraw.Draw(frame)
    for ov in _badges(cfg, f, t):
        k = ov["kind"]
        if k == "check":
            mascot.draw_check_badge(frame, x + tw - 34, y + 150, ov["local"])
        elif k == "star":
            mascot.draw_star_badge(frame, int(ov.get("x", w // 2)), int(ov.get("y", y + th // 2 - 30)),
                                   t, scale=float(ov.get("scale", 1.0)))
        elif k == "speed_pill":
            p = _spring(min(1.0, ov["local"] / 0.45))
            px = int(1240 - (1240 - 690) * p)
            py = y + 250
            label = ov.get("text", "5x SPEED")
            pw = 300
            d.rounded_rectangle([px - pw / 2, py, px + pw / 2, py + 84], radius=42,
                                fill=(255, 46, 126, 235), outline=(255, 160, 200), width=2)
            twd = d.textlength(label, font=f["pill"])
            d.text((px - twd / 2, py + 16), label, font=f["pill"], fill=(255, 255, 255))
            for i in range(3):
                lx = px - pw / 2 - 20 - i * 22
                d.line([(lx, py + 22 + i * 18), (lx - 14, py + 22 + i * 18)],
                       fill=(255, 46, 126, 120 - i * 30), width=4)
        elif k == "browser":
            p = _spring(min(1.0, ov["local"] / 0.55))
            cw, ch = 700, 330
            cx = w // 2
            cy = y + th - 330 + int((1 - p) * 90)
            alpha = _ease(min(1.0, ov["local"] / 0.3))
            tile = Image.new("RGBA", (cw + 40, ch + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            td.rounded_rectangle([20, 26, cw + 20, ch + 26], radius=24, fill=(0, 0, 0, 130))
            td.rounded_rectangle([16, 16, cw + 16, ch + 16], radius=24, fill=(30, 34, 51, 255),
                                 outline=(70, 78, 112), width=2)
            td.rounded_rectangle([16, 16, cw + 16, 66], radius=24, fill=(42, 47, 70))
            td.rectangle([16, 42, cw + 16, 66], fill=(42, 47, 70))
            for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
                td.ellipse([36 + i * 22, 32, 46 + i * 22, 42], fill=col)
            url = ov.get("url", "svenstaro.github.io/genact")
            td.text((110, 30), url, font=f["mono_s"], fill=(190, 198, 220))
            # live mini-terminal inside the preview card
            td.rounded_rectangle([40, 84, cw - 16, 226], radius=10,
                                 fill=(14, 18, 27, 255), outline=(48, 54, 80))
            logs = ov.get("lines") or []
            idx = int(max(0.0, ov["local"] - 0.15) * 2.6)
            visible = [str(x) for x in logs[idx: idx + 5]]
            for j, line in enumerate(visible):
                col = (126, 231, 135) if line.startswith("[ok") else (
                    (86, 212, 221) if line.startswith(("[web", "[wasm")) else (190, 198, 220))
                td.text((56, 96 + j * 25), line[:56], font=f["mono_xs"], fill=col)
            if int(ov["local"] * 3) % 2 == 0:
                cy2 = 96 + len(visible) * 25
                td.rectangle([56, cy2, 64, cy2 + 13], fill=(255, 123, 213))
            pill = ov.get("label", "WebAssembly")
            pw = td.textlength(pill, font=f["card_s"]) + 42
            td.rounded_rectangle([40, 248, 40 + pw, 292], radius=22, fill=(86, 212, 221, 50),
                                 outline=(86, 212, 221))
            td.text((61, 256), pill, font=f["card_s"], fill=(86, 212, 221))
            td.text((60 + pw, 260), "zero install", font=f["mono_s"], fill=DIM)
            td.ellipse([cw - 84, 244, cw - 20, 308], fill=(46, 190, 110))
            td.line([cw - 68, 276, cw - 56, 290, cw - 34, 262], fill=(255, 255, 255), width=6,
                    joint="curve")
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (cx - cw // 2 - 20, cy - 20), tile)
        elif k == "preview_card":
            p = _spring(min(1.0, ov["local"] / 0.55))
            cw, ch = 700, 470
            cx = w // 2
            cy = int(ov.get("y", 420)) + int((1 - p) * 80)
            alpha = _ease(min(1.0, ov["local"] / 0.3))
            tile = Image.new("RGBA", (cw + 40, ch + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, ch + 16], 24, border=pal["gold"] + (170,))
            td.rounded_rectangle([16, 16, cw + 16, 62], radius=24, fill=(34, 40, 62, 255))
            td.rectangle([16, 40, cw + 16, 62], fill=(34, 40, 62, 255))
            for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
                td.ellipse([36 + i * 22, 30, 46 + i * 22, 40], fill=col)
            td.text((110, 26), ov.get("title", "cutflow preview • split_top_card"),
                    font=f["mono_s"], fill=(200, 208, 228))
            frames = _load_frames(str(ov["frames"])) if ov.get("frames") else []
            if frames:
                idx = int(min(len(frames) - 1, max(0, ov["local"] * float(ov.get("clip_fps", 30)))))
                im = frames[idx]
                mask = Image.new("L", im.size, 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1],
                                                      radius=14, fill=255)
                tile.paste(im, (46, 78), mask)
            td.line([(46, 430), (cw - 30, 430)], fill=(70, 80, 116), width=1)
            td.text((46, 440), ov.get("label", "cinema_warm • 1 pass • -14.0 LUFS"),
                    font=f["mono_xs"], fill=DIM)
            td.ellipse([cw - 56, 442, cw - 30, 468], fill=(46, 190, 110))
            td.line([cw - 50, 456, cw - 44, 462, cw - 34, 450], fill=(255, 255, 255), width=3,
                    joint="curve")
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (cx - cw // 2 - 20, cy - 20), tile)
        elif k == "punch_badge":
            p = _spring(min(1.0, ov["local"] / 0.4))
            pw, ph = 300, 70
            px = int(1100 - (1100 - 640) * p)
            py = int(ov.get("y", 780))
            d.rounded_rectangle([px, py, px + pw, py + ph], radius=35,
                                fill=pal["gold"] + (240,), outline=(255, 255, 255, 180), width=2)
            label = ov.get("text", "108% PUNCH-IN")
            twd = d.textlength(label, font=f["mono_b"])
            d.text((px + (pw - twd) / 2, py + 20), label, font=f["mono_b"], fill=(24, 24, 30))
            for i in range(3):
                lx = px - 16 - i * 18
                d.line([(lx, py + 20 + i * 14), (lx - 12, py + 20 + i * 14)],
                       fill=pal["gold"] + (120 - i * 30,), width=3)
        elif k == "checklist":
            cw, chh = int(ov.get("w", 760)), int(ov.get("h", 420))
            ox, oy = int(ov.get("x", 70)), int(ov.get("y", 400))
            items = ov.get("items") or []
            times = ov.get("row_times") or []
            alpha = _ease(min(1.0, ov["local"] / 0.35))
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (130,))
            td.rectangle([40, 36, 100, 40], fill=pal["gold"])
            td.text((40, 50), str(ov.get("header", "CUTFLOW CORE")), font=f["card_s"],
                    fill=(255, 255, 255))
            active = sum(1 for rt in times if ov["local"] >= rt)
            badge = f"{active:02d}/{len(items):02d}"
            bw = td.textlength(badge, font=f["mono_b"]) + 28
            td.rounded_rectangle([cw - bw - 20, 40, cw - 20, 76], radius=14,
                                 fill=pal["gold"] + (235,))
            td.text((cw - bw - 6, 46), badge, font=f["mono_b"], fill=(20, 20, 20))
            row_h = (chh - 120) // max(1, len(items))
            for i, item in enumerate(items):
                ry = 100 + i * row_h
                on = i < active
                if on:
                    sw = _ease(min(1.0, (ov["local"] - times[i]) / 0.25))
                    hw = int((cw - 60) * sw)
                    td.rounded_rectangle([30, ry - 4, 30 + hw, ry + row_h - 12], radius=12,
                                         fill=pal["gold"] + (40,))
                    td.rectangle([30, ry - 4, 36, ry + row_h - 12], fill=pal["gold"] + (255,))
                td.text((46, ry), f"{i + 1:02d}", font=f["mono_b"],
                        fill=(pal["gold"] + (255,)) if on else (150, 156, 176, 255))
                td.text((100, ry), str(item), font=f["card_s"],
                        fill=(255, 255, 255, 255) if on else (200, 205, 220, 210))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "caption_preview":
            switch = float(ov.get("switch", 2.0))
            active = ov["local"] >= switch
            appear = _ease(min(1.0, ov["local"] / 0.3))
            cw, chh = 760, 84
            ox, oy = int(ov.get("x", 70)), int(ov.get("y", 840))
            tile = Image.new("RGBA", (cw + 20, chh + 20), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [10, 10, cw + 10, chh + 10], 22, border=(80, 90, 130, 160), shadow=False)
            td.text((30, 30), "CAPTION", font=f["mono_xs"], fill=DIM)
            sample = "BOXLESS CAPTIONS"
            twd = td.textlength(sample, font=f["card_s"])
            if not active:
                td.text((200, 24), sample, font=f["card_s"], fill=(255, 255, 255))
                td.line([(200, 62), (200 + twd, 62)], fill=pal["pink"] + (220,), width=4)
                label = "tiktok_pop"
            else:
                td.rounded_rectangle([190, 20, 190 + twd + 36, 68], radius=24,
                                     fill=pal["pink"] + (235,))
                td.text((208, 24), sample, font=f["card_s"], fill=(255, 255, 255))
                label = "active_pill"
            td.text((cw - 16 - td.textlength(label, font=f["mono_s"]), 34), label,
                    font=f["mono_s"], fill=pal["cyan"])
            if appear < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * appear)))
            frame.paste(tile, (ox - 10, oy - 10), tile)
        elif k == "qa_card":
            cw, chh = 720, 400
            ox, oy = int(ov.get("x", 60)), int(ov.get("y", 420))
            alpha = _ease(min(1.0, ov["local"] / 0.35))
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (140,))
            td.text((40, 36), "POST-RENDER QA", font=f["card_s"], fill=(255, 255, 255))
            td.rounded_rectangle([cw - 116, 30, cw - 10, 68], radius=16, fill=(46, 190, 110, 235))
            td.text((cw - 104, 36), "9/9", font=f["mono_b"], fill=(255, 255, 255))
            for i, row in enumerate(ov.get("rows") or []):
                at = float(row.get("at", i * 0.6))
                if ov["local"] < at:
                    continue
                pp = _spring(min(1.0, (ov["local"] - at) / 0.3))
                ry = 100 + i * 88
                td.rounded_rectangle([36, ry, cw - 20, ry + 70], radius=16, fill=(28, 34, 54, 230))
                td.text((56, ry + 18), str(row.get("text", "")), font=f["card_s"],
                        fill=(230, 235, 245))
                r = 20 * pp
                if r > 1:
                    td.ellipse([cw - 90 - r, ry + 35 - r, cw - 90 + r, ry + 35 + r],
                               fill=(46, 190, 110))
                    td.line([cw - 100, ry + 35, cw - 93, ry + 42, cw - 79, ry + 27],
                            fill=(255, 255, 255), width=4, joint="curve")
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "github_card":
            cw, chh = 700, 380
            ox, oy = int(ov.get("x", 80)), int(ov.get("y", 430))
            alpha = _ease(min(1.0, ov["local"] / 0.35))
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["pink"] + (150,))
            td.text((40, 34), "GITHUB", font=f["mono_s"], fill=pal["cyan"])
            td.text((40, 78), "github.com/", font=f["card_s"], fill=(200, 206, 224))
            td.text((40, 112), "carnoba/cutflow", font=f["card"], fill=(255, 255, 255))
            px = 40
            for pl in (ov.get("pills") or ["MIT", "v2.5.0", "CLI + MCP"]):
                pw = td.textlength(pl, font=f["mono_s"]) + 30
                td.rounded_rectangle([px, 212, px + pw, 252], radius=20, fill=(38, 44, 70),
                                     outline=(70, 80, 116))
                td.text((px + 15, 218), pl, font=f["mono_s"], fill=(210, 216, 232))
                px += pw + 12
            td.text((40, 292), "Open source • free forever", font=f["mono_s"], fill=DIM)
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                rr = 26 if i % 2 == 0 else 11
                pts.append((cw - 90 + math.cos(ang) * rr, 304 + math.sin(ang) * rr))
            td.polygon(pts, fill=pal["gold"] + (255,))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)


# ---------------------------------------------------------------- captions
def _words_for_scene(cfg: dict, voice: dict | None, idx: int) -> list[tuple[str, float]]:
    out = []
    if voice and idx < len(voice.get("beats", [])):
        b = voice["beats"][idx]
        for wd in b.get("words", []):
            out.append((wd["word"], float(b.get("start", 0)) + float(wd["start"])))
    return out


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def caption_at(scene: dict, rel: float) -> tuple[list, float]:
    """Caption lines + appear time (absolute) for a scene-relative time.

    Supports a single `caption` or timed sub-captions: `captions: [{at, lines}]`.
    """
    start = float(scene.get("start", 0))
    entries = scene.get("captions")
    if entries:
        cur = entries[0]
        for e in entries:
            if rel >= float(e.get("at", 0)) - 1e-6:
                cur = e
        return cur.get("lines") or [], start + float(cur.get("at", 0))
    return scene.get("caption") or [], start


def draw_captions(frame: Image.Image, cfg: dict, f: dict, t: float, voice: dict | None) -> None:
    scenes = cfg.get("scenes", [])
    idx = 0
    for i, sc in enumerate(scenes):
        if t >= float(sc.get("start", 0)) - 1e-6:
            idx = i
    sc = scenes[idx]
    lines, appear = caption_at(sc, t - float(sc.get("start", 0)))
    if not lines:
        return
    w = frame.size[0]
    words = _words_for_scene(cfg, voice, idx)
    base_y = int(sc.get("caption_y", 1470))
    for li, parts in enumerate(lines[:2]):
        delay = li * 0.09
        p = _ease((t - appear - delay) / 0.34)
        if p <= 0:
            continue
        tile_h = 130
        tile = Image.new("RGBA", (w, tile_h), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile)
        font = f["caption"]
        widths = [td.textlength(str(pt[0]), font=font) for pt in parts]
        total = sum(widths)
        xx = w / 2 - total / 2
        y = 8 + int((1 - p) * 36)
        for (text, color), wd in zip(parts, widths):
            col = PINK if str(color) == "pink" else (255, 255, 255)
            pulse = 0.0
            if str(color) == "pink":
                keys = [_norm(x) for x in str(text).split() if _norm(x)]
                for word, wt in words:
                    nw = _norm(word)
                    if any(k and (k in nw or nw in k) for k in keys):
                        dd = abs(t - wt)
                        if dd < 0.45:
                            pulse = max(pulse, 1.0 - dd / 0.45)
            if pulse > 0:
                for k in range(3):
                    td.text((xx + k, y - k), str(text), font=font,
                            fill=col + (int(60 * pulse),))
            td.text((xx, y), str(text), font=font, fill=col + (255,))
            xx += wd
        tile.putalpha(tile.getchannel("A").point(lambda a, pp=p: int(a * pp)))
        frame.paste(tile, (0, base_y + li * 122), tile)


# ---------------------------------------------------------------- audio
def _decode(path: Path, sr: int = SR) -> np.ndarray:
    p = subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-i", str(path),
                        "-f", "f32le", "-ac", "2", "-ar", str(sr), "pipe:1"],
                       capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return np.zeros((0, 2), dtype=np.float32)
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).copy()


def _bed(dur: float, sr: int = SR) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n) / sr
    out = np.zeros((n, 2), dtype=np.float32)
    chords = [
        [220.00, 261.63, 329.63, 392.00],
        [174.61, 220.00, 261.63, 329.63],
        [130.81, 164.81, 196.00, 246.94],
        [196.00, 246.94, 293.66, 392.00],
    ]
    seg = dur / len(chords)
    for i, notes in enumerate(chords):
        a, b = i * seg, min(dur, (i + 1) * seg)
        m = (t >= a) & (t < b)
        if not m.any():
            continue
        tt = t[m]
        env = np.minimum(1.0, (tt - a) / 0.8) * np.minimum(1.0, (b - tt) / 1.2)
        amp = env * (0.55 + 0.45 * np.sin(2 * math.pi * 0.13 * tt))
        for j, fq in enumerate(notes):
            sig = np.sin(2 * math.pi * fq * tt + j * 0.7) * 0.010
            sig += np.sin(2 * math.pi * fq * 2.001 * tt) * 0.003
            out[m, 0] += (sig * amp).astype(np.float32)
            out[m, 1] += (sig * amp * (0.9 + 0.1 * math.sin(j))).astype(np.float32)
    # slow heartbeat kick
    step = 1.4
    for k in range(int(dur / step) + 1):
        s0 = int(k * step * sr)
        ln = int(0.25 * sr)
        if s0 >= n:
            break
        ln = min(ln, n - s0)
        kt = np.arange(ln) / sr
        kick = (np.sin(2 * math.pi * 58 * kt) * np.exp(-16 * kt) * 0.05).astype(np.float32)
        out[s0:s0 + ln, 0] += kick
        out[s0:s0 + ln, 1] += kick
    # continuous warm drone: keeps the bed alive between sentences
    drone = (np.sin(2 * math.pi * 55.0 * t) * 0.010
             + np.sin(2 * math.pi * 110.0 * t + 0.6) * 0.005
             + np.sin(2 * math.pi * 164.81 * t + 1.2) * 0.003).astype(np.float32)
    out[:, 0] += drone
    out[:, 1] += drone
    # vinyl air
    rng = np.random.default_rng(3)
    air = rng.standard_normal(n).astype(np.float32) * 0.0016
    out[:, 0] += air
    out[:, 1] += np.roll(air, 31)
    return out


def _place(track: np.ndarray, clip: np.ndarray, at: float, sr: int = SR) -> None:
    s = int(round(at * sr))
    if s >= len(track) or len(clip) == 0:
        return
    e = min(len(track), s + len(clip))
    track[s:e] += clip[: e - s]


def load_voice_meta(cfg: dict) -> list[dict]:
    vdir = Path((cfg.get("voice") or {}).get("dir", ""))
    p = vdir / "voice_meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def build_voice_track(cfg: dict, sr: int = SR) -> np.ndarray:
    dur = float(cfg.get("duration", 27.0))
    starts = (cfg.get("voice") or {}).get("beat_starts", [])
    track = np.zeros((int(dur * sr), 2), dtype=np.float32)
    for i, beat in enumerate(load_voice_meta(cfg)):
        if i >= len(starts):
            break
        _place(track, _decode(Path(beat["mp3"]), sr=sr), float(starts[i]), sr=sr)
    return track


def word_times(cfg: dict) -> list[float]:
    starts = (cfg.get("voice") or {}).get("beat_starts", [])
    out: list[float] = []
    for i, b in enumerate(load_voice_meta(cfg)):
        if i >= len(starts):
            break
        out += [float(starts[i]) + float(wd["start"]) for wd in b.get("words", [])]
    return sorted(out)


def lip_levels(voice_track: np.ndarray, words: list[float], fps: int, dur: float,
               sr: int = SR) -> np.ndarray:
    """Per-frame mouth openness (0..1) from voice RMS + word-boundary pulses."""
    mono = voice_track.mean(axis=1) if voice_track.ndim > 1 else voice_track
    hop = max(1, int(sr * 0.01))
    n = len(mono) // hop
    if n == 0:
        return np.zeros(max(1, int(dur * fps)), dtype=np.float32)
    rms = np.sqrt(np.mean(mono[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    speech = rms[rms > 1e-4]
    ref = float(np.percentile(speech, 90)) if speech.size else 1.0
    norm = np.clip(rms / (ref + 1e-9), 0.0, 1.0)
    pulse = np.zeros(n, dtype=np.float32)
    for wt in words:
        i0 = int(wt / 0.01)
        for k in range(28):
            idx = i0 + k
            if 0 <= idx < n:
                pulse[idx] = max(pulse[idx], 0.55 * math.exp(-k * 0.01 / 0.085))
    val = np.clip(norm + 0.55 * pulse, 0.0, 1.0)
    out = np.zeros(n, dtype=np.float32)
    prev = 0.0
    for i, v in enumerate(val):
        prev += (float(v) - prev) * 0.38
        out[i] = prev
    tgrid = np.arange(max(1, int(dur * fps))) / fps
    return np.interp(tgrid, np.arange(n) * 0.01, out).astype(np.float32)


def build_audio(cfg: dict, workdir: Path, voice_track: np.ndarray | None = None) -> Path:
    dur = float(cfg.get("duration", 27.0))
    n = int(dur * SR)
    mix = np.zeros((n, 2), dtype=np.float32)
    voice_cfg = cfg.get("voice") or {}
    vt = voice_track if voice_track is not None else build_voice_track(cfg)
    if len(vt):
        m = min(n, len(vt))
        mix[:m] += vt[:m]
    bed = _bed(dur) * float(voice_cfg.get("bed_gain", 0.32))
    duck_db = float(voice_cfg.get("duck_db", 0.0))
    if duck_db < 0 and len(vt):
        # sidechain-style ducking of the bed under speech
        mono = np.abs(vt[:n].mean(axis=1)) if vt.ndim > 1 else np.abs(vt[:n])
        hop = int(SR * 0.02)
        nf = max(1, len(mono) // hop)
        env = np.sqrt(np.mean(mono[: nf * hop].reshape(nf, hop) ** 2, axis=1) + 1e-12)
        env = np.convolve(env, np.ones(5) / 5, mode="same")
        duck = 10 ** ((duck_db / 20.0) * np.clip(env / 0.04, 0, 1))
        duck_full = np.interp(np.arange(n) / SR, np.arange(nf) * 0.02, duck)
        bed *= duck_full[:n, None]
    mix += bed

    # foley: key clicks while typing + pops on UI events
    from cutflow import sfx_engine
    for ev in _events(cfg):
        k = ev.get("kind")
        if k == "cmd":
            text = ev.get("text", "")
            cps = float(ev.get("cps", 14))
            for ci in range(0, len(text), 3):
                clip = sfx_engine.click(sr=SR) * 0.5
                _place(mix, np.stack([clip, clip], axis=1), ev["t"] + ci / cps)
        elif k in {"check", "star", "browser", "speed_pill"}:
            kind = "pop" if k in {"check", "star"} else "whoosh"
            clip = sfx_engine.GENERATORS[kind](sr=SR) * 0.7
            _place(mix, np.stack([clip, clip], axis=1), ev["t"])

    # explicit layered SFX cues: [{kind, t, gain}]
    for cue in cfg.get("sfx") or []:
        kind = str(cue.get("kind", ""))
        if kind not in sfx_engine.GENERATORS:
            continue
        clip = sfx_engine.GENERATORS[kind](sr=SR) * float(cue.get("gain", 0.7))
        _place(mix, np.stack([clip, clip], axis=1), float(cue.get("t", 0.0)))

    mix = np.clip(mix, -1.0, 1.0)
    raw = workdir / "mix_raw.wav"
    _write_wav(raw, mix)
    master = workdir / "master.wav"
    _loudnorm(raw, master)
    return master


def _write_wav(path: Path, audio: np.ndarray, sr: int = SR) -> None:
    ensure_dir(path.parent)
    pcm = np.clip(audio, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((pcm * 32767).astype(np.int16).tobytes())


def _loudnorm(src: Path, out: Path, target: float = -14.0, tp: float = -1.5) -> dict:
    p = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-i", str(src), "-af",
                        f"loudnorm=I={target}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    data = {}
    for block in re.findall(r"\{[^{}]*\}", p.stderr or ""):
        try:
            d = json.loads(block)
            if "input_i" in d:
                data = d
                break
        except Exception:
            pass
    if not data:
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(src), str(out)], check=True)
        return {}
    af = (f"loudnorm=I={target}:TP={tp}:LRA=11:measured_I={data['input_i']}:"
          f"measured_TP={data['input_tp']}:measured_LRA={data['input_lra']}:"
          f"measured_thresh={data['input_thresh']}:offset={data['target_offset']}:linear=true,"
          f"alimiter=limit=0.841:level=false")
    subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", af,
                    "-ar", str(SR), "-ac", "2", str(out)], check=True)
    return data


# ---------------------------------------------------------------- render
def camera_at(cfg: dict, t: float) -> tuple[float, int, int]:
    """Eased 100% -> 105% push-in per scene, plus micro-shake on 5x SPEED."""
    sc = _scene_at(cfg, t)
    start = float(sc.get("start", 0))
    zoom = 1.0 + 0.05 * _ease(min(1.0, max(0.0, t - start) / 2.2))
    dx = dy = 0
    shake_t = None
    for ev in sc.get("events", []):
        if ev.get("kind") == "speed_pill":
            shake_t = start + float(ev.get("t", 0))
    if shake_t is not None and t >= shake_t:
        amp = 8.0 * math.exp(-(t - shake_t) * 3.5)
        if amp > 0.2:
            dx = int(math.sin(t * 90) * amp)
            dy = int(math.cos(t * 77) * amp)
    return zoom, dx, dy


def apply_camera(frame: Image.Image, zoom: float, dx: int = 0, dy: int = 0) -> Image.Image:
    if zoom <= 1.0001 and dx == 0 and dy == 0:
        return frame
    w, h = frame.size
    cw, ch = int(round(w / zoom)), int(round(h / zoom))
    x0 = max(0, min(w - cw, (w - cw) // 2 + dx))
    y0 = max(0, min(h - ch, (h - ch) // 2 + dy))
    return frame.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.BILINEAR)


def render(cfg: dict, out: Path, workdir: Path, clean: bool = True) -> dict:
    w, h = int(cfg.get("width", 1080)), int(cfg.get("height", 1920))
    fps = int(cfg.get("fps", 60))
    dur = float(cfg.get("duration", 27.0))
    ensure_dir(workdir)
    f = fonts(cfg)
    stage = make_stage(cfg, f)
    events = _events(cfg)
    voice = None
    vmeta = Path((cfg.get("voice") or {}).get("dir", "")) / "voice_meta.json"
    starts = (cfg.get("voice") or {}).get("beat_starts", [])
    if vmeta.exists():
        data = json.loads(vmeta.read_text(encoding="utf-8"))
        voice = {"beats": [{"start": starts[i] if i < len(starts) else 0, **b}
                           for i, b in enumerate(data)]}
    voice_track = build_voice_track(cfg)
    mouths = lip_levels(voice_track, word_times(cfg), fps, dur)
    mx = int(cfg.get("mascot_x", 900))
    feet = int(cfg.get("mascot_feet", 1196))
    mscale = float(cfg.get("mascot_scale", 1.22))

    video = workdir / "video.mp4"
    total = int(round(dur * fps))
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(video)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(total):
            t = i / fps
            frame = stage.copy()
            draw_terminal(frame, cfg, f, events, t)
            draw_overlays(frame, cfg, f, t)
            draw_key_glow(frame, cfg, t)
            sc = _scene_at(cfg, t)
            state = "idle"
            for m in sc.get("mascot", []):
                if t >= float(sc.get("start", 0)) + float(m.get("t", 0)):
                    state = str(m.get("state", "idle"))
            mouth = float(mouths[i]) if i < len(mouths) else 0.0
            head_dy = -2.2 * math.sin(t * 7.5) * mouth
            tilt = 1.6 * math.sin(t * 3.4) * mouth
            if state == "cool":
                tilt += 2.0 * math.sin(t * 4.0)
            if state == "proud":
                head_dy += 2.0 * math.sin(t * 2.4)
            mascot.draw_spotlight(frame, mx, feet - int(150 * mscale))
            mascot.draw_mascot(frame, mx, feet, t, state, mouth=mouth, scale=mscale,
                               tilt=tilt, head_dy=head_dy,
                               blink_period=float(cfg.get("blink_period", 2.8)))
            draw_captions(frame, cfg, f, t, voice)
            zoom, cdx, cdy = camera_at(cfg, t)
            frame = apply_camera(frame, zoom, cdx, cdy)
            proc.stdin.write(frame.tobytes())
    finally:
        if proc.stdin:
            proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        rc = proc.wait()
        if rc != 0:
            raise SystemExit(f"ffmpeg encode failed: {err.decode('utf-8', 'replace')[-1200:]}")

    master = build_audio(cfg, workdir, voice_track=voice_track)
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(video), "-i", str(master),
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", str(SR), "-shortest", "-movflags", "+faststart", str(out)], check=True)
    report = {"out": str(out), "width": w, "height": h, "fps": fps, "duration": dur,
              "frames": total, "video": str(video), "audio": str(master)}
    (workdir / "explainer_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if clean:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)
    return report


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Render an animated terminal explainer reel from JSON.")
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--no-clean", action="store_true")
    args = ap.parse_args(argv)
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    workdir = args.workdir or Path(args.out).with_suffix("").with_name(Path(args.out).stem + ".work")
    rep = render(cfg, Path(args.out), Path(workdir), clean=not args.no_clean)
    print(f"explainer {rep['frames']} frames @ {rep['fps']}fps -> {rep['out']}")


if __name__ == "__main__":
    main()
