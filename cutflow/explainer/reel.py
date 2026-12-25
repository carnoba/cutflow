"""Animated terminal explainer reel: PIL stage -> ffmpeg, config driven.

Config JSON (see docs): width/height/fps/duration, scenes with captions,
mascot states, terminal events and optional voice/foley audio.
"""
from __future__ import annotations

import argparse
import json
import math
import os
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


def package_font(name: str) -> Path:
    """Font bundled inside the installed package (wheel/sdist safe)."""
    return Path(__file__).resolve().parents[1] / "assets" / "fonts" / name


def _mono_candidates(bold: bool = False) -> list[str]:
    win = "C:/Windows/Fonts"
    mac = "/System/Library/Fonts"
    linux = "/usr/share/fonts/truetype"
    out = []
    if bold:
        out += [f"{win}/consolab.ttf", f"{win}/consola.ttf"]
        out += [f"{mac}/Menlo.ttc", f"{mac}/Monaco.ttf"]
        out += [f"{linux}/dejavu/DejaVuSansMono-Bold.ttf", f"{linux}/liberation/LiberationMono-Bold.ttf",
                f"{linux}/ubuntu/UbuntuMono-B.ttf"]
    else:
        out += [f"{win}/consola.ttf", f"{mac}/Menlo.ttc", f"{mac}/Monaco.ttf",
                f"{linux}/dejavu/DejaVuSansMono.ttf", f"{linux}/liberation/LiberationMono-Regular.ttf",
                f"{linux}/ubuntu/UbuntuMono-R.ttf"]
    return out


def _sans_bold_candidates() -> list[str]:
    return [
        "C:/Windows/Fonts/arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]


def fonts(cfg: dict) -> dict:
    mont = str(cfg.get("caption_font") or package_font("Montserrat-Bold.ttf"))
    mono_all = ([str(cfg["mono_font"])] if cfg.get("mono_font") else []) + _mono_candidates()
    mono_b_all = ([str(cfg["mono_bold_font"])] if cfg.get("mono_bold_font") else []) \
        + _mono_candidates(bold=True) + mono_all
    sans = [mont] + _sans_bold_candidates()
    serif_i = ["C:/Windows/Fonts/georgiai.ttf", "C:/Windows/Fonts/timesi.ttf",
               "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"]
    hsize = int(cfg.get("headline_font_size", 64))
    tsize = int(cfg.get("terminal_font_size", 34))
    return {
        "caption": _font(sans, 86),
        "subtitle": _font(sans, int(cfg.get("subtitle_font_size", 46))),
        "headline": _font(sans, hsize),
        "headline_i": _font(serif_i, hsize),
        "mono": _font(mono_all, tsize),
        "mono_b": _font(mono_b_all, tsize),
        "mono_s": _font(mono_all, max(14, int(tsize * 0.83))),
        "mono_xs": _font(mono_all, max(12, int(tsize * 0.63))),
        "title": _font(mono_b_all, 22),
        "pill": _font(sans, 44),
        "card": _font(sans, 60),
        "card_s": _font(sans, 26),
        "card_m": _font(sans, 34),
        "body_m": _font(sans, 28),
    }


# ---------------------------------------------------------------- stage
def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _spring(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c = 1.6
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


# Easing curves ported from the sibling stickflow engine (engine/core/easing.js).
def _ease_out_back(t: float) -> float:
    c1 = 1.70158
    c3 = c1 + 1
    t = max(0.0, min(1.0, t))
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _ease_out_expo(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * t)


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def _bezier(a: tuple, b: tuple, c: tuple, t: float) -> tuple[float, float]:
    """Quadratic bezier point (seek-safe packet tracks)."""
    t = max(0.0, min(1.0, t))
    u = 1 - t
    return (u * u * a[0] + 2 * u * t * b[0] + t * t * c[0],
            u * u * a[1] + 2 * u * t * b[1] + t * t * c[1])


THEMES: dict[str, dict[str, str]] = {
    # Warm alabaster studio, dark carbon terminal, silver keyboard, cobalt/coral.
    "keynote_light": {
        "bg": "#E6E2D6", "center": "#F5F3ED", "dot": "#D5D0C2",
        "ink": "#111827", "caption_hi": "#2563EB", "accent2": "#F97316",
        "term_bg": "#131722", "term_head": "#1E2433", "term_edge": "#2C3448",
        "term_text": "#E7ECF6", "term_dim": "#8A93A8",
        "key_deck": "#D9D7CF", "key_deck_edge": "#B9B6AB", "key_cap": "#EFEEE8",
        "key_cap_top": "#FBFBF7", "key_front": "#C9C6BC",
        "glow_a": "#2563EB", "glow_b": "#F97316",
        "card_a": "#FFFFFF", "card_b": "#F1EFE8", "card_text": "#111827",
        "card_dim": "#5F6675", "card_border": "#B9BEC9",
        "gold": "#D97706", "cyan": "#2563EB", "pink": "#2563EB",
    },
    # Deep forest studio with warm gold.
    "emerald_gold": {
        "bg": "#07110D", "center": "#0F241C", "dot": None,
        "ink": "#F2F5EF", "caption_hi": "#F2C14E", "accent2": "#7BE0A8",
        "term_bg": "#0C1A14", "term_head": "#14291F", "term_edge": "#24402F",
        "term_text": "#E8F2EA", "term_dim": "#8CA697",
        "key_deck": "#10251B", "key_deck_edge": "#1E3B2A", "key_cap": "#1B3627",
        "key_cap_top": "#274A35", "key_front": "#0D2017",
        "glow_a": "#F2C14E", "glow_b": "#4ADE80",
        "card_a": "#122A1E", "card_b": "#1A3A28", "card_text": "#F2F5EF",
        "card_dim": "#9DB8A8", "card_border": "#3A5C46",
        "gold": "#F2C14E", "cyan": "#7BE0A8", "pink": "#F2C14E",
    },
    # The previous VIP look.
    "obsidian_indigo": {
        "bg": "#0B0F19", "center": "#162038", "dot": None,
        "ink": "#FFFFFF", "caption_hi": "#FF2E7E", "accent2": "#38BDF8",
        "term_bg": "#1A1D2E", "term_head": "#252A40", "term_edge": "#30364E",
        "term_text": "#E6EAF2", "term_dim": "#8B93A7",
        "key_deck": "#171B2B", "key_deck_edge": "#282E46", "key_cap": "#2D334E",
        "key_cap_top": "#3E4566", "key_front": "#1E2333",
        "glow_a": "#FF2E7E", "glow_b": "#38BDF8",
        "card_a": "#121724", "card_b": "#1B2336", "card_text": "#FFFFFF",
        "card_dim": "#98A2B3", "card_border": "#434B66",
        "gold": "#F6D365", "cyan": "#38BDF8", "pink": "#FF2E7E",
    },
    # Warm dusk graphite with sunset accents.
    "sunset_graphite": {
        "bg": "#14100F", "center": "#2A1B18", "dot": None,
        "ink": "#FFF6EF", "caption_hi": "#FB7185", "accent2": "#FDBA74",
        "term_bg": "#1C1715", "term_head": "#2A2220", "term_edge": "#3D302C",
        "term_text": "#F3E9E2", "term_dim": "#A7978D",
        "key_deck": "#241C19", "key_deck_edge": "#3A2C26", "key_cap": "#332823",
        "key_cap_top": "#453630", "key_front": "#1B1513",
        "glow_a": "#FB7185", "glow_b": "#FDBA74",
        "card_a": "#221A17", "card_b": "#312420", "card_text": "#FFF6EF",
        "card_dim": "#B7A69A", "card_border": "#54413A",
        "gold": "#FDBA74", "cyan": "#FB7185", "pink": "#FB7185",
    },
    # Clean monochrome.
    "monochrome_pro": {
        "bg": "#0D0D0F", "center": "#1C1C21", "dot": None,
        "ink": "#FAFAFA", "caption_hi": "#FFFFFF", "accent2": "#A1A1AA",
        "term_bg": "#151518", "term_head": "#222227", "term_edge": "#34343B",
        "term_text": "#EDEDF0", "term_dim": "#8F8F98",
        "key_deck": "#17171B", "key_deck_edge": "#2B2B32", "key_cap": "#2A2A31",
        "key_cap_top": "#3A3A43", "key_front": "#1C1C21",
        "glow_a": "#FFFFFF", "glow_b": "#A1A1AA",
        "card_a": "#141417", "card_b": "#1F1F24", "card_text": "#FAFAFA",
        "card_dim": "#A0A0A8", "card_border": "#43434C",
        "gold": "#D4D4D8", "cyan": "#E4E4E7", "pink": "#FFFFFF",
    },
    # Dark-dev comedy: near-black studio, neon yellow/red/cyan.
    "viral_comedy": {
        "bg": "#08090F", "center": "#141724", "dot": "#232838",
        "ink": "#F8FAFC", "caption_hi": "#FFE600", "accent2": "#FF3B3B",
        "term_bg": "#0D1017", "term_head": "#171B26", "term_edge": "#2A3040",
        "term_text": "#EDF2FF", "term_dim": "#7D879C",
        "key_deck": "#0B0D13", "key_deck_edge": "#1A1F2B", "key_cap": "#151A24",
        "key_cap_top": "#202736", "key_front": "#0A0C11",
        "glow_a": "#00F5D4", "glow_b": "#FFE600",
        "card_a": "#11141D", "card_b": "#1A1F2C", "card_text": "#F8FAFC",
        "card_dim": "#9AA4B8", "card_border": "#39415A",
        "gold": "#FFE600", "cyan": "#00F5D4", "pink": "#FF3B3B",
    },
    # Gamified retro kiosk: midnight-slate blueprint, cream OS windows, cyan/amber/coral.
    "arcade_obsidian": {
        "bg": "#0B101B", "center": "#131C2E", "dot": "#1C2A44",
        "spark": "#00F5D4",
        "ink": "#FDF6E3", "caption_hi": "#FFB703", "accent2": "#00F5D4",
        "term_bg": "#0E1524", "term_head": "#182238", "term_edge": "#2A3A58",
        "term_text": "#EAF2FF", "term_dim": "#8FA3C0",
        "key_deck": "#0C1220", "key_deck_edge": "#1E2A44", "key_cap": "#172138",
        "key_cap_top": "#223150", "key_front": "#0A0F1A",
        "glow_a": "#00F5D4", "glow_b": "#FFB703",
        "card_a": "#FDF6E3", "card_b": "#F3EAD3", "card_text": "#1E293B",
        "card_dim": "#5B6B84", "card_border": "#C9BFA8",
        "gold": "#FFB703", "cyan": "#00F5D4", "pink": "#FF4D6D",
    },
    # Forensic intelligence desk: warm matte sage-slate, parchment evidence cards, muted accents.
    "forensic_noir": {
        "bg": "#1B2226", "center": "#252F34", "dot": "#2E3A3E",
        "grid": "#2A3438", "reticle": "#CF6E6E",
        "ink": "#E7E2D8", "caption_hi": "#D8A65E", "accent2": "#6EB8A8",
        "term_bg": "#171D21", "term_head": "#222A2F", "term_edge": "#414D54",
        "term_text": "#E7E2D8", "term_dim": "#8A979D",
        "key_deck": "#1A2125", "key_deck_edge": "#2C363B", "key_cap": "#242D31",
        "key_cap_top": "#313C41", "key_front": "#141A1D",
        "glow_a": "#6EB8A8", "glow_b": "#D8A65E",
        "card_a": "#E7E2D8", "card_b": "#DED8CB", "card_text": "#1E262B",
        "card_dim": "#5E686E", "card_border": "#414D54",
        "gold": "#D8A65E", "cyan": "#6EB8A8", "pink": "#CF6E6E",
    },
    # Offline silicon-supply vault: matte graphite-navy, slate-ivory cards, copper/cyan.
    "silicon_vault": {
        "bg": "#10151C", "center": "#18202B", "dot": "#1C2632",
        "grid": "#19212B", "reticle": "#C88A4B", "trace": "#1F2B38", "spark": "#5EC6D8",
        "ink": "#E8E6DF", "caption_hi": "#5EC6D8", "accent2": "#C88A4B",
        "term_bg": "#0D1218", "term_head": "#161E28", "term_edge": "#2A3644",
        "term_text": "#E8E6DF", "term_dim": "#7C8A99",
        "key_deck": "#121922", "key_deck_edge": "#26313F", "key_cap": "#1B2430",
        "key_cap_top": "#273342", "key_front": "#0E151D",
        "glow_a": "#5EC6D8", "glow_b": "#C88A4B",
        "card_a": "#E8E6DF", "card_b": "#DEDBD2", "card_text": "#141A22",
        "card_dim": "#5A6470", "card_border": "#B9B4A6",
        "gold": "#C88A4B", "cyan": "#5EC6D8", "pink": "#D96B6B",
        "amber_line": "#D8A65E", "amber_fill": "#2D2618",
    },
    # 100% white editorial paper: charcoal ink, cobalt accent, rust secondary.
    "paper_editorial_white": {
        "bg": "#F1F2F4", "center": "#FCFCFB", "dot": None,
        "grain": "#111827",
        "ink": "#111827", "caption_hi": "#1D74D8", "accent2": "#EA580C",
        "term_bg": "#FFFFFF", "term_head": "#DBEAFE", "term_edge": "#111827",
        "term_text": "#111827", "term_dim": "#64748B",
        "key_deck": "#E7ECF3", "key_deck_edge": "#CBD5E1", "key_cap": "#FFFFFF",
        "key_cap_top": "#FFFFFF", "key_front": "#D7DEE8",
        "glow_a": "#1D74D8", "glow_b": "#EA580C",
        "card_a": "#FFFFFF", "card_b": "#F5F8FC", "card_text": "#111827",
        "card_dim": "#64748B", "card_border": "#111827",
        "gold": "#EA580C", "cyan": "#1D74D8", "pink": "#EA580C",
        "slate": "#64748B", "amber": "#D97706", "sage": "#15803D",
    },
    # Pure white mint editorial: airy paper, teal accent, cobalt support.
    "mint_editorial_white": {
        "bg": "#FDFEFE", "center": "#F4FBF9", "dot": None,
        "grain": "#0F172A", "wash_a": "#CCFBF1", "wash_b": "#E0F2FE",
        "ink": "#111827", "caption_hi": "#0D9488", "accent2": "#EA580C",
        "term_bg": "#FFFFFF", "term_head": "#CCFBF1", "term_edge": "#111827",
        "term_text": "#111827", "term_dim": "#64748B",
        "key_deck": "#E6F4F1", "key_deck_edge": "#CBD5E1", "key_cap": "#FFFFFF",
        "key_cap_top": "#FFFFFF", "key_front": "#D7E3E0",
        "glow_a": "#14B8A6", "glow_b": "#1D74D8",
        "card_a": "#FFFFFF", "card_b": "#F7FBFA", "card_text": "#111827",
        "card_dim": "#64748B", "card_border": "#E2E8F0",
        "gold": "#EA580C", "cyan": "#0D9488", "pink": "#1D74D8",
        "slate": "#64748B", "amber": "#D97706", "sage": "#15803D",
        "mint": "#14B8A6", "ice": "#E0F2FE",
    },

    # Warm porcelain 3D-studio white: Blender orange hero, indigo studio accent.
    "studio_clay_white": {
        "bg": "#FAF9F6", "center": "#F1EFEA", "dot": None,
        "grain": "#18181B", "wash_tr": "#FFEDD5", "wash_bl": "#E0E7FF",
        "ink": "#18181B", "caption_hi": "#FB923C", "accent2": "#4F46E5",
        "term_bg": "#FFFFFF", "term_head": "#F5F5F4", "term_edge": "#18181B",
        "term_text": "#18181B", "term_dim": "#71717A",
        "key_deck": "#F0EEEA", "key_deck_edge": "#E4E4E7", "key_cap": "#FFFFFF",
        "key_cap_top": "#FFFFFF", "key_front": "#E7E5E4",
        "glow_a": "#EA580C", "glow_b": "#4F46E5",
        "card_a": "#FFFFFF", "card_b": "#FAFAF9", "card_text": "#18181B",
        "card_dim": "#71717A", "card_border": "#E4E4E7",
        "gold": "#EA580C", "cyan": "#4F46E5", "pink": "#EA580C",
        "slate": "#71717A", "amber": "#D97706", "sage": "#15803D",
        "grid": "#F2F1EE", "grid_step": 64, "grid_no_ticks": True,
    },
}
DEFAULT_THEME = "obsidian_indigo"

# 16:9 judge/presentation mode: merge into any config (backward compatible - the
# portrait reels never read it). Lower-third subtitles, no terminal, no pulses.
PRESENTATION_16X9 = {
    "width": 1920, "height": 1080, "fps": 60,
    "show_terminal": False, "keyboard": False,
    "caption_style": "lower_third", "caption_y": 990, "subtitle_font_size": 46,
    "outer_canvas_zoom_pulse": False, "dopamine": False, "viral": False,
    "mascot_scale": 0.9, "mascot_glide": "cubic",
}


def theme(cfg: dict) -> dict:
    """Resolved theme: preset name (cfg['theme']) + optional cfg['palette'] overrides."""
    name = str(cfg.get("theme") or DEFAULT_THEME)
    base = dict(THEMES.get(name, THEMES[DEFAULT_THEME]))
    for k, v in (cfg.get("palette") or {}).items():
        if v:
            base[k] = str(v)
    out: dict = {}
    for k, v in base.items():
        if v is None:
            out[k] = None
            continue
        if isinstance(v, bool):
            out[k] = v
            continue
        if isinstance(v, (int, float)):
            out[k] = v
            continue
        s = str(v).lstrip("#")
        if len(s) == 6 and all(c in "0123456789abcdefABCDEF" for c in s):
            out[k] = tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
        else:
            out[k] = v
    out["name"] = name
    bg = out.get("bg") or (0, 0, 0)
    out["light"] = sum(bg[:3]) > 384
    return out


def palette(cfg: dict) -> dict:
    """Backwards-compatible alias for the resolved theme dict."""
    return theme(cfg)


def _background(w: int, h: int, cfg: dict | None = None) -> Image.Image:
    th = theme(cfg or {})
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2, h * 0.40
    r = np.sqrt(((xx - cx) / (w * 0.78)) ** 2 + ((yy - cy) / (h * 0.62)) ** 2)
    t = np.clip(1.0 - r, 0.0, 1.0)[..., None] ** 1.7
    base = np.array(th["bg"], dtype=np.float32)
    cen = np.array(th["center"], dtype=np.float32)
    arr = base + (cen - base) * t
    if not th["light"]:
        # ambient studio spotlights behind the terminal (and behind the mascot)
        for (gx, gy, rx, ry, col, amp) in (
            (w * 0.50, 560, w * 0.52, 520, (56, 100, 160), 20),
            (w * 0.84, 1030, w * 0.22, 300, th["pink"], 10),
        ):
            g = np.exp(-(((xx - gx) / rx) ** 2 + ((yy - gy) / ry) ** 2) * 2.2)[..., None]
            arr += g * np.array(col, dtype=np.float32) * (amp / 255.0)
    rng = np.random.default_rng(7)
    arr += rng.normal(0, 1.0 if th["light"] else 1.6, (h, w, 1)).astype(np.float32)
    if th.get("grain"):
        # ultra-subtle paper speckles (~4% opacity), deterministic
        grng = np.random.default_rng(31)
        cnt = int(w * h * 0.0006)
        ys = grng.integers(0, h, cnt)
        xs = grng.integers(0, w, cnt)
        col = np.array(th["grain"], dtype=np.float32)
        arr[ys, xs] = arr[ys, xs] * 0.96 + col * 0.04
    if th.get("wash_a") or th.get("wash_tr") or th.get("wash_bl"):
        # soft radial washes in opposite corners (configurable positions)
        washes = []
        if th.get("wash_a"):
            washes += [(w * 0.12, h * 0.10, "wash_a"), (w * 0.88, h * 0.90, "wash_b")]
        if th.get("wash_tr"):
            washes.append((w * 0.88, h * 0.10, "wash_tr"))
        if th.get("wash_bl"):
            washes.append((w * 0.12, h * 0.90, "wash_bl"))
        for gx, gy, key in washes:
            col = th.get(key) or th.get("wash_a")
            if not col:
                continue
            gg = np.exp(-(((xx - gx) / (w * 0.46)) ** 2
                          + ((yy - gy) / (h * 0.34)) ** 2) * 2.2)[..., None]
            arr += gg * np.array(col, dtype=np.float32) * 0.16
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    if th.get("dot"):
        d = ImageDraw.Draw(img)
        dot = tuple(int(base[i] + (th["dot"][i] - base[i]) * 0.55) for i in range(3))
        step = 36
        for gy in range(step, h, step):
            for gx in range(step, w, step):
                d.ellipse([gx - 1, gy - 1, gx + 1, gy + 1], fill=dot)
    if th.get("spark"):
        # deterministic floating pixel sparks (no scrolling rain)
        d = ImageDraw.Draw(img)
        srng = np.random.default_rng(11)
        for _ in range(54):
            sx, sy = int(srng.integers(0, w)), int(srng.integers(0, h))
            ss = int(srng.integers(1, 4))
            al = 0.30 + 0.70 * float(srng.random())
            d.rectangle([sx, sy, sx + ss, sy + ss],
                        fill=tuple(int(c * al) for c in th["spark"]))
    if th.get("grid"):
        # coordinate grid (optional measurement ticks for forensic themes)
        d = ImageDraw.Draw(img)
        step = int(th.get("grid_step") or 90)
        grid = th["grid"]
        no_ticks = bool(th.get("grid_no_ticks"))
        for gx in range(step, w, step):
            d.line([(gx, 0), (gx, h)], fill=grid, width=1)
            if not no_ticks:
                d.line([(gx, 26), (gx, 38)], fill=th["term_dim"], width=2)
        for gy in range(step, h, step):
            d.line([(0, gy), (w, gy)], fill=grid, width=1)
            if not no_ticks:
                d.line([(26, gy), (38, gy)], fill=th["term_dim"], width=2)
    if th.get("trace"):
        # sparse PCB routing: right-angle traces ending in via pads
        d = ImageDraw.Draw(img)
        trng = np.random.default_rng(23)
        col = th["trace"]
        for _ in range(14):
            x0, y0 = int(trng.integers(60, w - 60)), int(trng.integers(60, h - 60))
            pts = [(x0, y0)]
            for _ in range(3):
                if trng.random() < 0.5:
                    x0 = int(np.clip(x0 + int(trng.integers(70, 240)) * (1 if trng.random() < 0.5 else -1),
                                    24, w - 24))
                else:
                    y0 = int(np.clip(y0 + int(trng.integers(70, 240)) * (1 if trng.random() < 0.5 else -1),
                                    24, h - 24))
                pts.append((x0, y0))
            d.line(pts, fill=col, width=1)
            ex, ey = pts[-1]
            d.ellipse([ex - 3, ey - 3, ex + 3, ey + 3], outline=col)
    return img


def keyboard_enabled(cfg: dict) -> bool:
    """Static keyboard is off by default (full-frame terminal); opt in with "keyboard": true."""
    return bool(cfg.get("keyboard", False))


def show_terminal(cfg: dict, scene: dict | None = None) -> bool:
    """Terminal chrome is on by default; ``show_terminal: false`` renders cards full-bleed."""
    if scene is not None and "show_terminal" in scene:
        return bool(scene["show_terminal"])
    return bool(cfg.get("show_terminal", True))


def card_width(cfg: dict, default_terminal: int = 740) -> int:
    """Evidence-card width: full-bleed wide when no terminal chrome constrains it."""
    if show_terminal(cfg):
        return default_terminal
    return min(920, int(cfg.get("width", 1080)) - 160)


def card_box(cfg: dict, ov: dict, h: int) -> tuple[int, int, int, int]:
    """Default evidence-card rect (x, y, w, h), widened and centred without a terminal."""
    cw = int(ov.get("w", card_width(cfg)))
    ox = int(ov.get("x", (int(cfg.get("width", 1080)) - cw) // 2))
    oy = int(ov.get("y", 150))
    return ox, oy, cw, h


def _terminal_rect(cfg: dict) -> tuple[int, int, int, int]:
    t = cfg.get("terminal", {})
    if keyboard_enabled(cfg):
        default = (80, 170, 920, 760)
    else:
        default = (100, 110, 880, 1285)  # ~85% of 1080x1920 with captions, safe at 1.15x
    return (int(t.get("x", default[0])), int(t.get("y", default[1])),
            int(t.get("w", default[2])), int(t.get("h", default[3])))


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


def _mix(a, b, t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _draw_keyboard(d: ImageDraw.ImageDraw, w: int, h: int, th: dict) -> None:
    cx = w // 2
    top_y, bot_y = 930, 1200
    top_w, bot_w = 950, 1015
    d.polygon([(cx - top_w / 2, top_y), (cx + top_w / 2, top_y),
               (cx + bot_w / 2, bot_y), (cx - bot_w / 2, bot_y)], fill=th["key_deck"])
    d.line([(cx - top_w / 2, top_y), (cx - bot_w / 2, bot_y)], fill=th["key_deck_edge"], width=2)
    d.line([(cx + top_w / 2, top_y), (cx + bot_w / 2, bot_y)], fill=th["key_deck_edge"], width=2)
    # underglow: blended solid colours (works on both light and dark decks)
    for i, col in enumerate((th["glow_a"], th["glow_b"])):
        off = (i - 0.5) * 300
        glow = _mix(th["key_deck"], col, 0.45 if th["light"] else 0.30)
        d.rounded_rectangle([cx + off - 220, bot_y - 8, cx + off + 220, bot_y + 2],
                            radius=6, fill=glow)
    for k in keyboard_keys(w, h):
        x0, y0, x1, y1 = [int(v) for v in k["rect"]]
        d.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=th["key_cap"],
                            outline=th["key_deck_edge"], width=1)
        d.rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 10], radius=4, fill=th["key_cap_top"])
        if k["char"] in "fj":
            d.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=_mix(th["key_cap"], th["glow_b"], 0.55))
        if k["char"] == " ":
            d.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=th["key_front"])
    # front lip
    d.rounded_rectangle([cx - bot_w / 2, bot_y - 18, cx + bot_w / 2, bot_y + 4],
                        radius=10, fill=th["key_front"])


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
    if not keyboard_enabled(cfg):
        return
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
        col = pal["glow_a"] if ch in "aeiou" else pal["glow_b"]
        x0, y0, x1, y1 = [int(v) for v in k["rect"]]
        d.rounded_rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], radius=7,
                            fill=col + (int(50 + 110 * inten),))
        d.rounded_rectangle([x0, y0, x1, y1], radius=6,
                            outline=col + (int(120 + 130 * inten),), width=2)


def _draw_terminal_shell(d: ImageDraw.ImageDraw, rect: tuple[int, int, int, int], f: dict,
                         th: dict) -> None:
    x, y, w, h = rect
    # shadow
    sh = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([40, 50, w + 40, h + 40], radius=34, fill=(0, 0, 0, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(18))
    # caller composites; handled in make_stage
    d.rounded_rectangle([x, y, x + w, y + h], radius=28, fill=th["term_bg"], outline=th["term_edge"], width=2)
    d.rounded_rectangle([x, y, x + w, y + 52], radius=28, fill=th["term_head"])
    d.rectangle([x, y + 26, x + w, y + 52], fill=th["term_head"])
    d.line([(x, y + 52), (x + w, y + 52)], fill=th["term_edge"], width=1)
    for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
        d.ellipse([x + 22 + i * 26, y + 19, x + 36 + i * 26, y + 33], fill=col)
    title = "zsh"
    tw = d.textlength(title, font=f["title"])
    d.text((x + w / 2 - tw / 2, y + 15), title, font=f["title"],
           fill=_mix(th["term_head"], th["term_text"], 0.55))
    # accent hairline under the header (theme gold -> theme cyan)
    for i in range(w):
        fr = i / max(1, w - 1)
        col = _mix(th["gold"], th["cyan"], fr)
        d.line([(x + i, y + 52), (x + i, y + 53)], fill=col)


def make_stage(cfg: dict, f: dict) -> Image.Image:
    w, h = int(cfg.get("width", 1080)), int(cfg.get("height", 1920))
    th = theme(cfg)
    stage = _background(w, h, cfg)
    d = ImageDraw.Draw(stage)
    if th.get("reticle"):
        # forensic viewfinder corner brackets (inside the 26px safe margin)
        col, L, m, t = th["reticle"], 48, 34, 3
        for cx, cy, sx, sy in ((m, m, 1, 1), (w - m, m, -1, 1),
                              (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
            d.line([(cx, cy), (cx + sx * L, cy)], fill=col, width=t)
            d.line([(cx, cy), (cx, cy + sy * L)], fill=col, width=t)
    if keyboard_enabled(cfg):
        _draw_keyboard(d, w, h, th)
    if not show_terminal(cfg):
        return stage
    x, y, tw, thh = _terminal_rect(cfg)
    sh = Image.new("RGBA", (tw + 120, thh + 120), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([60, 70, tw + 60, thh + 50], radius=34, fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    stage.paste(sh, (x - 60, y - 60), sh)
    _draw_terminal_shell(d, (x, y, tw, thh), f, th)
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
        elif k == "flash":
            lines.append({"kind": "text", "text": str(ev.get("text", "")),
                          "color": str(ev.get("color", "amber")), "t0": ev["t"],
                          "ttl": float(ev.get("dur", 0.9))})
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
    if not show_terminal(cfg, _scene_at(cfg, t)):
        return
    x, y, w, h = _terminal_rect(cfg)
    fsize = int(getattr(f["mono"], "size", 24) or 24)
    pad = max(24, int(fsize * 1.15))
    line_h = int(round(fsize * 1.38))
    inner_w, inner_h = max(1, w - 2 * pad), max(1, h - 70 - 24)
    max_lines = max(1, inner_h // line_h)
    lines = replay(events, t, max_lines)
    from cutflow.explainer import dopamine_director as dd
    zmax = float(cfg.get("terminal_zoom", 1.10)) if cfg.get("dopamine", True) else 1.0
    z = dd.viewport_zoom(len(lines), zmax)
    # fit to the *visible* width at this zoom so the right edge never clips
    char_w = max(1.0, f["mono"].getlength("M"))
    max_chars = max(20, int(inner_w / z / char_w))
    tile = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    row = 0
    for ln in lines:
        if ln.get("ttl") and t > float(ln["t0"]) + float(ln["ttl"]):
            continue
        yy = row * line_h
        if yy >= inner_h:
            break
        if ln["kind"] == "cmd":
            typed = ln["text"][: int(max(0.0, (t - ln["t0"]) * ln["cps"]))]
            d.text((0, yy), "$", font=f["mono_b"], fill=GREEN)
            px = d.textlength("$ ", font=f["mono_b"])
            d.text((px, yy), typed, font=f["mono_b"], fill=TEXT)
            if (t - ln["t0"]) * ln["cps"] < len(ln["text"]) + 14:
                cx = px + d.textlength(typed, font=f["mono_b"]) + 3
                if int(t * 3) % 2 == 0:
                    d.rectangle([cx, yy + 2, cx + int(fsize * 0.46), yy + int(fsize * 0.96)], fill=(255, 123, 213))
            row += 1
        elif ln["kind"] == "progress":
            pct, bar = _progress_text(ln, t)
            pre = ln["prefix"]
            d.text((0, yy), pre, font=f["mono"], fill=DIM)
            ox = d.textlength(pre, font=f["mono"])
            d.text((ox, yy), bar, font=f["mono"], fill=(86, 212, 221))
            d.text((ox + d.textlength(bar, font=f["mono"]) + 8, yy), f"{int(pct):3d}%",
                   font=f["mono"], fill=(242, 201, 76))
            row += 1
        else:
            text = str(ln["text"])
            has_check = text.rstrip().endswith("✓")
            if has_check:
                text = text.rstrip()[:-1].rstrip()
            col = ANSI.get(ln.get("color", "white"), TEXT)
            chunks = [text[i:i + max_chars] for i in range(0, len(text), max_chars)] or [""]
            for ci, chunk in enumerate(chunks):
                cy = yy + ci * line_h
                if cy >= inner_h:
                    break
                d.text((0, cy), chunk, font=f["mono"], fill=col)
            if has_check:
                last_y = yy + (len(chunks) - 1) * line_h
                xx = d.textlength(chunks[-1], font=f["mono"]) + 8
                d.line([xx, last_y + 14, xx + 5, last_y + 19, xx + 13, last_y + 5],
                       fill=(126, 231, 135), width=3)
            row += len(chunks)
    if z > 1.001:
        tile = tile.resize((int(inner_w * z), int(inner_h * z)), Image.LANCZOS)
        x0, y0 = dd.viewport_crop(inner_w, inner_h, max(0, row - 1) * line_h + line_h / 2, z)
        tile = tile.crop((x0, y0, x0 + inner_w, y0 + inner_h))
    frame.paste(tile, (x + pad, y + 70), tile)


# ---------------------------------------------------------------- overlays
def _badges(cfg: dict, f: dict, t: float) -> list[dict]:
    out = []
    scenes = cfg.get("scenes", [])
    for si, sc in enumerate(scenes):
        nxt = float(scenes[si + 1].get("start", 0)) if si + 1 < len(scenes) else None
        for ev in sc.get("events", []):
            if ev.get("kind") in {"check", "star", "speed_pill", "browser", "preview_card", "checklist",
                                  "caption_preview", "qa_card", "github_card", "punch_badge",
                                  "compare", "meta_pill", "menu_card", "kiosk_card", "stamped_window",
                                  "coin_meter_race", "high_score_board", "vending_slots",
                                  "blind_pen_tracker", "shredder_rebuild", "security_threat_board",
                                  "screen_clip", "bom_xray_graph", "connector_status_grid",
                                  "title_banner", "chapter_pill", "window_stack",
                                  "stopwatch_ring", "benchmark_pair", "calendar_30day_grid",
                                  "trash_bounce_card", "keycap_trio", "github_star_bar",
                                  "metric_flash", "logo_burst", "app_usage_list",
                                  "mini_graph_card", "spike_panel", "split_choice", "footnote",
                                  "pipeline_4stage_flow", "four_source_ingestion_grid",
                                  "tft_quantile_fan_chart", "dual_path_toggle_card",
                                  "sentiment_gauge", "risk_gauge", "equity_drawdown_curve",
                                  "architecture_swap_card", "code_window_mockup",
                                  "stack_replace_rows", "startup_race_bars",
                                  "memory_fill_compare", "workspace_trio_card",
                                  "os_platform_stack", "parity_progress_card",
                                  "decision_pair_cards", "follow_cta_card",
                                  "tool_chaos_to_nexly_hook", "architecture_flow_3col",
                                  "excel_automap_morph", "auto_tag_visualizer",
                                  "v1_v5_shuffle_and_catchall", "smtp_multi_sender_ring",
                                  "cloud_vs_local_ram_card", "nexly_closing_card",
                                  "app_showcase", "hero_gif_card", "freefall_hook_card", "demo_stills_montage",
                                  "trust_debate_card", "loop_question_card",
                                  "demo_flow_3step", "demo_modes_rows", "caveat_pill",
                                  "video_frame_card", "stacked_hero_compare",
                                  "corner_handle_tag", "engagement_cta_card",
    "before_after_wipe_card", "metric_compare_bars", "editorial_watermarks"}:
                tt = float(sc.get("start", 0)) + float(ev.get("t", 0))
                dur = float(ev.get("dur", 2.0))
                if nxt is not None:  # an overlay never bleeds into the next beat
                    dur = min(dur, max(0.0, nxt - tt))
                if tt <= t <= tt + dur:
                    out.append({**ev, "abs_t": tt, "local": t - tt})
    return out


def _glass_card(td: ImageDraw.ImageDraw, box, radius: int = 24,
                border: tuple | None = None, shadow: bool = True,
                th: dict | None = None) -> None:
    th = th or theme({})
    x0, y0, x1, y1 = [int(v) for v in box]
    if shadow:
        td.rounded_rectangle([x0 + 8, y0 + 12, x1 + 8, y1 + 12], radius=radius,
                             fill=(0, 0, 0, 55) if th["light"] else (0, 0, 0, 120))
    for yy in range(y0, y1):
        fr = (yy - y0) / max(1, y1 - y0)
        col = tuple(int(th["card_a"][i] + (th["card_b"][i] - th["card_a"][i]) * fr)
                    for i in range(3)) + (246,)
        td.line([(x0, yy), (x1, yy)], fill=col)
    td.rounded_rectangle([x0, y0, x1, y1], radius=radius,
                         outline=border or (th["card_border"] + (200,)), width=2)


_FRAME_CACHE: dict[str, list[Image.Image]] = {}


def _load_frames(folder: str) -> list[Image.Image]:
    if folder not in _FRAME_CACHE:
        files = sorted(Path(folder).glob("*.png"))
        _FRAME_CACHE[folder] = [Image.open(p).convert("RGB") for p in files]
    return _FRAME_CACHE[folder]


class _VideoFrames:
    """Forward-only video frame reader so long clips never fill RAM."""

    def __init__(self, path: str):
        self.path = path
        self._cap = None
        self._next = 0

    def _open(self) -> bool:
        try:
            import cv2
        except Exception:
            return False
        self._cap = cv2.VideoCapture(self.path)
        self._next = 0
        return bool(self._cap and self._cap.isOpened())

    def get(self, idx: int) -> Image.Image | None:
        import cv2
        if self._cap is None or idx < self._next:
            if not self._open():
                return None
        while self._next < idx:
            if not self._cap.grab():
                return None
            self._next += 1
        ok, frame = self._cap.read()
        if not ok:
            return None
        self._next += 1
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


_VID_CACHE: dict[str, _VideoFrames] = {}


def _cover(im: Image.Image, w: int, h: int) -> Image.Image:
    sc = max(w / im.width, h / im.height)
    nw, nh = max(w, int(im.width * sc + 0.5)), max(h, int(im.height * sc + 0.5))
    im = im.resize((nw, nh), Image.LANCZOS)
    x0, y0 = (nw - w) // 2, (nh - h) // 2
    return im.crop((x0, y0, x0 + w, y0 + h))


def _clip_panel(frame: Image.Image, clip_cfg: dict, idx: int, box: tuple[int, int, int, int],
                accent: tuple, font) -> None:
    x0, y0, w, h = box
    src = str(clip_cfg.get("src", ""))
    im = None
    if src:
        im = _video_frames(src).get(int(float(clip_cfg.get("ss", 0.0)) * float(clip_cfg.get("fps", 30))) + idx)
    d = ImageDraw.Draw(frame, "RGBA")
    if im is None:
        d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=12, fill=(130, 140, 160, 255))
    else:
        im = _cover(im, w, h)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=12, fill=255)
        frame.paste(im, (x0, y0), mask)
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=12, outline=accent + (230,), width=2)
    label = str(clip_cfg.get("label", ""))
    if label:
        tw = d.textlength(label, font=font)
        d.rounded_rectangle([x0 + 12, y0 + 12, x0 + 12 + tw + 24, y0 + 44], radius=16,
                            fill=accent + (225,))
        d.text((x0 + 24, y0 + 17), label, font=font, fill=(255, 255, 255, 255))


def _draw_lock_icon(d: ImageDraw.ImageDraw, x: int, y: int, size: int, col: tuple) -> None:
    """Crisp vector padlock (no emoji font needed)."""
    w = size * 0.86
    body_h = size * 0.58
    d.rounded_rectangle([x, y + size - body_h, x + w, y + size],
                        radius=max(2, int(size * 0.14)), fill=col)
    r = w * 0.32
    cx, cy = x + w / 2, y + size - body_h
    lw = max(2, int(size * 0.13))
    d.arc([cx - r, cy - r, cx + r, cy + r], 180, 360, fill=col, width=lw)
    d.line([(cx - r, cy), (cx - r, cy + r * 0.55)], fill=col, width=lw)
    d.line([(cx + r, cy), (cx + r, cy + r * 0.55)], fill=col, width=lw)
    kh = body_h * 0.45
    d.ellipse([cx - size * 0.07, y + size - kh, cx + size * 0.07, y + size - kh + size * 0.14],
              fill=(255, 255, 255))


def _overlay_alpha(ov: dict) -> float:
    """Overlay entrance alpha: 0.35s ease by default, instant with ``fade: 0``."""
    fade = float(ov.get("fade", 0.35))
    return 1.0 if fade <= 0 else _ease(min(1.0, float(ov.get("local", 0.0)) / fade))


def _awning(td: ImageDraw.ImageDraw, box: tuple, pal: dict, stripes: int = 9) -> None:
    """Retro storefront awning: alternating stripes with a scalloped gold lip."""
    x0, y0, x1, y1 = box
    sw = (x1 - x0) / stripes
    for i in range(stripes):
        col = pal["pink"] if i % 2 == 0 else pal["cyan"]
        td.polygon([(x0 + i * sw, y0), (x0 + (i + 1) * sw, y0),
                    (x0 + (i + 1) * sw, y1), (x0 + i * sw, y1 - (i % 2) * 7)],
                   fill=col + (235,))
    td.rounded_rectangle([x0 - 6, y1 - 6, x1 + 6, y1 + 10], radius=8, fill=pal["gold"] + (255,))


def _stamp(base: Image.Image, td: ImageDraw.ImageDraw, text: str, cx: float, cy: float,
           angle: float, col: tuple, font, alpha: int = 255) -> None:
    """Angled rubber stamp (rotated RGBA tile) for UNCENSORED-style ribbons."""
    bb = td.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0] + 48, bb[3] - bb[1] + 28
    tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    tt = ImageDraw.Draw(tile)
    tt.rounded_rectangle([2, 2, tw - 3, th - 3], radius=10, outline=col + (alpha,), width=5)
    tt.text(((tw - (bb[2] - bb[0])) / 2 - bb[0], (th - (bb[3] - bb[1])) / 2 - bb[1]),
            text, font=font, fill=col + (alpha,))
    tile = tile.rotate(angle, expand=True, resample=Image.BICUBIC)
    base.paste(tile, (int(cx - tile.width / 2), int(cy - tile.height / 2)), tile)




_CLIP_CACHE: dict = {}


def _crop_px(crop, src_w: int, src_h: int) -> tuple[int, int, int, int]:
    """Crop rect in pixels: (x, y, w, h) or normalized (x0, y0, x1, y1) fractions."""
    vals = [float(v) for v in crop]
    if all(0.0 <= v <= 1.0 for v in vals) and any(v < 1.0 for v in vals):
        x0, y0, x1, y1 = vals
        return (int(round(x0 * src_w)), int(round(y0 * src_h)),
                max(2, int(round((x1 - x0) * src_w))), max(2, int(round((y1 - y0) * src_h))))
    x, y, w, h = [int(v) for v in vals]
    return x, y, w, h


def _video_frames(path: str, ss: float, dur: float, crop,
                  size: tuple[int, int], fps: int = 8, mode: str = "cover") -> list:
    """Extract (and cache) cropped frames from a reference clip.

    ``crop`` accepts pixel (x, y, w, h) or normalized (x0, y0, x1, y1) fractions of
    the probed source size. ``mode="contain"`` pillarboxes instead of stretching.
    """
    key = (str(path), round(ss, 2), round(dur, 2), tuple(crop), size, fps, mode)
    if key in _CLIP_CACHE:
        return _CLIP_CACHE[key]
    import shutil
    import tempfile
    from cutflow.utils import ffprobe
    info = json.loads(subprocess.run([ffprobe(), "-v", "error", "-select_streams", "v:0",
                                     "-show_entries", "stream=width,height", "-of", "json",
                                     str(path)], capture_output=True, text=True).stdout or "{}")
    st = (info.get("streams") or [{}])[0]
    x, y, w, h = _crop_px(crop, int(st.get("width", 720)), int(st.get("height", 1280)))
    td = Path(tempfile.mkdtemp(prefix="cutflow_clip_"))
    if mode == "contain":
        vf = (f"crop={w}:{h}:{x}:{y},"
              f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease,"
              f"pad={size[0]}:{size[1]}:(ow-iw)/2:(oh-ih)/2:color=0x141A1D,fps={fps}")
    else:
        vf = (f"crop={w}:{h}:{x}:{y},"
              f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,"
              f"crop={size[0]}:{size[1]},fps={fps}")
    subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-ss", str(ss), "-t", str(dur),
                    "-i", str(path), "-vf", vf, str(td / "f_%04d.png")], check=True)
    frames = [Image.open(fp).convert("RGB") for fp in sorted(td.glob("f_*.png"))]
    shutil.rmtree(td, ignore_errors=True)
    _CLIP_CACHE[key] = frames
    return frames


class _SeqVideo:
    """Forward-only source reader with a last-frame cache (repeated indices are free)."""

    def __init__(self, path: str):
        if path not in _VID_CACHE:
            _VID_CACHE[path] = _VideoFrames(path)
        self.reader = _VID_CACHE[path]
        self.idx = -1
        self.frame: Image.Image | None = None

    def get(self, idx: int) -> Image.Image | None:
        idx = max(0, idx)
        if idx == self.idx and self.frame is not None:
            return self.frame
        im = self.reader.get(idx)
        if im is not None:
            self.idx, self.frame = idx, im
        return im if im is not None else self.frame


_SEQ_VIDEO: dict[str, _SeqVideo] = {}


def _seq_video(path: str) -> _SeqVideo:
    if path not in _SEQ_VIDEO:
        _SEQ_VIDEO[path] = _SeqVideo(path)
    return _SEQ_VIDEO[path]


def _crop_at(crop, local: float) -> tuple[float, float, float, float]:
    """Normalized source crop at ``local`` seconds: static rect or [t, x0, y0, x1, y1] keys."""
    if not crop:
        return (0.0, 0.0, 1.0, 1.0)
    if len(crop) == 4 and not isinstance(crop[0], (list, tuple)):
        return tuple(float(v) for v in crop)
    keys = sorted(([float(k[0])] + [float(v) for v in k[1:5]] for k in crop), key=lambda k: k[0])
    if local <= keys[0][0]:
        return tuple(keys[0][1:5])
    for a, b in zip(keys, keys[1:]):
        if a[0] <= local <= b[0]:
            p = (local - a[0]) / max(1e-6, b[0] - a[0])
            p = p * p * (3 - 2 * p)
            return tuple(a[i] + (b[i] - a[i]) * p for i in range(1, 5))
    return tuple(keys[-1][1:5])


def pen_layout(chh: int, track: bool) -> dict:
    """Vertical layout for the CASE #1 card: thumb strip, main viewport, privacy pane."""
    thumb_y = 78
    thumb_h = 104 if track else 0
    main_y = thumb_y + thumb_h + (16 if track else 26)
    main_h = max(120, chh - main_y - 40)
    return {"thumb_y": thumb_y, "thumb_h": thumb_h, "main_y": main_y,
            "main_h": main_h, "pane_y0": main_y + int(main_h * 0.78)}   # bottom 22%


def _pen_path(text: str, font, box_w: int, box_h: int,
              origin: tuple[int, int]) -> list[list[tuple[float, float]]]:
    """Stroke polylines traced from the text ink (column centroids) in tile coords."""
    bb = font.getbbox(text)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    mask = Image.new("L", (tw + 4, th + 4), 0)
    ImageDraw.Draw(mask).text((2 - bb[0], 2 - bb[1]), text, font=font, fill=255)
    m = np.asarray(mask) > 60
    sx, sy = box_w / max(1, tw), box_h / max(1, th)
    strokes, cur = [], []
    for x in range(0, tw + 4, 2):
        ys = np.where(m[:, x])[0]
        if len(ys) == 0:
            if cur:
                strokes.append(cur)
                cur = []
            continue
        cur.append((origin[0] + x * sx, origin[1] + float(ys.mean()) * sy))
    if cur:
        strokes.append(cur)
    return strokes

def _rainbow_text(base: Image.Image, font, text: str, progress: float,
                  xy: tuple[int, int]) -> None:
    """Write ``text`` stroke-by-stroke in a rainbow gradient (revealed left to right)."""
    bb = font.getbbox(text)
    tw, th = bb[2] - bb[0] + 12, bb[3] - bb[1] + 12
    mask = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(mask).text((6 - bb[0], 6 - bb[1]), text, font=font, fill=255)
    m = np.asarray(mask).astype(np.float32) / 255.0
    ys, xs = np.mgrid[0:th, 0:tw]
    hue = (xs / max(1, tw)).astype(np.float32)
    reveal = np.clip((progress * (tw + 60) - xs) / 50.0, 0.0, 1.0)
    i = (hue * 6).astype(int) % 6
    fr = hue * 6 - np.floor(hue * 6)
    v = np.ones_like(fr)
    p, q = v * (1 - fr), v * fr
    r = np.choose(i, [v, q, p, p, q, v])
    g = np.choose(i, [q, v, v, q, p, p])
    bl = np.choose(i, [p, p, q, v, v, q])
    alpha = (m * reveal)[..., None]
    rgba = np.concatenate([np.stack([r, g, bl], axis=-1) * 255, alpha * 255],
                         axis=-1).astype(np.uint8)
    tile = Image.fromarray(rgba, "RGBA")
    base.paste(tile, (int(xy[0]), int(xy[1])), tile)


def _fit_text(d: ImageDraw.ImageDraw, text: str, font, max_w: float) -> str:
    """Truncate with an ellipsis so labels never spill out of their card."""
    if d.textlength(text, font=font) <= max_w:
        return text
    while text and d.textlength(text + "\u2026", font=font) > max_w:
        text = text[:-1]
    return text + "\u2026"


def _focus_map(rect, crop: tuple, px: float, py: float, dw: float, dh: float,
               bounds: tuple) -> tuple[float, float, float, float]:
    """Map a normalized source rect through the active crop into frame space."""
    cx0, cy0, cx1, cy1 = crop
    sx, sy = dw / max(1e-6, cx1 - cx0), dh / max(1e-6, cy1 - cy0)
    x0, y0 = px + (float(rect[0]) - cx0) * sx, py + (float(rect[1]) - cy0) * sy
    x1, y1 = px + (float(rect[2]) - cx0) * sx, py + (float(rect[3]) - cy0) * sy
    bx0, by0, bx1, by1 = bounds
    return max(bx0, x0), max(by0, y0), min(bx1, x1), min(by1, y1)


def _screen_clip(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                 f: dict, pal: dict) -> None:
    """Source recording inside the phone viewport, with crop keyframes + focus callouts."""
    src = str(ov.get("src", ""))
    if not src or not Path(src).exists():
        return
    local = max(0.0, float(ov["local"]))
    fps = float(ov.get("src_fps", 30.0))
    loop = float(ov.get("loop", 0.0))
    st = float(ov.get("ss", 0.0)) + (local % loop if loop > 0 else local)
    im = _seq_video(src).get(int(st * fps))
    if im is None:
        return
    bx, by, bw, bh = [int(v) for v in (ov.get("box") or (48, 240, 984, 940))]
    hdr = str(ov.get("header", ""))
    hh = 48 if hdr else 0
    crop = _crop_at(ov.get("crop"), local)
    sw, sh = im.size
    x0, y0 = int(round(crop[0] * sw)), int(round(crop[1] * sh))
    x1, y1 = int(round(crop[2] * sw)), int(round(crop[3] * sh))
    x0, y0 = max(0, min(sw - 8, x0)), max(0, min(sh - 8, y0))
    x1, y1 = max(x0 + 8, min(sw, x1)), max(y0 + 8, min(sh, y1))
    tile = im.crop((x0, y0, x1, y1))
    vw, vh = bw, bh - hh
    sc = min(vw / tile.width, vh / tile.height)
    dw, dh = max(1, int(tile.width * sc + 0.5)), max(1, int(tile.height * sc + 0.5))
    tile = tile.resize((dw, dh), Image.LANCZOS)
    px, py = bx + (bw - dw) // 2, by + hh + (vh - dh) // 2
    d.rounded_rectangle([bx - 8, by - 8, bx + bw + 8, by + bh + 8], radius=20,
                        fill=pal["term_bg"] + (255,), outline=pal["ink"] + (255,), width=3)
    if hdr:
        d.rounded_rectangle([bx - 8, by - 8, bx + bw + 8, by + hh], radius=20,
                            fill=pal["term_head"] + (255,))
        d.rectangle([bx - 8, by + hh - 22, bx + bw + 8, by + hh], fill=pal["term_head"] + (255,))
        d.line([bx - 8, by + hh, bx + bw + 8, by + hh], fill=pal["ink"] + (255,), width=3)
        d.text((bx + 16, by + 10), _fit_text(d, hdr, f["mono_s"], bw - 32), font=f["mono_s"],
               fill=pal["card_text"])
    d.rectangle([bx, by + hh, bx + bw, by + bh], fill=(11, 15, 20, 255))
    frame.paste(tile, (px, py))
    for cx0, cy0, sx, sy in ((px, py, 1, 1), (px + dw, py, -1, 1),
                            (px, py + dh, 1, -1), (px + dw, py + dh, -1, -1)):
        d.line([(cx0, cy0), (cx0 + sx * 22, cy0)], fill=pal["gold"] + (200,), width=2)
        d.line([(cx0, cy0), (cx0, cy0 + sy * 22)], fill=pal["gold"] + (200,), width=2)
    for rd in ov.get("redactions") or []:
        rx0, ry0, rx1, ry1 = _focus_map(rd.get("rect") or (0, 0, 1, 1), crop, px, py, dw, dh,
                                       (px, py, px + dw, py + dh))
        if rx1 - rx0 < 8 or ry1 - ry0 < 6:
            continue
        d.rounded_rectangle([rx0 - 3, ry0 - 3, rx1 + 3, ry1 + 3], radius=6,
                            fill=(20, 26, 34, 255), outline=(58, 74, 92, 255))
        lab = _fit_text(d, str(rd.get("text", "[redacted]")), f["mono_xs"], rx1 - rx0 - 8)
        d.text((rx0 + 4, (ry0 + ry1) / 2 - 10), lab, font=f["mono_xs"], fill=(148, 163, 184))
    tag = str(ov.get("tag", ""))
    if tag:
        tag = _fit_text(d, tag, f["mono_xs"], dw - 60)
        tw = d.textlength(tag, font=f["mono_xs"])
        d.rounded_rectangle([px + 14, py + 12, px + 36 + tw, py + 40], radius=14,
                            fill=pal["term_bg"] + (225,), outline=pal["term_edge"] + (255,))
        d.text((px + 25, py + 17), tag, font=f["mono_xs"], fill=pal["term_text"])
    for fo in ov.get("focus") or []:
        ft, fdur = float(fo.get("t", 0.0)), float(fo.get("dur", 1.6))
        if not (ft - 0.15 <= local <= ft + fdur):
            continue
        p = _spring(min(1.0, max(0.0, (local - ft) / 0.3)))
        col = pal.get(str(fo.get("color", "cyan")), pal["cyan"])
        fx0, fy0, fx1, fy1 = _focus_map(fo.get("rect") or (0, 0, 1, 1), crop, px, py, dw, dh,
                                       (px, py, px + dw, py + dh))
        if fx1 - fx0 < 6 or fy1 - fy0 < 6:
            continue
        grow = int((1 - p) * 14)
        box = [fx0 - 6 - grow, fy0 - 6 - grow, fx1 + 6 + grow, fy1 + 6 + grow]
        d.rounded_rectangle(box, radius=12, outline=col + (int(235 * p),), width=3)
        for ax, ay, sx, sy in ((box[0], box[1], 1, 1), (box[2], box[1], -1, 1),
                              (box[0], box[3], 1, -1), (box[2], box[3], -1, -1)):
            d.line([(ax, ay), (ax + sx * 14, ay)], fill=col + (235,), width=4)
            d.line([(ax, ay), (ax, ay + sy * 14)], fill=col + (235,), width=4)
        label = str(fo.get("label", ""))
        if label:
            label = _fit_text(d, label, f["mono_s"], dw - 40)
            lw = d.textlength(label, font=f["mono_s"])
            pos = str(fo.get("label_pos", "above"))
            if pos == "below":
                lx = min(max(px + 8, box[0]), px + dw - lw - 34)
                ly = min(py + dh - 34, box[3] + 6)
            elif pos == "right":
                lx = min(px + dw - lw - 34, box[2] + 8)
                ly = min(max(py + 8, box[1]), py + dh - 34)
            elif pos == "left":
                lx = max(px + 8, box[0] - lw - 24)
                ly = min(max(py + 8, box[1]), py + dh - 34)
            else:
                lx = min(max(px + 8, box[0]), px + dw - lw - 34)
                ly = max(py + 8, box[1] - 34)
            d.rounded_rectangle([lx, ly, lx + lw + 20, ly + 30], radius=10, fill=col + (235,))
            d.text((lx + 10, ly + 3), label, font=f["mono_s"], fill=(14, 20, 26))


_BOM_NODE_W = 250
_BOM_NODE_PAD = 20
_CNX_CODE_W = 140
_CNX_GAP = 24


def _bom_xray_graph(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                    f: dict, pal: dict) -> None:
    """Three-level BOM trace on a solid graphite card (no app bleed-through)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 440)))
    alpha = _overlay_alpha(ov)
    tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([16, 16, cw + 16, chh + 16], radius=26,
                         fill=pal["term_bg"] + (255,), outline=pal["cyan"] + (255,), width=2)
    td.rounded_rectangle([16, 16, cw + 16, 76], radius=26, fill=pal["term_head"] + (255,))
    td.rectangle([16, 50, cw + 16, 76], fill=pal["term_head"] + (255,))
    td.text((40, 24), str(ov.get("header", "BOM X-RAY")), font=f["card_m"], fill=pal["ink"])
    td.text((40, 84), str(ov.get("sub", "3-LEVEL TRACE  \u2022  PART \u2192 COMPANY \u2192 FAB")),
            font=f["mono_xs"], fill=pal["term_dim"])
    rows = ov.get("rows") or [{"part": "STM32H743ZIT6", "company": "STMicro", "fab": "Crolles 300mm"},
                              {"part": "BMI088", "company": "Bosch", "fab": "Dresden Fab"}]
    colx = (160, cw // 2, cw - 160)
    top = 150
    rh = max(92, (chh - 230) // max(1, len(rows)))
    for li, lab in enumerate(("PART", "COMPANY", "FAB")):
        td.text((colx[li] - td.textlength(lab, font=f["mono_xs"]) / 2, top - 28), lab,
                font=f["mono_xs"], fill=pal["term_dim"])
    for i, row in enumerate(rows):
        ry = top + i * rh + rh / 2
        p = _spring(min(1.0, max(0.0, (ov["local"] - 0.15 - i * 0.2) / 0.4)))
        if p <= 0.01:
            continue
        cols = (row.get("color", "cyan"), "gold", row.get("fab_color", "pink"))
        edges = []
        for li, key in enumerate(("part", "company", "fab")):
            text = str(row.get(key, ""))
            text = _fit_text(td, text, f["mono_s"], _BOM_NODE_W - 2 * _BOM_NODE_PAD)
            tw = td.textlength(text, font=f["mono_s"])
            bw = min(_BOM_NODE_W, tw + 2 * _BOM_NODE_PAD)
            bx = colx[li] - bw / 2
            col = pal.get(str(cols[li]), pal["cyan"])
            td.rounded_rectangle([bx, ry - 28, bx + bw, ry + 28], radius=14,
                                 fill=pal["card_a"] + (255,), outline=col + (255,), width=2)
            td.text((bx + _BOM_NODE_PAD, ry - 13), text, font=f["mono_s"],
                    fill=pal["card_text"])
            edges.append((bx, bx + bw))
        for li in (0, 1):
            a, b = edges[li][1] + 6, edges[li + 1][0] - 6
            if b <= a:
                continue
            td.line([(a, ry), (b, ry)], fill=pal["term_edge"] + (255,), width=2)
            ph = (float(ov["local"]) * 0.55 + i * 0.4 + li * 0.22) % 1.0
            px = a + (b - a) * ph
            td.ellipse([px - 5, ry - 5, px + 5, ry + 5],
                       fill=(pal["cyan"] if li == 0 else pal["gold"]) + (255,))
    foot = str(ov.get("footer", "AIR-GAPPED \u2022 0 BYTES SENT TO CLOUD"))
    fw = td.textlength(foot, font=f["mono_s"]) + 40
    fx, fy = (cw - fw) / 2, chh - 54
    pill = tuple(int(pal["term_bg"][i] * 0.86 + pal["cyan"][i] * 0.14) for i in range(3))
    td.rounded_rectangle([fx, fy, fx + fw, fy + 38], radius=19, fill=pill + (255,),
                         outline=pal["cyan"] + (255,))
    td.text((fx + 20, fy + 6), foot, font=f["mono_s"], fill=pal["ink"])
    if alpha < 0.999:
        tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
    frame.paste(tile, (ox - 20, oy - 20), tile)


def _connector_status_grid(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                           f: dict, pal: dict) -> None:
    """Five enterprise connectors, all honestly UNVERIFIED while offline."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 500)))
    alpha = _overlay_alpha(ov)
    amber = pal.get("amber_line", pal["gold"])
    amber_fill = pal.get("amber_fill", pal["term_head"])
    tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([16, 16, cw + 16, chh + 16], radius=26,
                         fill=pal["term_bg"] + (255,), outline=amber + (255,), width=2)
    td.rounded_rectangle([16, 16, cw + 16, 76], radius=26, fill=pal["term_head"] + (255,))
    td.rectangle([16, 50, cw + 16, 76], fill=pal["term_head"] + (255,))
    td.text((40, 24), str(ov.get("header", "ENTERPRISE CONNECTORS")),
            font=f["card_m"], fill=pal["ink"])
    ver = str(ov.get("version", "OFFLINE v1.0.0"))
    td.text((cw - 40 - td.textlength(ver, font=f["mono_xs"]), 30), ver,
            font=f["mono_xs"], fill=pal["term_dim"])
    rows = ov.get("rows") or []
    top = 96
    rh = min(64, (chh - 160) // max(1, len(rows)))
    code_x = 56
    label_x = code_x + _CNX_CODE_W + _CNX_GAP
    pill_w = 168
    pill_x = cw - 40 - pill_w
    for i, row in enumerate(rows):
        p = _spring(min(1.0, max(0.0, (ov["local"] - 0.1 - i * 0.12) / 0.35)))
        if p <= 0.01:
            continue
        yy = top + i * rh
        slide = int((1 - p) * 40)
        td.rounded_rectangle([40 + slide, yy, cw - 40 + slide, yy + rh - 10], radius=12,
                             fill=pal["term_head"] + (255,), outline=pal["term_edge"] + (255,),
                             width=1)
        td.text((code_x + slide, yy + 9), str(row.get("id", "")), font=f["mono_b"],
                fill=pal["ink"])
        td.text((label_x + slide, yy + 12), str(row.get("what", "")), font=f["card_s"],
                fill=pal["term_dim"])
        td.rounded_rectangle([pill_x + slide, yy + 8, pill_x + pill_w + slide, yy + rh - 18],
                             radius=12, fill=amber_fill + (255,), outline=amber + (255,), width=2)
        td.ellipse([pill_x + 12 + slide, yy + rh / 2 - 9, pill_x + 20 + slide, yy + rh / 2 - 1],
                   fill=amber + (255,))
        td.text((pill_x + 28 + slide, yy + 11), "UNVERIFIED", font=f["mono_xs"], fill=amber)
    foot = str(ov.get("footer", "15m Enterprise Polling Ready"))
    td.text((40, chh - 46), foot, font=f["mono_s"], fill=pal["term_dim"])
    note = str(ov.get("note", "ALL 5 OFFLINE"))
    td.text((cw - 40 - td.textlength(note, font=f["mono_xs"]), chh - 42), note,
            font=f["mono_xs"], fill=amber)
    if alpha < 0.999:
        tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
    frame.paste(tile, (ox - 20, oy - 20), tile)




def _app_icon(td: ImageDraw.ImageDraw, x: float, y: float, size: float, kind: str,
              pal: dict) -> None:
    """Rounded app icon: amber lightning folder or the Argus cobalt dot matrix."""
    x0, y0, x1, y1 = x, y, x + size, y + size
    if kind == "folder_bolt":
        td.rounded_rectangle([x0, y0, x1, y1], radius=size * 0.24,
                             fill=(255, 247, 237, 255), outline=pal["gold"] + (255,), width=3)
        td.rounded_rectangle([x0 + size * 0.16, y0 + size * 0.30, x1 - size * 0.16,
                              y1 - size * 0.18], radius=size * 0.08,
                             fill=pal["gold"] + (255,))
        cx, cy = x + size / 2, y + size / 2
        td.polygon([(cx - size * 0.10, cy - size * 0.20), (cx + size * 0.10, cy - size * 0.02),
                    (cx - size * 0.02, cy + size * 0.02), (cx + size * 0.10, cy + size * 0.20),
                    (cx - size * 0.12, cy + size * 0.04), (cx, cy - size * 0.01)],
                   fill=(255, 255, 255, 255))
    else:  # argus dot matrix
        td.rounded_rectangle([x0, y0, x1, y1], radius=size * 0.24,
                             fill=(255, 255, 255, 255), outline=pal["ink"] + (255,), width=3)
        r = size * 0.055
        for gy in range(3):
            for gx in range(3):
                cx = x + size * (0.30 + gx * 0.20)
                cy = y + size * (0.30 + gy * 0.20)
                td.ellipse([cx - r, cy - r, cx + r, cy + r], fill=pal["cyan"] + (255,))


def _title_banner(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                  f: dict, pal: dict) -> None:
    """Presentation title/summary card: title + version pill + optional line list."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 460)))
    alpha = _overlay_alpha(ov)
    tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([16, 16, cw + 16, chh + 16], radius=24,
                         fill=(255, 255, 255, 255), outline=pal["ink"] + (255,), width=3)
    td.rounded_rectangle([16, 16, cw + 16, 76], radius=24, fill=pal["term_head"] + (255,))
    td.rectangle([16, 50, cw + 16, 76], fill=pal["term_head"] + (255,))
    td.line([16, 76, cw + 16, 76], fill=pal["ink"] + (255,), width=3)
    td.text((40, 24), str(ov.get("header", "SISILIC OS")), font=f["card_m"], fill=pal["card_text"])
    kicker = str(ov.get("kicker", ""))
    if kicker:
        td.text((cw - 40 - td.textlength(kicker, font=f["mono_xs"]), 30), kicker,
                font=f["mono_xs"], fill=pal["card_dim"])
    icons = ov.get("icons") or []
    icon_w = 0
    if icons:
        icon_w = len(icons) * 96
        for i, ic in enumerate(icons):
            _app_icon(td, cw - 44 - (len(icons) - i) * 92, 100, 78, str(ic), pal)
    title = str(ov.get("title", "SISILIC OS"))
    max_title = cw - 88 - icon_w
    while title and td.textlength(title, font=f["caption"]) > max_title:
        title = title[:-1]
    td.text((44, 104), title, font=f["caption"], fill=pal["card_text"])
    ver = str(ov.get("version", "v1.0.0"))
    if ver:
        tw = td.textlength(title, font=f["caption"])
        pw = td.textlength(ver, font=f["mono_b"]) + 30
        vx = min(cw - 40 - pw - icon_w, 44 + tw + 24)
        td.rounded_rectangle([vx, 128, vx + pw, 172], radius=22,
                             fill=pal["cyan"] + (38,), outline=pal["cyan"] + (255,))
        td.text((vx + 15, 137), ver, font=f["mono_b"], fill=pal["cyan"])
    lines = [str(x) for x in (ov.get("lines") or [])]
    if ov.get("ripple"):
        cxr, cyr = cw - 120, 150
        for k in range(3):
            ph = (float(ov["local"]) * 0.5 + k / 3) % 1.0
            rr = 34 + ph * 90
            td.ellipse([cxr - rr, cyr - rr, cxr + rr, cyr + rr],
                       outline=pal["cyan"] + (int(70 * (1 - ph)),), width=2)
    if ov.get("spark"):
        local = float(ov["local"])
        sx0, sx1, sy = cw - 420, cw - 60, 300
        prog = min(1.0, local / 1.8)
        pts = [(sx0 + k * (sx1 - sx0) / 24,
                sy - k * 1.6 - 22 * math.sin(k * 0.5 + local * 0.6)) for k in range(25)]
        td.line(pts[:max(2, int(len(pts) * prog))], fill=pal.get("amber", pal["gold"]), width=3)
        fade = max(0.0, 1 - max(0.0, local - 2.4) / 0.9)
        if fade > 0:
            for k in range(6):
                ax = sx0 + 20 + k * 30
                td.line([ax, sy + 64, ax + 18, sy + 44],
                        fill=pal["gold"] + (int(190 * fade),), width=3)
    chips = [str(x) for x in (ov.get("chips") or [])]
    if chips:
        cx2, cy2 = 44, chh - 96
        for chip in chips:
            pw2 = td.textlength(chip, font=f["mono_xs"]) + 24
            td.rounded_rectangle([cx2, cy2, cx2 + pw2, cy2 + 30], radius=15,
                                 fill=pal["term_head"] + (255,), outline=pal["cyan"] + (160,))
            td.text((cx2 + 12, cy2 + 4), chip, font=f["mono_xs"], fill=pal["card_text"])
            cx2 += pw2 + 10
    for i, line in enumerate(lines):
        ly = 224 + i * 42
        if ly + 34 > chh - 8:
            break
        td.text((44, ly), line, font=f["mono_s"],
                fill=pal["card_text"] if i == 0 else pal["card_dim"])
    typed = str(ov.get("type_text", ""))
    if typed:
        n = int(min(len(typed), max(0.0, float(ov["local"]) - 0.5) * 16))
        shown = typed[:n]
        ty = chh - 150
        pw = td.textlength(typed, font=f["mono_s"]) + 36
        td.rounded_rectangle([44, ty, 44 + pw, ty + 42], radius=12,
                             fill=pal["term_head"] + (255,), outline=pal["cyan"] + (255,))
        td.text((58, ty + 8), shown, font=f["mono_s"], fill=pal["card_text"])
        if int(float(ov["local"]) * 3) % 2 == 0:
            cx2 = 58 + td.textlength(shown, font=f["mono_s"])
            td.rectangle([cx2, ty + 8, cx2 + 12, ty + 34], fill=pal["cyan"] + (255,))
    pills = [str(x) for x in (ov.get("pills") or [])]
    if pills:
        px2, py2 = 44, chh - 96
        for pill in pills:
            pw = td.textlength(pill, font=f["mono_xs"]) + 26
            td.rounded_rectangle([px2, py2, px2 + pw, py2 + 30], radius=15,
                                 fill=(255, 255, 255, 255), outline=pal["card_border"] + (255,))
            td.text((px2 + 13, py2 + 4), pill, font=f["mono_xs"], fill=pal["card_text"])
            px2 += pw + 10
    foot = str(ov.get("footer", ""))
    if foot and not typed and not pills and chh - 42 > 224 + len(lines) * 42 + 6:
        td.text((44, chh - 42), foot, font=f["mono_xs"], fill=pal["card_dim"])
    if alpha < 0.999:
        tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
    frame.paste(tile, (ox - 20, oy - 20), tile)


def _chapter_pill(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                  f: dict, pal: dict) -> None:
    """Subtle ``03 / DET-01 NOISE FILTER`` chapter marker."""
    label = str(ov.get("text", ""))
    if not label:
        return
    x, y = int(ov.get("x", 48)), int(ov.get("y", 18))
    tw = d.textlength(label, font=f["mono_s"])
    p = _spring(min(1.0, max(0.0, float(ov["local"]) / 0.4)))
    if p <= 0.01:
        return
    x0 = x - int((1 - p) * 30)
    d.rounded_rectangle([x0, y, x0 + tw + 44, y + 38], radius=19,
                        fill=pal["term_bg"] + (235,), outline=pal["gold"] + (220,))
    d.ellipse([x0 + 14, y + 15, x0 + 22, y + 23], fill=pal["gold"] + (255,))
    d.text((x0 + 30, y + 6), label, font=f["mono_s"], fill=pal["ink"])


def _paper_tile(cw: int, chh: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """White editorial card: ink border, soft offset shadow."""
    tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([26, 32, cw + 26, chh + 32], radius=24, fill=(17, 24, 39, 22))
    td.rounded_rectangle([16, 16, cw + 16, chh + 16], radius=24,
                         fill=(255, 255, 255, 255), outline=(17, 24, 39, 255), width=3)
    return tile, td


def _paper_header(td: ImageDraw.ImageDraw, cw: int, title: str, kicker: str,
                  f: dict, pal: dict) -> None:
    td.rounded_rectangle([16, 16, cw + 16, 74], radius=24, fill=pal["term_head"] + (255,))
    td.rectangle([16, 50, cw + 16, 74], fill=pal["term_head"] + (255,))
    td.line([16, 74, cw + 16, 74], fill=pal["ink"] + (255,), width=3)
    td.text((40, 25), title, font=f["card_m"], fill=pal["card_text"])
    if kicker:
        td.text((cw - 40 - td.textlength(kicker, font=f["mono_xs"]), 30), kicker,
                font=f["mono_xs"], fill=pal["card_dim"])


def _finish(frame: Image.Image, tile: Image.Image, ox: int, oy: int, ov: dict) -> None:
    alpha = _overlay_alpha(ov)
    if alpha < 0.999:
        tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
    frame.paste(tile, (ox - 20, oy - 20), tile)


def _window_stack(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                  f: dict, pal: dict) -> None:
    """Stacked app windows with an optional frozen '(Not responding)' state + cursor."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 430)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "BUSY PC")),
                  str(ov.get("kicker", "3 apps open")), f, pal)
    wins = ov.get("windows") or ["Browser", "Video editor", "Task Manager"]
    stuck = int(ov.get("stuck_index", 0))
    stuck_now = bool(ov.get("not_responding")) and float(ov["local"]) >= float(ov.get("stuck_at", 0.0))
    for i, name in enumerate(wins):
        wx, wy = 52 + i * 26, 100 + i * 84
        ww, wh = cw - 160 - i * 12, 92
        jit = 0
        if i == stuck and stuck_now:
            jit = int(math.sin(float(ov["local"]) * 46.0) * 3)
        td.rounded_rectangle([wx + 8 + jit, wy + 10, wx + ww + 8 + jit, wy + wh + 10],
                             radius=14, fill=(17, 24, 39, 16))
        td.rounded_rectangle([wx + jit, wy, wx + ww + jit, wy + wh], radius=14,
                             fill=(255, 255, 255, 255), outline=pal["ink"] + (255,), width=3)
        td.rounded_rectangle([wx + jit, wy, wx + ww + jit, wy + 34], radius=14,
                             fill=pal["term_head"] + (255,))
        td.rectangle([wx + jit, wy + 22, wx + ww + jit, wy + 34], fill=pal["term_head"] + (255,))
        td.text((wx + 16 + jit, wy + 5), name, font=f["mono_s"], fill=pal["card_text"])
        for k in range(3):
            td.ellipse([wx + ww - 66 + k * 16 + jit, wy + 12, wx + ww - 56 + k * 16 + jit, wy + 22],
                       fill=pal["card_dim"] + (170,))
        if i == stuck and stuck_now:
            td.text((wx + 16 + jit, wy + 44), "(Not responding)", font=f["mono_s"],
                    fill=pal["gold"])
            td.line([wx + 16 + jit, wy + 74, wx + ww - 30 + jit, wy + 74],
                    fill=pal["card_dim"] + (110,), width=2)
    cx, cy = int(cw * 0.62), int(chh * 0.74)
    p = _spring(min(1.0, max(0.0, float(ov["local"]) / 0.5)))
    pts = [(cx, cy), (cx, cy + 46), (cx + 12, cy + 34), (cx + 22, cy + 50),
           (cx + 30, cy + 44), (cx + 20, cy + 29), (cx + 36, cy + 27)]
    td.polygon([(x, y - int((1 - p) * 18)) for x, y in pts], fill=pal["ink"] + (255,),
               outline=(255, 255, 255, 255))
    _finish(frame, tile, ox, oy, ov)


def _stopwatch_ring(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                    f: dict, pal: dict) -> None:
    """Chunky ring gauge sweeping from 0.8s to 4.9s with a giant numeric tick."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 400)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "ONE CLICK")),
                  str(ov.get("kicker", "Task Manager")), f, pal)
    cx, cy = cw / 2, chh / 2 + 30
    r = min(cw, chh) * 0.27
    a0, a1 = float(ov.get("from", 0.8)), float(ov.get("to", 4.9))
    t01 = _ease(min(1.0, max(0.0, float(ov["local"]) / float(ov.get("dur", 3.0)))))
    val = a0 + (a1 - a0) * t01
    for k in range(40):
        ang = -math.pi / 2 + k * math.pi * 2 / 40
        td.line([cx + math.cos(ang) * (r + 10), cy + math.sin(ang) * (r + 10),
                 cx + math.cos(ang) * (r + 18), cy + math.sin(ang) * (r + 18)],
                fill=pal["card_dim"] + (110,), width=2)
    td.arc([cx - r, cy - r, cx + r, cy + r], -90, 270, fill=pal["card_border"] + (60,), width=16)
    if t01 > 0.01:
        td.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * t01,
               fill=pal["gold"] + (255,), width=16)
    big = f"{val:.1f}s"
    td.text((cx - td.textlength(big, font=f["caption"]) / 2, cy - 46), big,
            font=f["caption"], fill=pal["card_text"])
    sub = str(ov.get("sub", "Task Manager"))
    td.text((cx - td.textlength(sub, font=f["mono_s"]) / 2, cy + r + 20), sub,
            font=f["mono_s"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _benchmark_pair(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                    f: dict, pal: dict) -> None:
    """Side-by-side timing bars plus a light process-monitor mock."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 420)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "ONE CLICK, BUSY PC")),
                  str(ov.get("kicker", "lower is better")), f, pal)
    rows = ov.get("rows") or [["Argus", 71, "cyan"], ["Task Manager", 4858, "gold"]]
    mx = max(float(v) for _, v, _ in rows)
    for i, (name, val, col) in enumerate(rows):
        yy = 100 + i * 78
        colr = pal.get(str(col), pal["cyan"])
        td.text((44, yy), str(name), font=f["mono_s"], fill=pal["card_text"])
        lab = f"{int(val):,} ms"
        td.text((cw - 44 - td.textlength(lab, font=f["mono_b"]), yy - 4), lab,
                font=f["mono_b"], fill=colr)
        bw = (cw - 88) * float(val) / mx
        td.rounded_rectangle([44, yy + 36, 44 + max(20, bw), yy + 56], radius=10,
                             fill=colr + (255,))
        td.rounded_rectangle([44, yy + 36, cw - 44, yy + 56], radius=10,
                             outline=pal["card_border"] + (70,), width=2)
    py = chh - 132
    td.rounded_rectangle([40, py, cw - 24, chh - 28], radius=14, fill=pal["card_b"] + (255,),
                         outline=pal["card_border"] + (90,), width=2)
    td.text((56, py + 8), "Processes", font=f["mono_xs"], fill=pal["card_dim"])
    for j, (nm, pct) in enumerate((("Argus.exe", 4), ("chrome.exe", 61), ("Code.exe", 22))):
        yy = py + 32 + j * 24
        td.text((56, yy), nm, font=f["mono_s"], fill=pal["card_text"])
        td.text((cw - 96, yy + 4), f"{pct}%", font=f["mono_xs"], fill=pal["card_dim"])
        td.rounded_rectangle([300, yy + 7, 300 + pct * 5, yy + 17], radius=5,
                             fill=pal["cyan"] + (170,))
    _finish(frame, tile, ox, oy, ov)


def _calendar_30day_grid(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """3x10 cobalt day tiles popping in over a mini timeline strip."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 430)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "ARGUS HISTORY")),
                  str(ov.get("kicker", "30 days")), f, pal)
    cols, gw = 10, (cw - 100) / 10
    for n in range(30):
        p = _spring(min(1.0, max(0.0, (float(ov["local"]) - 0.1 - n * 0.045) / 0.3)))
        if p <= 0.01:
            continue
        gx, gy = 50 + (n % cols) * gw, 92 + (n // cols) * 76
        td.rounded_rectangle([gx, gy, gx + gw - 12, gy + 60], radius=10,
                             fill=pal["cyan"] + (int(36 + 184 * p),), outline=pal["cyan"] + (255,),
                             width=2)
        num = str(n + 1)
        td.text((gx + (gw - 12 - td.textlength(num, font=f["mono_s"])) / 2, gy + 15), num,
                font=f["mono_s"], fill=pal["card_text"])
    ty = chh - 64
    td.line([50, ty, cw - 40, ty], fill=pal["card_border"] + (255,), width=3)
    for k in range(6):
        xx = 50 + k * (cw - 90) / 5
        td.ellipse([xx - 4, ty - 4, xx + 4, ty + 4], fill=pal["cyan"] + (255,))
    pill = str(ov.get("pill", "Earliest record \u2022 Oct 5, 00:06"))
    pw = td.textlength(pill, font=f["mono_xs"]) + 28
    td.rounded_rectangle([50, chh - 42, 50 + pw, chh - 10], radius=12,
                         fill=pal["term_head"] + (255,), outline=pal["cyan"] + (220,))
    td.text((64, chh - 38), pill, font=f["mono_xs"], fill=pal["card_text"])
    _finish(frame, tile, ox, oy, ov)


def _trash_bounce_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                       f: dict, pal: dict) -> None:
    """Tilted document bouncing off a soft-blue trash bin with a 'File in use' pill."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 400)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "DELETE A FILE")),
                  str(ov.get("kicker", "in use?")), f, pal)
    bx, by = cw - 190, chh - 230
    td.rounded_rectangle([bx, by, bx + 120, by + 130], radius=16,
                         fill=(234, 240, 247, 255), outline=pal["cyan"] + (255,), width=4)
    td.line([bx - 12, by, bx + 132, by], fill=pal["cyan"] + (255,), width=6)
    td.line([bx + 40, by - 14, bx + 80, by - 14], fill=pal["cyan"] + (255,), width=6)
    for k in range(3):
        td.line([bx + 26 + k * 30, by + 24, bx + 26 + k * 30, by + 106],
                fill=pal["cyan"] + (120,), width=4)
    ph = (float(ov["local"]) % 1.8) / 1.8
    if ph < 0.5:
        k = ph / 0.5
        dx = 470 * (1 - (1 - k) ** 3)
        lift = abs(math.sin(k * math.pi)) * 50
    else:
        k = (ph - 0.5) / 0.5
        dx = 470 - 210 * math.sin(k * math.pi) * math.exp(-k * 1.4)
        lift = max(0.0, 22 * (1 - k))
    doc = Image.new("RGBA", (170, 200), (0, 0, 0, 0))
    dd = ImageDraw.Draw(doc)
    dd.rounded_rectangle([4, 4, 150, 180], radius=12, fill=(255, 255, 255, 255),
                         outline=(17, 24, 39, 255), width=3)
    dd.text((18, 16), "Meeting", font=f["mono_s"], fill=(17, 24, 39, 255))
    dd.text((18, 44), "notes", font=f["mono_s"], fill=(17, 24, 39, 255))
    for k2 in range(4):
        dd.line([22, 90 + k2 * 22, 132 - k2 * 10, 90 + k2 * 22], fill=(100, 116, 139, 255), width=4)
    doc = doc.rotate(12, expand=True, resample=Image.BICUBIC)
    tile.paste(doc, (max(30, int(50 + dx)), int(chh - 220 - lift)), doc)
    pill = str(ov.get("pill", "File in use"))
    pw = td.textlength(pill, font=f["mono_s"]) + 30
    td.rounded_rectangle([cw - 44 - pw, 96, cw - 44, 140], radius=22, fill=pal["gold"] + (255,))
    td.text((cw - 44 - pw + 15, 101), pill, font=f["mono_s"], fill=(255, 255, 255, 255))
    _finish(frame, tile, ox, oy, ov)


def _keycap_trio(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                 f: dict, pal: dict) -> None:
    """Three tactile keycaps pressing down while turning cobalt."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 340)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "HOTKEY OVERRIDE")),
                  str(ov.get("kicker", "optional")), f, pal)
    keys = ov.get("keys") or ["Ctrl", "Shift", "Esc"]
    for i, k in enumerate(keys):
        p = min(1.0, max(0.0, (float(ov["local"]) - 0.25 - i * 0.25) / 0.35))
        press = int(_spring(p) * 10) if p > 0 else 0
        kx, ky = 56 + i * ((cw - 120 - 144) / 2), chh / 2 - 10 + press
        col = tuple(int(255 + (pal["cyan"][c] - 255) * p) for c in range(3))
        td.rounded_rectangle([kx + 6, ky + 16, kx + 150, ky + 92], radius=16,
                             fill=(17, 24, 39, 36))
        td.rounded_rectangle([kx, ky, kx + 144, ky + 76], radius=16, fill=col + (255,),
                             outline=pal["ink"] + (255,), width=3)
        td.text((kx + (144 - td.textlength(k, font=f["mono_b"])) / 2, ky + 20), k,
                font=f["mono_b"], fill=pal["ink"] if p < 0.5 else (255, 255, 255))
    _finish(frame, tile, ox, oy, ov)


def _github_star_bar(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                     f: dict, pal: dict) -> None:
    """Outlined repo pill bar with an orange focus ring and cursor click pop."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 250)))
    tile, td = _paper_tile(cw, chh)
    items = ov.get("items") or ["Notifications", "Fork 561", "Star 17.1k"]
    x, y = 40, chh / 2 - 34
    for i, it in enumerate(items):
        tw = td.textlength(it, font=f["mono_s"]) + 40
        hot = i == len(items) - 1
        td.rounded_rectangle([x, y, x + tw, y + 68], radius=34, fill=(255, 255, 255, 255),
                             outline=(pal["gold"] if hot else pal["card_border"]) + (255,),
                             width=3 if hot else 2)
        td.text((x + 20, y + 18), it, font=f["mono_s"], fill=pal["card_text"])
        x += tw + 16
    p = min(1.0, max(0.0, (float(ov["local"]) - 0.5) / 0.4))
    if p > 0:
        cx, cy = x - 70, y + 74
        td.polygon([(cx, cy), (cx, cy + 40), (cx + 10, cy + 30), (cx + 19, cy + 44),
                    (cx + 26, cy + 39), (cx + 17, cy + 25), (cx + 31, cy + 23)],
                   fill=pal["ink"] + (255,), outline=(255, 255, 255, 255))
        if p < 1:
            rr = 18 + 34 * p
            td.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                       outline=pal["gold"] + (int(210 * (1 - p)),), width=3)
    _finish(frame, tile, ox, oy, ov)


def _metric_flash(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                  f: dict, pal: dict) -> None:
    """Hero metric with radiating vector speedlines."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 320)))
    tile, td = _paper_tile(cw, chh)
    col = pal.get(str(ov.get("color", "cyan")), pal["cyan"])
    p = _spring(min(1.0, max(0.0, float(ov["local"]) / 0.45)))
    for k in range(7):
        yy = chh * 0.24 + k * chh * 0.075
        ln = 50 + (k * 37 + int(float(ov["local"]) * 90)) % 130
        td.line([cw - 44 - ln, yy, cw - 44, yy], fill=col + (int(90 * p),), width=4)
    big = str(ov.get("value", "68\u00d7"))
    tw = td.textlength(big, font=f["caption"])
    td.text(((cw - tw) / 2, chh * 0.28), big, font=f["caption"], fill=col + (255,))
    lab = str(ov.get("label", "faster than Task Manager"))
    td.text(((cw - td.textlength(lab, font=f["mono_s"])) / 2, chh * 0.28 + 104), lab,
            font=f["mono_s"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _logo_burst(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                f: dict, pal: dict) -> None:
    """Argus dot-grid icon popping in with UI shards."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 400)))
    tile, td = _paper_tile(cw, chh)
    cx, cy = cw / 2, chh / 2 - 6
    p = _spring(min(1.0, max(0.0, float(ov["local"]) / 0.5)))
    size = 136 * p
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = 104 + 46 * ((float(ov["local"]) * 0.8 + k * 0.1) % 1.0)
        sx, sy = cx + math.cos(ang) * rr, cy + math.sin(ang) * rr
        col = (pal["cyan"], pal["gold"], pal["ink"])[k % 3]
        fade = int(210 * (1 - (rr - 104) / 46))
        td.rectangle([sx - 6, sy - 3, sx + 6, sy + 3], fill=col + (fade,))
    if size > 4:
        _app_icon(td, cx - size / 2, cy - size / 2, size, str(ov.get("icon", "argus")), pal)
    lab = str(ov.get("label", "Argus"))
    td.text((cx - td.textlength(lab, font=f["card_m"]) / 2, cy + 100), lab,
            font=f["card_m"], fill=pal["card_text"])
    _finish(frame, tile, ox, oy, ov)


def _app_usage_list(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                    f: dict, pal: dict) -> None:
    """File-in-use rows with high-contrast names, culprit highlight and End task pills."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 440)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "FILE IN USE")),
                  str(ov.get("kicker", "2 apps hold it")), f, pal)
    rows = ov.get("rows") or ["Visual Studio Code", "Windows Safety", "Notepad"]
    hot = int(ov.get("highlight", 0))
    top = 96
    rh = min(96, (chh - 150) // max(1, len(rows)))
    for i, name in enumerate(rows):
        p = _spring(min(1.0, max(0.0, (float(ov["local"]) - 0.15 - i * 0.15) / 0.35)))
        if p <= 0.01:
            continue
        yy = top + i * rh
        slide = int((1 - p) * 30)
        border = pal["cyan"] if i == hot else pal["card_border"]
        td.rounded_rectangle([40 + slide, yy, cw - 40 + slide, yy + rh - 14], radius=14,
                             fill=(255, 255, 255, 255), outline=border + (255,),
                             width=4 if i == hot else 2)
        td.rounded_rectangle([56 + slide, yy + 16, 94 + slide, yy + 54], radius=8,
                             fill=(pal["cyan"] if i == hot else pal["card_dim"]) + (255,))
        td.text((108 + slide, yy + 12), name, font=f["card_m"], fill=pal["card_text"])
        lab = "End task"
        pw = td.textlength(lab, font=f["mono_s"]) + 28
        px = cw - 56 - pw + slide
        td.rounded_rectangle([px, yy + 16, px + pw, yy + rh - 30], radius=16,
                             fill=(255, 241, 242, 255), outline=(225, 29, 72, 255), width=2)
        td.text((px + 14, yy + 21), lab, font=f["mono_s"], fill=(190, 18, 60))
    _finish(frame, tile, ox, oy, ov)


def _mini_graph_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                     f: dict, pal: dict) -> None:
    """Muted 60-second line graph (Task Manager's short memory)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 420)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "TASK MANAGER")),
                  str(ov.get("kicker", "short memory")), f, pal)
    lab = str(ov.get("label", "60 seconds"))
    td.text((44, 96), lab, font=f["card"], fill=pal["card_dim"])
    base = chh - 108
    td.line([44, base, cw - 44, base], fill=pal["card_border"] + (70,), width=2)
    pts = []
    for i in range(30):
        v = 26 + 12 * math.sin(i * 0.9) + 8 * math.sin(i * 0.31 + 1.2)
        pts.append((44 + i * (cw - 88) / 29, base - max(4, v)))
    td.line(pts, fill=pal["card_dim"] + (190,), width=4)
    td.text((44, chh - 58), str(ov.get("foot", "Task Manager \u2022 60s rolling")),
            font=f["mono_s"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _spike_panel(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                 f: dict, pal: dict) -> None:
    """30-day telemetry with the culprit spike circled in rust."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 420)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "ARGUS \u2022 30 DAYS")),
                  str(ov.get("kicker", "spike found")), f, pal)
    base = chh - 118
    td.line([44, base, cw - 44, base], fill=pal["card_border"] + (70,), width=2)
    pts = []
    for i in range(30):
        v = 18 + 10 * math.sin(i * 0.9) + (86 if i == 21 else 0)
        pts.append((44 + i * (cw - 88) / 29, base - max(4, v)))
    td.line(pts, fill=pal["cyan"] + (220,), width=4)
    px, py = pts[21]
    td.ellipse([px - 36, py - 36, px + 36, py + 36], outline=pal["gold"] + (255,), width=5)
    td.text((44, chh - 74), "chrome.exe", font=f["mono_s"], fill=pal["card_text"])
    td.rounded_rectangle([cw - 184, chh - 82, cw - 40, chh - 36], radius=12,
                         fill=pal["gold"] + (26,), outline=pal["gold"] + (255,), width=2)
    td.text((cw - 170, chh - 74), "62% CPU", font=f["mono_xs"], fill=pal["gold"])
    _finish(frame, tile, ox, oy, ov)


def _split_choice(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                  f: dict, pal: dict) -> None:
    """Task Manager (Not responding) vs Argus, with the cursor clicking Argus."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 430)))
    tile, td = _paper_tile(cw, chh)
    half = (cw - 96) / 2
    td.rounded_rectangle([36, 44, 36 + half, chh - 44], radius=16, fill=pal["card_b"] + (255,),
                         outline=pal["card_dim"] + (160,), width=3)
    td.text((52, 64), "Task Manager", font=f["card_m"], fill=pal["card_dim"])
    td.text((52, 112), "(Not responding)", font=f["mono_s"], fill=pal["gold"])
    rx = 36 + half + 24
    td.rounded_rectangle([rx, 44, rx + half, chh - 44], radius=16, fill=(255, 255, 255, 255),
                         outline=pal["cyan"] + (255,), width=4)
    _app_icon(td, rx + half / 2 - 54, 78, 108, "argus", pal)
    td.text((rx + half / 2 - td.textlength("Argus", font=f["caption"]) / 2, chh - 156),
            "Argus", font=f["caption"], fill=pal["card_text"])
    k = min(1.0, max(0.0, (float(ov["local"]) - 0.6) / 1.2))
    cx = 36 + half + 26 + (half - 20) * k
    cy = chh - 230
    td.polygon([(cx, cy), (cx, cy + 38), (cx + 9, cy + 29), (cx + 17, cy + 42),
                (cx + 24, cy + 37), (cx + 16, cy + 24), (cx + 29, cy + 22)],
               fill=pal["ink"] + (255,), outline=(255, 255, 255, 255))
    if 0.72 < k < 1.0:
        rr = 14 + 28 * ((k - 0.72) / 0.28)
        td.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                   outline=pal["cyan"] + (int(210 * (1 - (k - 0.72) / 0.28)),), width=3)
    _finish(frame, tile, ox, oy, ov)


def _footnote(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
              f: dict, pal: dict) -> None:
    """Compact slate footnote tucked under a card."""
    text = str(ov.get("text", ""))
    if not text:
        return
    p = _ease(min(1.0, max(0.0, float(ov["local"]) / 0.4)))
    col = pal.get(str(ov.get("color", "slate")), pal["card_dim"])
    x, y = int(ov.get("x", 72)), int(ov.get("y", 700))
    d.text((x, y), text, font=f["mono_xs"], fill=tuple(int(c * p) for c in col))


def _wrap_text(d: ImageDraw.ImageDraw, text: str, font, max_w: float) -> list[str]:
    lines, cur = [], ""
    for word in str(text).split():
        test = (cur + " " + word).strip()
        if d.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _pipeline_4stage_flow(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                          f: dict, pal: dict) -> None:
    """Left-to-right editorial architecture flow with sequential highlight pulses."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 520)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "FINRIX PIPELINE")),
                  str(ov.get("kicker", "end to end")), f, pal)
    stages = ov.get("stages") or [
        {"n": "1", "title": "Trigger", "sub": "main.py Rich CLI", "file": "main.py"},
        {"n": "2", "title": "Collect + Enrich", "sub": "4 sources + FinBERT", "file": "data_fetcher.py"},
        {"n": "3", "title": "Forecast", "sub": "Local CPU / Modal A10G TFT", "file": "model_engine.py"},
        {"n": "4", "title": "Evaluate", "sub": "trade_risk.py backtest", "file": "trade_risk.py"},
    ]
    act = min(len(stages) - 1,
              int(max(0.0, float(ov["local"])) / max(0.8, float(ov.get("stage_secs", 1.6)))))
    gap = 52
    bw = (cw - 80 - gap * (len(stages) - 1)) / len(stages)
    top, bh = 108, chh - 168
    for i, stg in enumerate(stages):
        bx = 40 + i * (bw + gap)
        on = i == act
        col = pal["cyan"] if on else pal["card_border"]
        if on:
            pul = 0.5 + 0.5 * math.sin(float(ov["local"]) * 4.0)
            td.rounded_rectangle([bx - 5, top - 5, bx + bw + 5, top + bh + 5], radius=20,
                                 outline=pal["cyan"] + (int(45 + 55 * pul),), width=3)
        td.rounded_rectangle([bx + 6, top + 12, bx + bw + 6, top + bh + 12], radius=16,
                             fill=(17, 24, 39, 16))
        td.rounded_rectangle([bx, top, bx + bw, top + bh], radius=16,
                             fill=(255, 255, 255, 255), outline=col + (255,), width=4 if on else 2)
        td.ellipse([bx + 18, top + 18, bx + 54, top + 54],
                   fill=(pal["cyan"] if on else pal["term_head"]) + (255,))
        td.text((bx + 30, top + 24), str(stg["n"]), font=f["mono_s"], fill=pal["card_text"])
        tlines = _wrap_text(td, str(stg["title"]), f["card_m"], bw - 30)[:2]
        for j, ln in enumerate(tlines):
            td.text((bx + 18, top + 66 + j * 36), ln, font=f["card_m"], fill=pal["card_text"])
        sub_y = top + 74 + len(tlines) * 36
        for j, ln in enumerate(_wrap_text(td, stg["sub"], f["mono_xs"], bw - 30)[:3]):
            td.text((bx + 18, sub_y + j * 26), ln, font=f["mono_xs"], fill=pal["card_dim"])
        td.text((bx + 18, top + bh - 34), str(stg["file"]), font=f["mono_xs"], fill=pal["cyan"])
        if i < len(stages) - 1:
            ax0, ax1, ay = bx + bw + 10, bx + bw + gap - 10, top + bh / 2
            hot = i == act
            td.line([ax0, ay, ax1 - 10, ay],
                    fill=(pal["cyan"] if hot else pal["card_dim"]) + (220,), width=3)
            td.polygon([(ax1, ay), (ax1 - 11, ay - 7), (ax1 - 11, ay + 7)],
                       fill=(pal["cyan"] if hot else pal["card_dim"]) + (255,))
            if hot:
                fx2 = ax0 + (ax1 - 10 - ax0) * ((float(ov["local"]) * 0.9) % 1.0)
                td.ellipse([fx2 - 5, ay - 5, fx2 + 5, ay + 5], fill=pal["cyan"] + (255,))
    _finish(frame, tile, ox, oy, ov)


def _bezier3(a: tuple, b: tuple, c: tuple, e: tuple, t: float) -> tuple[float, float]:
    """Cubic bezier point for smooth S-shaped routing tracks."""
    t = max(0.0, min(1.0, t))
    u = 1 - t
    return (u ** 3 * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t ** 3 * e[0],
            u ** 3 * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t ** 3 * e[1])


def _four_source_ingestion_grid(frame: Image.Image, cfg: dict, ov: dict,
                                d: ImageDraw.ImageDraw, f: dict, pal: dict) -> None:
    """Left source column -> open routing channel -> hub sockets (tracks never cross)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 620)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "4-SOURCE INGESTION")),
                  str(ov.get("kicker", "data_fetcher.py")), f, pal)
    srcs = ov.get("sources") or [
        ["Yahoo Finance", "OHLCV price"], ["FRED", "Federal Reserve macro"],
        ["CFTC", "Institutional COT"], ["RSS Feeds", "real-time news"]]
    pops = ov.get("pop_times") or [0.1, 0.6, 1.1, 1.6]
    local = float(ov["local"])
    hub_x = cw - 360
    col_x0, col_w = 40, 330
    hub_w = cw - 40 - hub_x
    hub_y0, hub_h = 100, chh - 180

    # hub card + four receiving sockets on its left edge
    sock_ys = [hub_y0 + 52 + k * (hub_h - 104) / 3 for k in range(4)]
    td.rounded_rectangle([hub_x, hub_y0, hub_x + hub_w, hub_y0 + hub_h], radius=18,
                         fill=pal["term_head"] + (255,), outline=pal["cyan"] + (255,), width=3)
    for j, ln in enumerate(_wrap_text(td, "FinBERT Sentiment + Quant Dataset",
                                     f["card_m"], hub_w - 56)[:4]):
        td.text((hub_x + 28, hub_y0 + 26 + j * 40), ln, font=f["card_m"], fill=pal["card_text"])
    td.text((hub_x + 28, hub_y0 + hub_h - 40), "one pipeline", font=f["mono_xs"],
            fill=pal["card_dim"])
    track_cols = [pal["cyan"], pal.get("amber", pal["gold"]), pal.get("slate", pal["card_dim"]),
                  pal["gold"]]
    for k, sy in enumerate(sock_ys):
        td.ellipse([hub_x - 8, sy - 8, hub_x + 8, sy + 8], fill=(255, 255, 255, 255),
                   outline=track_cols[k] + (255,), width=3)

    slot_h = (chh - 190) / 4
    for i, (name, sub) in enumerate(srcs):
        gy = 100 + i * slot_h
        card_h = slot_h - 10
        p = _ease_out_back(min(1.0, max(0.0, (local - float(pops[i])) / 0.4)))
        if p <= 0.01:
            td.rounded_rectangle([col_x0, gy, col_x0 + col_w, gy + card_h], radius=14,
                                 outline=pal["card_border"] + (55,), width=2)
            continue
        td.rounded_rectangle([col_x0 + 6, gy + 10, col_x0 + col_w + 6, gy + card_h + 10],
                             radius=14, fill=(17, 24, 39, 16))
        td.rounded_rectangle([col_x0, gy, col_x0 + col_w, gy + card_h], radius=14,
                             fill=(255, 255, 255, 255), outline=pal["card_border"] + (255,),
                             width=2)
        td.rounded_rectangle([col_x0, gy + 12, col_x0 + 10, gy + card_h - 12], radius=5,
                             fill=track_cols[i] + (255,))
        td.text((col_x0 + 26, gy + 10), str(name), font=f["card_m"], fill=pal["card_text"])
        td.text((col_x0 + 26, gy + 48), str(sub), font=f["mono_xs"], fill=pal["card_dim"])
        td.text((col_x0 + 26, gy + card_h - 32), f"{i + 1}", font=f["mono_xs"],
                fill=track_cols[i])

        port = (col_x0 + col_w, gy + card_h / 2)
        end = (hub_x, sock_ys[i])
        c1, c2 = (port[0] + 80, port[1]), (end[0] - 90, end[1])
        track = [_bezier3(port, c1, c2, end, k / 24) for k in range(25)]
        td.line(track, fill=track_cols[i] + (150,), width=3)
        for q in range(2):
            ph = (local * 0.5 + i * 0.19 + q * 0.5) % 1.0
            if ph < 0.02:
                continue
            bx, by = _bezier3(port, c1, c2, end, ph)
            td.rounded_rectangle([bx - 6, by - 4, bx + 6, by + 4], radius=4,
                                 fill=track_cols[i] + (255,))
    _finish(frame, tile, ox, oy, ov)


def _price_ticks(levels: int = 5, top: float = 4200.0, step: float = 75.0) -> list[str]:
    """Y-axis labels for the fan chart: higher price first (upright axis)."""
    return [f"${top - g * step:,.0f}" for g in range(levels)]


def _tft_quantile_fan_chart(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                           f: dict, pal: dict) -> None:
    """Animated candlestick history unfurling into P90/P50/P10 quantile bands."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 520)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "TFT QUANTILE FORECAST")),
                  str(ov.get("kicker", "model_engine.py")), f, pal)
    amber = pal.get("amber", pal["gold"])
    local = float(ov["local"])
    x0, y0, x1, y1 = 60, 110, cw - 290, chh - 110
    prog = _ease_in_out_cubic(min(1.0, max(0.0, local / 2.4)))
    mid = y0 + (y1 - y0) * 0.55
    split = x0 + (x1 - x0) * 0.44
    for g, tick in enumerate(_price_ticks()):
        gy = y0 + (y1 - y0) * g / 4
        td.line([x0, gy, x1, gy], fill=pal["card_border"] + (26,), width=1)
        td.text((x0 - 44, gy - 10), tick, font=f["mono_xs"], fill=pal["card_dim"])
    n = 16
    vals = [mid - 34 * math.sin(k * 0.7) - 12 * math.sin(k * 0.31) for k in range(n)]
    upto = int(n * min(1.0, prog * 1.7))
    for k in range(max(1, upto)):
        px = x0 + k * (split - x0) / (n - 1)
        o, c = vals[k], vals[k] + 10 * math.sin(k)
        if k % 2:
            o, c = c, o
        hi, lo = min(o, c) - 8 - 4 * (k % 3), max(o, c) + 8 + 4 * ((k + 1) % 3)
        col = pal["cyan"] if c < o else amber
        td.line([px, hi, px, lo], fill=col + (220,), width=2)
        td.rectangle([px - 4, min(o, c), px + 4, max(o, c)], fill=col + (190,))
    up, med, low = [], [], []
    steps = int(16 * min(1.0, max(0.0, (prog - 0.3) / 0.7)))
    wave = 0.5 + 0.5 * math.sin(local * 2.0)
    for j in range(steps + 1):
        xx = split + (x1 - split) * j / 16
        spread = 8 + 76 * (j / 16) ** 1.2 + 4 * math.sin(local * 1.8 - j * 0.3)
        yy = mid + 9 * math.sin(j * 0.4 + local * 1.2)
        med.append((xx, yy))
        up.append((xx, yy - spread))
        low.append((xx, yy + spread))
    if len(med) > 1:
        td.polygon(up + low[::-1], fill=pal["cyan"] + (int(18 + 10 * wave),))
        td.polygon(med + low[::-1], fill=amber + (int(16 + 8 * wave),))
        for series, col in ((up, pal["cyan"]), (low, amber), (med, pal["ink"])):
            td.line(series, fill=col + (215,), width=3)
            ex, ey = series[-1]
            for k in range(3):
                td.line([ex + 10 + k * 10, ey, ex + 16 + k * 10, ey], fill=col + (255,), width=2)
    for i, (lab, col) in enumerate((("Upside P90", pal["cyan"]), ("Median P50", pal["ink"]),
                                   ("Downside P10", amber))):
        ly = y0 + 44 + i * 46
        td.rounded_rectangle([x1 + 20, ly - 10, x1 + 34, ly + 4], radius=3, fill=col + (255,))
        td.text((x1 + 46, ly - 14), lab, font=f["mono_s"], fill=col)
    td.text((50, chh - 56), str(ov.get("foot", "conceptual quantile band illustration")),
            font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _dual_path_toggle_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                           f: dict, pal: dict) -> None:
    """Local CPU vs Modal A10G with a tactile sliding pill toggle and upload stream."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 430)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "EXECUTION ENGINE")),
                  str(ov.get("kicker", "system settings")), f, pal)
    amber = pal.get("amber", pal["gold"])
    sage = pal.get("sage", pal["cyan"])
    local = float(ov["local"])
    phase = 0.5 - 0.5 * math.cos(local * 2.2)
    if "active_at" in ov:
        phase = 1.0 if local >= float(ov["active_at"]) else 0.0
    active = 1 if phase > 0.5 else 0
    half = (cw - 90) / 2
    top = 150
    for i, (name, sub) in enumerate((("Local CPU", "on-device inference"),
                                    ("Modal A10G", "cloud GPU worker"))):
        x = 36 + i * (half + 18)
        on = i == active
        col = pal["cyan"] if i == 0 else amber
        td.rounded_rectangle([x + 6, top + 10, x + half + 6, chh - 36], radius=16,
                             fill=(17, 24, 39, 14))
        td.rounded_rectangle([x, top, x + half, chh - 46], radius=16, fill=(255, 255, 255, 255),
                             outline=(col if on else pal["card_border"]) + (255,),
                             width=4 if on else 2)
        td.text((x + 20, top + 18), name, font=f["card_m"], fill=pal["card_text"])
        td.text((x + 20, top + 58), sub, font=f["mono_xs"], fill=pal["card_dim"])
        ix, iy = x + half - 100, chh - 170
        if i == 0:
            td.rounded_rectangle([ix, iy, ix + 60, iy + 60], radius=8, outline=col + (255,), width=3)
            for k in range(3):
                td.line([ix - 8, iy + 12 + k * 18, ix, iy + 12 + k * 18], fill=col + (255,), width=3)
                td.line([ix + 60, iy + 12 + k * 18, ix + 68, iy + 12 + k * 18],
                        fill=col + (255,), width=3)
        else:
            for ex, ey in ((ix + 4, iy + 18), (ix + 24, iy + 10), (ix + 44, iy + 20)):
                td.ellipse([ex, ey, ex + 26, ey + 24], fill=col + (255,))
        if on:
            pul = 0.5 + 0.5 * math.sin(local * 3.2)
            td.rounded_rectangle([x - 4, top - 4, x + half + 4, chh - 42], radius=20,
                                 outline=col + (int(30 + 50 * pul),), width=3)
            td.ellipse([x + half - 40, top + 18, x + half - 20, top + 38],
                       fill=(sage if i == 0 else amber) + (255,))
    # tactile pill toggle
    sx, sy, sw2 = cw / 2 - 70, 88, 140
    td.rounded_rectangle([sx, sy, sx + sw2, sy + 38], radius=19, fill=pal["term_head"] + (255,),
                         outline=pal["ink"] + (255,), width=2)
    knob = sx + 4 + (sw2 - 46) * phase
    td.ellipse([knob, sy + 4, knob + 38, sy + 34],
               fill=(pal["cyan"] if active == 0 else amber) + (255,))
    if active == 1:
        for k in range(4):
            ph = (local * 0.9 + k * 0.25) % 1.0
            ux = (36 + half + 18 + half / 2) - 60 * ph
            uy = top - 10 - 18 * math.sin(ph * math.pi)
            td.ellipse([ux - 3, uy - 3, ux + 3, uy + 3], fill=amber + (int(220 * (1 - ph)),))
    _finish(frame, tile, ox, oy, ov)


def _sentiment_gauge(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                     f: dict, pal: dict) -> None:
    """Horizontal -1..+1 sentiment meter sliding to the measured velocity."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 250)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "SENTIMENT VELOCITY")),
                  str(ov.get("kicker", "FinBERT")), f, pal)
    bx0, bx1, by = 50, cw - 50, chh - 92
    seg = (bx1 - bx0) / 3
    td.rounded_rectangle([bx0, by, bx0 + seg, by + 26], radius=13, fill=pal["gold"] + (60,))
    td.rounded_rectangle([bx0 + seg, by, bx0 + 2 * seg, by + 26], radius=13, fill=pal["card_b"] + (255,))
    td.rounded_rectangle([bx0 + 2 * seg, by, bx1, by + 26], radius=13,
                         fill=pal.get("sage", pal["cyan"]) + (60,))
    for lab, xx in (("-1.0 Bearish", bx0), ("0", bx0 + 1.5 * seg - 6),
                    ("+1.0 Bullish", bx1 - 120)):
        td.text((xx, by + 34), lab, font=f["mono_xs"], fill=pal["card_dim"])
    val = float(ov.get("value", -0.2))
    p = _ease_out_expo(min(1.0, max(0.0, float(ov["local"]) / 1.6)))
    cur = val * p
    mx = bx0 + (cur + 1) / 2 * (bx1 - bx0)
    td.line([mx, by - 8, mx, by + 34], fill=pal["ink"] + (255,), width=4)
    td.polygon([(mx - 8, by - 18), (mx + 8, by - 18), (mx, by - 8)], fill=pal["ink"] + (255,))
    mood = "BEARISH" if cur < -0.05 else ("BULLISH" if cur > 0.05 else "NEUTRAL")
    lab = f"{cur:.4f} \u2022 {mood}"
    td.text((cw / 2 - td.textlength(lab, font=f["mono_b"]) / 2, 90), lab, font=f["mono_b"],
            fill=pal["gold"] if cur < 0 else pal["cyan"])
    _finish(frame, tile, ox, oy, ov)


def _risk_gauge(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                f: dict, pal: dict) -> None:
    """0..10% risk bar filling past the dashed 2% limit into the danger zone."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 260)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "RISK PER TRADE")),
                  str(ov.get("kicker", "2% rule")), f, pal)
    bx0, bx1, by = 50, cw - 50, chh - 104
    scale = float(ov.get("scale", 10.0))
    td.rounded_rectangle([bx0, by, bx1, by + 28], radius=14, fill=pal["card_b"] + (255,),
                         outline=pal["card_border"] + (60,), width=2)
    lim = bx0 + (bx1 - bx0) * float(ov.get("limit", 2.0)) / scale
    td.line([lim, by - 12, lim, by + 40], fill=pal["cyan"] + (255,), width=3)
    td.text((lim - 62, by + 44), "2.00% MAX", font=f["mono_xs"], fill=pal["cyan"])
    val = float(ov.get("value", 8.3443))
    p = _ease_out_expo(min(1.0, max(0.0, float(ov["local"]) / 1.8)))
    cur = val * p
    fx = bx0 + (bx1 - bx0) * min(cur, scale) / scale
    if fx > bx0 + 8:
        td.rounded_rectangle([bx0, by, fx, by + 28], radius=14, fill=pal["gold"] + (190,))
    td.rounded_rectangle([lim, by, bx1, by + 28], radius=14, outline=pal["gold"] + (200,), width=2)
    pul = 0.5 + 0.5 * math.sin(float(ov["local"]) * 5.0)
    rr = 6 + 5 * pul
    td.ellipse([fx - rr, by + 14 - rr, fx + rr, by + 14 + rr],
               outline=pal["gold"] + (int(120 + 100 * pul),), width=3)
    lab = f"{cur:.2f}% ACTUAL RISK \u2022 {cur / 2.0:.2f}\u00d7 OVER LIMIT"
    td.text((cw / 2 - td.textlength(lab, font=f["mono_b"]) / 2, 94), lab, font=f["mono_b"],
            fill=pal["gold"])
    _finish(frame, tile, ox, oy, ov)


def _equity_drawdown_curve(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                           f: dict, pal: dict) -> None:
    """Animated honest-loss equity curve with drawdown statistics."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 330)))
    tile, td = _paper_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "HONEST REPLAY")),
                  str(ov.get("kicker", "RSI Mean Reversion \u2022 15m")), f, pal)
    x0, y0, x1, y1 = 60, 100, cw - 60, chh - 78
    prog = _ease_in_out_cubic(min(1.0, max(0.0, float(ov["local"]) / 2.6)))
    n = 40
    pts = []
    for k in range(n):
        u = k / (n - 1)
        eq = -27.59 * u ** 1.5 + 4 * math.sin(u * 9) * (1 - u)
        pts.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * min(1.0, -eq / 45)))
    upto = max(2, int(n * prog))
    td.line([x0, y0, x0, y1], fill=pal["card_dim"] + (110,), width=2)
    td.line([x0, y1, x1, y1], fill=pal["card_dim"] + (110,), width=2)
    td.polygon([(x0, y0)] + pts[:upto] + [(pts[upto - 1][0], y0)], fill=pal["gold"] + (24,))
    td.line(pts[:upto], fill=pal["gold"] + (255,), width=4)
    td.ellipse([pts[upto - 1][0] - 6, pts[upto - 1][1] - 6, pts[upto - 1][0] + 6, pts[upto - 1][1] + 6],
               fill=pal["gold"] + (255,))
    if upto > 2:
        k2 = int((float(ov["local"]) * 9) % upto)
        ex2, ey2 = pts[k2]
        td.ellipse([ex2 - 5, ey2 - 5, ex2 + 5, ey2 + 5], fill=pal["cyan"] + (230,))
    for k, (lab, val) in enumerate((("Net return", "-27.59%"), ("Max drawdown", "41.86%"),
                                   ("Win rate", "31.89%"))):
        xx = 60 + k * 240
        td.text((xx, y1 + 12), lab, font=f["mono_xs"], fill=pal["card_dim"])
        td.text((xx, y1 + 40), val, font=f["mono_b"],
                fill=pal["gold"] if k == 0 else pal["card_text"])
    _finish(frame, tile, ox, oy, ov)


def _mint_tile(cw: int, chh: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """White mint-editorial card: hairline edge plus a layered soft shadow."""
    tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([24, 30, cw + 24, chh + 30], radius=26, fill=(15, 23, 42, 12))
    td.rounded_rectangle([20, 24, cw + 20, chh + 24], radius=24, fill=(15, 23, 42, 10))
    td.rounded_rectangle([16, 16, cw + 16, chh + 16], radius=24,
                         fill=(255, 255, 255, 255), outline=(226, 232, 240, 255), width=2)
    return tile, td


def _architecture_swap_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                            f: dict, pal: dict) -> None:
    """Electron card -> pulsing arrow -> native Rust card, then the speed reveal pill."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 360)))
    tile, td = _mint_tile(cw, chh)
    ink, teal, dim = pal["ink"], pal["cyan"], pal["card_dim"]
    local = float(ov["local"])
    lw = (cw - 80 - 60) / 2
    for i, (name, sub, col, fill) in enumerate((
            ("Electron", "Chromium + JS", dim, (248, 250, 252, 255)),
            ("Native Rust", "GPUI Engine", teal, (236, 253, 245, 255)))):
        x = 40 + i * (lw + 60)
        td.rounded_rectangle([x + 5, 92, x + lw + 5, chh - 96], radius=16, fill=(15, 23, 42, 12))
        td.rounded_rectangle([x, 86, x + lw, chh - 102], radius=16, fill=fill,
                             outline=(col if i else ink) + (255,), width=3 if i else 2)
        td.text((x + 18, 102), name, font=f["card_m"], fill=ink)
        td.text((x + 18, 142), sub, font=f["mono_xs"], fill=dim)
    ax0, ax1 = 40 + lw + 8, 40 + lw + 36
    ay = (86 + chh - 102) / 2
    td.line([ax0, ay, ax1 - 8, ay], fill=teal + (210,), width=4)
    td.polygon([(ax1, ay), (ax1 - 12, ay - 8), (ax1 - 12, ay + 8)], fill=teal + (255,))
    ph = (local * 0.9) % 1.0
    bx = ax0 + (ax1 - ax0 - 10) * ph
    td.ellipse([bx, ay - 6, bx + 10, ay + 6], fill=teal + (255,))
    pp = _ease_in_out_cubic(min(1.0, max(0.0, (local - 1.4) / 0.5)))
    if pp > 0.01:
        pill = "Startup ready speed  |  6.7\u00d7 faster"
        pw = td.textlength(pill, font=f["mono_s"]) + 44
        td.rounded_rectangle([(cw - pw) / 2, chh - 70, (cw + pw) / 2, chh - 24],
                             radius=23, fill=teal + (int(235 * pp),))
        td.text(((cw - td.textlength(pill, font=f["mono_s"])) / 2, chh - 63), pill,
                font=f["mono_s"], fill=(255, 255, 255, int(255 * pp)))
    _finish(frame, tile, ox, oy, ov)


def _code_window_mockup(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Native Rust editor mockup with file tree, syntax colours, scroll and caret blink."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 520)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov["local"])
    bg, chrome, side = (15, 23, 42), (30, 41, 59), (17, 24, 39)
    td.rounded_rectangle([20, 20, cw - 20, chh - 20], radius=18, fill=bg + (255,))
    td.rounded_rectangle([20, 20, cw - 20, 62], radius=18, fill=chrome + (255,))
    td.rectangle([20, 44, cw - 20, 62], fill=chrome + (255,))
    for k in range(3):
        td.ellipse([36 + k * 20, 33, 46 + k * 20, 43], fill=(148, 163, 184, 255))
    td.text((116, 30), "rscode \u2022 src/editor/offset.rs", font=f["mono_xs"],
            fill=(148, 163, 184))
    td.rectangle([20, 62, 196, chh - 20], fill=side + (255,))
    td.text((34, 76), "EXPLORER", font=f["mono_xs"], fill=(148, 163, 184))
    for j, name in enumerate(("src", "  lib.rs", "  main.rs", "  editor.rs", "  offset.rs")):
        td.text((34, 108 + j * 28), name, font=f["mono_xs"],
                fill=(226, 232, 240) if j else (148, 163, 184))
    kw, ty, st, cm = (45, 212, 191), (147, 197, 253), (251, 191, 36), (100, 116, 139)
    code = [
        [("impl ", kw), ("OffsetRange", ty), (" {", (226, 232, 240))],
        [("    fn ", kw), ("intersects", (125, 211, 252)), ("(&self, other: ", (226, 232, 240)),
         ("&Self", ty), (") -> ", (226, 232, 240)), ("bool", kw), (" {", (226, 232, 240))],
        [("        self.start < other.end", (226, 232, 240))],
        [("            && self.end > other.start", (226, 232, 240))],
        [("    }", (226, 232, 240))],
        [("    fn ", kw), ("line_range", (125, 211, 252)), ("(&self) -> ", (226, 232, 240)),
         ("Range", ty), ("<usize> {", (226, 232, 240))],
        [("        // half-open, never inverted", cm)],
        [("        self.start..self.end", (226, 232, 240))],
        [("    }", (226, 232, 240))],
        [("}", (226, 232, 240))],
    ]
    scroll = 0
    for i, spans in enumerate(code):
        yy = 82 + (i - scroll) * 30
        if yy < 70 or yy > chh - 40:
            continue
        xx = 214
        for txt, col in spans:
            td.text((xx, yy), txt, font=f["mono_xs"], fill=col)
            xx += td.textlength(txt, font=f["mono_xs"])
    if int(local * 2.5) % 2 == 0:
        cy = 82 + (5 - scroll) * 30
        td.rectangle([214, cy, 218, cy + 20], fill=(45, 212, 191, 255))
    _finish(frame, tile, ox, oy, ov)


def _stack_replace_rows(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Two comparison rows sliding up with spring bounce."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 300)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov["local"])
    rows = [("Electron Runtime", "Bundled Chromium renderer", "Replaced", pal["card_dim"]),
            ("Rust + GPUI", "Native GPU-accelerated UI", "Native", pal["cyan"])]
    for i, (a, b, pill, col) in enumerate(rows):
        p = _spring(min(1.0, max(0.0, (local - 0.15 - i * 0.3) / 0.45)))
        if p <= 0.01:
            continue
        yy = 62 + i * 106 + int((1 - p) * 34)
        td.rounded_rectangle([36, yy, cw - 36, yy + 84], radius=14, fill=(255, 255, 255, 255),
                             outline=(226, 232, 240, 255), width=2)
        td.text((56, yy + 12), a, font=f["card_m"], fill=pal["card_text"])
        td.text((56, yy + 52), b, font=f["mono_xs"], fill=pal["card_dim"])
        pw = td.textlength(pill, font=f["mono_s"]) + 28
        td.rounded_rectangle([cw - 56 - pw, yy + 26, cw - 56, yy + 58], radius=16,
                             fill=col + (30,), outline=col + (255,))
        td.text((cw - 42 - pw, yy + 31), pill, font=f["mono_s"], fill=col)
    _finish(frame, tile, ox, oy, ov)


def _startup_race_bars(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                       f: dict, pal: dict) -> None:
    """Racing bars with ticking decimal counters and the 6.7x badge."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 420)))
    tile, td = _mint_tile(cw, chh)
    p = _ease_out_expo(min(1.0, max(0.0, float(ov["local"]) / 3.2)))
    rows = [("VS Code 1.151.0", 11.99, pal["slate"]),
            ("RSCode 1.151.0.4", 1.79, pal.get("mint", pal["cyan"]))]
    for i, (name, val, col) in enumerate(rows):
        yy = 74 + i * 100
        cur = val * p
        td.text((44, yy), name, font=f["mono_s"], fill=pal["card_text"])
        lab = f"{cur:.2f} s"
        td.text((cw - 44 - td.textlength(lab, font=f["mono_b"]), yy - 4), lab,
                font=f["mono_b"], fill=col)
        td.rounded_rectangle([44, yy + 38, cw - 44, yy + 60], radius=11,
                             outline=(226, 232, 240, 255), width=2)
        bw = (cw - 88) * cur / 11.99
        if bw > 8:
            td.rounded_rectangle([44, yy + 38, 44 + bw, yy + 60], radius=11, fill=col + (255,))
    td.text((44, 274), "First window: 0.65 s", font=f["mono_xs"], fill=pal["card_dim"])
    bp = _ease_out_back(min(1.0, max(0.0, (float(ov["local"]) - 2.6) / 0.45)))
    if bp > 0.01:
        badge = "6.7\u00d7 faster"
        pw = td.textlength(badge, font=f["mono_s"]) + 36
        td.rounded_rectangle([cw - 44 - pw, 270, cw - 44, 306], radius=18,
                             fill=pal.get("sage", pal["cyan"]) + (int(230 * bp),))
        td.text((cw - 30 - pw, 275), badge, font=f["mono_s"], fill=(255, 255, 255, int(255 * bp)))
    td.text((44, chh - 46), "Apple M1 Max \u2022 32 GiB RAM \u2022 developer release benchmark",
            font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _memory_fill_compare(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """Two vertical tanks with high-contrast counters and the -78% badge drawn last."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 440)))
    tile, td = _mint_tile(cw, chh)
    p = _ease_out_expo(min(1.0, max(0.0, float(ov["local"]) / 2.6)))
    tanks = [("VS Code", 1221, pal["slate"], "Over 1.2 GiB peak"),
             ("RSCode", 264, pal.get("mint", pal["cyan"]), "264 MiB peak")]
    tw = (cw - 140) / 2
    ty0, ty1 = 150, chh - 36
    for i, (name, val, col, note) in enumerate(tanks):
        x = 50 + i * (tw + 40)
        td.text((x, 96), name, font=f["card_m"], fill=pal["card_text"])
        cnt = f"{int(val * p):,} MiB"
        td.text((x + tw - td.textlength(cnt, font=f["mono_b"]), 92), cnt, font=f["mono_b"],
                fill=pal["card_text"])
        td.rounded_rectangle([x, ty0, x + tw, ty1], radius=20, fill=(248, 250, 252, 255),
                             outline=(226, 232, 240, 255), width=2)
        fillh = (ty1 - ty0 - 8) * (val * p) / 1221
        if fillh > 4:
            td.rounded_rectangle([x + 4, ty1 - 4 - fillh, x + tw - 4, ty1 - 4], radius=16,
                                 fill=col + (225,))
        if fillh > 70:
            td.text((x + 18, ty1 - 42), note, font=f["mono_s"], fill=(255, 255, 255))
    # badge on top, in clear space above both tanks
    bp = _ease_out_back(min(1.0, max(0.0, (float(ov["local"]) - 2.2) / 0.5)))
    if bp > 0.01:
        badge = "-78%"
        pw = td.textlength(badge, font=f["card"]) + 44
        td.rounded_rectangle([(cw - pw) / 2, 16, (cw + pw) / 2, 82], radius=30,
                             fill=pal.get("mint", pal["cyan"]) + (int(240 * bp),))
        td.text(((cw - td.textlength(badge, font=f["card"])) / 2, 24), badge,
                font=f["card"], fill=(17, 24, 39, int(255 * bp)))
    _finish(frame, tile, ox, oy, ov)


def _workspace_trio_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """Explorer sidebar + palette keycaps, .vscode import toggle, rust-analyzer install."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 460)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov["local"])
    td.rounded_rectangle([24, 24, 190, chh - 24], radius=14, fill=(248, 250, 252, 255),
                         outline=(226, 232, 240, 255), width=2)
    td.text((40, 40), "EXPLORER", font=f["mono_xs"], fill=pal["card_dim"])
    for j, n in enumerate(("src", "lib.rs", "main.rs", "theme.rs", "keymap.rs")):
        td.text((40, 74 + j * 26), n, font=f["mono_xs"],
                fill=pal["card_text"] if j else pal["card_dim"])
    x0 = 210
    # 1 - command palette keycaps
    td.rounded_rectangle([x0, 30, cw - 24, 124], radius=14, fill=(255, 255, 255, 255),
                         outline=(226, 232, 240, 255), width=2)
    td.text((x0 + 16, 40), "Command Palette", font=f["mono_xs"], fill=pal["card_dim"])
    for k, key in enumerate(("Ctrl", "Shift", "P")):
        key = key[:1].upper() + key[1:]
        press = 9 if local > 0.35 + k * 0.22 else 0
        kx = x0 + 16 + k * 110
        ky = 66 + press
        td.rounded_rectangle([kx + 4, ky + 10, kx + 96, ky + 50], radius=10, fill=(15, 23, 42, 30))
        td.rounded_rectangle([kx, ky, kx + 92, ky + 40], radius=10, fill=pal["cyan"] + (255,),
                             outline=pal["ink"] + (255,), width=2)
        td.text((kx + (92 - td.textlength(key, font=f["mono_xs"])) / 2, ky + 8), key,
                font=f["mono_xs"], fill=(255, 255, 255))
    # 2 - import .vscode toggle
    td.rounded_rectangle([x0, 136, cw - 24, 230], radius=14, fill=(255, 255, 255, 255),
                         outline=(226, 232, 240, 255), width=2)
    td.text((x0 + 16, 146), "import .vscode", font=f["mono_s"], fill=pal["card_text"])
    tg = _ease_in_out_cubic(min(1.0, max(0.0, (local - 1.1) / 0.55)))
    td.rounded_rectangle([cw - 140, 176, cw - 56, 212], radius=18,
                         fill=(226, 232, 240, 255) if tg < 0.5 else pal["cyan"] + (255,),
                         outline=pal["ink"] + (255,), width=2)
    kn = cw - 136 + 50 * tg
    td.ellipse([kn, 180, kn + 28, 208], fill=(255, 255, 255, 255))
    # 3 - rust-analyzer install
    td.rounded_rectangle([x0, 242, cw - 24, chh - 30], radius=14, fill=(255, 255, 255, 255),
                         outline=(226, 232, 240, 255), width=2)
    td.text((x0 + 16, 252), "rust-analyzer", font=f["mono_s"], fill=pal["card_text"])
    inst = local > 2.2
    lab = "Installed" if inst else "Install"
    tw = td.textlength(lab, font=f["mono_s"])
    ck = 20 if inst else 0
    pw = tw + ck + 34
    bx0, by0 = cw - 40 - pw, 278
    td.rounded_rectangle([bx0, by0, bx0 + pw, by0 + 40], radius=20,
                         fill=(pal["cyan"] + (255,)) if inst else ((255, 255, 255, 255)),
                         outline=pal["cyan"] + (255,), width=2)
    td.text((bx0 + 17, by0 + 5), lab, font=f["mono_s"],
            fill=(255, 255, 255) if inst else pal["cyan"])
    if inst:
        cx2 = bx0 + 17 + tw + 7
        td.line([(cx2, by0 + 22), (cx2 + 6, by0 + 28), (cx2 + 14, by0 + 12)],
                fill=(255, 255, 255), width=4, joint="curve")
    _finish(frame, tile, ox, oy, ov)


def _os_platform_stack(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                       f: dict, pal: dict) -> None:
    """Windows / macOS / Linux rows gliding in with install-method pills."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 380)))
    tile, td = _mint_tile(cw, chh)
    rows = [("Windows", "WinGet \u2022 Scoop \u2022 Setup", "x64 / ARM64", pal["pink"]),
            ("macOS", "Homebrew \u2022 DMG", "Apple / Intel", pal["card_dim"]),
            ("Linux", "APT \u2022 DNF \u2022 AppImage", "Native", pal.get("mint", pal["cyan"]))]
    for i, (name, mgrs, pill, col) in enumerate(rows):
        p = _spring(min(1.0, max(0.0, (float(ov["local"]) - 0.1 - i * 0.22) / 0.4)))
        if p <= 0.01:
            continue
        yy = 44 + i * 104
        xx = int((1 - p) * 90)
        td.rounded_rectangle([36 + xx, yy + 8, cw - 28 + xx, yy + 92], radius=16,
                             fill=(15, 23, 42, 12))
        td.rounded_rectangle([32 + xx, yy, cw - 32 + xx, yy + 84], radius=16,
                             fill=(255, 255, 255, 255), outline=(226, 232, 240, 255), width=2)
        td.rounded_rectangle([48 + xx, yy + 16, 96 + xx, yy + 64], radius=12,
                             fill=pal["card_b"] + (255,), outline=col + (200,), width=2)
        td.text((62 + xx, yy + 30), name[:1], font=f["card_m"], fill=col)
        td.text((114 + xx, yy + 14), name, font=f["card_m"], fill=pal["card_text"])
        td.text((114 + xx, yy + 52), mgrs, font=f["mono_xs"], fill=pal["card_dim"])
        pw = td.textlength(pill, font=f["mono_xs"]) + 26
        td.rounded_rectangle([cw - 48 - pw + xx, yy + 24, cw - 48 + xx, yy + 56], radius=16,
                             fill=col + (26,), outline=col + (255,))
        td.text((cw - 35 - pw + xx, yy + 28), pill, font=f["mono_xs"], fill=col)
    _finish(frame, tile, ox, oy, ov)


def _parity_progress_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                          f: dict, pal: dict) -> None:
    """Rust preview + a blue-to-teal parity bar filling to 94.1% with 26 open gaps."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 360)))
    tile, td = _mint_tile(cw, chh)
    td.rounded_rectangle([36, 30, cw - 36, 176], radius=14, fill=(15, 23, 42, 255))
    for i, (txt, col) in enumerate((("impl Editor {", (45, 212, 191)),
                                   ("    fn render(&mut self) {", (226, 232, 240)),
                                   ("        self.parity.track();", (125, 211, 252)),
                                   ("    }", (226, 232, 240)),
                                   ("}", (226, 232, 240)))):
        td.text((56, 46 + i * 26), txt, font=f["mono_xs"], fill=col)
    td.text((44, 196), "VS Code 1.151.0 parity", font=f["card_m"], fill=pal["card_text"])
    gap = "26 open gaps"
    td.text((cw - 44 - td.textlength(gap, font=f["mono_s"]), 200), gap, font=f["mono_s"],
            fill=pal["gold"])
    p = _ease_in_out_cubic(min(1.0, max(0.0, float(ov["local"]) / 3.0)))
    by = 250
    td.rounded_rectangle([44, by, cw - 44, by + 30], radius=15, fill=(241, 245, 249, 255),
                         outline=(226, 232, 240, 255), width=2)
    fill_w = (cw - 88) * 0.941 * p
    if fill_w > 6:
        for k in range(int(fill_w)):
            fr = k / max(1.0, fill_w)
            col = tuple(int(pal["pink"][c] + (pal["cyan"][c] - pal["pink"][c]) * fr) for c in range(3))
            td.line([44 + k, by + 3, 44 + k, by + 27], fill=col + (255,))
    td.text((44, by + 42), f"{94.1 * p:.1f}%", font=f["mono_b"], fill=pal["cyan"])
    _finish(frame, tile, ox, oy, ov)


def _decision_pair_cards(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """Love VS Code? / Hate the RAM usage? with the repo URL strip."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 380)))
    tile, td = _mint_tile(cw, chh)
    cards = [("Love VS Code?", "Keep your shortcuts, settings & Open VSX", pal["pink"], "check"),
             ("Hate the RAM usage?", "Drop from 1.2 GiB down to 264 MiB peak", pal["gold"], "bolt")]
    half = (cw - 92) / 2
    for i, (head, body, col, icon) in enumerate(cards):
        p = _spring(min(1.0, max(0.0, (float(ov["local"]) - 0.1 - i * 0.2) / 0.4)))
        if p <= 0.01:
            continue
        x = 36 + i * (half + 20)
        td.rounded_rectangle([x, 32, x + half, chh - 90], radius=16, fill=(255, 255, 255, 255),
                             outline=col + (255,), width=3)
        icx, icy = x + 40, 76
        if icon == "check":
            td.ellipse([icx - 18, icy - 18, icx + 18, icy + 18], fill=col + (255,))
            td.line([icx - 8, icy, icx - 2, icy + 7, icx + 9, icy - 8], fill=(255, 255, 255), width=4)
        else:
            td.polygon([(icx + 4, icy - 20), (icx - 10, icy + 2), (icx, icy + 2),
                        (icx - 4, icy + 20), (icx + 12, icy - 4), (icx + 2, icy - 4)],
                       fill=col + (255,))
        td.text((x + 16, 104), head, font=f["card_m"], fill=pal["card_text"])
        for j, ln in enumerate(_wrap_text(td, body, f["mono_xs"], half - 32)[:3]):
            td.text((x + 16, 144 + j * 26), ln, font=f["mono_xs"], fill=pal["card_dim"])
    url = "github.com/rokartur/rscode \u2022 rscode.app"
    td.text(((cw - td.textlength(url, font=f["mono_xs"])) / 2, chh - 56), url,
            font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _follow_cta_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                     f: dict, pal: dict) -> None:
    """Minimalist creator profile card. NO mascot code lives here - the single
    global kumo_bot is drawn by the render loop in the outer margin."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 520)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov["local"])
    # brand avatar badge with a white vector </> glyph
    ax, ay, ar = 100, 92, 44
    td.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], fill=pal["ink"] + (255,))
    td.arc([ax - ar + 6, ay - ar + 6, ax + ar - 6, ay + ar - 6], 210, 330,
           fill=pal["mint"] + (255,), width=3)
    td.line([(ax - 20, ay - 10), (ax - 32, ay), (ax - 20, ay + 10)], fill=(255, 255, 255), width=4,
            joint="curve")
    td.line([(ax + 20, ay - 10), (ax + 32, ay), (ax + 20, ay + 10)], fill=(255, 255, 255), width=4,
            joint="curve")
    td.line([(ax + 6, ay - 14), (ax - 6, ay + 14)], fill=pal["mint"], width=4)
    td.text((160, 50), "carnoba dev", font=f["card_m"], fill=pal["card_text"])
    td.text((160, 94), "@carnoba_dev", font=f["mono_s"], fill=pal["card_dim"])
    tag = "Hidden open-source tools & dev gems, without the hype."
    for j, ln in enumerate(_wrap_text(td, tag, f["mono_s"], cw - 96)[:2]):
        td.text(((cw - td.textlength(ln, font=f["mono_s"])) / 2, 168 + j * 34), ln,
                font=f["mono_s"], fill=pal["card_dim"])
    clicked = local > 1.5
    bw2, bh2 = 250, 64
    bx0, by0 = cw / 2 - bw2 / 2, 320
    bx1, by1 = bx0 + bw2, by0 + bh2
    dip = 4 if 1.4 < local < 1.62 else 0
    td.rounded_rectangle([bx0, by0 + dip, bx1, by1 + dip], radius=bh2 / 2,
                         fill=(pal["cyan"] if clicked else pal["ink"]) + (255,))
    lab = "Following" if clicked else "Follow"
    tw2 = td.textlength(lab, font=f["mono_b"])
    total2 = tw2 + (24 if clicked else 0)
    tx2 = (cw - total2) / 2
    td.text((tx2, by0 + 13 + dip), lab, font=f["mono_b"], fill=(255, 255, 255))
    if clicked:
        cx2 = tx2 + tw2 + 8
        td.line([(cx2, by0 + 38), (cx2 + 6, by0 + 44), (cx2 + 14, by0 + 26)],
                fill=(255, 255, 255), width=4, joint="curve")
    # cursor: click on the pill, then rest 36px to its right, level with it
    k = _ease_in_out_cubic(min(1.0, max(0.0, (local - 0.4) / 1.0)))
    cx = 120 + (bx1 - 40 - 120) * k
    cy = chh - 70 + (by0 + 18 - (chh - 70)) * k
    if local > 1.65:
        k2 = _ease_in_out_cubic(min(1.0, (local - 1.65) / 0.3))
        cx += (bx1 + 36 - cx) * k2
        cy += (by0 + bh2 / 2 - cy) * k2
    td.polygon([(cx, cy), (cx, cy + 34), (cx + 8, cy + 26), (cx + 16, cy + 38),
                (cx + 22, cy + 34), (cx + 14, cy + 22), (cx + 26, cy + 20)],
               fill=pal["ink"] + (255,), outline=(255, 255, 255, 255))
    if clicked:
        for q in range(10):
            ang = q * math.pi / 5
            rr = 150 + 40 * min(1.0, (local - 1.5) / 0.6)
            ex, ey = cw / 2 + math.cos(ang) * rr, (by0 + 32) + math.sin(ang) * rr
            td.ellipse([ex - 3, ey - 3, ex + 3, ey + 3],
                       fill=(pal["mint"] if q % 2 else pal["pink"]) + (180,))
    src = "Source: github.com/rokartur/rscode (Apache-2.0)"
    td.text(((cw - td.textlength(src, font=f["mono_xs"])) / 2, chh - 44), src,
            font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _nexly_hook(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                f: dict, pal: dict) -> None:
    """Scattered pain cards converge into NEXLY CORE; subtitle sits below the pill."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 560)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov["local"])
    converge = float(ov.get("converge_at", 2.0))
    p = _ease_in_out_cubic(min(1.0, max(0.0, (local - converge) / 2.0)))
    tools = [("Scraper", "40% dupes"), ("Messy Excel", "broken headers"),
             ("Manual Emails", "spam risk"), ("Broken SMTP", "SMTP fail")]
    quads = [(0.22, 0.24), (0.78, 0.22), (0.20, 0.52), (0.80, 0.54)]
    cx, cy = cw / 2, chh * 0.46
    for i, (name, badge) in enumerate(tools):
        qx, qy = quads[i][0] * cw, quads[i][1] * chh
        x = qx + (cx - qx) * p
        y = qy + (cy - qy) * p
        if p > 0.985:
            continue
        tilt = (12, -10, -8, 9)[i] * (1 - p) + int(6 * math.sin(local * 2 + i)) * (1 - p)
        tw = td.textlength(name, font=f["mono_s"]) + 44
        doc = Image.new("RGBA", (int(tw) + 16, 78), (0, 0, 0, 0))
        dd = ImageDraw.Draw(doc)
        dd.rounded_rectangle([2, 2, tw + 2, 70], radius=12, fill=(255, 255, 255, 255),
                             outline=(17, 24, 39, 255), width=2)
        dd.text((14, 8), name, font=f["mono_s"], fill=(17, 24, 39, 255))
        bw = dd.textlength(badge, font=f["mono_xs"]) + 14
        dd.rounded_rectangle([14, 40, 14 + bw, 62], radius=8, fill=(217, 119, 6, 255))
        dd.text((21, 43), badge, font=f["mono_xs"], fill=(255, 255, 255, 255))
        doc = doc.rotate(tilt, expand=True, resample=Image.BICUBIC)
        tile.paste(doc, (int(x - doc.width / 2), int(y - doc.height / 2)), doc)
    if 4.5 <= local < converge:
        gp = min(1.0, (local - 4.5) / 1.5)
        gx0, gx1, gy = cw * 0.28, cw * 0.72, chh - 54
        td.rounded_rectangle([gx0, gy, gx1, gy + 22], radius=11,
                             fill=(241, 245, 249, 255), outline=(203, 213, 225, 255))
        td.rounded_rectangle([gx0, gy, gx0 + (gx1 - gx0) * gp, gy + 22], radius=11,
                             fill=pal["gold"] + (255,))
        td.text((gx0, gy - 32), "1 GB LIMIT \u2022 CRASH", font=f["mono_xs"],
                fill=pal["gold"])
    bp = _ease_out_back(min(1.0, max(0.0, (local - converge - 1.2) / 0.5)))
    if bp > 0.01:
        badge = "NEXLY CORE"
        bw2 = td.textlength(badge, font=f["caption"]) + 70
        bh = 112
        bxc, byc = cw / 2, chh * 0.44
        for k in range(3):
            ph2 = (local * 0.5 + k / 3) % 1.0
            rr = bw2 * 0.4 + ph2 * 130
            td.ellipse([bxc - rr, byc - rr, bxc + rr, byc + rr],
                       outline=pal["cyan"] + (int(46 * (1 - ph2)),), width=2)
        td.rounded_rectangle([bxc - bw2 / 2, byc - bh / 2, bxc + bw2 / 2, byc + bh / 2],
                             radius=28, fill=(255, 255, 255, 255), outline=pal["cyan"] + (255,),
                             width=4)
        td.text((bxc - td.textlength(badge, font=f["caption"]) / 2, byc - 46), badge,
                font=f["caption"], fill=pal["card_text"])
        tag = "Autonomous B2B Lead Intelligence & Outreach Engine"
        ty = byc + bh / 2 + 26
        td.text(((cw - td.textlength(tag, font=f["mono_xs"])) / 2, ty), tag,
                font=f["mono_xs"], fill=pal["card_dim"])
        caps = ov.get("caps") or ["Discover", "Clean", "Shuffle", "Deliver"]
        total = sum(td.textlength(c, font=f["mono_xs"]) + 34 for c in caps)
        px = (cw - total) / 2
        for c in caps:
            pw = td.textlength(c, font=f["mono_xs"]) + 26
            td.rounded_rectangle([px, ty + 40, px + pw, ty + 72], radius=16,
                                 fill=pal["term_head"] + (255,), outline=pal["cyan"] + (160,))
            td.text((px + 13, ty + 44), c, font=f["mono_xs"], fill=pal["card_text"])
            px += pw + 8
    _finish(frame, tile, ox, oy, ov)


def _architecture_flow_3col(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                            f: dict, pal: dict) -> None:
    """Four stack cards -> non-crossing tracks -> mission-control hub."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 600)))
    tile, td = _mint_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "NEXLY ARCHITECTURE")),
                  str(ov.get("kicker", "zero exposed keys")), f, pal)
    rows = ov.get("rows") or [
        ["Playwright", "JS web crawling"], ["CrewAI + Gemini", "multi-agent AI"],
        ["Pandas + OpenPyXL", "dirty sheet engine"], ["Gmail SMTP", "multi-sender delivery"]]
    local = float(ov["local"])
    hub_x = cw - 350
    col_w = 330
    hub_w = cw - 40 - hub_x
    hub_y0, hub_h = 100, chh - 180
    sock = [hub_y0 + 54 + k * (hub_h - 108) / 3 for k in range(4)]
    cols = [pal["cyan"], pal.get("amber", pal["gold"]), pal.get("slate", pal["card_dim"]),
            pal["gold"]]
    td.rounded_rectangle([hub_x, hub_y0, hub_x + hub_w, hub_y0 + hub_h], radius=18,
                         fill=pal["term_head"] + (255,), outline=pal["cyan"] + (255,), width=3)
    for j, ln in enumerate(_wrap_text(td, "SQLite + 5-Tab Streamlit Mission Control",
                                     f["card_m"], hub_w - 52)[:5]):
        td.text((hub_x + 26, hub_y0 + 26 + j * 40), ln, font=f["card_m"], fill=pal["card_text"])
    td.rounded_rectangle([hub_x + 20, hub_y0 + hub_h - 70, hub_x + hub_w - 20, hub_y0 + hub_h - 28],
                         radius=20, fill=pal.get("sage", pal["cyan"]) + (28,),
                         outline=pal.get("sage", pal["cyan"]) + (220,))
    td.text((hub_x + 34, hub_y0 + hub_h - 64), "IS_CLOUD safe \u2022 0 Exposed Keys",
            font=f["mono_xs"], fill=pal.get("sage", pal["cyan"]))
    for k, sy in enumerate(sock):
        td.ellipse([hub_x - 8, sy - 8, hub_x + 8, sy + 8], fill=(255, 255, 255, 255),
                   outline=cols[k] + (255,), width=3)
    slot = (chh - 190) / 4
    for i, (name, sub) in enumerate(rows):
        gy = 100 + i * slot
        gh = slot - 12
        td.rounded_rectangle([40, gy, 40 + col_w, gy + gh], radius=14, fill=(255, 255, 255, 255),
                             outline=pal["card_border"] + (255,), width=2)
        td.rounded_rectangle([40, gy + 12, 50, gy + gh - 12], radius=5, fill=cols[i] + (255,))
        td.text((66, gy + 8), str(name), font=f["card_m"], fill=pal["card_text"])
        td.text((66, gy + 46), str(sub), font=f["mono_xs"], fill=pal["card_dim"])
        port = (40 + col_w, gy + gh / 2)
        end = (hub_x, sock[i])
        c1, c2 = (port[0] + 70, port[1]), (end[0] - 80, end[1])
        track = [_bezier3(port, c1, c2, end, k / 24) for k in range(25)]
        td.line(track, fill=cols[i] + (160,), width=3)
        for q in range(2):
            ph = (local * 0.5 + i * 0.21 + q * 0.5) % 1.0
            bx, by = _bezier3(port, c1, c2, end, ph)
            td.rounded_rectangle([bx - 6, by - 4, bx + 6, by + 4], radius=4, fill=cols[i] + (255,))
    _finish(frame, tile, ox, oy, ov)


def _excel_automap_morph(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """Messy header chips snap into the clean schema with a live counter strip."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 500)))
    tile, td = _mint_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "SMART EXCEL AUTO-FORMATTER")),
                  str(ov.get("kicker", "fuzzy header match")), f, pal)
    messy = ov.get("messy") or ["E-mail", "Clinic", "Site", "Telephone", "Address", "Category"]
    clean = ov.get("clean") or ["email", "business_name", "website", "phone", "city", "tags"]
    p_all = _ease_in_out_cubic(min(1.0, max(0.0, (float(ov["local"]) - 0.4) / 2.4)))
    for i, (a, b) in enumerate(zip(messy, clean)):
        pp = min(1.0, max(0.0, p_all * 1.6 - i * 0.08))
        y = 100 + i * 52
        td.text((46, y), str(a), font=f["mono_s"], fill=pal["card_dim"])
        ax = 46 + td.textlength(str(a), font=f["mono_s"]) + 18
        bx = cw - 300
        xx = ax + (bx - ax) * pp
        td.line([ax, y + 14, xx - 6, y + 14], fill=pal["card_dim"] + (int(80 * (1 - pp)),), width=2)
        td.polygon([(xx, y + 14), (xx - 10, y + 8), (xx - 10, y + 20)],
                   fill=pal["cyan"] + (int(220 * pp),))
        if pp > 0.55:
            tw = td.textlength(str(b), font=f["mono_s"]) + 36
            td.rounded_rectangle([bx, y, bx + tw, y + 30], radius=15,
                                 fill=pal["cyan"] + (int(30 + 60 * pp),),
                                 outline=pal["cyan"] + (255,))
            td.text((bx + 18, y + 1), str(b), font=f["mono_s"], fill=pal["card_text"])
    cy = chh - 84
    stats = ov.get("stats") or [["Duplicates Dropped", "42"], ["Invalid Emails Filtered", "17"],
                                ["Synced to SQLite", "128"]]
    w3 = (cw - 80) / 3
    for i, (lab, val) in enumerate(stats):
        x = 40 + i * w3
        td.rounded_rectangle([x, cy, x + w3 - 16, cy + 52], radius=12, fill=pal["card_b"] + (255,),
                             outline=pal["card_border"] + (255,))
        td.text((x + 14, cy + 6), str(lab), font=f["mono_xs"], fill=pal["card_dim"])
        td.text((x + 14, cy + 26), str(val), font=f["mono_b"], fill=pal["cyan"])
    _finish(frame, tile, ox, oy, ov)


def _auto_tag_visualizer(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """URL + niche split into staggered lowercase tag pills."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 500)))
    tile, td = _mint_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "AUTO-TAGGING")),
                  str(ov.get("kicker", "Tab 2 \u2022 Target Acquisition")), f, pal)
    url = str(ov.get("url", "bronx-ny-dentist.com"))
    city = str(ov.get("city", "NYC Dental"))
    td.rounded_rectangle([40, 96, cw - 40, 148], radius=14, fill=pal["card_b"] + (255,),
                         outline=pal["card_border"] + (255,))
    td.text((56, 104), url, font=f["mono_s"], fill=pal["card_text"])
    td.text((cw - 40 - td.textlength(city, font=f["mono_s"]) - 16, 104), city,
            font=f["mono_s"], fill=pal["card_dim"])
    parts = ov.get("tags") or ["bronx", "ny", "dentist", "dental", "clinic"]
    x, y = 44, 190
    for i, tag in enumerate(parts):
        p = _spring(min(1.0, max(0.0, (float(ov["local"]) - 0.35 - i * 0.18) / 0.35)))
        if p <= 0.01:
            continue
        tw = td.textlength(str(tag), font=f["mono_s"]) + 28
        if x + tw > cw - 44:
            x, y = 44, y + 52
        td.rounded_rectangle([x, y, x + tw, y + 38], radius=19, fill=pal["cyan"] + (28,),
                             outline=pal["cyan"] + (255,))
        td.text((x + 14, y + 4), str(tag), font=f["mono_s"], fill=pal["card_text"])
        x += tw + 12
    badge = str(ov.get("badge", "0 blank tags"))
    pw = td.textlength(badge, font=f["mono_s"]) + 34
    td.rounded_rectangle([cw - 44 - pw, chh - 66, cw - 44, chh - 24], radius=21,
                         fill=pal.get("sage", pal["cyan"]) + (30,),
                         outline=pal.get("sage", pal["cyan"]) + (255,))
    td.text((cw - 30 - pw, chh - 60), badge, font=f["mono_s"], fill=pal.get("sage", pal["cyan"]))
    _finish(frame, tile, ox, oy, ov)


def _v1_v5_shuffle(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                   f: dict, pal: dict) -> None:
    """V1-V5 rotating row above a clean vertical routing funnel (no crossing strokes)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 540)))
    tile, td = _mint_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "V1-V5 SHUFFLE")),
                  str(ov.get("kicker", "spam-pattern breaker")), f, pal)
    variants = ov.get("variants") or [["V1", "Direct Booking"], ["V2", "Missed Calls"],
                                      ["V3", "Open Chair"], ["V4", "Curiosity"],
                                      ["V5", "No-Show Reactivation"]]
    act = int(float(ov["local"]) * 1.2) % len(variants)
    bw = (cw - 80 - 4 * 14) / 5
    for i, (tag, lab) in enumerate(variants):
        on = i == act
        x = 40 + i * (bw + 14)
        lift = 8 if on else 0
        td.rounded_rectangle([x, 92 - lift, x + bw, 196 - lift], radius=14,
                             fill=(255, 255, 255, 255),
                             outline=(pal["cyan"] if on else pal["card_border"]) + (255,),
                             width=4 if on else 2)
        td.text((x + 12, 98 - lift), str(tag), font=f["mono_b"], fill=pal["cyan"])
        for j, ln in enumerate(_wrap_text(td, lab, f["mono_xs"], bw - 20)[:3]):
            td.text((x + 12, 134 - lift + j * 18), ln, font=f["mono_xs"], fill=pal["card_dim"])
    ax = cw / 2
    td.line([ax, 208, ax, 228], fill=pal["cyan"] + (220,), width=4)
    td.polygon([(ax, 234), (ax - 8, 224), (ax + 8, 224)], fill=pal["cyan"] + (255,))
    p1 = "All Lead Fields Scanned"
    pw1 = td.textlength(p1, font=f["mono_s"]) + 36
    td.rounded_rectangle([(cw - pw1) / 2, 242, (cw + pw1) / 2, 280], radius=19,
                         fill=pal["term_head"] + (255,), outline=pal["cyan"] + (255,), width=2)
    td.text(((cw - td.textlength(p1, font=f["mono_s"])) / 2, 247), p1, font=f["mono_s"],
            fill=pal["card_text"])
    lc, rc = cw * 0.30, cw * 0.70
    td.line([ax, 280, ax, 290], fill=pal["card_dim"] + (180,), width=2)
    td.line([lc, 290, rc, 290], fill=pal["card_dim"] + (180,), width=2)
    td.line([lc, 290, lc, 300], fill=pal["card_dim"] + (180,), width=2)
    td.line([rc, 290, rc, 300], fill=pal["card_dim"] + (180,), width=2)
    for x, lab, col in ((lc, "Keyword Match", pal["cyan"]), (rc, "General Catch-All", pal["gold"])):
        pw = td.textlength(lab, font=f["mono_s"]) + 32
        td.rounded_rectangle([x - pw / 2, 302, x + pw / 2, 338], radius=18,
                             fill=(255, 255, 255, 255), outline=col + (255,), width=2)
        td.text((x - td.textlength(lab, font=f["mono_s"]) / 2, 306), lab, font=f["mono_s"],
                fill=col)
        td.line([x, 338, x, 350], fill=pal["card_dim"] + (180,), width=2)
    td.line([lc, 350, rc, 350], fill=pal["card_dim"] + (180,), width=2)
    td.line([ax, 350, ax, 362], fill=pal["card_dim"] + (180,), width=2)
    lab = "0 Valid Leads Skipped"
    tw = td.textlength(lab, font=f["mono_s"])
    pw = tw + 34 + 24 + 20
    bx, by = cw / 2 - pw / 2, 366
    td.rounded_rectangle([bx, by, bx + pw, by + 56], radius=28,
                         fill=pal.get("sage", pal["cyan"]) + (28,),
                         outline=pal.get("sage", pal["cyan"]) + (255,), width=2)
    td.text((bx + 22, by + 10), lab, font=f["mono_s"], fill=pal.get("sage", pal["cyan"]))
    ckx = bx + 22 + tw + 12
    td.line([(ckx, by + 28), (ckx + 6, by + 34), (ckx + 15, by + 18)], fill=pal["cyan"], width=4,
            joint="curve")
    _finish(frame, tile, ox, oy, ov)


def _smtp_multi_sender_ring(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                           f: dict, pal: dict) -> None:
    """Three masked Gmail senders rotating with vector padlocks."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 470)))
    tile, td = _mint_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "MULTI-SENDER SMTP")),
                  str(ov.get("kicker", "Tab 4 \u2022 Accounts")), f, pal)
    senders = ov.get("senders") or [["Maya Chen", "maya@nexlydemo.example"],
                                    ["Noah Patel", "noah@nexlydemo.example"],
                                    ["Ava Brooks", "ava@nexlydemo.example"]]
    act = int(float(ov["local"]) * 1.1) % len(senders)
    for i, (name, mail) in enumerate(senders):
        yy = 100 + i * 104
        on = i == act
        td.rounded_rectangle([40, yy, cw - 40, yy + 88], radius=14, fill=(255, 255, 255, 255),
                             outline=(pal["cyan"] if on else pal["card_border"]) + (255,),
                             width=3 if on else 2)
        td.ellipse([56, yy + 20, 104, yy + 68], fill=pal["term_head"] + (255,),
                   outline=pal["ink"] + (255,), width=2)
        td.text((68, yy + 30), str(name)[:1], font=f["mono_b"], fill=pal["card_text"])
        td.text((120, yy + 14), str(name), font=f["card_m"], fill=pal["card_text"])
        td.text((120, yy + 50), str(mail), font=f["mono_xs"], fill=pal["card_dim"])
        badge = "App Pass \u2022 16ch"
        pw2 = td.textlength(badge, font=f["mono_xs"]) + 46
        bxx = cw - 44 - pw2
        td.rounded_rectangle([bxx, yy + 28, cw - 44, yy + 62], radius=17,
                             fill=pal["card_b"] + (255,), outline=pal["gold"] + (220,), width=2)
        lx, ly = bxx + 10, yy + 38
        td.rounded_rectangle([lx, ly + 8, lx + 16, ly + 22], radius=3, fill=pal["gold"] + (255,))
        td.arc([lx + 3, ly, lx + 13, ly + 12], 180, 360, fill=pal["gold"] + (255,), width=3)
        td.text((bxx + 32, yy + 34), badge, font=f["mono_xs"], fill=pal["gold"])
        if on:
            td.rounded_rectangle([40, yy - 4, cw - 40, yy], radius=2, fill=pal["cyan"] + (255,))
    _finish(frame, tile, ox, oy, ov)


def _cloud_vs_local_ram_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                            f: dict, pal: dict) -> None:
    """Naive imports OOM vs lazy imports, plus the IS_CLOUD / LOCAL toggle."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 560)))
    tile, td = _mint_tile(cw, chh)
    _paper_header(td, cw, str(ov.get("header", "ENGINEERING WINS")),
                  str(ov.get("kicker", "1 GB RAM limit")), f, pal)
    p = _ease_out_expo(min(1.0, max(0.0, float(ov["local"]) / 2.6)))
    rows = [("Naive top-level imports", 1000, pal.get("amber", pal["gold"]), "1 GB RAM OOM Crash"),
            ("Nexly lazy imports", 480, pal.get("sage", pal["cyan"]), "<500 ms UI-First")]
    for i, (name, val, col, note) in enumerate(rows):
        yy = 108 + i * 104
        td.text((44, yy), name, font=f["mono_s"], fill=pal["card_text"])
        td.rounded_rectangle([44, yy + 38, cw - 360, yy + 66], radius=14,
                             outline=pal["card_border"] + (70,), width=2)
        bw = (cw - 404) * (val / 1000) * p
        if bw > 10:
            td.rounded_rectangle([44, yy + 38, 44 + bw, yy + 66], radius=14, fill=col + (255,))
        td.text((cw - 44 - td.textlength(note, font=f["mono_xs"]), yy + 4), note,
                font=f["mono_xs"], fill=col)
    # IS_CLOUD / LOCAL toggle with labels strictly outside the track
    ty = 340
    cloud = int(float(ov["local"]) * 0.5) % 2 == 0
    td.rounded_rectangle([44, ty, cw - 44, ty + 130], radius=16, fill=pal["card_b"] + (255,),
                         outline=pal["card_border"] + (255,))
    tx0, tx1 = 250, cw - 300
    td.text((60, ty + 30), "IS_CLOUD", font=f["mono_s"],
            fill=pal["cyan"] if cloud else pal["card_dim"])
    td.text((tx1 + 26, ty + 30), "LOCAL", font=f["mono_s"],
            fill=pal["cyan"] if not cloud else pal["card_dim"])
    td.rounded_rectangle([tx0, ty + 22, tx1, ty + 68], radius=23, fill=(255, 255, 255, 255),
                         outline=pal["card_border"] + (255,), width=2)
    kx = tx0 + 5 if cloud else tx1 - 51
    td.ellipse([kx, ty + 27, kx + 36, ty + 63], fill=pal["cyan"] + (255,))
    sub = ("cloud: browser CSV download \u2022 pysqlite3 shim \u2022 tkinter guard" if cloud
           else "local: ./exports auto-sync")
    td.text((60, ty + 90), sub, font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _nexly_closing_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Hackathon finale: brand badge, stack pills, two CTA boxes, footer strip."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 560)))
    tile, td = _mint_tile(cw, chh)
    cx = cw / 2
    p = _spring(min(1.0, max(0.0, float(ov["local"]) / 0.5)))
    local = float(ov["local"])
    for k in range(3):
        ph = (local * 0.45 + k / 3) % 1.0
        rr = 50 + ph * 96
        td.ellipse([cx - rr, 34 - rr, cx + rr, 34 + rr],
                   outline=pal["cyan"] + (int(42 * (1 - ph)),), width=2)
    r = 46 * p
    if r > 3:
        td.ellipse([cx - r, 34 - r, cx + r, 34 + r], fill=pal["cyan"] + (255,))
        td.line([(cx - 18, 34 - 10), (cx - 30, 34), (cx - 18, 34 + 10)], fill=(255, 255, 255),
                width=4, joint="curve")
        td.line([(cx + 18, 34 - 10), (cx + 30, 34), (cx + 18, 34 + 10)], fill=(255, 255, 255),
                width=4, joint="curve")
    title = "NEXLY CORE"
    td.text((cx - td.textlength(title, font=f["caption"]) / 2, 92), title,
            font=f["caption"], fill=pal["card_text"])
    pills = ov.get("pills") or ["STREAMLIT", "CREWAI", "GEMINI 2.5 FLASH", "PLAYWRIGHT",
                                "SQLITE", "GMAIL SMTP"]
    px, py = 40, 196
    for pill in pills:
        pw = td.textlength(pill, font=f["mono_xs"]) + 26
        if px + pw > cw - 40:
            px, py = 40, py + 40
        td.rounded_rectangle([px, py, px + pw, py + 30], radius=15, fill=pal["card_b"] + (255,),
                             outline=pal["cyan"] + (180,))
        td.text((px + 13, py + 4), pill, font=f["mono_xs"], fill=pal["card_text"])
        px += pw + 10
    boxes = ov.get("boxes") or [["GitHub Repo", "github.com/carnoba/nexly"],
                                ["Try Live App", "nexlyelite.streamlit.app"]]
    bw = (cw - 96) / 2
    for i, (head, url) in enumerate(boxes):
        x = 40 + i * (bw + 16)
        by = py + 56
        td.rounded_rectangle([x, by, x + bw, by + 96], radius=16, fill=(255, 255, 255, 255),
                             outline=pal["cyan"] + (255,), width=3)
        td.text((x + 18, by + 12), head, font=f["mono_s"], fill=pal["card_dim"])
        shown = url[:int(min(len(url), max(0.0, local - 1.0 - i * 0.8) * 22))]
        td.text((x + 18, by + 48), shown, font=f["mono_s"], fill=pal["cyan"])
        if len(shown) < len(url) and int(local * 3) % 2 == 0:
            cxx = x + 18 + td.textlength(shown, font=f["mono_s"])
            td.rectangle([cxx, by + 48, cxx + 10, by + 74], fill=pal["cyan"] + (255,))
    foot = str(ov.get("footer", "UI-First \u2022 Zero Exposed API Keys \u2022 100% Valid-Lead Reach"))
    td.text((cx - td.textlength(foot, font=f["mono_xs"]) / 2, chh - 40), foot,
            font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _app_showcase(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                  f: dict, pal: dict) -> None:
    """Pure-white vector recreation of a Nexly tab (zero source pixels)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 520)))
    tile, td = _mint_tile(cw, chh)
    tab = str(ov.get("tab", "Campaign & Folders"))
    tabs = ["Campaign & Folders", "Target Acquisition", "Global Outreach", "Accounts", "Settings"]
    local = float(ov["local"])
    td.rounded_rectangle([16, 16, cw + 16, 62], radius=24, fill=pal["term_head"] + (255,))
    td.line([16, 62, cw + 16, 62], fill=pal["ink"] + (255,), width=2)
    for k, col in enumerate(((240, 90, 90), (250, 190, 60), (60, 190, 110))):
        td.ellipse([36 + k * 18, 30, 44 + k * 18, 38], fill=col + (255,))
    td.text((120, 26), f"NEXLY CORE \u2022 {tab}", font=f["mono_s"], fill=pal["card_text"])
    td.rounded_rectangle([24, 76, 320, chh - 24], radius=12, fill=pal["card_b"] + (255,),
                         outline=pal["card_border"] + (255,))
    td.text((40, 90), "NEXLY CORE", font=f["mono_xs"], fill=pal["card_dim"])
    for j, name in enumerate(tabs):
        on = name == tab
        yy = 118 + j * 40
        if on:
            td.rounded_rectangle([34, yy - 6, 310, yy + 26], radius=8, fill=pal["cyan"] + (28,))
        td.text((44, yy), name, font=f["mono_xs"],
                fill=pal["cyan"] if on else pal["card_dim"])
    kpis = ov.get("kpis") or [["Leads", "128"], ["Queued", "24"], ["Replied", "7"]]
    kx0 = 344
    kw = (cw - 40 - kx0 - (len(kpis) - 1) * 12) / len(kpis)
    for i, (lab, val) in enumerate(kpis):
        x = kx0 + i * (kw + 12)
        td.rounded_rectangle([x, 76, x + kw, 142], radius=12, fill=(255, 255, 255, 255),
                             outline=pal["card_border"] + (255,))
        td.text((x + 14, 84), str(lab), font=f["mono_xs"], fill=pal["card_dim"])
        td.text((x + 14, 104), str(val), font=f["card_m"], fill=pal["card_text"])
    rows = ov.get("rows") or []
    ty = 158
    td.rounded_rectangle([kx0, ty, cw - 24, chh - 24], radius=12, fill=(255, 255, 255, 255),
                         outline=pal["card_border"] + (255,))
    td.text((kx0 + 14, ty + 8), str(ov.get("table_title", "Live Data")), font=f["mono_xs"],
            fill=pal["card_dim"])
    for i, row in enumerate(rows[:6]):
        t0 = 0.05 if i == 0 else 0.15 + i * 0.12
        p = _spring(min(1.0, max(0.0, (local - t0) / 0.35)))
        if p <= 0.01:
            continue
        yy = ty + 38 + i * 34
        td.line([kx0 + 10, yy + 28, cw - 34, yy + 28], fill=pal["card_border"] + (90,), width=1)
        td.text((kx0 + 14 + int((1 - p) * 20), yy), str(row), font=f["mono_xs"],
                fill=pal["card_text"])
        if i == 0:
            td.rounded_rectangle([cw - 148, yy - 2, cw - 38, yy + 24], radius=12,
                                 fill=pal["cyan"] + (26,), outline=pal["cyan"] + (200,))
            td.text((cw - 134, yy + 2), "Active", font=f["mono_xs"], fill=pal["cyan"])
    cta = str(ov.get("cta", ""))
    if cta:
        pw = td.textlength(cta, font=f["mono_s"]) + 34
        td.rounded_rectangle([cw - 40 - pw, chh - 74, cw - 40, chh - 30], radius=22,
                             fill=pal["cyan"] + (255,))
        td.text((cw - 40 - pw + 17, chh - 68), cta, font=f["mono_s"], fill=(255, 255, 255))
    _finish(frame, tile, ox, oy, ov)


_GIF_CACHE: dict[str, list] = {}
_IMG_CACHE: dict[str, Image.Image] = {}
_VIDEO_CACHE: dict[str, dict] = {}


def _gif_frames(path: str) -> list:
    if path not in _GIF_CACHE:
        frames = []
        try:
            im = Image.open(path)
            while True:
                frames.append(im.convert("RGB").copy())
                im.seek(im.tell() + 1)
        except Exception:
            pass
        _GIF_CACHE[path] = frames
    return _GIF_CACHE[path]


def _img(path: str) -> Image.Image | None:
    if path not in _IMG_CACHE:
        try:
            _IMG_CACHE[path] = Image.open(path).convert("RGB")
        except Exception:
            return None
    return _IMG_CACHE[path]


def _video_frame(path: str, t: float) -> Image.Image | None:
    """Read a frame from an mp4 at time t (seconds), cached by opened capture."""
    import cv2
    cap = _VIDEO_CACHE.get(path)
    if cap is None:
        c = cv2.VideoCapture(path)
        if not c.isOpened():
            raise RuntimeError(f"video_frame_card: could not open video: {path}")
        fps = c.get(cv2.CAP_PROP_FPS) or 30.0
        n = int(c.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w = int(c.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(c.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        cap = {"cap": c, "fps": fps, "n": n, "w": w, "h": h}
        _VIDEO_CACHE[path] = cap
        print(f"video_frame_card: loaded {path} frames={n} size={w}x{h} fps={fps}")
    fps = cap["fps"] or 30.0
    n = cap["n"] or 1
    idx = int(max(0, t) * fps) % max(1, n)
    cap["cap"].set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap["cap"].read()
    if not ok or frame is None:
        raise RuntimeError(f"video_frame_card: could not read frame t={t} idx={idx} from {path}")
    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    return Image.fromarray(frame)


def _mac_window(td: ImageDraw.ImageDraw, f: dict, pal: dict, box, title: str) -> tuple:
    """macOS-style window mockup; returns the inner content rect."""
    wx, wy, ww, wh = box
    td.rounded_rectangle([wx + 8, wy + 12, wx + ww + 8, wy + wh + 12], radius=18,
                         fill=(17, 24, 39, 16))
    td.rounded_rectangle([wx, wy, wx + ww, wy + wh], radius=18, fill=(255, 255, 255, 255),
                         outline=(226, 232, 240, 255), width=2)
    td.rounded_rectangle([wx, wy, wx + ww, wy + 40], radius=18, fill=(248, 250, 252, 255))
    td.rectangle([wx, wy + 22, wx + ww, wy + 40], fill=(248, 250, 252, 255))
    for k, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
        td.ellipse([wx + 14 + k * 18, wy + 14, wx + 26 + k * 18, wy + 26], fill=col + (255,))
    td.text((wx + 78, wy + 10), title, font=f["mono_xs"], fill=pal["card_dim"])
    return (wx + 14, wy + 48, wx + ww - 14, wy + wh - 44)


def _hero_gif_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Framed macOS window playing the real repo GIF (never stretched full-screen)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 720)))
    tile, td = _mint_tile(cw, chh)
    ww = min(int(ov.get("win_w", 760)), 840)
    wh = int(ov.get("win_h", min(chh - 110, ww)))
    wx, wy = (cw - ww) / 2, 18
    inner = _mac_window(td, f, pal, (wx, wy, ww, wh), "blender-anything • Live Demo")
    gif = _gif_frames(str(ov.get("gif", ""))) or []
    iw, ih = inner[2] - inner[0], inner[3] - inner[1]
    gcr = ov.get("crop") or (0.0, 0.0, 1.0, 1.0)
    nw = nh = px = py = 0
    if gif:
        speed = float(ov.get("gif_speed", 1.0))
        frame_indices = ov.get("frame_indices")
        if frame_indices:
            # show only selected frames, spread over duration
            dur = max(0.1, float(ov.get("dur", 4.5)))
            pos = (float(ov.get("local", 0.0)) * speed) % dur
            fi = int(pos / dur * len(frame_indices)) % len(frame_indices)
            idx = int(frame_indices[fi]) % len(gif)
        else:
            idx = int(float(ov["local"]) * 1000 / 70 * speed) % len(gif)
        im = gif[idx]
        im = im.crop((int(gcr[0] * im.width), int(gcr[1] * im.height),
                      int(gcr[2] * im.width), int(gcr[3] * im.height)))
        sc = min(iw / im.width, ih / im.height)
        nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
        im = im.resize((nw, nh), Image.LANCZOS)
        px = int(inner[0] + (iw - nw) / 2)
        py = int(inner[1] + (ih - nh) / 2)
        tile.paste(im, (px, py))
    # inner pill, inside the card's bottom padding (no waveform bars; clean centered label)
    pill_left = "Video"
    pill_right = "Editable Blender 3D"
    gap = 34
    tw_left = d.textlength(pill_left, font=f["mono_xs"])
    tw_right = d.textlength(pill_right, font=f["mono_xs"])
    pw2 = int(tw_left + gap + tw_right + 48)
    px2 = (cw - pw2) / 2
    py2 = chh - 54
    td.rounded_rectangle([px2, py2, px2 + pw2, py2 + 32], radius=16,
                         fill=pal["cyan"] + (34,), outline=pal["cyan"] + (255,))
    tx = px2 + 24
    ty = py2 + 6
    td.text((tx, ty), pill_left, font=f["mono_xs"], fill=pal["card_text"])
    ax = tx + tw_left + 10
    ay = py2 + 16
    # crisp vector arrow
    td.line([(ax, ay), (ax + 16, ay)], fill=pal["cyan"] + (255,), width=2)
    td.line([(ax + 11, ay - 4), (ax + 16, ay)], fill=pal["cyan"] + (255,), width=2)
    td.line([(ax + 11, ay + 4), (ax + 16, ay)], fill=pal["cyan"] + (255,), width=2)
    td.text((ax + 24, ty), pill_right, font=f["mono_xs"], fill=pal["card_text"])
    footer = str(ov.get("footer_text", ""))
    if footer:
        td.rounded_rectangle([wx + 8, wy + wh - 32, wx + ww - 8, wy + wh - 6], radius=12,
                             fill=(248, 250, 252, 255))
        td.text((wx + 20, wy + wh - 28), footer, font=f["mono_xs"],
                fill=pal["card_text"])
    # 4-panel corner labels over the hero gif (cover baked-in labels)
    panels = ov.get("hero_4panel") or []
    if panels and gif:
        # compute where the gif was pasted
        # im was resized to (nw,nh) and pasted at (px,py) inside tile coords
        px = int(inner[0] + (iw - nw) / 2)
        py = int(inner[1] + (ih - nh) / 2)
        # 4 quadrant positions relative to pasted image
        quads = [
            (px, py, nw//2, nh//2),
            (px + nw//2, py, nw - nw//2, nh//2),
            (px, py + nh//2, nw//2, nh - nh//2),
            (px + nw//2, py + nh//2, nw - nw//2, nh - nh//2),
        ]
        labels4 = ["Real Video", "Blender Render", "3D Wireframe", "Clay Mesh"]
        for qi, (qx,qy,qw,qh) in enumerate(quads):
            lab = labels4[qi] if qi < len(labels4) else ""
            # dark pill in corner of quadrant (covers baked-in label)
            ltw = d.textlength(lab, font=f["mono_xs"])
            pill_w = int(ltw + 24)
            pill_h = 30
            bx = qx + 8
            by = qy + 8
            td.rounded_rectangle([bx, by, bx+pill_w, by+pill_h], radius=8, fill=(24,24,27,235))
            td.text((bx+12, by+6), lab, font=f["mono_xs"], fill=(255,255,255,240))
    _finish(frame, tile, ox, oy, ov)


def _demo_stills_montage(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Crossfading real repo stills in a macOS window + persistent caveat pill."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 760)))
    tile, td = _mint_tile(cw, chh)
    ww = min(int(ov.get("win_w", 780)), 840)
    wx, wy = (cw - ww) / 2, 74
    wh = chh - 150
    inner = _mac_window(td, f, pal, (wx, wy, ww, wh), "blender-anything • Demo Stills")
    stills = ov.get("stills") or []
    seg = 3.2
    scr = ov.get("crop")
    local = float(ov["local"])
    if stills:
        idx = min(len(stills) - 1, int(local / seg))
        cur = _img(str(stills[idx]))
        nxt = _img(str(stills[(idx + 1) % len(stills)])) if len(stills) > 1 else None
        k = min(1.0, max(0.0, (local - idx * seg - seg + 0.45) / 0.45))
        iw, ih = inner[2] - inner[0], inner[3] - inner[1]
        for im, alpha in ((cur, 1.0), (nxt, k)):
            if im is None or alpha <= 0.01:
                continue
            z = 1.0 + 0.05 * min(1.0, local / 9.0)
            sc = min(iw / im.width, ih / im.height) * z
            nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
            base_im = im
            if scr:
                base_im = im.crop((int(scr[0] * im.width), int(scr[1] * im.height),
                                  int(scr[2] * im.width), int(scr[3] * im.height)))
            sc = min(iw / base_im.width, ih / base_im.height) * z
            nw, nh = max(1, int(base_im.width * sc)), max(1, int(base_im.height * sc))
            pic = base_im.resize((nw, nh), Image.LANCZOS).convert("RGBA")
            pic.putalpha(int(255 * alpha))
            tile.paste(pic, (int(inner[0] + (iw - nw) / 2), int(inner[1] + (ih - nh) / 2)), pic)
    cav = str(ov.get("caveat", ""))
    if cav:
        pw = td.textlength(cav, font=f["mono_xs"]) + 32
        td.rounded_rectangle([(cw - pw) / 2, 22, (cw + pw) / 2, 58], radius=18,
                             fill=(248, 250, 252, 255), outline=(203, 213, 225, 255), width=2)
        td.text(((cw - td.textlength(cav, font=f["mono_xs"])) / 2, 28), cav,
                font=f["mono_xs"], fill=pal["card_dim"])
    rings = ov.get("rings") or ([ov["ring"]] if ov.get("ring") else [])
    for ri, ring in enumerate(rings):
        r = ring if isinstance(ring, dict) else {"rect": ring}
        rt0 = float(r.get("t", 0.0))
        rtd = float(r.get("dur", 99.0))
        if not (rt0 <= local <= rt0 + rtd):
            continue
        rect = r["rect"]
        rx0, ry0 = inner[0] + rect[0] * iw, inner[1] + rect[1] * ih
        rx1, ry1 = inner[0] + rect[2] * iw, inner[1] + rect[3] * ih
        rp = 0.5 + 0.5 * math.sin(local * 4.0)
        td.rounded_rectangle([rx0 - 6, ry0 - 6, rx1 + 6, ry1 + 6], radius=10,
                             outline=pal["cyan"] + (int(150 + 90 * rp),), width=4)
        for q in range(2):
            ph3 = (local - rt0) % 0.9 / 0.9
            rr2 = 10 + 34 * ph3
            td.ellipse([(rx0 + rx1) / 2 - rr2, (ry0 + ry1) / 2 - rr2,
                        (rx0 + rx1) / 2 + rr2, (ry0 + ry1) / 2 + rr2],
                       outline=pal["cyan"] + (int(140 * (1 - ph3)),), width=3)
    # ticking latency pill, right; repo strip stays left with a wide gutter
    val = 23 * min(1.0, local / 0.6)
    lat = f"{val:.0f} ms \u2022 p50"
    lw = td.textlength(lat, font=f["mono_s"]) + 28
    td.rounded_rectangle([wx + ww - lw - 8, wy + wh - 40, wx + ww - 8, wy + wh - 6], radius=17,
                         fill=pal["cyan"] + (28,), outline=pal["cyan"] + (220,))
    td.text((wx + ww - lw + 6, wy + wh - 36), lat, font=f["mono_s"], fill=pal["cyan"])
    td.rounded_rectangle([wx + 8, wy + wh - 40, wx + 320, wy + wh - 6], radius=12,
                         fill=(248, 250, 252, 255))
    td.text((wx + 20, wy + wh - 36), str(ov.get("footer_text","TiElixir/blender-anything")), font=f["mono_xs"],
            fill=pal["card_text"])
    _finish(frame, tile, ox, oy, ov)


def _trust_debate_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                       f: dict, pal: dict) -> None:
    """Rust-accented editorial card for honest caveats (configurable rows/chips)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 520)))
    tile, td = _mint_tile(cw, chh)
    td.rounded_rectangle([16, 16, cw + 16, 84], radius=24, fill=(255, 237, 213, 255))
    td.rectangle([16, 60, cw + 16, 84], fill=(255, 237, 213, 255))
    td.line([16, 84, cw + 16, 84], fill=pal["gold"] + (255,), width=3)
    td.text((40, 28), str(ov.get("header", "READ BEFORE TRYING")), font=f["card_m"],
            fill=pal["card_text"])
    ex, ey = cw - 70, 50
    td.polygon([(ex, ey - 22), (ex + 22, ey + 16), (ex - 22, ey + 16)], fill=pal["gold"] + (255,))
    td.text((ex - 4, ey - 8), "!", font=f["mono_b"], fill=(255, 255, 255))
    rows = ov.get("rows") or [
        ["1+ hour per room", "Slow builds & AI back-and-forth"],
        ["Tricky real-world scenes", "Trees • Water • Crowds • Mirrors"],
    ]
    rt = ov.get("row_times") or [0.20, 0.75]
    y = 112
    for i, row in enumerate(rows):
        title = str(row[0])
        sub = row[1] if len(row) > 1 else ""
        chips = row[2] if len(row) > 2 and isinstance(row[2], list) else None
        t0 = 0.05 if i == 0 else (float(rt[i]) if i < len(rt) else 0.2 + i * 0.35)
        p = _spring(min(1.0, max(0.0, (float(ov["local"]) - t0) / 0.4)))
        if p <= 0.01:
            continue
        ry = y + int((1 - p) * 24)
        if i % 2 == 0:
            td.rectangle([24, ry - 8, cw - 24, ry + (118 if chips else 96)], fill=(255, 255, 255, 90))
        # small warning marker (vector, no icon font)
        mx,my = 64, ry + 30
        td.polygon([(mx, my-18),(mx+18,my+14),(mx-18,my+14)], fill=pal["gold"]+(230,))
        td.text((mx-4, my-6), "!", font=f["mono_b"], fill=(255,255,255,255))
        td.text((112, ry), title, font=f["card_m"], fill=pal["card_text"][:3] + (int(255 * p),))
        if chips:
            cx = 112
            cy = ry + 56
            for chip in chips:
                ct = str(chip)
                tw = d.textlength(ct, font=f["mono_xs"])
                bw = int(tw + 28)
                td.rounded_rectangle([cx, cy, cx + bw, cy + 34], radius=17,
                                     fill=(255, 237, 213, 235), outline=pal["gold"] + (200,), width=2)
                td.text((cx + 14, cy + 6), ct, font=f["mono_xs"], fill=pal["card_text"])
                cx += bw + 10
            y = ry + 126
        else:
            td.text((112, ry + 50), str(sub), font=f["body_m"], fill=pal["card_dim"][:3] + (int(255 * p),))
            y = ry + 112
        if i < len(rows) - 1:
            td.line([40, y - 6, cw - 40, y - 6], fill=pal.get("card_line", pal.get("line", (203,213,225))) + (220,), width=2)
    # tighten to content (no giant blank bottom)
    used = min(chh, y + 18)
    if used < chh - 20:
        tile = tile.crop((0, 0, cw, used)).convert("RGBA")
        if frame.mode != "RGBA":
            frame.paste(tile.convert("RGB"), (int(ox), int(oy)), tile)
        else:
            frame.alpha_composite(tile, (int(ox), int(oy)))
        return
    _finish(frame, tile, ox, oy, ov)

def _loop_question_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Populated trust/wait choice with a clamped hovering cursor and hover highlight."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 420)))
    tile, td = _mint_tile(cw, chh)
    half = (cw - 92) / 2
    left_cx, right_cx = 36 + half / 2, 36 + half + 20 + half / 2
    k = 0.5 - 0.5 * math.cos(float(ov["local"]) * 1.6)
    cx = left_cx + (right_cx - left_cx) * k
    hover = 0 if cx < (left_cx + right_cx) / 2 else 1
    opts = ov.get("rows") or [
        ("Try it now", ["Free editable .blend", "Skips blank setup", "Needs Blender 5"], pal["cyan"], "shield"),
        ("Wait for v2", ["1+ hr per room", "Weak trees & water", "about 5% error"],
         pal["gold"], "clock"),
    ]
    # rows may come as [title, ...bullets] from config
    norm = []
    for i, row in enumerate(opts):
        if len(row) == 4 and isinstance(row[2], (tuple, list)):
            norm.append(row); continue
        col = pal["cyan"] if i == 0 else pal["gold"]
        icon = "shield" if i == 0 else "clock"
        norm.append((str(row[0]), [str(x) for x in row[1:]], col, icon))
    opts = norm
    for i, (head, bullets, col, icon) in enumerate(opts):
        x = 36 + i * (half + 20)
        on = i == hover
        td.rounded_rectangle([x + 6, 42, x + half + 6, chh - 62], radius=16,
                             fill=(17, 24, 39, 14))
        td.rounded_rectangle([x, 34, x + half, chh - 70], radius=16,
                             fill=(255, 255, 255, 255), outline=col + (255,),
                             width=5 if on else 2)
        td.rounded_rectangle([x + 20, 52, x + half - 20, 58], radius=3, fill=col + (255,))
        icx, icy = x + 44, 92
        if icon == "shield":
            td.polygon([(icx, icy - 18), (icx + 16, icy - 10), (icx + 16, icy + 8),
                        (icx, icy + 20), (icx - 16, icy + 8), (icx - 16, icy - 10)],
                       outline=col + (255,), width=3)
            td.line([(icx - 7, icy), (icx - 2, icy + 6), (icx + 8, icy - 7)], fill=col, width=3,
                    joint="curve")
        else:
            td.ellipse([icx - 18, icy - 18, icx + 18, icy + 18], outline=col + (255,), width=3)
            td.line([icx, icy - 10, icx, icy, icx + 9, icy + 6], fill=col + (255,), width=3)
        td.text((x + 76, 76), head, font=f["card_m"], fill=pal["card_text"])
        bullet_font = f["mono_xs"]
        try:
            bullet_font = f["mono_xs"].font_variant(size=f["mono_xs"].size + 3)
        except Exception:
            pass
        for j, bl in enumerate(bullets):
            by = 128 + j * 40
            td.ellipse([x + 26, by + 10, x + 32, by + 16], fill=col + (255,))
            td.text((x + 44, by), bl, font=bullet_font, fill=pal["card_dim"])
    td.polygon([(cx, chh - 150), (cx, chh - 112), (cx + 9, chh - 121), (cx + 17, chh - 108),
                (cx + 24, chh - 113), (cx + 16, chh - 126), (cx + 29, chh - 128)],
               fill=pal["ink"] + (255,), outline=(255, 255, 255, 255))
    micro = "Comment your pick \u2193"
    td.text(((cw - td.textlength(micro, font=f["mono_s"])) / 2, chh - 54), micro,
            font=f["mono_s"], fill=pal["ink"])
    _finish(frame, tile, ox, oy, ov)


def _demo_flow_3step(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                     f: dict, pal: dict) -> None:
    """Three large-font steps (Voice -> Vision -> Click) with a travelling pulse."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 620)))
    tile, td = _mint_tile(cw, chh)
    steps = ov.get("steps") or [["Voice", "push to talk"], ["Vision", "reads the screen"],
                                ["Click", "acts for you"]]
    local = float(ov["local"])
    band = (chh - 80) / 3
    for i, (head, sub) in enumerate(steps):
        yy = 40 + i * band
        hgt = band - 16
        t0 = 0.05 if i == 0 else 0.25 + i * 0.3
        p = _ease_out_back(min(1.0, max(0.0, (local - t0) / 0.4)))
        if p <= 0.01:
            continue
        td.rounded_rectangle([36 + 6, yy + 10, cw - 36 + 6, yy + hgt + 10], radius=14,
                             fill=(17, 24, 39, 16))
        td.rounded_rectangle([36, yy, cw - 36, yy + hgt], radius=14, fill=(255, 255, 255, 255),
                             outline=pal["card_border"] + (255,), width=2)
        td.rounded_rectangle([52, yy + hgt / 2 - 26, 104, yy + hgt / 2 + 26], radius=12,
                             fill=pal["cyan"] + (28,), outline=pal["cyan"] + (255,), width=2)
        td.text((66, yy + hgt / 2 - 13), str(i + 1), font=f["mono_s"], fill=pal["cyan"])
        td.text((124, yy + 12), str(head), font=f["card_m"], fill=pal["card_text"])
        td.text((124, yy + 54), str(sub), font=f["mono_xs"], fill=pal["card_dim"])
        if i < 2:
            td.line([cw / 2, yy + hgt, cw / 2, yy + hgt + 16], fill=pal["cyan"] + (140,), width=3)
    ph = (local * 0.5) % 1.0
    dot_y = 60 + ph * (chh - 120)
    td.ellipse([cw - 50, dot_y - 6, cw - 38, dot_y + 6], fill=pal["gold"] + (255,))
    _finish(frame, tile, ox, oy, ov)


def _demo_modes_rows(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                     f: dict, pal: dict) -> None:
    """Three mobile-readable mode rows plus the animated 0 -> 23 ms latency bar."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 620)))
    tile, td = _mint_tile(cw, chh)
    rows = ov.get("rows") or [["Dry run", "shows, never clicks"],
                             ["Background", "works inside the app"],
                             ["Drive", "real mouse and keys"]]
    local = float(ov["local"])
    rts = ov.get("row_times") or [0.0, 2.0, 4.0]
    act = 0
    for k2, rtk in enumerate(rts):
        if local >= float(rtk):
            act = k2
    bar_at = float(ov.get("bar_at", 0.0))
    for i, (head, sub) in enumerate(rows):
        yy = 36 + i * 118
        t0 = 0.05 if i == 0 else 0.1 + i * 0.22
        p = _spring(min(1.0, max(0.0, (local - t0) / 0.4)))
        if p <= 0.01:
            continue
        on = i == act
        td.rounded_rectangle([36, yy, cw - 36, yy + 104], radius=14,
                             fill=((236, 253, 245) if on else (255, 255, 255)) + (255,),
                             outline=(pal["cyan"] if on else pal["card_border"]) + (255,),
                             width=3 if on else 2)
        td.rounded_rectangle([36, yy + 16, 46, yy + 88], radius=5,
                             fill=(pal["cyan"] if on else pal["card_dim"]) + (255,))
        td.text((64, yy + 12), str(head), font=f["card_m"], fill=pal["card_text"])
        td.text((64, yy + 54), str(sub), font=f["mono_xs"], fill=pal["card_dim"])
        tag = f"mode {i + 1}"
        td.text((cw - 56 - td.textlength(tag, font=f["mono_xs"]), yy + 40), tag,
                font=f["mono_xs"], fill=pal["card_dim"])
    val = 23 * min(1.0, max(0.0, local - bar_at) / 0.6)
    by = chh - 70
    td.text((36, by - 32), f"0 to 23 ms  \u2022  dev benchmark \u2022 offline p50",
            font=f["mono_xs"], fill=pal["card_dim"])
    td.rounded_rectangle([36, by, cw - 36, by + 18], radius=9, fill=(241, 245, 249, 255),
                         outline=(226, 232, 240, 255))
    bw = (cw - 72) * val / 23
    if bw > 6:
        td.rounded_rectangle([36, by, 36 + bw, by + 18], radius=9, fill=pal["cyan"] + (255,))
    _finish(frame, tile, ox, oy, ov)


def _caveat_pill(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                 f: dict, pal: dict) -> None:
    """Persistent unobtrusive caveat pill above a demo card."""
    text = str(ov.get("text", ""))
    if not text:
        return
    y = int(ov.get("y", 345))
    w = frame.size[0]
    tw = d.textlength(text, font=f["mono_xs"])
    pw = tw + 32
    d.rounded_rectangle([(w - pw) / 2, y, (w + pw) / 2, y + 36], radius=18,
                        fill=(248, 250, 252, 255), outline=(203, 213, 225, 255), width=2)
    d.text(((w - tw) / 2, y + 7), text, font=f["mono_xs"], fill=pal["card_dim"])


def _editorial_watermarks(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                          f: dict, pal: dict) -> None:
    """Faint slow-parallax editorial watermarks for studio themes."""
    w, h = frame.size
    local = float(ov.get("local", 0.0))
    drift = local * 6.0
    color = (228, 227, 224)  # ~3.5% ink on warm white
    font = f.get("title_l") or f["title_m"]
    # top-left
    t1 = str(ov.get("left", "BLENDER"))
    d.text((54 - drift * 0.3, 420), t1, font=font, fill=color)
    # bottom-left area
    t2 = str(ov.get("right", "3D SCENE"))
    d.text((54 + drift * 0.2, h - 520), t2, font=font, fill=color)


def before_after_wipe_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                           f: dict, pal: dict) -> None:
    """One full-width before/after pair with an animated wipe divider."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 760)))
    tile, td = _mint_tile(cw, chh)
    pairs = ov.get("pairs") or []
    if not pairs:
        _finish(frame, tile, ox, oy, ov)
        return
    local = float(ov.get("local", 0.0))
    hold = float(ov.get("hold", 3.8))
    idx = min(len(pairs) - 1, int(max(0.0, local) / hold))
    pair = pairs[idx]
    src = pair.get("src") or pair.get("image")
    bbox = pair.get("bbox")
    labels = ov.get("labels") or ["Original", "3D Rebuild"]
    pad = 28
    iw, ih = cw - pad * 2, chh - 120
    if src and Path(src).exists():
        im = Image.open(src).convert("RGB")
        if bbox:
            im = im.crop(tuple(int(v) for v in bbox))
        # preserve aspect, fit width
        scale = iw / max(1, im.size[0])
        nh = max(1, int(im.size[1] * scale))
        im = im.resize((iw, nh), Image.LANCZOS)
        if nh > ih:
            # center crop vertically
            top = (nh - ih) // 2
            im = im.crop((0, top, iw, top + ih))
            nh = ih
        y0 = 84 + (ih - nh) // 2
        tile.paste(im, (pad, y0))
        # clip area border
        td.rounded_rectangle([pad, y0, pad + iw, y0 + nh], radius=18, outline=pal["card_border"] + (255,), width=2)
        # animated wipe divider
        t_in_pair = local - idx * hold
        sweep = 0.18 + 0.64 * (0.5 - 0.5 * math.cos(min(1.0, max(0.0, (t_in_pair - 0.2) / 1.4)) * math.pi))
        # gentle settle oscillation after sweep
        if t_in_pair > 1.6:
            sweep += 0.02 * math.sin((t_in_pair - 1.6) * 1.4)
        dx = pad + int(iw * sweep)
        # divider line + handle
        td.rectangle([dx - 2, y0, dx + 2, y0 + nh], fill=(255, 255, 255, 240))
        td.rectangle([dx - 1, y0, dx + 1, y0 + nh], fill=pal["gold"] + (255,))
        hy = y0 + nh // 2
        td.ellipse([dx - 18, hy - 18, dx + 18, hy + 18], fill=pal["gold"] + (255,), outline=(255, 255, 255, 255), width=3)
        td.line([(dx - 8, hy), (dx - 3, hy - 5)], fill=(255, 255, 255, 255), width=2)
        td.line([(dx - 8, hy), (dx - 3, hy + 5)], fill=(255, 255, 255, 255), width=2)
        td.line([(dx + 8, hy), (dx + 3, hy - 5)], fill=(255, 255, 255, 255), width=2)
        td.line([(dx + 8, hy), (dx + 3, hy + 5)], fill=(255, 255, 255, 255), width=2)
        # labels
        for lab, lx, anchor_right in ((labels[0], pad + 16, False), (labels[1], pad + iw - 16, True)):
            lw = td.textlength(lab, font=f["mono_s"])
            bx = (lx - lw - 16) if anchor_right else lx
            by = y0 + 14
            td.rounded_rectangle([bx, by, bx + lw + 16, by + 34], radius=10, fill=(255, 255, 255, 235), outline=pal["card_border"] + (255,), width=1)
            td.text((bx + 8, by + 5), lab, font=f["mono_s"], fill=pal["card_text"])
    # pair counter pill
    counter = f"{idx + 1} / {len(pairs)}"
    ctw = td.textlength(counter, font=f["mono_xs"])
    td.rounded_rectangle([cw - pad - ctw - 24, 18, cw - pad, 48], radius=12, fill=(255, 255, 255, 240), outline=pal["card_border"] + (255,), width=1)
    td.text((cw - pad - ctw - 12, 24), counter, font=f["mono_xs"], fill=pal["card_dim"])
    # header
    td.text((pad, 24), str(ov.get("header", "Before / After")), font=f["card_m"], fill=pal["card_text"])
    _finish(frame, tile, ox, oy, ov)


def metric_compare_bars(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                        f: dict, pal: dict) -> None:
    """Animated comparison bars for synthetic vs real accuracy."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 560)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov.get("local", 0.0))
    bars = ov.get("bars") or [
        {"label": "Synthetic test films", "value": "0.8–1.6 cm", "note": "dev's own test",
         "fill": 0.22, "color": "cyan"},
        {"label": "Real footage clip", "value": "~5% error", "note": "real clip test",
         "fill": 0.62, "color": "gold"},
    ]
    td.text((36, 28), str(ov.get("header", "Accuracy check")), font=f["card_m"], fill=pal["card_text"])
    for i, b in enumerate(bars[:2]):
        yy = 96 + i * 150
        col = pal.get(b.get("color", "cyan"), pal["cyan"])
        # label row
        td.text((36, yy), str(b.get("label", "")), font=f["body_m"], fill=pal["card_text"])
        val = str(b.get("value", ""))
        vw = td.textlength(val, font=f["card_m"])
        td.text((cw - 36 - vw, yy - 2), val, font=f["card_m"], fill=col)
        # bar track
        tx0, tx1, ty = 36, cw - 36, yy + 54
        td.rounded_rectangle([tx0, ty, tx1, ty + 26], radius=13, fill=(241, 245, 249, 255), outline=pal["card_border"] + (255,), width=1)
        p = min(1.0, max(0.0, (local - 0.15 - i * 0.25) / 0.8))
        fw = int((tx1 - tx0 - 4) * float(b.get("fill", 0.5)) * p)
        if fw > 8:
            td.rounded_rectangle([tx0 + 2, ty + 2, tx0 + 2 + fw, ty + 24], radius=11, fill=col + (230,))
        # note
        note = str(b.get("note", ""))
        if note:
            nw = td.textlength(note, font=f["mono_xs"])
            td.text((cw - 36 - nw, yy + 90), note, font=f["mono_xs"], fill=pal["card_dim"])
    # footer pills
    footer = ov.get("footer") or ["Agent: Claude Code only", "2 open issues"]
    fx = 36
    fy = chh - 64
    for item in footer:
        tw = td.textlength(str(item), font=f["mono_xs"])
        td.rounded_rectangle([fx, fy, fx + tw + 40, fy + 38], radius=19, fill=(248, 250, 252, 255), outline=pal["card_border"] + (255,), width=1)
        dot_col = pal["cyan"] if "Claude" in str(item) else pal["gold"]
        td.ellipse([fx + 10, fy + 14, fx + 20, fy + 24], fill=dot_col + (255,))
        td.text((fx + 32, fy + 8), str(item), font=f["mono_xs"], fill=pal["card_text"])  # 12px gap after dot
        fx += tw + 56
    _finish(frame, tile, ox, oy, ov)



def _video_frame_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                      f: dict, pal: dict) -> None:
    """Play a muted mp4 clip inside a framed card (frame-by-frame)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 760)))
    tile, td = _mint_tile(cw, chh)
    ww = min(int(ov.get("win_w", 860)), cw - 40)
    wx, wy = (cw - ww) / 2, 18
    wh = chh - 90
    inner = _mac_window(td, f, pal, (wx, wy, ww, wh), str(ov.get("title", "blender-anything • Courtyard")))
    src = str(ov.get("src", ""))
    if not src:
        raise RuntimeError("video_frame_card: missing src")
    local = float(ov.get("local", 0.0))
    im = _video_frame(src, local)
    if im is None:
        raise RuntimeError(f"video_frame_card: no frame decoded from {src}")
    iw, ih = inner[2] - inner[0], inner[3] - inner[1]
    if im is not None:
        # tight crop + subtle zoom 1.00->1.04
        crop = ov.get("crop") or (0.0, 0.0, 1.0, 1.0)
        im = im.crop((int(crop[0]*im.width), int(crop[1]*im.height), int(crop[2]*im.width), int(crop[3]*im.height)))
        zoom = 1.0 + 0.04 * min(1.0, max(0.0, local / max(0.1, float(ov.get("dur", 6.0)))))
        sc = max(iw / im.width, ih / im.height) * zoom
        nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
        imr = im.resize((nw, nh), Image.LANCZOS)
        # center crop to inner
        left = (nw - iw) // 2
        top = (nh - ih) // 2
        imr = imr.crop((left, top, left + iw, top + ih))
        tile.paste(imr, (int(inner[0]), int(inner[1])))
    # footer labels
    left_lbl = str(ov.get("footer_left", ""))
    right_lbl = str(ov.get("footer_right", ""))
    if left_lbl or right_lbl:
        td.rounded_rectangle([wx + 8, wy + wh - 34, wx + ww - 8, wy + wh - 6], radius=12, fill=(248, 250, 252, 235))
        if left_lbl:
            td.text((wx + 20, wy + wh - 30), left_lbl, font=f["mono_xs"], fill=pal["card_text"])
        if right_lbl:
            tw = d.textlength(right_lbl, font=f["mono_xs"])
            td.text((wx + ww - 20 - tw, wy + wh - 30), right_lbl, font=f["mono_xs"], fill=pal["card_dim"])
    _finish(frame, tile, ox, oy, ov)


def _stacked_hero_compare(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                          f: dict, pal: dict) -> None:
    """Two stacked hero.gif quadrant crops (real top, 3D bottom), alternating scenes."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 860)))
    tile, td = _mint_tile(cw, chh)
    gif_path = str(ov.get("gif", ""))
    gif = _gif_frames(gif_path) or []
    if not gif:
        raise RuntimeError(f"stacked_hero_compare: could not load gif frames: {gif_path}")
    local = float(ov.get("local", 0.0))
    scenes = ov.get("scenes") or [
        {"top": (0.0,0.0,0.5,0.5), "bottom": (0.0,0.5,0.5,1.0), "bottom_label": "BLENDER 3D MESH"},
        {"top": (0.0,0.0,0.5,0.5), "bottom": (0.5,0.5,1.0,1.0), "bottom_label": "BLENDER 3D MESH"},
    ]
    seg = float(ov.get("scene_dur", 3.7))
    si = min(len(scenes)-1, int(max(0.0, local) / seg))
    scene = scenes[si]
    # pick a representative frame (middle-ish) but allow gentle motion
    if gif:
        # slow drift across a small range for life, but keep clear
        idx = int(10 + (local * 0.8)) % len(gif)
        base = gif[idx].convert("RGB")
    else:
        base = None
    pad = 28
    gap = 18
    area_h = chh - 120
    half_h = (area_h - gap) // 2
    box_w = cw - pad*2
    def crop_quad(im, quad):
        x0,y0,x1,y1 = quad
        # crop off tiny baked labels by inset
        inset = 0.04
        q = im.crop((int((x0+inset*(x1-x0))*im.width), int((y0+inset*(y1-y0))*im.height),
                     int((x1-inset*(x1-x0))*im.width), int((y1-inset*(y1-y0))*im.height)))
        return q
    def paste_fit(im, x, y, w, h, zoom=1.0, badge=None, glow=False):
        sc = max(w / im.width, h / im.height) * zoom
        nw, nh = max(1,int(im.width*sc)), max(1,int(im.height*sc))
        r = im.resize((nw,nh), Image.LANCZOS)
        left = (nw-w)//2; top=(nh-h)//2
        r = r.crop((left, top, left+w, top+h))
        if glow:
            # subtle warm highlight overlay
            g = Image.new("RGBA", (w,h), (255,237,213,0))
            gd = ImageDraw.Draw(g)
            gd.rectangle([0,0,w,h], outline=(234,88,12,220), width=6)
            gd.rectangle([6,6,w-6,h-6], outline=(251,146,60,140), width=3)
            tile.paste(r, (x,y))
            tile.alpha_composite(g, (x,y))
        else:
            tile.paste(r, (x,y))
        td.rounded_rectangle([x, y, x+w, y+h], radius=18, outline=pal["card_border"] + (255,), width=2)
        if badge:
            bw = int(d.textlength(badge, font=f["mono_xs"]) + 26)
            by = y + 12
            bx = x + 12
            td.rounded_rectangle([bx,by,bx+bw,by+30], radius=8, fill=(24,24,27,210))
            td.text((bx+13, by+6), badge, font=f["mono_xs"], fill=(255,255,255,235))
    y_top = 90
    y_bot = y_top + half_h + gap
    if base is not None:
        top_im = crop_quad(base, tuple(scene.get("top", (0,0,0.5,0.5))))
        bot_im = crop_quad(base, tuple(scene.get("bottom", (0.0,0.5,0.5,1.0))))
        tzoom = 1.0 + 0.015 * min(1.0, local / max(0.1, float(ov.get("dur",7.0))))
        bzoom = 1.02 + 0.04 * min(1.0, local / max(0.1, float(ov.get("dur",7.0))))
        paste_fit(top_im, pad, y_top, box_w, half_h, zoom=tzoom, badge=str(ov.get("top_label","REAL PHONE VIDEO")), glow=False)
        paste_fit(bot_im, pad, y_bot, box_w, half_h, zoom=bzoom, badge=str(scene.get("bottom_label", ov.get("bottom_label","BLENDER 3D MESH"))), glow=True)
    # small divider label
    mid = y_top + half_h + gap//2
    td.line([pad+20, mid, cw-pad-20, mid], fill=pal.get("card_line", pal.get("line", (203,213,225))) + (180,), width=2)
    _finish(frame, tile, ox, oy, ov)

def _corner_handle_tag(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                       f: dict, pal: dict) -> None:
    """Subtle muted handle tag at top-left (safe area)."""
    tag = str(ov.get("text", "@carnoba_dev"))
    x = int(ov.get("x", 68))
    y = int(ov.get("y", 88))
    font = f.get("mono_xs") or f["body_m"]
    # subtle pill
    tw = d.textlength(tag, font=font)
    pad_x, pad_y = 14, 7
    d.rounded_rectangle([x, y, x + tw + pad_x*2, y + 28], radius=14,
                        fill=(255,255,255,170), outline=(228,228,231,220), width=1)
    d.text((x + pad_x, y + pad_y - 1), tag, font=font, fill=(113,113,122,235))


def _engagement_cta_card(frame: Image.Image, cfg: dict, ov: dict, d: ImageDraw.ImageDraw,
                         f: dict, pal: dict) -> None:
    """Clean engagement/support CTA card (no mascot inside)."""
    ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 760)))
    tile, td = _mint_tile(cw, chh)
    local = float(ov.get("local", 0.0))
    ink = (24, 24, 27, 255)
    muted = (113, 113, 122, 255)
    line = (228, 228, 231, 255)
    orange = (234, 88, 12, 255)
    indigo = (79, 70, 229, 255)
    # visible card surface/border (studio_clay_white)
    td.rounded_rectangle([16, 16, cw-16, chh-16], radius=28, fill=(229,228,225,255), outline=(200,198,194,255), width=2)

    # profile header row
    ax, ay = 64, 56
    ar = 42  # radius => 84px
    # avatar circle with subtle gradient
    for i in range(ar, 0, -1):
        t = i / ar
        r = int(24 + (79-24) * (1-t) * 0.35)
        g = int(24 + (70-24) * (1-t) * 0.25)
        b = int(27 + (229-27) * (1-t) * 0.20)
        td.ellipse([ax-ar+i*0, ay-ar+i*0, ax+ar-i*0, ay+ar-i*0], fill=(r,g,b,255))
    td.ellipse([ax-ar, ay-ar, ax+ar, ay+ar], fill=(24,24,27,255), outline=(63,63,70,255), width=2)
    # crisp white vector </> glyph
    glyph_font = f.get("card_m") or f["body_m"]
    # draw </> as vector strokes (no text glyph ambiguity)
    td.line([(ax-16, ay), (ax-6, ay-12)], fill=(255,255,255,255), width=3)
    td.line([(ax-16, ay), (ax-6, ay+12)], fill=(255,255,255,255), width=3)
    td.line([(ax-2, ay+12), (ax+6, ay-12)], fill=(255,255,255,255), width=3)
    td.line([(ax+10, ay-12), (ax+20, ay)], fill=(255,255,255,255), width=3)
    td.line([(ax+10, ay+12), (ax+20, ay)], fill=(255,255,255,255), width=3)

    name_x = ax + ar + 24
    td.text((name_x, ay - 28), "carnoba dev", font=f.get("card_m") or f["title_m"], fill=ink)
    td.text((name_x, ay + 10), "@carnoba_dev", font=f.get("body_m") or f["mono_xs"], fill=muted)

    # bio
    bio_y = ay + ar + 40
    bio = str(ov.get("bio", "Honest AI & open-source finds, without the hype."))
    # wrap simple
    max_w = cw - 128
    words = bio.split()
    lines = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(test, font=f.get("body_m") or f["mono_xs"]) <= max_w:
            cur = test
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    for i, ln in enumerate(lines[:2]):
        td.text((64, bio_y + i*40), ln, font=f.get("body_m") or f["mono_xs"], fill=(63,63,70,255))

    # Save + Share mini-pills
    pill_y = bio_y + len(lines[:2])*40 + 36
    # timing: highlight when spoken
    save_on = local >= 0.1 and local < 1.6
    share_on = local >= 0.8 and local < 2.2
    def mini_pill(x, y, label, icon, active_col, active):
        font = f.get("body_m") or f["mono_xs"]
        tw = d.textlength(label, font=font)
        pw = int(tw + 72)
        ph = 52
        fill = (active_col[0], active_col[1], active_col[2], 28) if active else (255,255,255,255)
        border = active_col if active else (212,212,216,255)
        td.rounded_rectangle([x, y, x+pw, y+ph], radius=26, fill=fill, outline=border, width=2)
        ix = x + 20
        iy = y + ph//2
        if icon == "bookmark":
            # vector bookmark outline
            td.line([(ix, iy-12),(ix, iy+14),(ix+7, iy+8),(ix+14, iy+14),(ix+14, iy-12),(ix, iy-12)], fill=active_col if active else (82,82,91,255), width=2, joint="curve")
        else:
            # share/send arrow
            td.line([(ix, iy+8),(ix+18, iy-10)], fill=active_col if active else (82,82,91,255), width=2)
            td.line([(ix+8, iy-10),(ix+18, iy-10),(ix+18, iy)], fill=active_col if active else (82,82,91,255), width=2)
            td.line([(ix, iy+8),(ix+8, iy+2),(ix+18, iy-10)], fill=active_col if active else (82,82,91,255), width=2)
        td.text((x + 42, y + 12), label, font=font, fill=active_col if active else ink)
        return pw
    save_w = mini_pill(64, pill_y, "Save", "bookmark", indigo, save_on)
    mini_pill(64 + save_w + 18, pill_y, "Share", "share", orange, share_on)

    # CTA button
    btn_y = pill_y + 96
    btn_h = 72
    btn_w = max(320, cw - 128)
    btn_x = 64
    follow_at = float(ov.get("follow_at", 2.6))
    clicked = local >= follow_at
    press = max(0.0, 1.0 - abs(local - follow_at) / 0.18) if local > follow_at - 0.18 else 0.0
    btn_fill = (24,24,27,255) if not clicked else (39,39,42,255)
    td.rounded_rectangle([btn_x, btn_y, btn_x+btn_w, btn_y+btn_h], radius=20, fill=btn_fill, outline=(63,63,70,255), width=2)
    if not clicked:
        label = "Follow"
        fontb = f.get("card_m") or f["body_m"]
        tw = d.textlength(label, font=fontb)
        td.text((btn_x + (btn_w-tw)/2, btn_y + 18), label, font=fontb, fill=(255,255,255,255))
    else:
        label = "Following"
        fontb = f.get("card_m") or f["body_m"]
        tw = d.textlength(label, font=fontb)
        total = tw + 40
        sx = btn_x + (btn_w-total)/2
        td.text((sx, btn_y + 18), label, font=fontb, fill=(255,255,255,255))
        # crisp white vector polyline checkmark (generous padding)
        cxk = sx + tw + 22
        cyk = btn_y + 36
        td.line([(cxk-8, cyk), (cxk-2, cyk+8), (cxk+12, cyk-10)], fill=(255,255,255,255), width=3, joint="curve")

    # cursor: moves to button, clicks, then rests ~36px right of button, vertically centered, above footer
    # cursor positions
    start_cx, start_cy = btn_x + btn_w - 60, btn_y + btn_h + 50
    click_cx, click_cy = btn_x + btn_w*0.62, btn_y + btn_h*0.55
    rest_cx = btn_x + btn_w + 36
    rest_cy = btn_y + btn_h/2
    if local < follow_at - 0.5:
        p = min(1.0, max(0.0, local / max(0.1, follow_at-0.5)))
        cxp = start_cx + (click_cx-start_cx)*p
        cyp = start_cy + (click_cy-start_cy)*p
    elif local < follow_at + 0.25:
        # click/settle
        cxp, cyp = click_cx, click_cy + press*3
    else:
        # glide to rest
        p = min(1.0, max(0.0, (local - (follow_at+0.25)) / 0.35))
        cxp = click_cx + (rest_cx-click_cx)*p
        cyp = click_cy + (rest_cy-click_cy)*p
    # draw cursor (simple arrow pointer)
    cxp, cyp = int(cxp), int(cyp)
    cursor = [(cxp, cyp), (cxp, cyp+28), (cxp+8, cyp+22), (cxp+13, cyp+32), (cxp+18, cyp+30), (cxp+12, cyp+20), (cxp+22, cyp+20)]
    td.polygon(cursor, fill=(24,24,27,255), outline=(255,255,255,255))

    # footer
    footer = str(ov.get("footer", "Source: github.com/TiElixir/blender-anything (MIT)"))
    fy = btn_y + btn_h + 50  # >=50px gap
    # ensure inside card
    if fy > chh - 40:
        fy = chh - 40
    td.text((64, fy), footer, font=f.get("mono_xs") or f["body_m"], fill=(113,113,122,255))

    _finish(frame, tile, ox, oy, ov)


def draw_overlays(frame: Image.Image, cfg: dict, f: dict, t: float) -> None:
    w, h = frame.size
    x, y, tw, th = _terminal_rect(cfg)
    pal = palette(cfg)
    d = ImageDraw.Draw(frame)
    for ov in _badges(cfg, f, t):
        k = ov["kind"]
        if k == "screen_clip":
            _screen_clip(frame, cfg, ov, d, f, pal)
        elif k == "bom_xray_graph":
            _bom_xray_graph(frame, cfg, ov, d, f, pal)
        elif k == "connector_status_grid":
            _connector_status_grid(frame, cfg, ov, d, f, pal)
        elif k == "title_banner":
            _title_banner(frame, cfg, ov, d, f, pal)
        elif k == "chapter_pill":
            _chapter_pill(frame, cfg, ov, d, f, pal)
        elif k == "window_stack":
            _window_stack(frame, cfg, ov, d, f, pal)
        elif k == "stopwatch_ring":
            _stopwatch_ring(frame, cfg, ov, d, f, pal)
        elif k == "benchmark_pair":
            _benchmark_pair(frame, cfg, ov, d, f, pal)
        elif k == "calendar_30day_grid":
            _calendar_30day_grid(frame, cfg, ov, d, f, pal)
        elif k == "trash_bounce_card":
            _trash_bounce_card(frame, cfg, ov, d, f, pal)
        elif k == "keycap_trio":
            _keycap_trio(frame, cfg, ov, d, f, pal)
        elif k == "github_star_bar":
            _github_star_bar(frame, cfg, ov, d, f, pal)
        elif k == "metric_flash":
            _metric_flash(frame, cfg, ov, d, f, pal)
        elif k == "logo_burst":
            _logo_burst(frame, cfg, ov, d, f, pal)
        elif k == "app_usage_list":
            _app_usage_list(frame, cfg, ov, d, f, pal)
        elif k == "mini_graph_card":
            _mini_graph_card(frame, cfg, ov, d, f, pal)
        elif k == "spike_panel":
            _spike_panel(frame, cfg, ov, d, f, pal)
        elif k == "split_choice":
            _split_choice(frame, cfg, ov, d, f, pal)
        elif k == "footnote":
            _footnote(frame, cfg, ov, d, f, pal)
        elif k == "pipeline_4stage_flow":
            _pipeline_4stage_flow(frame, cfg, ov, d, f, pal)
        elif k == "four_source_ingestion_grid":
            _four_source_ingestion_grid(frame, cfg, ov, d, f, pal)
        elif k == "tft_quantile_fan_chart":
            _tft_quantile_fan_chart(frame, cfg, ov, d, f, pal)
        elif k == "dual_path_toggle_card":
            _dual_path_toggle_card(frame, cfg, ov, d, f, pal)
        elif k == "sentiment_gauge":
            _sentiment_gauge(frame, cfg, ov, d, f, pal)
        elif k == "risk_gauge":
            _risk_gauge(frame, cfg, ov, d, f, pal)
        elif k == "equity_drawdown_curve":
            _equity_drawdown_curve(frame, cfg, ov, d, f, pal)
        elif k == "architecture_swap_card":
            _architecture_swap_card(frame, cfg, ov, d, f, pal)
        elif k == "code_window_mockup":
            _code_window_mockup(frame, cfg, ov, d, f, pal)
        elif k == "stack_replace_rows":
            _stack_replace_rows(frame, cfg, ov, d, f, pal)
        elif k == "startup_race_bars":
            _startup_race_bars(frame, cfg, ov, d, f, pal)
        elif k == "memory_fill_compare":
            _memory_fill_compare(frame, cfg, ov, d, f, pal)
        elif k == "workspace_trio_card":
            _workspace_trio_card(frame, cfg, ov, d, f, pal)
        elif k == "os_platform_stack":
            _os_platform_stack(frame, cfg, ov, d, f, pal)
        elif k == "parity_progress_card":
            _parity_progress_card(frame, cfg, ov, d, f, pal)
        elif k == "decision_pair_cards":
            _decision_pair_cards(frame, cfg, ov, d, f, pal)
        elif k == "follow_cta_card":
            _follow_cta_card(frame, cfg, ov, d, f, pal)
        elif k == "tool_chaos_to_nexly_hook":
            _nexly_hook(frame, cfg, ov, d, f, pal)
        elif k == "architecture_flow_3col":
            _architecture_flow_3col(frame, cfg, ov, d, f, pal)
        elif k == "excel_automap_morph":
            _excel_automap_morph(frame, cfg, ov, d, f, pal)
        elif k == "auto_tag_visualizer":
            _auto_tag_visualizer(frame, cfg, ov, d, f, pal)
        elif k == "v1_v5_shuffle_and_catchall":
            _v1_v5_shuffle(frame, cfg, ov, d, f, pal)
        elif k == "smtp_multi_sender_ring":
            _smtp_multi_sender_ring(frame, cfg, ov, d, f, pal)
        elif k == "cloud_vs_local_ram_card":
            _cloud_vs_local_ram_card(frame, cfg, ov, d, f, pal)
        elif k == "nexly_closing_card":
            _nexly_closing_card(frame, cfg, ov, d, f, pal)
        elif k == "app_showcase":
            _app_showcase(frame, cfg, ov, d, f, pal)
        elif k in ("hero_gif_card", "freefall_hook_card"):
            _hero_gif_card(frame, cfg, ov, d, f, pal)
        elif k == "video_frame_card":
            _video_frame_card(frame, cfg, ov, d, f, pal)
        elif k == "stacked_hero_compare":
            _stacked_hero_compare(frame, cfg, ov, d, f, pal)
        elif k == "demo_stills_montage":
            _demo_stills_montage(frame, cfg, ov, d, f, pal)
        elif k == "trust_debate_card":
            _trust_debate_card(frame, cfg, ov, d, f, pal)
        elif k == "loop_question_card":
            _loop_question_card(frame, cfg, ov, d, f, pal)

        elif k == "editorial_watermarks":
            _editorial_watermarks(frame, cfg, ov, d, f, pal)
        elif k == "before_after_wipe_card":
            before_after_wipe_card(frame, cfg, ov, d, f, pal)
        elif k == "metric_compare_bars":
            metric_compare_bars(frame, cfg, ov, d, f, pal)
        elif k == "demo_flow_3step":
            _demo_flow_3step(frame, cfg, ov, d, f, pal)
        elif k == "demo_modes_rows":
            _demo_modes_rows(frame, cfg, ov, d, f, pal)
        elif k == "caveat_pill":
            _caveat_pill(frame, cfg, ov, d, f, pal)
        elif k == "corner_handle_tag":
            _corner_handle_tag(frame, cfg, ov, d, f, pal)
        elif k == "engagement_cta_card":
            _engagement_cta_card(frame, cfg, ov, d, f, pal)
        elif k == "check":
            mascot.draw_check_badge(frame, x + tw - 34, y + 150, ov["local"])
        elif k == "star":
            star_col = ov.get("color")
            mascot.draw_star_badge(frame, int(ov.get("x", w // 2)), int(ov.get("y", y + th // 2 - 30)),
                                   t, scale=float(ov.get("scale", 1.0)),
                                   color=pal[star_col] if star_col in pal else None)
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
            _glass_card(td, [16, 16, cw + 16, ch + 16], 24, border=pal["gold"] + (170,), th=pal)
            head_fill = (240, 238, 230, 255) if pal["light"] else (34, 40, 62, 255)
            td.rounded_rectangle([16, 16, cw + 16, 62], radius=24, fill=head_fill)
            td.rectangle([16, 40, cw + 16, 62], fill=head_fill)
            for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
                td.ellipse([36 + i * 22, 30, 46 + i * 22, 40], fill=col)
            td.text((110, 26), ov.get("title", "cutflow preview • split_top_card"),
                    font=f["mono_s"], fill=pal["card_text"])
            frames = _load_frames(str(ov["frames"])) if ov.get("frames") else []
            if frames:
                idx = int(min(len(frames) - 1, max(0, ov["local"] * float(ov.get("clip_fps", 30)))))
                im = frames[idx]
                mask = Image.new("L", im.size, 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1],
                                                      radius=14, fill=255)
                tile.paste(im, (46, 78), mask)
            td.line([(46, 430), (cw - 30, 430)], fill=pal["card_border"], width=1)
            td.text((46, 440), ov.get("label", "cinema_warm • 1 pass • -14.0 LUFS"),
                    font=f["mono_xs"], fill=pal["card_dim"])
            td.ellipse([cw - 56, 442, cw - 30, 468], fill=(46, 190, 110))
            td.line([cw - 50, 456, cw - 44, 462, cw - 34, 450], fill=(255, 255, 255), width=3,
                    joint="curve")
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (cx - cw // 2 - 20, cy - 20), tile)
        elif k == "punch_badge":
            p = _spring(min(1.0, ov["local"] / 0.4))
            label = ov.get("text", "108% PUNCH-IN")
            icon = str(ov.get("icon", ""))
            twd = d.textlength(label, font=f["mono_b"])
            iw = 40 if icon == "lock" else 0
            pw, ph = max(300, int(twd + 64 + iw)), 70
            px = int(1100 - (1100 - 640) * p)
            py = int(ov.get("y", 780))
            fill = pal.get(str(ov.get("color", "gold")), pal["gold"])
            d.rounded_rectangle([px, py, px + pw, py + ph], radius=35,
                                fill=fill + (240,), outline=(255, 255, 255, 180), width=2)
            tx = px + (pw - (twd + iw)) / 2
            if icon == "lock":
                _draw_lock_icon(d, int(tx), py + 23, 24, (24, 24, 30))
                tx += iw
            d.text((tx, py + 20), label, font=f["mono_b"], fill=(24, 24, 30))
            for i in range(3):
                lx = px - 16 - i * 18
                d.line([(lx, py + 20 + i * 14), (lx - 12, py + 20 + i * 14)],
                       fill=fill + (120 - i * 30,), width=3)
        elif k == "meta_pill":
            p = _spring(min(1.0, ov["local"] / 0.45))
            label = str(ov.get("text", "META PROOF • 100% Built by cutflow"))
            pw = int(d.textlength(label, font=f["mono_s"]) + 74)
            y0 = int(ov.get("y", 78)) - int((1 - p) * 36)
            x0 = (w - pw) // 2
            tile = Image.new("RGBA", (pw + 24, 80), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [12, 12, pw + 12, 66], 27, border=pal["cyan"] + (140,), th=pal)
            td.ellipse([30, 32, 44, 46], fill=pal["cyan"] + (255,))
            td.ellipse([46, 36, 56, 46], fill=pal["accent2"] + (255,))
            td.text((66, 30), label, font=f["mono_s"], fill=pal["card_text"])
            frame.paste(tile, (x0 - 12, y0 - 12), tile)
        elif k == "compare":
            cw, chh = int(ov.get("w", 780)), int(ov.get("h", 640))
            ox, oy = int(ov.get("x", 70)), int(ov.get("y", 300))
            alpha = _ease(min(1.0, ov["local"] / 0.4))
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (150,), th=pal)
            td.text((40, 30), str(ov.get("title", "BEFORE → AFTER")), font=f["card_s"],
                    fill=pal["card_text"])
            live = ov.get("live_text", "real moving footage • same window")
            td.text((cw - 24 - td.textlength(live, font=f["mono_xs"]), 38), live,
                    font=f["mono_xs"], fill=pal["card_dim"])
            gap = 18
            pw = (cw - 44 - gap) // 2
            ph = chh - 128
            idx = int(ov["local"] * float(ov.get("fps", 30)))
            _clip_panel(tile, ov.get("left", {}), idx, (28, 78, pw, ph), pal["card_dim"], f["mono_xs"])
            _clip_panel(tile, ov.get("right", {}), idx, (28 + pw + gap, 78, pw, ph),
                        pal["cyan"], f["mono_xs"])
            # animated wipe sheen across the split
            span = cw + 240
            sw = (ov["local"] * 260) % span - 120
            shine = Image.new("RGBA", tile.size, (0, 0, 0, 0))
            ImageDraw.Draw(shine).polygon(
                [(28 + sw, 78), (28 + sw + 90, 78), (28 + sw + 40, 78 + ph), (28 + sw - 50, 78 + ph)],
                fill=(255, 255, 255, 22))
            tile.alpha_composite(shine)
            # divider + progress
            mx = 28 + pw + gap // 2
            td.line([(mx, 78), (mx, 78 + ph)], fill=pal["card_text"] + (120,), width=2)
            td.rounded_rectangle([28, chh - 34, cw - 12, chh - 26], radius=4,
                                 fill=pal["card_border"] + (180,))
            fw = int((cw - 40) * min(1.0, ov["local"] / max(0.1, float(ov.get("dur", 1.0)))))
            td.rounded_rectangle([28, chh - 34, 28 + fw, chh - 26], radius=4, fill=pal["cyan"] + (230,))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "checklist":
            cw, chh = int(ov.get("w", 760)), int(ov.get("h", 420))
            ox, oy = int(ov.get("x", 70)), int(ov.get("y", 400))
            items = ov.get("items") or []
            times = ov.get("row_times") or []
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (130,), th=pal)
            td.rectangle([40, 36, 100, 40], fill=pal["gold"])
            td.text((40, 50), str(ov.get("header", "CUTFLOW CORE")), font=f["card_s"],
                    fill=pal["card_text"])
            active = sum(1 for rt in times if ov["local"] >= rt)
            badge = f"{active:02d}/{len(items):02d}"
            bw = td.textlength(badge, font=f["mono_b"]) + 28
            td.rounded_rectangle([cw - bw - 20, 40, cw - 20, 76], radius=14,
                                 fill=pal["gold"] + (235,))
            td.text((cw - bw - 6, 46), badge, font=f["mono_b"], fill=(255, 255, 255))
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
                        fill=(pal["gold"] + (255,)) if on else pal["card_dim"] + (255,))
                td.text((100, ry), str(item), font=f["card_s"],
                        fill=pal["card_text"] + (255,) if on else pal["card_dim"] + (210,))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "menu_card":
            cw = int(ov.get("w", 640))
            items = [str(it) for it in (ov.get("items") or [])]
            row_h = 74
            chh = 150 + row_h * max(1, len(items)) + 40
            ox, oy = int(ov.get("x", 70)), int(ov.get("y", 520))
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (150,), th=pal)
            td.rectangle([40, 36, 100, 40], fill=pal["gold"])
            td.text((40, 50), str(ov.get("header", "PICK A FIX")), font=f["card_s"],
                    fill=pal["card_text"])
            cycle = float(ov.get("cycle", 1.1))
            idx = int(ov["local"] / max(0.2, cycle)) % max(1, len(items))
            for i, item in enumerate(items):
                ry = 104 + i * row_h
                on = i == idx
                if on:
                    pulse = 0.5 + 0.5 * math.sin(ov["local"] * 9)
                    td.rounded_rectangle([30, ry - 6, cw - 14, ry + row_h - 16], radius=14,
                                         fill=pal["cyan"] + (int(70 + 30 * pulse),))
                    td.rectangle([30, ry - 6, 37, ry + row_h - 16], fill=pal["cyan"] + (255,))
                td.text((46, ry), f"{i + 1}.", font=f["mono_b"],
                        fill=(pal["gold"] + (255,)) if on else pal["card_dim"] + (255,))
                td.text((98, ry), item, font=f["card_s"],
                        fill=pal["cyan"] + (255,) if on else pal["card_dim"] + (210,))
                if on:
                    td.text((cw - 52, ry - 2), ">", font=f["mono_b"], fill=pal["gold"] + (255,))
            td.text((46, 108 + len(items) * row_h),
                    str(ov.get("hint", "UP/DOWN select   ENTER run   CTRL-C cancel")),
                    font=f["mono_xs"], fill=pal["card_dim"])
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
            _glass_card(td, [10, 10, cw + 10, chh + 10], 22, border=pal["card_border"] + (160,),
                        shadow=False, th=pal)
            td.text((30, 30), "CAPTION", font=f["mono_xs"], fill=pal["card_dim"])
            sample = "BOXLESS CAPTIONS"
            twd = td.textlength(sample, font=f["card_s"])
            if not active:
                td.text((200, 24), sample, font=f["card_s"], fill=pal["card_text"])
                td.line([(200, 62), (200 + twd, 62)], fill=pal["accent2"] + (220,), width=4)
                label = "tiktok_pop"
            else:
                td.rounded_rectangle([190, 20, 190 + twd + 36, 68], radius=24,
                                     fill=pal["caption_hi"] + (235,))
                td.text((208, 24), sample, font=f["card_s"], fill=(255, 255, 255))
                label = "active_pill"
            td.text((cw - 16 - td.textlength(label, font=f["mono_s"]), 34), label,
                    font=f["mono_s"], fill=pal["cyan"])
            if appear < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * appear)))
            frame.paste(tile, (ox - 10, oy - 10), tile)
        elif k == "qa_card":
            rows_cfg = ov.get("rows") or []
            cw, chh = 720, max(400, 120 + len(rows_cfg) * 88)
            ox, oy = int(ov.get("x", 60)), int(ov.get("y", 420))
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (140,), th=pal)
            td.text((40, 36), "POST-RENDER QA", font=f["card_s"], fill=pal["card_text"])
            td.rounded_rectangle([cw - 116, 30, cw - 10, 68], radius=16, fill=(46, 190, 110, 235))
            td.text((cw - 104, 36), "9/9", font=f["mono_b"], fill=(255, 255, 255))
            for i, row in enumerate(ov.get("rows") or []):
                at = float(row.get("at", i * 0.6))
                if ov["local"] < at:
                    continue
                pp = _spring(min(1.0, (ov["local"] - at) / 0.3))
                ry = 100 + i * 88
                td.rounded_rectangle([36, ry, cw - 20, ry + 70], radius=16,
                                     fill=(241, 239, 232, 255) if pal["light"] else (28, 34, 54, 230))
                td.text((56, ry + 18), str(row.get("text", "")), font=f["card_s"],
                        fill=pal["card_text"])
                r = 20 * pp
                if r > 1:
                    td.ellipse([cw - 90 - r, ry + 35 - r, cw - 90 + r, ry + 35 + r],
                               fill=(46, 190, 110))
                    td.line([cw - 100, ry + 35, cw - 93, ry + 42, cw - 79, ry + 27],
                            fill=(255, 255, 255), width=4, joint="curve")
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "kiosk_card":
            cw, chh = int(ov.get("w", 860)), 240
            ox = int(ov.get("x", 110))
            # the tile is pasted 4px above the card body: keep the card below the
            # terminal header AND the first command/output lines
            oy = int(ov.get("y", 160))
            if show_terminal(cfg):
                oy = max(oy, y + 105)
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (160,), th=pal)
            _awning(td, (40, 42, cw - 24, 96), pal)
            stage = str(ov.get("stage", "SITE 1 / 3"))
            pw = td.textlength(stage, font=f["mono_s"]) + 36
            td.rounded_rectangle([40, 116, 40 + pw, 158], radius=21, fill=pal["cyan"] + (235,))
            td.text((58, 123), stage, font=f["mono_s"], fill=(12, 18, 26))
            td.text((44, 182), str(ov.get("title", "1AI API Key")), font=f["card_m"],
                    fill=pal["card_text"])
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "stamped_window":
            cw, chh = int(ov.get("w", 860)), 380
            ox, oy = int(ov.get("x", 110)), int(ov.get("y", 420))
            models = [str(m) for m in (ov.get("models") or ["DeepSeek V4.1", "GLM 5.3"])]
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["gold"] + (170,), th=pal)
            td.rounded_rectangle([16, 16, cw + 16, 74], radius=26, fill=pal["term_head"] + (255,))
            td.rectangle([16, 46, cw + 16, 74], fill=pal["term_head"] + (255,))
            for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
                td.ellipse([38 + i * 24, 34, 54 + i * 24, 50], fill=col)
            td.text((130, 32), str(ov.get("header", "MODEL")), font=f["mono_s"],
                    fill=pal["term_text"])
            for j, name in enumerate(models[:3]):
                ry = 100 + j * 88
                td.rounded_rectangle([40, ry, cw - 24, ry + 72], radius=16,
                                     fill=pal["card_b"] + (255,), outline=pal["card_border"], width=2)
                td.text((62, ry + 10), name, font=f["card_m"], fill=pal["card_text"])
                td.text((62, ry + 46), "uncensored • daily free tier", font=f["mono_xs"],
                        fill=pal["card_dim"])
                td.ellipse([cw - 70, ry + 24, cw - 42, ry + 52], fill=pal["cyan"] + (255,))
                td.line([cw - 62, ry + 38, cw - 56, ry + 44, cw - 48, ry + 30],
                        fill=(12, 18, 26), width=3, joint="curve")
            p = _spring(min(1.0, max(0.0, ov["local"] - 0.4) / 0.4))
            if p > 0.05:
                _stamp(tile, td, str(ov.get("stamp", "UNCENSORED")), cw / 2 + 30, 210, -18,
                       pal["pink"], f["pill"], alpha=int(240 * p))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "coin_meter_race":
            cw, chh = int(ov.get("w", 860)), 430
            ox, oy = int(ov.get("x", 110)), int(ov.get("y", 820))
            values = [float(v) for v in (ov.get("values") or [3.0])]
            labels = [str(v) for v in (ov.get("labels") or ["1AI", "Inferway", "Malibu"])]
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (150,), th=pal)
            td.text((64, 24), str(ov.get("header", "FREE TOKENS / DAY")), font=f["card_m"],
                    fill=pal["card_text"])
            shown = sum(values) * _ease(min(1.0, ov["local"] / 1.4))
            label = f"{shown:,.1f}M"
            td.text((64, 70), label, font=f["card"], fill=pal["gold"])
            label_right = 64 + td.textlength(label, font=f["card"])
            coin_x = int(max(70, label_right + 22))   # coins never cover the numbers
            coins = min(40, int(round(shown * 9)))
            for i in range(coins):
                cy = 330 - i * 6
                td.ellipse([coin_x, cy, coin_x + 70, cy + 18], fill=pal["gold"] + (255,),
                           outline=(120, 80, 10, 255))
                td.ellipse([coin_x + 14, cy + 5, coin_x + 56, cy + 13], fill=(255, 226, 140, 255))
            bw, bx0 = 130, 360
            hmax = 220
            for j, val in enumerate(values[:3]):
                pj = _ease(min(1.0, max(0.0, ov["local"] - 0.25 - j * 0.2) / 1.0))
                hh = int(hmax * pj * val / max(values))
                x0 = bx0 + j * (bw + 34)
                col = (pal["cyan"], pal["gold"], pal["pink"])[j % 3]
                td.rectangle([x0, 330 - hh, x0 + bw, 330], fill=col + (240,))
                td.rectangle([x0, 330 - hh, x0 + bw, 330 - hh + 8], fill=(255, 255, 255, 120))
                td.text((x0 + 8, 338), f"{val:g}M", font=f["mono_b"], fill=pal["card_text"])
                td.text((x0 + 8, 296 - hh), labels[j][:9], font=f["mono_s"], fill=pal["card_dim"])
            td.line([(340, 330), (cw - 24, 330)], fill=pal["card_border"], width=2)
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "high_score_board":
            cw, chh = int(ov.get("w", 780)), 1000
            ox, oy = int(ov.get("x", 150)), int(ov.get("y", 220))
            rows = [str(r) for r in (ov.get("rows") or ["GPT-6 LUNA", "CLAUDE SONNET",
                                                        "CLAUDE HAIKU", "KIMI K3.1 PRO"])]
            row_times = [float(x) for x in (ov.get("row_times") or [0.2, 0.6, 1.0, 1.4])]
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["gold"] + (170,), th=pal)
            head = "HIGH SCORES"
            tw = td.textlength(head, font=f["pill"])
            td.text(((cw - tw) / 2, 34), head, font=f["pill"], fill=pal["card_text"])
            for i in range(3):
                td.rectangle([cw / 2 - 120 + i * 90, 96, cw / 2 - 60 + i * 90, 102], fill=pal["gold"])
            for j, name in enumerate(rows[:5]):
                rt = row_times[j] if j < len(row_times) else 0.2 + 0.4 * j
                on = ov["local"] >= rt
                pp = _spring(min(1.0, max(0.0, ov["local"] - rt) / 0.3)) if on else 0.0
                ry = 140 + j * 170
                td.rounded_rectangle([40, ry, cw - 24, ry + 140], radius=18,
                                     fill=(pal["card_b"] if not on else pal["cyan"]) + (255 if on else 180,),
                                     outline=pal["card_border"], width=2)
                td.text((62, ry + 22), f"#{j + 1}", font=f["mono_b"],
                        fill=pal["gold"] if on else pal["card_dim"])
                td.text((160, ry + 26), name, font=f["card_s"],
                        fill=pal["card_text"] if on else pal["card_dim"])
                sc = f"{int(99999 - j * 13579)}"
                td.text((cw - 40 - td.textlength(sc, font=f["mono_xs"]), ry + 30), sc,
                        font=f["mono_xs"], fill=pal["card_text"] if on else pal["card_dim"])
                if pp > 0.02:
                    td.rectangle([40, ry + 140 - 8, 40 + int((cw - 64) * min(1.0, pp)), ry + 140],
                                 fill=pal["pink"] + (int(255 * min(1.0, pp)),))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "vending_slots":
            cw, chh = int(ov.get("w", 860)), 560
            ox, oy = int(ov.get("x", 110)), int(ov.get("y", 480))
            slots = [str(x) for x in (ov.get("slots") or ["DeepSeek V4.1", "GLM 5.3",
                                                          "Qwen 3.8", "GLM 5.3 Flash"])]
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["pink"] + (170,), th=pal)
            td.text((40, 30), str(ov.get("header", "SPEND THEM ANY WAY")), font=f["card_m"],
                    fill=pal["card_text"])
            for j, name in enumerate(slots[:4]):
                sx = 40 + j * 200
                td.rounded_rectangle([sx, 92, sx + 180, 470], radius=16, fill=pal["card_b"] + (255,),
                                     outline=pal["card_border"], width=2)
                pp = _spring(min(1.0, max(0.0, ov["local"] - 0.3 - j * 0.25) / 0.45))
                iy = 96 + int(pp * 54)   # chips stay below the header bar
                td.rounded_rectangle([sx + 46, iy, sx + 134, iy + 86], radius=14,
                                     fill=pal["cyan"] + (255,))
                td.rectangle([sx + 60, iy + 20, sx + 120, iy + 62], fill=(12, 18, 26, 255))
                for q in range(4):
                    td.line([sx + 66 + q * 14, iy + 60, sx + 66 + q * 14, iy + 74],
                            fill=pal["cyan"] + (255,), width=3)
                td.rounded_rectangle([sx + 28, 420, sx + 152, 442], radius=10,
                                     fill=pal["term_bg"] + (255,))
                td.text((sx + 10, 450), name[:14], font=f["mono_xs"], fill=pal["card_dim"])
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "blind_pen_tracker":
            ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 820)))
            stage_name = str(ov.get("stage", "blind"))
            local = ov["local"]
            is_track = stage_name == "track"
            is_reveal = stage_name == "reveal"
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["cyan"] + (150,), th=pal)
            td.text((40, 24), str(ov.get("header", "CASE #1 \u2022 PEN RECONSTRUCTION")),
                    font=f["card_m"], fill=pal["card_text"])
            badge = "GPT-6.3 ASTRA"
            td.text((cw - 40 - td.textlength(badge, font=f["mono_s"]), 30), badge,
                    font=f["mono_s"], fill=pal["card_text"])
            reveal_text = str(ov.get("reveal_text", "Ai is scary"))
            video = str(ov.get("video") or "")
            has_video = bool(video) and Path(video).exists()
            lay = pen_layout(chh, is_track)
            view_w, view_h = cw - 140, lay["main_h"]
            clip: list = []
            if has_video and not is_reveal:
                clip = _video_frames(video, float(ov.get("clip_ss", 0.0)),
                                     float(ov.get("clip_dur", 10.0)),
                                     tuple(ov.get("clip_crop") or (0, 0, 1, 1)),
                                     (view_w, view_h), mode="contain")
            path_origin = (64, 214)
            strokes = _pen_path(reveal_text, f["card"], cw - 150, 130, origin=path_origin)
            total = sum(len(st) for st in strokes)
            write_p = _ease(min(1.0, max(0.0, local) / 2.8))
            drawn, n, lim = [], 0, write_p * total
            for st in strokes:
                take = []
                for pt in st:
                    if n >= lim:
                        break
                    take.append(pt)
                    n += 1
                if take:
                    drawn.append(take)
                if n >= lim:
                    break
            if not is_reveal:
                vx, vy = 62, lay["main_y"]
                td.rounded_rectangle([vx - 6, vy - 6, vx + view_w + 6, vy + view_h + 6], radius=12,
                                     fill=(22, 28, 32, 255), outline=pal["card_border"])
                if clip:
                    idx = int(max(0.0, local) * 8) % len(clip)
                    tile.paste(clip[idx], (vx, vy))
                else:
                    for st in drawn:
                        if len(st) > 1:
                            td.line(st, fill=(30, 38, 43, 255), width=6, joint="curve")
                if is_track:
                    for j in range(4):
                        fx = 44 + j * ((cw - 88) // 4)
                        fw2 = (cw - 88) // 4 - 12
                        fy = lay["thumb_y"]
                        td.rounded_rectangle([fx, fy, fx + fw2, fy + lay["thumb_h"]], radius=10,
                                             fill=(24, 30, 34, 255), outline=pal["card_border"])
                        if clip:
                            ti = int(len(clip) * (0.15 + 0.22 * j)) % len(clip)
                            th2 = clip[ti]
                            cw2 = max(1, int(th2.height * fw2 / lay["thumb_h"]))
                            left2 = max(0, (th2.width - cw2) // 2)
                            tile.paste(th2.crop((left2, 0, left2 + cw2, th2.height))
                                       .resize((fw2, lay["thumb_h"]), Image.LANCZOS), (fx, fy))
                    hx = vx + int(view_w * (0.35 + 0.10 * math.sin(local * 1.6)))
                    hy = vy + int(view_h * (0.32 + 0.08 * math.cos(local * 1.9)))
                    for a0, b0 in (((hx - 34, hy), (hx - 8, hy)), ((hx + 8, hy), (hx + 34, hy)),
                                   ((hx, hy - 34), (hx, hy - 8)), ((hx, hy + 8), (hx, hy + 34))):
                        td.line([a0, b0], fill=pal["pink"] + (255,), width=3)
                    td.ellipse([hx - 5, hy - 5, hx + 5, hy + 5], fill=pal["pink"] + (255,))
                    for di in range(0, 90, 14):
                        td.line([(hx, hy + 40 + di), (hx - 6, hy + 48 + di)],
                                fill=pal["gold"] + (200,), width=2)
                    coord = f"({int(max(60, 195 - local * 22))}, {int(375 + local * 12)})"
                    strip_y = chh - 46
                    meta = "IMG_0288.MOV \u2022 6m 26s"
                    td.text((40, strip_y), meta, font=f["mono_s"], fill=pal["card_dim"])
                    td.text((cw - 40 - td.textlength(coord, font=f["mono_b"]), strip_y - 4), coord,
                            font=f["mono_b"], fill=(255, 138, 128))
                # compact privacy strip: bottom 22% of the viewport only
                py0, py1 = lay["pane_y0"], vy + view_h
                region = tile.crop((vx, py0, vx + view_w, py1)).filter(ImageFilter.GaussianBlur(10))
                shade = Image.new("RGBA", region.size, (24, 30, 34, 170))
                region = Image.alpha_composite(region, shade)
                mask = Image.new("L", region.size, 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, region.width - 1, region.height - 1],
                                                      radius=12, fill=255)
                tile.paste(region, (vx, py0), mask)
                pill = "TIP & PAPER HIDDEN"
                pw = td.textlength(pill, font=f["mono_s"]) + 34
                cxp = cw / 2 - pw / 2
                td.rounded_rectangle([cxp, py0 + 10, cxp + pw, py0 + 48], radius=19,
                                     fill=pal["pink"] + (210,))
                td.text((cxp + 17, py0 + 15), pill, font=f["mono_s"], fill=(20, 24, 28))
            else:
                ty = 240
                td.text((62, ty - 34), "ASTRA RECONSTRUCTION", font=f["mono_xs"],
                        fill=pal["card_dim"])
                td.rounded_rectangle([56, ty, cw - 40, ty + 148], radius=8,
                                     fill=(250, 248, 242, 255), outline=pal["card_border"])
                for gx in range(70, cw - 52, 34):
                    td.line([(gx, ty + 8), (gx, ty + 140)], fill=(214, 224, 226, 255), width=1)
                for gy in range(ty + 12, ty + 140, 28):
                    td.line([(66, gy), (cw - 52, gy)], fill=(214, 224, 226, 255), width=1)
                write = _ease(min(1.0, max(0.0, local) / 1.6))
                _rainbow_text(tile, f["card"], reveal_text, write, (86, ty + 30))
                by = 420
                td.text((62, by - 34), "REAL PAPER \u2022 RECOVERED", font=f["mono_xs"],
                        fill=pal["card_dim"])
                td.rounded_rectangle([56, by, cw - 40, by + 148], radius=8,
                                     fill=(238, 234, 224, 255), outline=pal["card_border"])
                if has_video:
                    bot_rect = tuple(ov.get("panel_bottom") or (0.07, 0.625, 0.89, 0.775))
                    bot_img = _video_frames(video, float(ov.get("paper_ss", 51.0)), 0.2, bot_rect,
                                            (cw - 140, 140), fps=2)
                    if bot_img:
                        tile.paste(bot_img[0], (62, by + 4))
                p = _spring(min(1.0, max(0.0, local - 1.2) / 0.5))
                if p > 0.02:
                    _stamp(tile, td, "MATCHED", cw - 152, chh - 74, -12, (52, 128, 96),
                           f["pill"], alpha=int(235 * p))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "shredder_rebuild":
            ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 560)))
            local = ov["local"]
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["gold"] + (150,), th=pal)
            td.text((40, 22), "CASE #2 \u2022 SHREDDED PAPER", font=f["card_m"],
                    fill=pal["card_text"])
            td.text((40, chh - 38), "ILLUSTRATIVE DEMO \u2022 CASE #2", font=f["mono_xs"],
                    fill=pal["card_dim"])
            doc_w, doc_h = 440, 280
            doc_x, doc_y = (cw - doc_w) // 2, 110
            doc = Image.new("RGBA", (doc_w, doc_h), (0, 0, 0, 0))
            dd = ImageDraw.Draw(doc)
            dd.rectangle([0, 0, doc_w - 1, doc_h - 1], fill=(238, 234, 224, 255),
                         outline=(150, 144, 128, 255))
            dd.text((14, 8), "CONFIDENTIAL", font=f["card_s"], fill=(140, 50, 55))
            dd.text((14, 42), "BANK ACCT \u2022\u2022\u2022\u2022\u2022\u2022", font=f["mono_s"], fill=(30, 38, 43))
            dd.text((14, 68), "SECRET MEMO", font=f["mono_s"], fill=(30, 38, 43))
            for i in range(5):
                dd.rectangle([14, 104 + i * 28, doc_w - 30 - i * 18, 112 + i * 28],
                             fill=(96, 102, 110, 255))
            cols, rows = 16, 5
            pw, ph = doc_w / cols, doc_h / rows
            rng = np.random.default_rng(7)
            n = cols * rows
            scatter = [(float(rng.uniform(-80, 80)), float(rng.uniform(10, 120)),
                        float(rng.uniform(-42, 42))) for _ in range(n)]
            jitter = [int(rng.integers(0, 4)) for _ in range(n * 8)]
            for j in range(rows):
                for i in range(cols):
                    idx = j * cols + i
                    piece = doc.crop((int(i * pw), int(j * ph), int((i + 1) * pw), int((j + 1) * ph)))
                    mask = Image.new("L", piece.size, 255)
                    md = ImageDraw.Draw(mask)
                    for yy in range(0, piece.height, 5):
                        no = jitter[(idx * 8 + yy // 5) % len(jitter)]
                        md.rectangle([0, yy, no, yy + 4], fill=0)
                        md.rectangle([piece.width - 1 - no, yy, piece.width - 1, yy + 4], fill=0)
                    app = _spring(min(1.0, max(0.0, local - 0.9 - idx * 0.004) / 0.30))
                    back = _spring(min(1.0, max(0.0, local - 3.6 - idx * 0.012) / 0.35))
                    mix = app * (1.0 - back)
                    px = doc_x + i * pw + scatter[idx][0] * mix
                    py = doc_y + j * ph + scatter[idx][1] * mix
                    ang = scatter[idx][2] * mix
                    if abs(ang) > 2:
                        piece = piece.rotate(ang, expand=True, resample=Image.BICUBIC)
                        mask = mask.rotate(ang, expand=True, resample=Image.BICUBIC)
                    if mix > 0.05:
                        sh = Image.new("RGBA", (piece.width + 6, piece.height + 6), (0, 0, 0, 0))
                        sh.paste(piece, (3, 3), mask)
                        tile.paste(sh, (int(px), int(py)), sh.point(lambda v: int(v * 0.35)))
                    tile.paste(piece, (int(px), int(py)), mask)
            # shredder teeth over the document top
            td.rectangle([doc_x - 12, doc_y - 26, doc_x + doc_w + 12, doc_y - 4], fill=(28, 34, 38, 255))
            for i in range(0, doc_w + 24, 16):
                td.polygon([(doc_x - 12 + i, doc_y - 4), (doc_x + 4 + i, doc_y - 4),
                            (doc_x - 4 + i, doc_y + 8)], fill=(64, 74, 80, 255))
            # scan beam + torn-edge match vectors
            if 1.8 <= local <= 3.6:
                sp = (local - 1.8) / 1.8
                sx = doc_x - 40 + sp * (doc_w + 80)
                td.line([(sx, doc_y - 16), (sx, doc_y + doc_h + 40)], fill=pal["cyan"] + (220,), width=3)
                matched = int(12 + sp * 52)
                td.text((cw - 40 - td.textlength(f"edges matched: {matched}", font=f["mono_s"]), 214),
                        f"edges matched: {matched}", font=f["mono_s"], fill=pal["cyan"])
                mrng = np.random.default_rng(3)
                for i in range(14):
                    ex = doc_x + float(mrng.uniform(20, doc_w - 20))
                    ey = doc_y + float(mrng.uniform(0, doc_h))
                    if abs(ex - sx) < 120:
                        td.line([(ex - 12, ey), (ex + 12, ey + 8)], fill=pal["gold"] + (200,), width=2)
            if local > 5.2:
                p = _spring(min(1.0, (local - 5.2) / 0.45))
                _stamp(tile, td, "RECONSTRUCTED", cw - 244, chh - 74, -16, pal["pink"], f["pill"],
                       alpha=int(240 * p))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "security_threat_board":
            ox, oy, cw, chh = card_box(cfg, ov, int(ov.get("h", 620)))
            rows = ov.get("rows") or [["Cropped camera frame", "DECODED"],
                                      ["Office paper shredder", "REVERSIBLE"],
                                      ["Phone filming from 6 ft", "EXPOSED"]]
            row_times = [float(x) for x in (ov.get("row_times") or [0.4, 1.2, 2.0])]
            local = ov["local"]
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["pink"] + (160,), th=pal)
            td.text((40, 26), "SECURITY RISK IMPACT", font=f["card_m"], fill=pal["card_text"])
            for j, row in enumerate(rows[:4]):
                label, verdict = str(row[0]), str(row[1])
                rt = row_times[j] if j < len(row_times) else 0.4 + 0.6 * j
                on = local >= rt
                pp = _spring(min(1.0, max(0.0, local - rt) / 0.35)) if on else 0.0
                ry = 96 + j * 116
                td.rounded_rectangle([40, ry, cw - 24, ry + 96], radius=16,
                                     fill=pal["card_b"] + (255,), outline=pal["card_border"], width=2)
                td.text((60, ry + 10), label, font=f["card_s"], fill=pal["card_text"])
                chip = verdict if on else "SAFE?"
                col = pal["pink"] if on else pal["gold"]
                pw = td.textlength(chip, font=f["mono_s"]) + 30
                td.rounded_rectangle([cw - 30 - pw, ry + 30, cw - 30, ry + 68], radius=19,
                                     fill=col + (255,))
                td.text((cw - 30 - pw + 15, ry + 34), chip, font=f["mono_s"], fill=(16, 18, 24))
                if 0 < pp < 1:
                    td.rectangle([40, ry, cw - 24, ry + 96], fill=(255, 255, 255, int(110 * (1 - pp))))
            my = 96 + len(rows[:4]) * 116 + 20
            val = _ease(min(1.0, local / 3.0))
            td.rounded_rectangle([40, my, cw - 24, my + 42], radius=21, fill=(20, 24, 30, 255))
            fw = int((cw - 64) * val)
            for kk in range(max(0, fw)):
                fr = kk / max(1, cw - 64)
                col = _mix(pal["cyan"], pal["pink"], min(1.0, fr * 1.3))
                td.line([(40 + kk, my + 4), (40 + kk, my + 38)], fill=col + (255,))
            td.text((54, my + 10), "OLD AI", font=f["mono_xs"], fill=(10, 12, 16))
            lab = "GPT-6.3 ASTRA"
            td.text((cw - 52 - td.textlength(lab, font=f["mono_xs"]), my + 10), lab,
                    font=f["mono_xs"], fill=(10, 12, 16))
            if val > 0.9:
                pulse = 0.5 + 0.5 * math.sin(local * 8.0)
                crit = "CRITICAL"
                td.text(((cw - td.textlength(crit, font=f["pill"])) / 2, my + 58), crit,
                        font=f["pill"], fill=pal["pink"] + (int(150 + 100 * pulse),))
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (ox - 20, oy - 20), tile)
        elif k == "github_card":
            cw, chh = 700, 380
            ox, oy = int(ov.get("x", 80)), int(ov.get("y", 430))
            alpha = _overlay_alpha(ov)
            tile = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            _glass_card(td, [16, 16, cw + 16, chh + 16], 26, border=pal["pink"] + (150,), th=pal)
            td.text((40, 34), "GITHUB", font=f["mono_s"], fill=pal["cyan"])
            td.text((40, 78), "github.com/", font=f["card_s"], fill=pal["card_dim"])
            td.text((40, 112), "carnoba/cutflow", font=f["card"], fill=pal["card_text"])
            px = 40
            for pl in (ov.get("pills") or ["MIT", "v2.5.0", "CLI + MCP"]):
                pw = td.textlength(pl, font=f["mono_s"]) + 30
                td.rounded_rectangle([px, 212, px + pw, 252], radius=20,
                                     fill=(241, 239, 232) if pal["light"] else (38, 44, 70),
                                     outline=pal["card_border"])
                td.text((px + 15, 218), pl, font=f["mono_s"], fill=pal["card_text"])
                px += pw + 12
            td.text((40, 292), "Open source • free forever", font=f["mono_s"], fill=pal["card_dim"])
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


def _pauses_for_scene(voice: dict | None, idx: int) -> list[tuple[float, float]]:
    """Absolute protected-pause ranges for one beat (keeps caption bursts from merging)."""
    if not voice or idx >= len(voice.get("beats", [])):
        return []
    b = voice["beats"][idx]
    st = float(b.get("start", 0))
    return [(st + float(a), st + float(z)) for a, z in (b.get("protected") or [])]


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


def use_kinetic(cfg: dict, voice: dict | None) -> bool:
    """Word-burst captions own the caption layer whenever word timings exist."""
    return bool(voice and cfg.get("kinetic_captions", True))


def _lower_third(frame: Image.Image, f: dict, words: list[tuple[str, float]],
                 t: float, y: int) -> bool:
    """Calm single-line presentation subtitle with a soft fade; False when nothing is due."""
    from cutflow.explainer import kinetic_captions as kc
    toks = kc.merge_tokens(words)
    if not toks:
        return False
    lines: list[list[tuple[str, float]]] = []
    cur: list[tuple[str, float]] = []
    for word, start in toks:
        if cur and (cur[-1][0][-1:] in ".?!" or len(cur) >= 8
                    or sum(len(x) + 1 for x in cur) + len(word) > 64
                    or start - cur[-1][1] > 0.9):
            lines.append(cur)
            cur = []
        cur.append((word, start))
    if cur:
        lines.append(cur)
    active = lines[0]
    for ln in lines:
        if t >= ln[0][1] - 1e-6:
            active = ln
    p = _ease(min(1.0, max(0.0, (t - active[0][1]) / 0.20)))
    if p <= 0.01:
        return True
    text = " ".join(w for w, _ in active)
    font = f.get("subtitle") or f["caption"]
    w = frame.size[0]
    tw = ImageDraw.Draw(frame).textlength(text, font=font)
    tile = Image.new("RGBA", (w, 90), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    x, yy = (w - tw) / 2, 14 + int((1 - p) * 10)
    td.rounded_rectangle([x - 26, yy - 8, x + tw + 26, yy + 54], radius=16,
                         fill=(10, 14, 20, int(170 * p)))
    td.text((x + 1, yy + 1), text, font=font, fill=(0, 0, 0, int(160 * p)))
    td.text((x, yy), text, font=font, fill=(232, 230, 223, int(255 * p)))
    frame.paste(tile, (0, int(y) - 14), tile)
    return True


def draw_captions(frame: Image.Image, cfg: dict, f: dict, t: float, voice: dict | None) -> None:
    scenes = cfg.get("scenes", [])
    idx = 0
    for i, sc in enumerate(scenes):
        if t >= float(sc.get("start", 0)) - 1e-6:
            idx = i
    sc = scenes[idx]
    lines, appear = caption_at(sc, t - float(sc.get("start", 0)))
    if str(cfg.get("caption_style", "")) == "lower_third":
        if _lower_third(frame, f, _words_for_scene(cfg, voice, idx), t,
                        int(sc.get("caption_y", cfg.get("caption_y", 990)))):
            return
    style = str(cfg.get("caption_style", ""))
    if style in ("editorial", "editorial_karaoke"):
        from cutflow.explainer import kinetic_captions as kc
        words = _words_for_scene(cfg, voice, idx)
        if words or sc.get("headline"):
            y = int(sc.get("caption_y", cfg.get("caption_y", 160)))
            if sc.get("headline"):
                kc.draw_headline(frame, f, sc["headline"], t, y, colors=theme(cfg),
                                 since=float(sc.get("start", 0)))
            else:
                kc.draw_editorial(frame, f, words, t, y,
                                  accents=sc.get("accent_words") or [], colors=theme(cfg),
                                  upper=bool(sc.get("headline_upper", False)),
                                  rust=sc.get("accent_rust") or [])
            if style == "editorial_karaoke":
                kc.draw_karaoke_pill(frame, f, words, t, int(sc.get("pill_y", 1665)),
                                     colors=theme(cfg))
            return
    if use_kinetic(cfg, voice):
        # mutually exclusive: word-burst mode fully replaces the static beat caption
        from cutflow.explainer import kinetic_captions as kc
        kc.draw(frame, f, _words_for_scene(cfg, voice, idx), t, int(sc.get("caption_y", 1475)),
                pauses=_pauses_for_scene(voice, idx),
                mask=bool(cfg.get("mask_profanity", False)))
        return
    if not lines:
        return
    w = frame.size[0]
    th = theme(cfg)
    words = _words_for_scene(cfg, voice, idx)
    base_y = int(sc.get("caption_y", 1475))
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
            cname = str(color).lower()
            if cname in ("pink", "hi", "blue"):
                col = th["caption_hi"]
            elif cname in ("orange", "coral", "gold"):
                col = th["accent2"]
            elif cname == "cyan":
                col = th["cyan"]
            else:
                col = th["ink"]
            hot = cname != "white"
            pulse = 0.0
            if hot:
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


def _trim_edges(audio: np.ndarray, sr: int = SR, thresh_db: float = -42.0,
                pad: float = 0.025) -> tuple[np.ndarray, float]:
    """Strip TTS lead/tail silence, keep a 25ms micro-pad; returns (audio, lead_seconds)."""
    mono = audio.mean(axis=1) if audio.ndim > 1 else audio
    hop = max(1, int(sr * 0.005))
    n = len(mono) // hop
    if n == 0:
        return audio, 0.0
    rms = np.sqrt(np.mean(mono[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    active = np.where(rms > 10 ** (thresh_db / 20.0))[0]
    if not len(active):
        return audio, 0.0
    a = max(0, int(active[0] * hop - pad * sr))
    z = min(len(mono), int((active[-1] + 1) * hop + pad * sr))
    return audio[a:z], a / sr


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
    return out


def _place(track: np.ndarray, clip: np.ndarray, at: float, sr: int = SR) -> None:
    s = int(round(at * sr))
    if s >= len(track) or len(clip) == 0:
        return
    e = min(len(track), s + len(clip))
    track[s:e] += clip[: e - s]


PROFANITY = {"fucking", "fuck", "fucked", "fucker", "fucks", "motherfucker",
             "shit", "shitty", "dumbass", "bitch", "asshole"}


def spoken_profanity(cfg: dict) -> list[tuple[float, float]]:
    """Absolute (start, end) windows of spoken profanity from the word timings."""
    starts = (cfg.get("voice") or {}).get("beat_starts", [])
    out = []
    for i, b in enumerate(load_voice_meta(cfg)):
        if i >= len(starts):
            break
        st = float(starts[i])
        for wd in b.get("words", []):
            core = re.sub(r"[^a-z]", "", str(wd.get("word", "")).lower())
            if core in PROFANITY:
                a = st + float(wd["start"])
                out.append((a, a + float(wd["dur"])))
    return out


def partial_onset_window(start: float, end: float, onset: float = 0.065, tail: float = 0.035,
                         min_frac: float = 0.80) -> tuple[float, float]:
    """Vowel-core window for comedy bleeps: consonant onset and tail stay audible.

    Keeps the first ``onset`` and final ``tail`` seconds at natural volume and
    covers the middle at least ``min_frac`` of the word (clamped for short words;
    the spec's floor is 55%, 80% keeps short profanities from being reconstructable).
    """
    dur = max(0.0, end - start)
    c0, c1 = start + onset, end - tail
    min_span = dur * min_frac
    if c1 - c0 < min_span:
        mid = (start + end) / 2
        c0, c1 = mid - min_span / 2, mid + min_span / 2
    return max(start, c0), min(end, c1)


def _duck(track: np.ndarray, a: float, b: float, db: float = -32.0, sr: int = SR,
          fade: float = 0.012) -> None:
    """Duck ``track`` over [a, b] with a click-free 12ms fade."""
    if not len(track):
        return
    i0, i1 = max(0, int(a * sr)), min(len(track), int(b * sr))
    if i1 <= i0:
        return
    gain = 10 ** (db / 20.0)
    env = np.full(i1 - i0, gain, dtype=np.float32)
    fd = min(max(1, int(fade * sr)), (i1 - i0) // 2)
    if fd > 0:
        env[:fd] = np.linspace(1.0, gain, fd, dtype=np.float32)
        env[-fd:] = np.linspace(gain, 1.0, fd, dtype=np.float32)
    track[i0:i1] *= env[:, None] if track.ndim > 1 else env


def load_voice_meta(cfg: dict) -> list[dict]:
    vdir = Path((cfg.get("voice") or {}).get("dir", ""))
    p = vdir / "voice_meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


# ---------------------------------------------------------------- TTS
OPENAI_TTS_MODEL = "gpt-4o-mini-tts"
OPENAI_TTS_VOICE = "ash"
OPENAI_TTS_INSTRUCTIONS = ("Speak like an energetic, hilarious tech creator reacting to a funny "
                           "terminal command - lively excitement, comedic timing, crisp articulation.")
DEFAULT_TTS_VOICE = "en-US-GuyNeural"
DEFAULT_TTS_FALLBACKS = ("en-US-DavisNeural",)


def beat_voice_text(scene: dict) -> str:
    """Spoken line for a beat: `tts_text` (phonetic/comedic) wins over the on-screen text."""
    return str(scene.get("tts_text") or scene.get("text") or "").strip()


def tts_settings(cfg: dict) -> dict:
    v = cfg.get("voice") or {}
    return {
        "provider": str(v.get("tts_provider", "auto")).lower(),
        "voice": str(v.get("tts_voice") or DEFAULT_TTS_VOICE),
        "fallbacks": [str(x) for x in (v.get("tts_fallback_voices") or DEFAULT_TTS_FALLBACKS)],
        "rate": str(v.get("tts_rate", "+13%")),
        "pitch": str(v.get("tts_pitch", "+13Hz")),
        "instructions": v.get("tts_instructions"),
    }


def resolve_tts_provider(cfg: dict) -> str:
    """auto -> openai when OPENAI_API_KEY + the openai package are available, else edge."""
    want = tts_settings(cfg)["provider"]
    if want in ("auto", "openai") and os.environ.get("OPENAI_API_KEY"):
        try:
            import openai  # noqa: F401
            return "openai"
        except Exception:
            if want == "openai":
                raise SystemExit("tts_provider=openai needs `pip install openai`")
    return "edge"


async def _edge_beat(text: str, voice: str, rate: str, pitch: str, out: Path) -> list[dict]:
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    words: list[dict] = []
    with open(out, "wb") as fh:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                fh.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"word": chunk["text"], "start": chunk["offset"] / 1e7,
                              "dur": chunk["duration"] / 1e7})
    return words


async def _edge_beat_retry(text: str, voice: str, rate: str, pitch: str, out: Path,
                           attempts: int = 4) -> list[dict]:
    import asyncio
    for attempt in range(attempts):
        try:
            return await _edge_beat(text, voice, rate, pitch, out)
        except Exception:
            if attempt == attempts - 1:
                raise
            await asyncio.sleep(3 + 2 * attempt)


def _openai_beat(text: str, out: Path, instructions: str | None = None) -> None:
    from openai import OpenAI
    client = OpenAI()
    with client.audio.speech.with_streaming_response.create(
            model=OPENAI_TTS_MODEL, voice=OPENAI_TTS_VOICE, input=text,
            instructions=instructions or OPENAI_TTS_INSTRUCTIONS) as resp:
        resp.stream_to_file(out)


def _estimate_words(text: str, duration: float) -> list[dict]:
    # shortcut: OpenAI TTS returns no word boundaries - spread words by length.
    # Upgrade to forced alignment if exact karaoke timing is needed.
    toks = text.split()
    weights = [max(1, len(re.sub(r"[^A-Za-z0-9]", "", w))) for w in toks]
    total = sum(weights) or 1
    words, t = [], 0.05
    for tok, wt in zip(toks, weights):
        d = max(0.05, (duration - 0.1) * wt / total)
        words.append({"word": tok, "start": round(t, 4), "dur": round(d, 4)})
        t += d
    return words


_PAUSE = re.compile(r"\[pause:\s*([0-9.]+)\s*s?\]", re.I)


def split_pauses(text: str) -> list[tuple[str, float]]:
    """Split 'a [pause: 0.6s] b' into [('a', 0.6), ('b', 0.0)] - tags never reach TTS."""
    out, last = [], 0
    for m in _PAUSE.finditer(text):
        chunk = text[last:m.start()].strip()
        if chunk:
            out.append((chunk, float(m.group(1))))
        last = m.end()
    tail = text[last:].strip()
    if tail:
        out.append((tail, 0.0))
    return out or [(text, 0.0)]


def _speak(text: str, audio: Path, st: dict, provider: str) -> list[dict]:
    import asyncio
    if provider == "openai":
        _openai_beat(text, audio, st.get("instructions"))
        return _estimate_words(text, len(_decode(audio)) / SR)
    voices = [st["voice"]] + [v for v in st["fallbacks"] if v != st["voice"]]
    for vi, voice in enumerate(voices):
        try:
            return asyncio.run(_edge_beat_retry(text, voice, st["rate"], st["pitch"], audio))
        except Exception as exc:
            print(f"tts: {voice} failed ({type(exc).__name__})")
            if vi == len(voices) - 1:
                raise
    return []


def synthesize_voice(cfg: dict, out_dir: Path) -> list[dict]:
    """Synthesize each beat's spoken line (tts_text if set) and write voice_meta.json.

    Explicit ``[pause: Xs]`` tags are never spoken: the beat is synthesized in
    chunks and exact silence is inserted between them (recorded in ``protected``
    so the silence trimmer leaves intentional comedic pauses alone).
    """
    vdir = Path(out_dir)
    ensure_dir(vdir)
    st = tts_settings(cfg)
    provider = resolve_tts_provider(cfg)
    meta = []
    for i, sc in enumerate(cfg.get("scenes", [])):
        text = beat_voice_text(sc)
        if not text:
            continue
        chunks = split_pauses(text)
        audio = vdir / f"voice_{i}.mp3"
        protected: list[tuple[float, float]] = []
        if len(chunks) == 1:
            words = _speak(chunks[0][0], audio, st, provider)
        else:
            pieces, words, cursor = [], [], 0.0
            for ci, (chunk, pause) in enumerate(chunks):
                part = vdir / f"voice_{i}_{ci}.mp3"
                cw = _speak(chunk, part, st, provider)
                part_audio = _decode(part)
                if bool((cfg.get("voice") or {}).get("chunk_trim")):
                    vcfg = cfg.get("voice") or {}
                    part_audio, lead = _trim_edges(
                        part_audio, sr=SR, thresh_db=float(vcfg.get("chunk_trim_db", -42.0)),
                        pad=float(vcfg.get("chunk_trim_pad", 0.025)))
                    cw = [{**wd, "start": round(max(0.0, float(wd["start"]) - lead), 4)}
                          for wd in cw]
                pieces.append(part_audio)
                words += [{**wd, "start": round(float(wd["start"]) + cursor, 4)} for wd in cw]
                cursor += len(part_audio) / SR
                part.unlink(missing_ok=True)
                if pause > 0:
                    pieces.append(np.zeros((int(pause * SR), 2), dtype=np.float32))
                    protected.append((round(cursor + 0.02, 4), round(cursor + pause - 0.02, 4)))
                    cursor += pause
            audio = vdir / f"voice_{i}.wav"
            _write_wav(audio, np.concatenate(pieces))
        meta.append({"i": i, "text": text, "mp3": str(audio), "words": words,
                     "protected": protected})
    (vdir / "voice_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def _quiet_runs(mono: np.ndarray, sr: int, thresh: float = 0.005,
                hop_ms: int = 10) -> list[tuple[int, int]]:
    """Sample ranges quieter than ``thresh`` (~-46 dB, matches the QA silence floor)."""
    hop = max(1, int(sr * hop_ms / 1000))
    n = len(mono) // hop
    if n == 0:
        return []
    rms = np.sqrt(np.mean(mono[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    quiet = rms < thresh
    runs, i = [], 0
    while i < n:
        if not quiet[i]:
            i += 1
            continue
        j = i
        while j < n and quiet[j]:
            j += 1
        runs.append((i * hop, j * hop))
        i = j
    return runs


def _silence_cuts(audio: np.ndarray, sr: int, max_gap: float, keep: float,
                  thresh: float = 0.005,
                  protected: list[tuple[float, float]] | None = None,
                  tail_floor: float | None = None) -> list[tuple[int, int]]:
    """Sample ranges of quiet runs longer than ``max_gap`` (keeps ``keep`` around speech).

    ``protected`` ranges (explicit comedic pauses) are carved out of the cut, so the
    intentional silence survives even when a quiet run spans across it. The trailing
    run is cut only after ``tail_floor`` (last word end + decay buffer), never into
    the final word, and leaves 0.0s of dead silence for a seamless loop.
    """
    mono = audio.mean(axis=1) if audio.ndim > 1 else audio
    prot = [(int(p0 * sr), int(p1 * sr)) for p0, p1 in (protected or [])]
    cuts = []
    for a, b in _quiet_runs(mono, sr, thresh):
        trailing = b >= len(mono) - 1
        if (b - a) / sr <= max_gap and not trailing:
            continue
        pieces = [(a, b)]
        for p0, p1 in prot:
            out = []
            for x0, x1 in pieces:
                if p1 <= x0 or p0 >= x1:
                    out.append((x0, x1))
                    continue
                if p0 > x0:
                    out.append((x0, p0))
                if p1 < x1:
                    out.append((p1, x1))
            pieces = out
        for x0, x1 in pieces:
            if trailing:
                x0 = max(x0, int((tail_floor or 0.0) * sr))
                if x1 - x0 > 0:
                    cuts.append((x0, x1))
                continue
            if (x1 - x0) / sr <= max_gap:
                continue
            lo, hi = x0 + int(keep * sr), x1 - int(keep * sr)
            if hi - lo > 0:
                cuts.append((lo, hi))
    return sorted(cuts)


def trim_voice(meta: list[dict], out_dir: Path, max_gap: float = 0.14, keep: float = 0.06,
               sr: int = SR) -> list[dict]:
    """Strip dead air longer than ``max_gap`` (75ms in viral mode), keep word timings in sync."""
    out_dir = Path(out_dir)
    for b in meta:
        audio = _decode(Path(b["mp3"]), sr=sr)
        words = b.get("words") or []
        trimmed = audio
        last_end = (float(words[-1]["start"]) + float(words[-1]["dur"])) if words else 0.0
        cuts = _silence_cuts(audio, sr, max_gap, keep, protected=b.get("protected") or [],
                             tail_floor=last_end + 0.12)
        if cuts:
            mask = np.ones(len(audio), dtype=bool)
            for a, z in cuts:
                mask[a:min(len(audio), z)] = False
            trimmed = audio[mask]
            joins, removed = [], 0
            for a, z in cuts:
                joins.append(a - removed)
                removed += z - a
            half = int(0.003 * sr)
            for j in joins:  # 3ms smoothing at each cut so the join never clicks
                lo, hi = max(0, j - half), min(len(trimmed), j + half)
                if hi - lo > 4:
                    seg = trimmed[lo:hi].copy()
                    avg = np.stack([np.convolve(seg[:, c], np.ones(5) / 5, mode="same")
                                    for c in range(2)], axis=1)
                    trimmed[lo:hi] = (seg * 0.85 + avg * 0.15).astype(np.float32)

            def new_t(t: float) -> float:
                rem = 0
                for a, z in cuts:
                    if z <= t * sr:
                        rem += z - a
                    elif a < t * sr:
                        rem += t * sr - a
                return (t * sr - rem) / sr

            out_words = []
            for wd in words:
                w2 = dict(wd)
                w2["start"] = round(new_t(float(wd["start"])), 4)
                w2["dur"] = round(max(0.05, new_t(float(wd["start"]) + float(wd["dur"])) - w2["start"]), 4)
                out_words.append(w2)
            b["words"] = out_words
        wav = out_dir / f"voice_{b['i']}.wav"
        _write_wav(wav, trimmed)
        b["mp3"] = str(wav)
    (out_dir / "voice_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def retime_from_voice(cfg: dict, meta: list[dict]) -> None:
    """Re-sync scene starts / beat starts / duration to the actual narration length."""
    v = cfg.setdefault("voice", {})
    gap = float(v.get("gap", 0.16))
    lead = float(v.get("lead", 0.3))
    tail = float(v.get("tail", 0.3))
    fps = max(1, int(cfg.get("fps", 60)))
    pad = float(v.get("pad", 0.10))
    starts, t = [], lead
    for b in meta:
        starts.append(round(t, 3))
        t += float(b["words"][-1]["start"]) + float(b["words"][-1]["dur"]) + pad + gap
    duration = round(round((t - gap + tail) * fps) / fps, 3)
    for i, sc in enumerate(cfg.get("scenes", [])):
        if i < len(starts):
            sc["start"] = starts[i]
    v["beat_starts"] = starts
    cfg["duration"] = duration


def ensure_voice(cfg: dict, workdir: Path) -> bool:
    """Synthesize + de-air narration when the config asks for TTS and has no voice_meta yet."""
    v = cfg.setdefault("voice", {})
    vdir = Path(v.get("dir") or (Path(workdir) / "voice"))
    v["dir"] = str(vdir)
    if (vdir / "voice_meta.json").exists() or not v.get("tts"):
        return False
    meta = synthesize_voice(cfg, vdir)
    trim_voice(meta, vdir, max_gap=float(v.get("max_gap", 0.14)), keep=float(v.get("keep", 0.06)))
    retime_from_voice(cfg, meta)
    return True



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
    censored: list[tuple[float, float]] = ([partial_onset_window(a, b) for a, b in spoken_profanity(cfg)]
                                          if cfg.get("censor_bleeps") else [])
    for a0, b0 in censored:
        # classic TV censor: only the vowel core is ducked, the consonant
        # onset/tail stay at natural volume so it reads "f-[beep]-ing"
        _duck(vt, a0, b0, db=-28.0)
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
    viral = bool(cfg.get("viral"))
    for ev in _events(cfg):
        k = ev.get("kind")
        if k == "cmd":
            text = ev.get("text", "")
            cps = float(ev.get("cps", 14))
            key = sfx_engine.keystroke_burst if viral else sfx_engine.click
            for ci in range(0, len(text), 3):
                clip = key(sr=SR) * 0.5
                _place(mix, np.stack([clip, clip], axis=1), ev["t"] + ci / cps)
        elif k in {"check", "star", "browser", "speed_pill"}:
            kind = "pop" if k in {"check", "star"} else "click"
            clip = sfx_engine.GENERATORS[kind](sr=SR) * 0.7
            _place(mix, np.stack([clip, clip], axis=1), ev["t"])

    # explicit layered SFX cues: [{kind, t, gain}]
    for cue in cfg.get("sfx") or []:
        kind = str(cue.get("kind", ""))
        if kind not in sfx_engine.GENERATORS:
            continue
        clip = sfx_engine.GENERATORS[kind](sr=SR) * float(cue.get("gain", 0.7))
        _place(mix, np.stack([clip, clip], axis=1), float(cue.get("t", 0.0)))

    if viral:
        # tonal micro-SFX only (zero noise): beeps on errors/easter eggs, thump on punches
        for ev in _events(cfg):
            if ev.get("kind") == "flash":
                clip = sfx_engine.glitch_beep(sr=SR) * 0.4
                _place(mix, np.stack([clip, clip], axis=1), float(ev["t"]))
            elif ev.get("kind") == "out":
                for j, item in enumerate(ev.get("lines", [])):
                    if len(item) > 1 and str(item[1]) in ("red", "amber"):
                        clip = sfx_engine.glitch_beep(sr=SR) * 0.3
                        _place(mix, np.stack([clip, clip], axis=1), float(ev["t"]) + j * 0.06)
        from cutflow.explainer import dopamine_director as dd
        for r in dd.reset_times(dur, float(cfg.get("reset_interval", dd.RESET_INTERVAL))):
            clip = sfx_engine.sub_bass_thump(sr=SR) * 0.45
            _place(mix, np.stack([clip, clip], axis=1), r)

    for a0, b0 in censored:
        clip = sfx_engine.censor_bleep(duration=max(0.06, b0 - a0 + 0.02), sr=SR)
        _place(mix, np.stack([clip, clip], axis=1), max(0.0, a0 - 0.01))

    fade = float(cfg.get("fade_out", 0.0))
    if fade > 0:
        nf = min(n, int(fade * SR))
        if nf > 1:
            mix[n - nf:] *= (np.linspace(1.0, 0.0, nf, dtype=np.float32) ** 1.5)[:, None]

    mix = np.clip(mix, -1.0, 1.0)
    raw = workdir / "mix_raw.wav"
    _write_wav(raw, mix)
    master = workdir / "master.wav"
    _loudnorm(raw, master, dur=dur)
    return master


def _write_wav(path: Path, audio: np.ndarray, sr: int = SR) -> None:
    ensure_dir(path.parent)
    pcm = np.clip(audio, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((pcm * 32767).astype(np.int16).tobytes())


def _loudnorm(src: Path, out: Path, target: float = -14.0, tp: float = -1.5,
              dur: float | None = None) -> dict:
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
          f"alimiter=limit=0.82:level=false")
    if dur:
        # exact-length master: guarantees 0.0 ms A/V drift on mux
        af += f",apad=whole_dur={float(dur):.6f},atrim=0:{float(dur):.6f}"
    subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", af,
                    "-ar", str(SR), "-ac", "2", str(out)], check=True)
    return data


# ---------------------------------------------------------------- render
# ---------------------------------------------------------------- camera
MASCOT_ALIASES = {"neutral": "idle", "smug": "cool", "skull": "amazed", "hype": "happy"}

MASCOT_ANCHORS = {
    "bottom_center": (540, 1400),
    "mid_right": (830, 1000),
    "bottom_left": (240, 1400),
    "top_right": (840, 680),
    "mid_left": (250, 1000),
    "bottom_right": (860, 1196),
}

MASCOT_GLIDE_SECS = 0.32


def mascot_anchor(scene: dict, cfg: dict) -> tuple[int, int]:
    """Resolve a beat's mascot anchor (named preset or explicit [x, y])."""
    a = scene.get("mascot_anchor") or cfg.get("mascot_anchor")
    if isinstance(a, (list, tuple)) and len(a) == 2:
        return int(a[0]), int(a[1])
    if a and str(a) in MASCOT_ANCHORS:
        return MASCOT_ANCHORS[str(a)]
    return int(cfg.get("mascot_x", 900)), int(cfg.get("mascot_feet", 1196))


def mascot_at(cfg: dict, t: float) -> tuple[int, int, float, float]:
    """Anchored mascot position: 320ms spring glide + hop arc + lean toward the card.

    Returns (x, feet_y, tilt_degrees, hop_height). Bottom-row anchors are clamped
    above the caption block.
    """
    scenes = cfg.get("scenes", [])
    idx = 0
    for i, s in enumerate(scenes):
        if t >= float(s.get("start", 0)) - 1e-6:
            idx = i
    sc = scenes[idx] if scenes else {}
    tx, ty = mascot_anchor(sc, cfg)
    floor = int(cfg.get("mascot_max_feet", 1460))
    if ty > 1200:  # bottom row: never overlap the caption lines
        ty = min(ty, floor)
    px, py = mascot_anchor(scenes[idx - 1], cfg) if idx > 0 else (tx, ty)
    if py > 1200:
        py = min(py, floor)
    moving = abs(tx - px) + abs(ty - py) > 20
    p = min(1.0, max(0.0, (t - float(sc.get("start", 0))) / MASCOT_GLIDE_SECS)) if moving else 1.0
    if moving and cfg.get("mascot_cross_cut") and \
            ((tx < int(cfg.get("width", 1080)) / 2) != (px < int(cfg.get("width", 1080)) / 2)):
        p = 1.0  # never glide across the stage centre: cut instead of crossing a card
    e = _ease(p) if str(cfg.get("mascot_glide", "spring")) == "cubic" else _spring(p)
    x = px + (tx - px) * e
    y = py + (ty - py) * e
    hop = 44.0 * math.sin(math.pi * min(1.0, p)) if moving else 0.0
    y -= hop
    lean = max(-7.0, min(7.0, (x - int(cfg.get("width", 1080)) / 2) / 500.0 * 7.0))
    return int(round(x)), int(round(y)), round(lean, 2), round(hop, 1)


def mascot_state(name: str) -> str:
    """Viral beat names -> existing mascot pose presets."""
    return MASCOT_ALIASES.get(str(name).lower(), str(name))


def content_bounds(cfg: dict, scene: dict | None = None) -> tuple[int, int, int, int]:
    """Content box (terminal shell + caption block) for camera framing/safe zoom."""
    cap_y = int((scene or {}).get("caption_y", 1475))
    if not show_terminal(cfg, scene):
        return (0, 40, int(cfg.get("width", 1080)), cap_y + 252)
    x, y, w, h = _terminal_rect(cfg)
    return (x, y, x + w, cap_y + 252)


def camera_at(cfg: dict, t: float) -> tuple[float, int, int]:
    """Eased push-in per scene, plus 1.6s spring punches/micro-shakes in dopamine mode.

    ``outer_canvas_zoom_pulse: false`` keeps the outer terminal canvas rock-steady
    at 1.0x (no heartbeat zoom, no reset shake) - the inner cards carry the energy.
    """
    sc = _scene_at(cfg, t)
    start = float(sc.get("start", 0))
    pulse = bool(cfg.get("outer_canvas_zoom_pulse", True))
    maxz = float(cfg.get("camera_max_zoom", 1.05))
    push = float(cfg.get("camera_push_secs", 2.2))
    zoom = 1.0
    if pulse:
        zoom += (maxz - 1.0) * _ease(min(1.0, max(0.0, t - start) / max(0.2, push)))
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
    if cfg.get("dopamine", True):
        from cutflow.explainer import dopamine_director as dd
        resets = dd.reset_times(float(cfg.get("duration", 0)),
                                float(cfg.get("reset_interval", dd.RESET_INTERVAL)))
        box = content_bounds(cfg, sc)
        fw, fh = int(cfg.get("width", 1080)), int(cfg.get("height", 1920))
        if pulse:
            zoom = min(dd.safe_zoom(fw, fh, box), zoom + dd.punch(t, resets))
            sx, sy = dd.shake(t, resets)
            dx += sx
            dy += dd.focus_offset(fh, box) + sy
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
    pauses: list[tuple[float, float]] = []
    if voice:
        for b in voice["beats"]:
            st0 = float(b.get("start", 0))
            for a, z in b.get("protected", []) or []:
                pauses.append((st0 + float(a), st0 + float(z)))
    voice_track = build_voice_track(cfg)
    mouths = lip_levels(voice_track, word_times(cfg), fps, dur)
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
                    state = mascot_state(str(m.get("state", "idle")))
            if any(a <= t < b for a, b in pauses):
                state = str(cfg.get("pause_mascot_state", "amazed"))
            mouth = float(mouths[i]) if i < len(mouths) else 0.0
            mx, feet, lean, _hop = mascot_at(cfg, t)
            head_dy = -2.2 * math.sin(t * 7.5) * mouth
            tilt = 1.6 * math.sin(t * 3.4) * mouth + lean
            if state == "cool":
                tilt += 2.0 * math.sin(t * 4.0)
            if state == "proud":
                head_dy += 2.0 * math.sin(t * 2.4)
            pose = ""
            if str(sc.get("mascot_pose", "")) == "pointing":
                pose = "pointing_r" if mx < int(cfg.get("width", 1080)) / 2 else "pointing"
            if cfg.get("mascot_spotlight", True):
                mascot.draw_spotlight(frame, mx, feet - int(150 * mscale))
            mascot.draw_mascot(frame, mx, feet, t, state, mouth=mouth, scale=mscale,
                               tilt=tilt, head_dy=head_dy,
                               blink_period=float(cfg.get("blink_period", 2.8)),
                               style=str(cfg.get("mascot_style", "keycap_classic")),
                               pose=pose)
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

    def _mux(audio: Path) -> None:
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(video), "-i", str(audio),
                        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-ar", str(SR), "-movflags", "+faststart", str(out)], check=True)

    _mux(master)
    sync_ms = None
    if cfg.get("av_sync_fix", True):
        # AAC quantizes duration; pad the audio so the container reports 0.0 ms drift
        from cutflow.core.qa import av_sync, probe, video_stream
        info = probe(out)
        vdur = float(video_stream(info).get("duration") or 0.0)
        adur = max([float(st.get("duration") or 0.0) for st in info.get("streams", [])
                    if st.get("codec_type") == "audio"] or [0.0])
        if 0 < vdur - adur:
            padded = workdir / "master_sync.wav"
            subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(master), "-af",
                            f"apad=pad_dur={vdur - adur:.6f}", "-ar", str(SR), str(padded)], check=True)
            _mux(padded)
        sync_ms = av_sync(out)["delta_ms"]
    report = {"out": str(out), "width": w, "height": h, "fps": fps, "duration": dur,
              "frames": total, "video": str(video), "audio": str(master), "av_sync_ms": sync_ms,
              "mascot_anchors": [
                  {"start": round(float(sc.get("start", 0)), 3),
                   "anchor": sc.get("mascot_anchor"),
                   "pose": sc.get("mascot_pose"),
                   "xy": list(mascot_at(cfg, float(sc.get("start", 0)) + MASCOT_GLIDE_SECS + 0.05)[:2])}
                  for sc in cfg.get("scenes", []) if sc.get("mascot_anchor")]}
    (workdir / "explainer_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if clean:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)
    return report


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Render an animated terminal explainer reel from JSON.")
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--viral-mode", action="store_true",
                    help="retention-tuned Shorts/Reels mode (built-in demo script when no --config)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--no-clean", action="store_true")
    args = ap.parse_args(argv)
    if args.config:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    elif args.viral_mode:
        from cutflow.explainer.viral_presets import viral_demo_config
        cfg = viral_demo_config()
    else:
        ap.error("--config is required unless --viral-mode is used")
    if args.viral_mode:
        from cutflow.explainer.viral_presets import apply_viral_mode
        cfg = apply_viral_mode(cfg)
    workdir = args.workdir or Path(args.out).with_suffix("").with_name(Path(args.out).stem + ".work")
    ensure_voice(cfg, Path(workdir))
    if "duration" not in cfg:  # cached voice: derive the timeline from voice_meta
        meta = load_voice_meta(cfg)
        if meta:
            retime_from_voice(cfg, meta)
    rep = render(cfg, Path(args.out), Path(workdir), clean=not args.no_clean)
    print(f"explainer {rep['frames']} frames @ {rep['fps']}fps -> {rep['out']}")
    for m in rep.get("mascot_anchors") or []:
        print(f"mascot {m['start']:6.2f}s {str(m['anchor']):14s} -> ({m['xy'][0]}, {m['xy'][1]})"
              f"  pose={m['pose'] or '-'}")


if __name__ == "__main__":
    main()
