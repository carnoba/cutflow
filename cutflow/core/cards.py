"""Animated true-alpha motion cards (qtrle/argb .mov). No colorkey."""
from __future__ import annotations

import subprocess
from pathlib import Path

from cutflow.core.graphics import _ease_out, _pil, font
from cutflow.utils import ffmpeg

GOLD = (255, 212, 0, 255)
BLUE = (42, 127, 255, 255)
DARK = (18, 20, 26, 235)


def _mov_writer(out_mov: Path, width: int, height: int, fps: int):
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
           "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an",
           "-c:v", "qtrle", "-pix_fmt", "argb", str(out_mov)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _finish(proc: subprocess.Popen, name: str) -> None:
    try:
        if proc.stdin:
            proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        if proc.wait() != 0:
            raise SystemExit(f"{name} encode failed: {err.decode('utf-8', 'replace')[-800:]}")
    finally:
        if proc.poll() is None:
            proc.kill()


def _rounded(draw, box, radius: int, fill):
    # PIL >= 8 has rounded_rectangle; fallback to rectangle.
    try:
        draw.rounded_rectangle(box, radius=radius, fill=fill)
    except Exception:
        draw.rectangle(box, fill=fill)


def checklist_card(items: list[str], out_mov: Path, width: int = 720, height: int = 520,
                   dur: float = 4.0, fps: int = 30, header: str = "CHECKLIST",
                   row_times: list[float] | None = None) -> Path:
    """Dark glass card with a gold highlight sweeping down rows by timestamp."""
    Image, ImageDraw, _ = _pil()
    proc = _mov_writer(out_mov, width, height, fps)
    frames = max(1, int(round(dur * fps)))
    title_f = font(max(24, int(width * 0.05)))
    row_f = font(max(20, int(width * 0.038)))
    badge_f = font(max(16, int(width * 0.03)))
    n = max(1, len(items))
    row_times = row_times or [dur * (i + 0.6) / (n + 0.5) for i in range(n)]
    pad = int(width * 0.06)
    row_h = int((height - pad * 3) / (n + 1.4))
    try:
        for i in range(frames):
            t = i / fps
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            pop = _ease_out(min(1.0, t / 0.28))
            card_w = int(width * (0.92 + 0.08 * (1 - pop)))
            card_hh = int(height * (0.92 + 0.08 * (1 - pop)))
            x0 = (width - card_w) // 2
            y0 = (height - card_hh) // 2
            _rounded(draw, [x0, y0, x0 + card_w, y0 + card_hh], 28, DARK)
            draw.rectangle([x0, y0, x0 + card_w, y0 + 5], fill=BLUE)
            # badge counter
            active = sum(1 for rt in row_times[:len(items)] if t >= rt)
            badge = f"{active:02d}/{n:02d}"
            bw = draw.textbbox((0, 0), badge, font=badge_f)[2] + 28
            bh = int(badge_f.size * 1.8)
            bx = x0 + card_w - bw - pad
            by = y0 + pad // 2
            _rounded(draw, [bx, by, bx + bw, by + bh], 14, (255, 212, 0, 230))
            draw.text((bx + 14, by + 6), badge, font=badge_f, fill=(20, 20, 20, 255))
            draw.text((x0 + pad, y0 + pad // 2), header.upper(), font=title_f, fill=(255, 255, 255, 255))
            # rows
            base_y = y0 + pad + int(row_h * 1.1)
            for idx, item in enumerate(items):
                y = base_y + idx * row_h
                rt = row_times[idx] if idx < len(row_times) else dur
                on = t >= rt
                # sweeping highlight bar
                if on:
                    sweep = _ease_out(min(1.0, (t - rt) / 0.25))
                    hw = int((card_w - pad * 2) * sweep)
                    _rounded(draw, [x0 + pad // 2, y - 6, x0 + pad // 2 + hw, y + row_h - 10], 12, (255, 212, 0, 55))
                    draw.rectangle([x0 + pad // 2, y - 6, x0 + pad // 2 + 6, y + row_h - 10], fill=GOLD)
                num = f"{idx+1:02d}"
                draw.text((x0 + pad, y), num, font=row_f, fill=(255, 212, 0, 255) if on else (160, 160, 160, 255))
                draw.text((x0 + pad + int(width * 0.09), y), str(item), font=row_f,
                          fill=(255, 255, 255, 255) if on else (210, 210, 210, 220))
            proc.stdin.write(img.tobytes())
        _finish(proc, "checklist_card")
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise
    return out_mov


def progress_bar(out_mov: Path, width: int = 900, height: int = 120, dur: float = 2.5, fps: int = 30,
                 start: int = 0, end: int = 5, label: str = "") -> Path:
    Image, ImageDraw, _ = _pil()
    proc = _mov_writer(out_mov, width, height, fps)
    frames = max(1, int(round(dur * fps)))
    label_f = font(max(20, int(height * 0.32)))
    try:
        for i in range(frames):
            t = i / max(1, frames - 1)
            p = _ease_out(t)
            val = start + (end - start) * p
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            pad = int(height * 0.2)
            bar_y = int(height * 0.55)
            bar_h = int(height * 0.22)
            _rounded(draw, [pad, bar_y, width - pad, bar_y + bar_h], bar_h // 2, (255, 255, 255, 45))
            fill_w = int((width - pad * 2) * p)
            if fill_w > 0:
                _rounded(draw, [pad, bar_y, pad + fill_w, bar_y + bar_h], bar_h // 2, (255, 212, 0, 240))
            txt = f"{int(round(val))}/{end}" + (f"  {label}" if label else "")
            draw.text((pad, int(height * 0.1)), txt, font=label_f, fill=(255, 255, 255, 255))
            proc.stdin.write(img.tobytes())
        _finish(proc, "progress_bar")
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise
    return out_mov


def counter_pop(out_mov: Path, width: int = 420, height: int = 220, dur: float = 1.6, fps: int = 30,
                start: int = 5, end: int = 999, suffix: str = " -> ∞") -> Path:
    Image, ImageDraw, _ = _pil()
    proc = _mov_writer(out_mov, width, height, fps)
    frames = max(1, int(round(dur * fps)))
    big = font(max(56, int(height * 0.42)))
    small = font(max(22, int(height * 0.16)))
    try:
        for i in range(frames):
            t = i / max(1, frames - 1)
            p = _ease_out(min(1.0, t / 0.8))
            # spring pop
            pop = 1.0 + 0.12 * (1.0 - p) * (1 if i < frames * 0.3 else 0)
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            _rounded(draw, [10, 10, width - 10, height - 10], 28, DARK)
            val = int(round(start + (end - start) * p)) if end < 900 else (start if p < 0.85 else "∞")
            txt = f"{val}{suffix if isinstance(val, str) else ''}"
            if not isinstance(val, str):
                txt = str(val)
            bbox = draw.textbbox((0, 0), txt, font=big)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            # simple scale by drawing (no transform) - use position pop
            y = int((height - th) / 2 - 10 - (1 - pop) * 10)
            draw.text(((width - tw) // 2, y), txt, font=big, fill=GOLD)
            if end >= 900:
                sub = f"{start} -> unlimited"
                sw = draw.textbbox((0, 0), sub, font=small)[2]
                draw.text(((width - sw) // 2, int(height * 0.72)), sub, font=small, fill=(230, 230, 230, 255))
            proc.stdin.write(img.tobytes())
        _finish(proc, "counter_pop")
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise
    return out_mov


def floating_pill(text: str, out_mov: Path, width: int = 640, height: int = 120, dur: float = 2.0, fps: int = 30,
                  accent: tuple = GOLD) -> Path:
    Image, ImageDraw, _ = _pil()
    proc = _mov_writer(out_mov, width, height, fps)
    frames = max(1, int(round(dur * fps)))
    fnt = font(max(24, int(height * 0.34)))
    try:
        for i in range(frames):
            t = i / fps
            pop = _ease_out(min(1.0, t / 0.22))
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            tw = draw.textbbox((0, 0), text, font=fnt)[2]
            pw, ph = tw + int(height * 0.9), int(height * 0.72)
            x0 = (width - pw) // 2
            y0 = int((height - ph) // 2 + (1 - pop) * 18)
            alpha = int(235 * pop)
            _rounded(draw, [x0, y0, x0 + pw, y0 + ph], ph // 2, (20, 22, 28, alpha))
            draw.rectangle([x0 + 18, y0 + ph - 6, x0 + 18 + int(pw * 0.22), y0 + ph - 2], fill=accent[:3] + (alpha,))
            draw.text((x0 + int(height * 0.35), y0 + int(ph * 0.2)), text, font=fnt, fill=(255, 255, 255, alpha))
            proc.stdin.write(img.tobytes())
        _finish(proc, "floating_pill")
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise
    return out_mov


def cta_overlay(text: str, out_mov: Path, width: int = 1080, height: int = 180, dur: float = 2.5, fps: int = 30,
                subtext: str = "Like  •  Share  •  Follow") -> Path:
    Image, ImageDraw, _ = _pil()
    proc = _mov_writer(out_mov, width, height, fps)
    frames = max(1, int(round(dur * fps)))
    fnt = font(max(28, int(height * 0.24)))
    sub = font(max(18, int(height * 0.16)))
    try:
        for i in range(frames):
            t = i / fps
            p = _ease_out(min(1.0, t / 0.3))
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            y0 = int((1 - p) * 30)
            _rounded(draw, [40, y0 + 10, width - 40, height - 10], 26, (15, 16, 20, 230))
            draw.rectangle([40, y0 + 10, width - 40, y0 + 16], fill=GOLD)
            tw = draw.textbbox((0, 0), text, font=fnt)[2]
            draw.text(((width - tw) // 2, y0 + 42), text, font=fnt, fill=(255, 255, 255, 255))
            sw = draw.textbbox((0, 0), subtext, font=sub)[2]
            draw.text(((width - sw) // 2, y0 + 100), subtext, font=sub, fill=(220, 220, 220, 255))
            proc.stdin.write(img.tobytes())
        _finish(proc, "cta_overlay")
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise
    return out_mov


def make_card(kind: str, out_mov: Path, **kw) -> Path:
    kind = str(kind).lower()
    if kind == "checklist_card":
        return checklist_card(kw.pop("items", ["Step 1", "Step 2", "Step 3"]), out_mov, **kw)
    if kind == "progress_bar":
        return progress_bar(out_mov, **kw)
    if kind == "counter_pop":
        return counter_pop(out_mov, **kw)
    if kind == "floating_pill":
        return floating_pill(kw.pop("text", "100% Automated"), out_mov, **kw)
    if kind == "cta_overlay":
        return cta_overlay(kw.pop("text", 'Comment "FLOW"'), out_mov, **kw)
    raise ValueError(f"unknown card kind: {kind}")
