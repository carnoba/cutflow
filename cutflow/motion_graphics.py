from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
from pathlib import Path

from cutflow.utils import ensure_dir


def _require_pil():
    try:
        from PIL import Image, ImageDraw, ImageFont  # noqa: F401
        return True
    except Exception:
        return False


def _font(size: int):
    from PIL import ImageFont
    for name in ["arialbd.ttf", "Arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


def make_lower_third(text: str, subtext: str, out: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
    if not _require_pil():
        raise SystemExit("Pillow not installed. Install: pip install pillow")
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 60
    box_h = 140
    y0 = h - pad - box_h
    d.rounded_rectangle([pad, y0, w - pad, y0 + box_h], radius=18, fill=(10, 10, 10, 190))
    d.rectangle([pad, y0, pad + 10, y0 + box_h], fill=(255, 70, 70, 255))
    d.text((pad + 30, y0 + 20), text, font=_font(48), fill=(255, 255, 255, 255))
    if subtext:
        d.text((pad + 30, y0 + 78), subtext, font=_font(30), fill=(220, 220, 220, 255))
    ensure_dir(out.parent)
    img.save(out)
    return out


def make_title_card(title: str, subtitle: str, out: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
    if not _require_pil():
        raise SystemExit("Pillow not installed. Install: pip install pillow")
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # semi backdrop
    d.rectangle([0, int(h * 0.35), w, int(h * 0.68)], fill=(0, 0, 0, 140))
    # center text (approx)
    title_font = _font(72)
    sub_font = _font(38)
    d.text((w * 0.1, h * 0.42), title, font=title_font, fill=(255, 255, 255, 255))
    if subtitle:
        d.text((w * 0.1, h * 0.54), subtitle, font=sub_font, fill=(255, 220, 120, 255))
    ensure_dir(out.parent)
    img.save(out)
    return out


def make_callout(text: str, out: Path, size: tuple[int, int] = (1080, 300)) -> Path:
    if not _require_pil():
        raise SystemExit("Pillow not installed. Install: pip install pillow")
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([20, 40, w - 20, h - 40], radius=28, fill=(255, 245, 90, 235))
    d.text((60, h * 0.38), text, font=_font(52), fill=(15, 15, 15, 255))
    ensure_dir(out.parent)
    img.save(out)
    return out


def make_progress_bar(out: Path, size: tuple[int, int] = (1920, 1080), progress: float = 0.35) -> Path:
    if not _require_pil():
        raise SystemExit("Pillow not installed. Install: pip install pillow")
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 80
    y = h - 70
    d.rounded_rectangle([pad, y, w - pad, y + 16], radius=8, fill=(255, 255, 255, 60))
    fill_w = pad + int((w - 2 * pad) * max(0.0, min(progress, 1.0)))
    d.rounded_rectangle([pad, y, fill_w, y + 16], radius=8, fill=(255, 80, 80, 240))
    ensure_dir(out.parent)
    img.save(out)
    return out


def overlay_filter(overlay_path: Path, x: str = "0", y: str = "0", start: float = 0.0, end: float | None = None) -> str:
    p = Path(overlay_path).as_posix().replace(":", "\\:")
    enable = f"between(t,{start:.3f},{end:.3f})" if end is not None else f"gte(t,{start:.3f})"
    return f"movie='{p}'[ov];[in][ov]overlay={x}:{y}:enable='{enable}'"


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate motion-graphics overlay PNGs (lower third/title/callout/progress).")
    ap.add_argument("kind", choices=["lower-third", "title", "callout", "progress"])
    ap.add_argument("--text", default="")
    ap.add_argument("--subtext", default="")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--progress", type=float, default=0.35)
    args = ap.parse_args()
    size = (args.width, args.height)
    if args.kind == "lower-third":
        make_lower_third(args.text or "Title", args.subtext, args.out, size=size)
    elif args.kind == "title":
        make_title_card(args.text or "Title", args.subtext, args.out, size=size)
    elif args.kind == "callout":
        make_callout(args.text or "Callout", args.out, size=(args.width, args.height))
    else:
        make_progress_bar(args.out, size=size, progress=args.progress)
    print(f"overlay -> {args.out}")


if __name__ == "__main__":
    main()



def render_caption_png(text: str, out: Path, width: int = 1080, height: int = 1920, style: str = "hormozi") -> Path:
    """Render a caption/title card as transparent PNG (works without libass)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as e:
        raise SystemExit("Pillow is required for caption PNGs: pip install pillow") from e
    img = Image.new("RGBA", (width, height), (0,0,0,0))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 64 if style=="hormozi" else 48)
        font_small = ImageFont.truetype("arial.ttf", 40)
    except Exception:
        font = ImageFont.load_default(); font_small = font
    text = str(text).replace("{","(").replace("}",")")
    # simple wrapped text
    words = text.split()
    lines, line = [], ""
    for w in words:
        t = (line + " " + w).strip()
        bbox = draw.textbbox((0,0), t, font=font)
        if bbox[2]-bbox[0] > width*0.84 and line:
            lines.append(line); line = w
        else:
            line = t
    if line: lines.append(line)
    y = int(height*0.72)
    for ln in lines[:4]:
        bbox = draw.textbbox((0,0), ln, font=font)
        tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
        x = (width-tw)//2
        pad = 16
        draw.rectangle([x-pad, y-pad, x+tw+pad, y+th+pad], fill=(0,0,0,170))
        draw.text((x,y), ln, font=font, fill=(255,255,255,255))
        y += th + 28
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def render_title_slate_video(title: str, subtitle: str, out: Path, width: int = 1920, height: int = 1080, duration: float = 3.0, fps: int = 30, kind: str = "outro") -> Path:
    """Render an animated intro/outro title slate (PIL + FFmpeg) with fade and subtle audio swell."""
    from PIL import Image, ImageDraw, ImageFont
    import subprocess
    from cutflow.utils import ffmpeg
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), (12, 14, 18))
    draw = ImageDraw.Draw(img)
    try:
        font_big = ImageFont.truetype("arial.ttf", 84)
        font_small = ImageFont.truetype("arial.ttf", 42)
    except Exception:
        font_big = ImageFont.load_default(); font_small = font_big
    title = str(title)[:80]; subtitle = str(subtitle)[:120]
    tb = draw.textbbox((0,0), title, font=font_big)
    tw, th = tb[2]-tb[0], tb[3]-tb[1]
    draw.text(((width-tw)//2, height//2 - th), title, font=font_big, fill=(245,245,245))
    sb = draw.textbbox((0,0), subtitle, font=font_small)
    sw, sh = sb[2]-sb[0], sb[3]-sb[1]
    draw.text(((width-sw)//2, height//2 + 20), subtitle, font=font_small, fill=(180,220,255))
    draw.rectangle([width//2-140, height//2 + 90, width//2+140, height//2 + 94], fill=(120,255,200))
    tmp_png = out.with_suffix('.png')
    img.save(tmp_png)
    afade_out = max(0.1, duration-0.5)
    cmd = [ffmpeg(), "-y", "-loop","1","-i",str(tmp_png), "-f","lavfi","-i",f"sine=frequency=220:sample_rate=44100:duration={duration}",
           "-filter_complex", f"[0:v]scale={width}:{height},format=yuv420p,fade=t=in:st=0:d=0.4,fade=t=out:st={afade_out:.2f}:d=0.4[v];[1:a]volume=0.06,afade=t=in:st=0:d=0.3,afade=t=out:st={afade_out:.2f}:d=0.4[a]",
           "-map","[v]","-map","[a]","-t",str(duration),"-r",str(fps),"-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","128k","-movflags","+faststart",str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    try: tmp_png.unlink()
    except Exception: pass
    if r.returncode != 0:
        cmd = [ffmpeg(), "-y", "-loop","1","-i",str(tmp_png), "-f","lavfi","-i","anullsrc=r=44100:cl=stereo","-filter_complex", f"[0:v]scale={width}:{height},format=yuv420p,fade=t=in:st=0:d=0.4,fade=t=out:st={afade_out:.2f}:d=0.4[v];[1:a]atrim=0:{duration},asetpts=PTS-STARTPTS[a]", "-map","[v]","-map","[a]","-t",str(duration),"-r",str(fps),"-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-shortest","-movflags","+faststart",str(out)]
        subprocess.run(cmd, capture_output=True, text=True)
    return out
