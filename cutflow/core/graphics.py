"""Procedural graphics: intro/outro cards and true-alpha overlays.

Alpha is real: PNG -> qtrle with `-pix_fmt argb` -> overlay. No colorkey.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from cutflow.utils import ffmpeg

ASSETS = Path(__file__).resolve().parents[1] / "assets"
FONT_BOLD = ASSETS / "fonts" / "Montserrat-Bold.ttf"
GOLD = (255, 212, 0, 255)


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:
        raise SystemExit("Pillow is required for graphics: pip install pillow") from exc
    return Image, ImageDraw, ImageFont


def font(size: int):
    _, _, ImageFont = _pil()
    try:
        return ImageFont.truetype(str(FONT_BOLD), size)
    except Exception:
        return ImageFont.load_default()


def _wrap(draw, text: str, fnt, max_width: int) -> list[str]:
    words, lines, cur = str(text).split(), [], ""
    for word in words:
        cand = f"{cur} {word}".strip()
        if cur and draw.textbbox((0, 0), cand, font=fnt)[2] > max_width:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def frame_at(src: Path, ts: float, out_png: Path) -> Path:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [ffmpeg(), "-nostdin", "-v", "error", "-y", "-ss", f"{max(0.0, ts):.3f}",
         "-i", str(src), "-frames:v", "1", str(out_png)],
        check=True, capture_output=True,
    )
    return out_png


def _cover(path: Path, width: int, height: int):
    Image, _, _ = _pil()
    img = Image.open(path).convert("RGB")
    scale = max(width / img.width, height / img.height)
    img = img.resize((max(width, int(img.width * scale + 0.5)),
                      max(height, int(img.height * scale + 0.5))), Image.LANCZOS)
    left = (img.width - width) // 2
    top = (img.height - height) // 2
    return img.crop((left, top, left + width, top + height))


def _shade(img, width: int, height: int):
    Image, ImageDraw, _ = _pil()
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    start = int(height * 0.35)
    for y in range(start, height):
        a = int(200 * (y - start) / max(1, height - start))
        draw.line([(0, y), (width, y)], fill=(0, 0, 0, a))
    return Image.alpha_composite(img.convert("RGBA"), overlay)


def _ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def make_intro(title: str, subtitle: str, bg_png: Path, out_mp4: Path,
               width: int, height: int, dur: float = 3.0, fps: int = 30) -> Path:
    Image, ImageDraw, _ = _pil()
    base = _shade(_cover(bg_png, width, height), width, height)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
           "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)]
    title_font = font(max(44, int(width * 0.062)))
    sub_font = font(max(20, int(width * 0.024)))
    frames = max(1, int(round(dur * fps)))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(frames):
            t = i / fps
            img = base.copy()
            draw = ImageDraw.Draw(img)
            rise = (1.0 - _ease_out(t / 0.55)) * height * 0.035
            alpha = int(255 * _ease_out(t / 0.40))
            x = int(width * 0.075)
            bar_y = int(height * 0.60 - rise)
            bar_w = int(width * 0.11 * _ease_out(t / 0.45))
            draw.rectangle([x, bar_y, x + bar_w, bar_y + max(4, int(height * 0.006))],
                           fill=GOLD[:3] + (alpha,))
            y = bar_y + int(height * 0.035)
            for line in _wrap(draw, title.upper(), title_font, int(width * 0.86))[:3]:
                draw.text((x, y), line, font=title_font, fill=(255, 255, 255, alpha))
                y += int(title_font.size * 1.10)
            if subtitle:
                sub_alpha = int(255 * _ease_out((t - 0.25) / 0.45))
                for line in _wrap(draw, subtitle, sub_font, int(width * 0.86))[:2]:
                    draw.text((x, y + int(height * 0.012)), line, font=sub_font,
                              fill=(224, 224, 224, sub_alpha))
                    y += int(sub_font.size * 1.25)
            proc.stdin.write(img.tobytes())
        proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        if proc.wait() != 0:
            raise SystemExit(f"intro encode failed: {err.decode('utf-8', 'replace')[-800:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
    return out_mp4


def make_title(title: str, subtitle: str, out_mp4: Path, width: int, height: int,
               dur: float = 3.0, fps: int = 30) -> Path:
    Image, ImageDraw, _ = _pil()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
           "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)]
    title_font = font(max(40, int(width * 0.052)))
    sub_font = font(max(18, int(width * 0.022)))
    frames = max(1, int(round(dur * fps)))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(frames):
            t = i / fps
            img = Image.new("RGBA", (width, height), (11, 11, 12, 255))
            draw = ImageDraw.Draw(img)
            alpha = int(255 * _ease_out(t / 0.35))
            lines = _wrap(draw, title.upper(), title_font, int(width * 0.84))[:3]
            block_h = len(lines) * int(title_font.size * 1.12)
            y = int((height - block_h) / 2) - int(height * 0.02)
            for line in lines:
                w = draw.textbbox((0, 0), line, font=title_font)[2]
                draw.text(((width - w) // 2, y), line, font=title_font, fill=(255, 255, 255, alpha))
                y += int(title_font.size * 1.12)
            bar_w = int(width * 0.09 * _ease_out(t / 0.45))
            draw.rectangle([(width - bar_w) // 2, y + int(height * 0.02),
                            (width + bar_w) // 2, y + int(height * 0.02) + max(3, int(height * 0.005))],
                           fill=GOLD[:3] + (alpha,))
            if subtitle:
                sw = draw.textbbox((0, 0), subtitle, font=sub_font)[2]
                draw.text(((width - sw) // 2, y + int(height * 0.055)), subtitle,
                          font=sub_font, fill=(210, 210, 210, alpha))
            proc.stdin.write(img.tobytes())
        proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        if proc.wait() != 0:
            raise SystemExit(f"outro encode failed: {err.decode('utf-8', 'replace')[-800:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
    return out_mp4


def make_lower_third(name: str, role: str, out_png: Path, width: int, height: int) -> Path:
    Image, ImageDraw, _ = _pil()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    name_font = font(max(22, int(width * 0.030)))
    role_font = font(max(15, int(width * 0.017)))
    pad = max(14, int(width * 0.018))
    name_w = draw.textbbox((0, 0), name, font=name_font)[2]
    role_w = draw.textbbox((0, 0), role, font=role_font)[2]
    box_w = max(name_w, role_w) + pad * 3
    box_h = int(name_font.size * 1.5 + role_font.size * 1.6) + pad
    x = int(width * 0.06)
    y = int(height * 0.72)
    draw.rectangle([x, y, x + box_w, y + box_h], fill=(12, 12, 14, 214))
    draw.rectangle([x, y, x + max(5, int(width * 0.006)), y + box_h], fill=GOLD)
    draw.text((x + pad * 2, y + int(pad * 0.6)), name, font=name_font, fill=(255, 255, 255, 255))
    draw.text((x + pad * 2, y + int(pad * 0.6) + int(name_font.size * 1.35)), role,
              font=role_font, fill=(200, 200, 200, 255))
    img.save(out_png)
    return out_png


def make_alpha_mov(png: Path, out_mov: Path, dur: float, fps: int = 30) -> Path:
    """Encode a PNG to a qtrle/argb video. Verified by ffprobe in the caller."""
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y", "-loop", "1", "-framerate", str(fps),
           "-i", str(png), "-t", f"{max(0.1, dur):.3f}", "-vf", "format=argb",
           "-c:v", "qtrle", "-pix_fmt", "argb", str(out_mov)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit(f"alpha overlay encode failed: {(p.stderr or '')[-800:]}")
    return out_mov
