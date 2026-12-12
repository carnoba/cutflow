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


def _background(w: int, h: int) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2, h * 0.40
    r = np.sqrt(((xx - cx) / (w * 0.78)) ** 2 + ((yy - cy) / (h * 0.62)) ** 2)
    t = np.clip(1.0 - r, 0.0, 1.0)[..., None] ** 1.7
    base = np.array(BG, dtype=np.float32)
    cen = np.array(BG_CENTER, dtype=np.float32)
    arr = base + (cen - base) * t
    rng = np.random.default_rng(7)
    arr += rng.normal(0, 1.6, (h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _terminal_rect(cfg: dict) -> tuple[int, int, int, int]:
    t = cfg.get("terminal", {})
    return (int(t.get("x", 80)), int(t.get("y", 170)),
            int(t.get("w", 920)), int(t.get("h", 760)))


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
    for row in range(4):
        f = row / 3
        ty = top_y + 24 + row * 58
        row_w = top_w - 34 + (bot_w - top_w + 24) * f
        n = 15 - row
        gap = 7
        kw = (row_w - gap * (n + 1)) / n
        kh = 38 + row * 3
        for i in range(n):
            kx = cx - row_w / 2 + gap + i * (kw + gap)
            d.rounded_rectangle([kx, ty, kx + kw, ty + kh], radius=6,
                                fill=(45, 51, 78), outline=(58, 64, 96), width=1)
            d.rounded_rectangle([kx + 2, ty + 2, kx + kw - 2, ty + 10], radius=4,
                                fill=(62, 70, 106))
            if row == 1 and i == 3:
                d.rounded_rectangle([kx, ty, kx + kw, ty + kh], radius=6, fill=(120, 42, 78))
            if row == 3 and i == 7:
                d.rounded_rectangle([kx, ty, kx + kw, ty + kh], radius=6, fill=(38, 44, 70))
    # front lip
    d.rounded_rectangle([cx - bot_w / 2, bot_y - 18, cx + bot_w / 2, bot_y + 4],
                        radius=10, fill=(30, 35, 55))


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


def make_stage(cfg: dict, f: dict) -> Image.Image:
    w, h = int(cfg.get("width", 1080)), int(cfg.get("height", 1920))
    stage = _background(w, h)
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
            d.text((tx, yy), text, font=f["mono"], fill=ANSI.get(ln.get("color", "white"), TEXT))


# ---------------------------------------------------------------- overlays
def _badges(cfg: dict, f: dict, t: float) -> list[dict]:
    out = []
    for sc in cfg.get("scenes", []):
        for ev in sc.get("events", []):
            if ev.get("kind") in {"check", "star", "speed_pill", "browser"}:
                tt = float(sc.get("start", 0)) + float(ev.get("t", 0))
                if tt <= t <= tt + float(ev.get("dur", 2.0)):
                    out.append({**ev, "abs_t": tt, "local": t - tt})
    return out


def draw_overlays(frame: Image.Image, cfg: dict, f: dict, t: float) -> None:
    w, h = frame.size
    x, y, tw, th = _terminal_rect(cfg)
    d = ImageDraw.Draw(frame)
    for ov in _badges(cfg, f, t):
        k = ov["kind"]
        if k == "check":
            mascot.draw_check_badge(frame, x + tw - 34, y + 150, ov["local"])
        elif k == "star":
            mascot.draw_star_badge(frame, w // 2, y + th // 2 - 30, t, scale=1.0)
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
            cw, ch = 700, 300
            cx = w // 2
            cy = y + th - 230 + int((1 - p) * 90)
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
            td.text((70, 110), "genact", font=f["card"], fill=(255, 255, 255))
            pill = ov.get("label", "WebAssembly")
            pw = td.textlength(pill, font=f["card_s"]) + 42
            td.rounded_rectangle([70, 196, 70 + pw, 240], radius=22, fill=(86, 212, 221, 50),
                                 outline=(86, 212, 221))
            td.text((91, 204), pill, font=f["card_s"], fill=(86, 212, 221))
            td.ellipse([cw - 84, 190, cw - 20, 254], fill=(46, 190, 110))
            td.line([cw - 68, 222, cw - 56, 236, cw - 34, 208], fill=(255, 255, 255), width=6,
                    joint="curve")
            if alpha < 0.999:
                tile.putalpha(tile.getchannel("A").point(lambda a: int(a * alpha)))
            frame.paste(tile, (cx - cw // 2 - 20, cy - 20), tile)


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


def draw_captions(frame: Image.Image, cfg: dict, f: dict, t: float, voice: dict | None) -> None:
    scenes = cfg.get("scenes", [])
    idx = 0
    for i, sc in enumerate(scenes):
        if t >= float(sc.get("start", 0)) - 1e-6:
            idx = i
    sc = scenes[idx]
    start = float(sc.get("start", 0))
    lines = sc.get("caption") or []
    if not lines:
        return
    w = frame.size[0]
    words = _words_for_scene(cfg, voice, idx)
    base_y = int(sc.get("caption_y", 1470))
    for li, parts in enumerate(lines[:2]):
        delay = li * 0.09
        p = _ease((t - start - delay) / 0.34)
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
                key = _norm(str(text))
                for word, wt in words:
                    if key and (key in _norm(word) or _norm(word) in key):
                        d = abs(t - wt)
                        if d < 0.45:
                            pulse = max(pulse, 1.0 - d / 0.45)
                        break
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


def build_audio(cfg: dict, workdir: Path) -> Path:
    dur = float(cfg.get("duration", 27.0))
    n = int(dur * SR)
    mix = np.zeros((n, 2), dtype=np.float32)
    voice_cfg = cfg.get("voice") or {}
    vdir = Path(voice_cfg.get("dir", ""))
    meta = vdir / "voice_meta.json"
    starts = voice_cfg.get("beat_starts", [])
    if meta.exists():
        data = json.loads(meta.read_text(encoding="utf-8"))
        for i, beat in enumerate(data):
            if i >= len(starts):
                break
            clip = _decode(Path(beat["mp3"]))
            _place(mix, clip, float(starts[i]))
    mix += _bed(dur) * float(voice_cfg.get("bed_gain", 0.32))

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
            sc = _scene_at(cfg, t)
            state = "idle"
            for m in sc.get("mascot", []):
                if t >= float(sc.get("start", 0)) + float(m.get("t", 0)):
                    state = str(m.get("state", "idle"))
            mascot.draw_mascot(frame, int(cfg.get("mascot_x", 884)), int(cfg.get("mascot_feet", 1176)), t, state)
            draw_captions(frame, cfg, f, t, voice)
            proc.stdin.write(frame.tobytes())
    finally:
        if proc.stdin:
            proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        rc = proc.wait()
        if rc != 0:
            raise SystemExit(f"ffmpeg encode failed: {err.decode('utf-8', 'replace')[-1200:]}")

    master = build_audio(cfg, workdir)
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
