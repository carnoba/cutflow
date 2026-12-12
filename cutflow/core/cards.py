"""Animated true-alpha motion cards (qtrle/argb .mov). No colorkey."""
from __future__ import annotations

import subprocess
from pathlib import Path

from cutflow.core.graphics import _pil, font
from cutflow.utils import ffmpeg

GOLD = (255, 212, 0, 255)
BLUE = (42, 127, 255, 255)
DARK_A = (18, 23, 36, 236)   # #121724
DARK_B = (27, 35, 54, 236)   # #1B2336
BORDER = (255, 255, 255, 46)


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _spring(x: float) -> float:
    """Cubic-ish ease-out with slight spring overshoot."""
    x = max(0.0, min(1.0, x))
    c = 1.25
    return 1 + (c + 1) * pow(x - 1, 3) + c * pow(x - 1, 2)


def _anim(t: float, dur: float) -> tuple[float, float, float]:
    """(alpha, y_offset_px, scale) for entry/exit."""
    enter = min(1.0, t / 0.25)
    exit = min(1.0, max(0.0, (dur - t) / 0.22))
    a = _ease_out_cubic(enter) * _ease_out_cubic(exit)
    y = (1 - _ease_out_cubic(enter)) * 36
    s = 0.90 + 0.10 * _spring(enter)
    if exit < 1.0:
        s = 0.98 + 0.02 * _ease_out_cubic(exit)
    return a, y, s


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
    try:
        draw.rounded_rectangle(box, radius=radius, fill=fill)
    except Exception:
        draw.rectangle(box, fill=fill)


def _glass(draw, box, radius: int = 26, shadow: bool = True):
    x0, y0, x1, y1 = [int(v) for v in box]
    if shadow:
        _rounded(draw, [x0 + 6, y0 + 10, x1 + 6, y1 + 10], radius, (0, 0, 0, 55))
    # gradient fill
    for i, y in enumerate(range(y0, y1)):
        t = i / max(1, (y1 - y0))
        r = int(DARK_A[0] + (DARK_B[0] - DARK_A[0]) * t)
        g = int(DARK_A[1] + (DARK_B[1] - DARK_A[1]) * t)
        b = int(DARK_A[2] + (DARK_B[2] - DARK_A[2]) * t)
        draw.line([(x0, y), (x1, y)], fill=(r, g, b, 236))
    # crisp border
    try:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, outline=BORDER, width=2)
    except Exception:
        draw.rectangle([x0, y0, x1, y1], outline=BORDER)


def _scaled_box(width: int, height: int, scale: float, y_off: float, margin: int = 14):
    w = int((width - margin * 2) * scale)
    h = int((height - margin * 2) * scale)
    x0 = (width - w) // 2
    y0 = (height - h) // 2 + int(y_off)
    return [x0, y0, x0 + w, y0 + h]


def checklist_card(items: list[str], out_mov: Path, width: int = 720, height: int = 520,
                   dur: float = 4.0, fps: int = 30, header: str = "CHECKLIST",
                   row_times: list[float] | None = None) -> Path:
    Image, ImageDraw, _ = _pil()
    proc = _mov_writer(out_mov, width, height, fps)
    frames = max(1, int(round(dur * fps)))
    title_f = font(max(24, int(width * 0.05)))
    row_f = font(max(20, int(width * 0.038)))
    badge_f = font(max(16, int(width * 0.03)))
    n = max(1, len(items))
    row_times = row_times or [dur * (i + 0.6) / (n + 0.5) for i in range(n)]
    pad = int(width * 0.06)
    try:
        for i in range(frames):
            t = i / fps
            alpha, yoff, scale = _anim(t, dur)
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            x0, y0, x1, y1 = _scaled_box(width, height, scale, yoff)
            _glass(draw, [x0, y0, x1, y1], 28)
            draw.rectangle([x0 + 24, y0 + 16, x0 + 84, y0 + 20], fill=BLUE)
            active = sum(1 for rt in row_times[:len(items)] if t >= rt)
            badge = f"{active:02d}/{n:02d}"
            bw = draw.textbbox((0, 0), badge, font=badge_f)[2] + 28
            bh = int(badge_f.size * 1.8)
            bx = x1 - bw - pad
            by = y0 + pad // 2
            _rounded(draw, [bx, by, bx + bw, by + bh], 14, (255, 212, 0, 230))
            draw.text((bx + 14, by + 6), badge, font=badge_f, fill=(20, 20, 20, 255))
            draw.text((x0 + pad, y0 + pad // 2), header.upper(), font=title_f, fill=(255, 255, 255, int(255 * alpha)))
            row_h = int(((y1 - y0) - pad * 2) / (n + 1.2))
            base_y = y0 + pad + int(row_h * 1.05)
            for idx, item in enumerate(items):
                y = base_y + idx * row_h
                rt = row_times[idx] if idx < len(row_times) else dur
                on = t >= rt
                if on:
                    sweep = _ease_out_cubic(min(1.0, (t - rt) / 0.25))
                    hw = int((x1 - x0 - pad * 2) * sweep)
                    _rounded(draw, [x0 + pad // 2, y - 6, x0 + pad // 2 + hw, y + row_h - 12], 12, (255, 212, 0, 45))
                    draw.rectangle([x0 + pad // 2, y - 6, x0 + pad // 2 + 6, y + row_h - 12], fill=GOLD)
                num = f"{idx+1:02d}"
                draw.text((x0 + pad, y), num, font=row_f, fill=(255, 212, 0, 255) if on else (160, 160, 160, 255))
                draw.text((x0 + pad + int(width * 0.09), y), str(item), font=row_f,
                          fill=(255, 255, 255, 255) if on else (210, 210, 210, 220))
            # apply global alpha by compositing
            if alpha < 0.999:
                img = Image.blend(Image.new("RGBA", (width, height), (0, 0, 0, 0)), img, alpha)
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
            alpha, yoff, scale = _anim(i / fps, dur)
            p = _ease_out_cubic(t)
            val = start + (end - start) * p
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            x0, y0, x1, y1 = _scaled_box(width, height, scale, yoff, 10)
            _glass(draw, [x0, y0, x1, y1], 22, shadow=True)
            pad = 24
            bar_y = y0 + int((y1 - y0) * 0.58)
            bar_h = max(12, int((y1 - y0) * 0.18))
            _rounded(draw, [x0 + pad, bar_y, x1 - pad, bar_y + bar_h], bar_h // 2, (255, 255, 255, 45))
            fill_w = int((x1 - x0 - pad * 2) * p)
            if fill_w > 0:
                _rounded(draw, [x0 + pad, bar_y, x0 + pad + fill_w, bar_y + bar_h], bar_h // 2, (255, 212, 0, 240))
            txt = f"{int(round(val))}/{end}" + (f"  {label}" if label else "")
            draw.text((x0 + pad, y0 + 14), txt, font=label_f, fill=(255, 255, 255, 255))
            if alpha < 0.999:
                img = Image.blend(Image.new("RGBA", (width, height), (0, 0, 0, 0)), img, alpha)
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
            alpha, yoff, scale = _anim(i / fps, dur)
            p = _ease_out_cubic(min(1.0, t / 0.8))
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            x0, y0, x1, y1 = _scaled_box(width, height, scale, yoff, 10)
            _glass(draw, [x0, y0, x1, y1], 28)
            val = int(round(start + (end - start) * p)) if end < 900 else (start if p < 0.85 else "∞")
            txt = f"{val}" if not isinstance(val, str) else val
            bbox = draw.textbbox((0, 0), txt, font=big)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(((width - tw) // 2, y0 + int((y1-y0-th)/2) - 10), txt, font=big, fill=GOLD)
            if end >= 900:
                sub = f"{start} -> unlimited"
                sw = draw.textbbox((0, 0), sub, font=small)[2]
                draw.text(((width - sw) // 2, y0 + int((y1-y0) * 0.72)), sub, font=small, fill=(230, 230, 230, 255))
            if alpha < 0.999:
                img = Image.blend(Image.new("RGBA", (width, height), (0, 0, 0, 0)), img, alpha)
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
            alpha, yoff, scale = _anim(t, dur)
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            tw = draw.textbbox((0, 0), text, font=fnt)[2]
            pw, ph = int((tw + int(height * 0.9)) * scale), int(int(height * 0.72) * scale)
            x0 = (width - pw) // 2
            y0 = int((height - ph) // 2 + yoff)
            _glass(draw, [x0, y0, x0 + pw, y0 + ph], ph // 2, shadow=True)
            draw.rectangle([x0 + 18, y0 + ph - 8, x0 + 18 + int(pw * 0.22), y0 + ph - 4], fill=accent[:3] + (255,))
            draw.text((x0 + int(height * 0.35 * scale), y0 + int(ph * 0.2)), text, font=fnt, fill=(255, 255, 255, 255))
            if alpha < 0.999:
                img = Image.blend(Image.new("RGBA", (width, height), (0, 0, 0, 0)), img, alpha)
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
            alpha, yoff, scale = _anim(t, dur)
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            x0, y0, x1, y1 = _scaled_box(width, height, scale, yoff, 20)
            _glass(draw, [x0, y0, x1, y1], 26)
            draw.rectangle([x0 + 20, y0 + 8, x1 - 20, y0 + 12], fill=GOLD)
            tw = draw.textbbox((0, 0), text, font=fnt)[2]
            draw.text(((width - tw) // 2, y0 + int((y1-y0)*0.28)), text, font=fnt, fill=(255, 255, 255, 255))
            sw = draw.textbbox((0, 0), subtext, font=sub)[2]
            draw.text(((width - sw) // 2, y0 + int((y1-y0)*0.62)), subtext, font=sub, fill=(220, 220, 220, 255))
            if alpha < 0.999:
                img = Image.blend(Image.new("RGBA", (width, height), (0, 0, 0, 0)), img, alpha)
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
