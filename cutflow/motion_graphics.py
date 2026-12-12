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


def render_subtitle_overlay_video(segments: list[dict], out: Path, width: int = 854, height: int = 480, fps: int = 30, style: str = "eye_comfort", max_words: int = 5) -> Path:
    """Render timed subtitle overlay video (black bg + caption pills). Overlay with colorkey."""
    from PIL import Image, ImageDraw
    import subprocess
    from cutflow.utils import ffmpeg
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    phrases = []
    for seg in segments:
        words = seg.get("words") or []
        if words:
            buf = []
            for w in words:
                buf.append(w)
                if len(buf) >= max_words:
                    phrases.append({"start": float(buf[0]["start"]), "end": float(buf[-1].get("end", buf[-1]["start"]+0.3)), "text": " ".join(x["word"].strip() for x in buf if x.get("word"))})
                    buf = []
            if buf:
                phrases.append({"start": float(buf[0]["start"]), "end": float(buf[-1].get("end", buf[-1]["start"]+0.3)), "text": " ".join(x["word"].strip() for x in buf if x.get("word"))})
        else:
            txt = str(seg.get("text","")).strip()
            if not txt: continue
            ws = txt.split()
            start = float(seg.get("start",0.0)); end = float(seg.get("end", start+1.0))
            dur = max(0.2, end-start); step = dur / max(1, len(ws))
            buf=[]; bs=start
            for i,w in enumerate(ws):
                buf.append(w)
                if len(buf)>=max_words or i==len(ws)-1:
                    be = min(end, bs + step*len(buf))
                    phrases.append({"start": bs, "end": be, "text": " ".join(buf)})
                    bs = be; buf=[]
    cleaned = []
    for ph in phrases:
        t = ph["text"].strip()
        if not t: continue
        s0 = max(0.0, float(ph["start"])); e0 = max(s0+0.2, float(ph["end"]))
        cleaned.append({"start": s0, "end": e0, "text": t})
    phrases = cleaned
    if not phrases:
        subprocess.run([ffmpeg(),"-y","-f","lavfi","-i",f"color=c=black:s={width}x{height}:r={fps}","-t","1","-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p",str(out)], capture_output=True, text=True)
        return out
    tmp = out.parent / (out.stem + "_caps"); tmp.mkdir(parents=True, exist_ok=True)
    black = tmp / "black.png"
    Image.new("RGB", (width, height), (0,0,0)).save(black)
    entries = []; cur = 0.0
    for i,ph in enumerate(phrases):
        s0,e0 = ph["start"], ph["end"]
        if s0 - cur > 0.05:
            entries.append((black, s0-cur))
        cap = tmp / f"cap_{i:04d}.png"
        pill = Image.new("RGBA", (width, height), (0,0,0,0))
        draw = ImageDraw.Draw(pill)
        text = ph["text"].replace("{","(").replace("}",")")
        font = _fit_font(draw, text, "arial.ttf", int(width*0.82), 42 if width < 1000 else 54, 22)
        bbox = draw.textbbox((0,0), text, font=font)
        tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
        x = (width-tw)//2; y = int(height*0.80) - th//2
        pad_x, pad_y = 24, 14
        draw.rectangle([x-pad_x, y-pad_y, x+tw+pad_x, y+th+pad_y], fill=(15,18,24,210))
        draw.rectangle([x-pad_x, y+th+pad_y-3, x+tw+pad_x, y+th+pad_y], fill=(246,211,101,230))
        draw.text((x,y), text, font=font, fill=(244,244,238,255))
        bg = Image.new("RGBA", (width, height), (0,0,0,255))
        Image.alpha_composite(bg, pill).convert("RGB").save(cap)
        entries.append((cap, max(0.2, e0-s0)))
        cur = e0
    concat = tmp / "concat.txt"
    lines = []
    for pth, dur in entries:
        lines.append(f"file '{pth.as_posix()}'")
        lines.append(f"duration {dur:.3f}")
    if entries:
        lines.append(f"file '{entries[-1][0].as_posix()}'")
    concat.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run([ffmpeg(), "-y", "-f","concat","-safe","0","-i",str(concat), "-vf", f"fps={fps},scale={width}:{height},format=yuv420p", "-c:v","libx264","-preset","veryfast","-crf","20","-an","-movflags","+faststart", str(out)], capture_output=True, text=True)
    return out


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



def _fit_font(draw, text: str, font_name: str, max_width: int, start_size: int, min_size: int = 24):
    from PIL import ImageFont
    size = start_size
    while size > min_size:
        try:
            font = ImageFont.truetype(font_name, size)
        except Exception:
            return ImageFont.load_default()
        bbox = draw.textbbox((0,0), text, font=font)
        if (bbox[2]-bbox[0]) <= max_width:
            return font
        size -= 2
    try:
        return ImageFont.truetype(font_name, min_size)
    except Exception:
        return ImageFont.load_default()


def render_caption_png(text: str, out: Path, width: int = 1080, height: int = 1920, style: str = "hormozi") -> Path:
    """Render a caption/title card as transparent PNG (works without libass)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as e:
        raise SystemExit("Pillow is required for caption PNGs: pip install pillow") from e
    img = Image.new("RGBA", (width, height), (0,0,0,0))
    draw = ImageDraw.Draw(img)
    base_size = 64 if style == "hormozi" else 48
    text = str(text).replace("{","(").replace("}",")")
    if style == "eye_comfort":
        # short phrase pill: soft off-white, dark rounded-ish pill, warm highlight accent
        font = _fit_font(draw, text, "arial.ttf", int(width*0.82), 56, 28)
        bbox = draw.textbbox((0,0), text, font=font)
        tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
        x = (width-tw)//2
        y = int(height*0.78) - th//2
        pad_x, pad_y = 28, 18
        draw.rectangle([x-pad_x, y-pad_y, x+tw+pad_x, y+th+pad_y], fill=(15,18,24,184))
        # gentle warm accent underline
        draw.rectangle([x-pad_x, y+th+pad_y-4, x+tw+pad_x, y+th+pad_y], fill=(246,211,101,220))
        draw.text((x,y), text, font=font, fill=(244,244,238,255))
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out)
        return out
    try:
        font = ImageFont.truetype("arial.ttf", base_size)
    except Exception:
        font = ImageFont.load_default()
    # simple wrapped text
    words = text.split()
    lines, line = [], ""
    for w in words:
        t = (line + " " + w).strip()
        bbox = draw.textbbox((0,0), t, font=font)
        if bbox[2]-bbox[0] > width*0.82 and line:
            lines.append(line); line = w
        else:
            line = t
    if line: lines.append(line)
    # fit any long line
    fitted = []
    for ln in lines[:4]:
        fitted.append((ln, _fit_font(draw, ln, "arial.ttf", int(width*0.82), base_size, 24)))
    total_h = sum((draw.textbbox((0,0), ln, font=f)[3]-draw.textbbox((0,0), ln, font=f)[1]) + 28 for ln,f in fitted)
    y = int(height*0.72) - total_h//4
    for ln, font in fitted:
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


def render_title_slate_video(title: str, subtitle: str, out: Path, width: int = 1920, height: int = 1080, duration: float = 3.5, fps: int = 30, kind: str = "outro") -> Path:
    """Animated intro/outro slate (PIL + FFmpeg). Auto-fits text, no drawtext dependency."""
    from PIL import Image, ImageDraw, ImageFont
    import subprocess
    from cutflow.utils import ffmpeg
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    W, H = width, height
    # dark gradient canvas
    bg = Image.new("RGBA", (W, H), (10, 12, 18, 255))
    draw_bg = ImageDraw.Draw(bg)
    for y in range(H):
        a = int(18 + 30 * (y / max(1, H)))
        draw_bg.line([(0, y), (W, y)], fill=(10 + a//6, 14 + a//8, 28 + a//3, 255))
    # glassmorphic card
    card_w, card_h = int(W*0.82), int(H*0.34)
    cx, cy = (W-card_w)//2, (H-card_h)//2
    card = Image.new("RGBA", (W, H), (0,0,0,0))
    dc = ImageDraw.Draw(card)
    dc.rectangle([cx, cy, cx+card_w, cy+card_h], fill=(255,255,255,22), outline=(120,255,200,90), width=2)
    # accent line
    dc.rectangle([W//2-140, cy+card_h-18, W//2+140, cy+card_h-14], fill=(120,255,200,220))
    # text layer (transparent, animated slide)
    txt = Image.new("RGBA", (W, H), (0,0,0,0))
    d = ImageDraw.Draw(txt)
    title = str(title)[:90]; subtitle = str(subtitle)[:120]
    max_w = int(W*0.78)
    font_big = _fit_font(d, title, "arial.ttf", max_w, 84 if W>=1280 else 56, 28)
    font_small = _fit_font(d, subtitle, "arial.ttf", max_w, 42 if W>=1280 else 30, 20)
    badge_font = _fit_font(d, (kind or "intro").upper(), "arial.ttf", int(W*0.3), 28, 16)
    badge = (kind or "intro").upper()
    bb = d.textbbox((0,0), badge, font=badge_font)
    bw,bh = bb[2]-bb[0], bb[3]-bb[1]
    bx, by = W//2-bw//2, cy+28
    d.rectangle([bx-18, by-10, bx+bw+18, by+bh+10], fill=(120,255,200,35), outline=(120,255,200,160), width=1)
    d.text((bx,by), badge, font=badge_font, fill=(180,255,220,255))
    tb = d.textbbox((0,0), title, font=font_big)
    tw, th = tb[2]-tb[0], tb[3]-tb[1]
    d.text(((W-tw)//2, cy + card_h//2 - th//2 - 6), title, font=font_big, fill=(245,245,245,255))
    sb = d.textbbox((0,0), subtitle, font=font_small)
    sw, sh = sb[2]-sb[0], sb[3]-sb[1]
    d.text(((W-sw)//2, cy + card_h//2 + th//2 + 10), subtitle, font=font_small, fill=(190,210,225,255))

    bg_path = out.with_name(out.stem + "_bg.png")
    card_path = out.with_name(out.stem + "_card.png")
    txt_path = out.with_name(out.stem + "_txt.png")
    Image.alpha_composite(bg, card).convert("RGB").save(bg_path)
    txt.save(txt_path)

    afade_out = max(0.1, duration-0.5)
    # kinetic text slide-in (ease-out approx) + fade; subtle whoosh/swell audio
    slide = "x='(W-w)/2 - 60*max(0,1-t/0.45)':y='(H-h)/2'"
    fc = (
        f"[0:v]scale={W}:{H},format=yuv420p,fade=t=in:st=0:d=0.35,fade=t=out:st={afade_out:.2f}:d=0.4[bg];"
        f"[1:v]scale={W}:{H},format=rgba,fade=t=in:st=0:d=0.35,fade=t=out:st={afade_out:.2f}:d=0.35[txt];"
        f"[bg][txt]overlay={slide}:enable='between(t,0,{duration:.2f})'[v];"
        f"[2:a]volume=0.10,afade=t=in:st=0:d=0.25,afade=t=out:st={afade_out:.2f}:d=0.35,lowpass=f=1200[a0];"
        f"[3:a]volume=0.03,afade=t=in:st=0:d=0.2,afade=t=out:st={afade_out:.2f}:d=0.4,highpass=f=1200,lowpass=f=5000[a1];"
        f"[a0][a1]amix=inputs=2:duration=first:normalize=0[a]"
    )
    cmd = [ffmpeg(), "-y", "-loop","1","-i",str(bg_path), "-loop","1","-i",str(txt_path),
           "-f","lavfi","-i",f"sine=frequency=180:sample_rate=44100:duration={duration}",
           "-f","lavfi","-i",f"anoisesrc=color=white:sample_rate=44100:amplitude=0.12:duration={duration}",
           "-filter_complex", fc,
           "-map","[v]","-map","[a]","-t",str(duration),"-r",str(fps),
           "-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","128k","-movflags","+faststart",str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    for pth in (bg_path, card_path, txt_path):
        try: pth.unlink()
        except Exception: pass
    if r.returncode != 0:
        # fallback simple slate
        from PIL import Image as _I
        _I.alpha_composite(bg, txt).convert("RGB").save(bg_path)
        cmd = [ffmpeg(), "-y", "-loop","1","-i",str(bg_path), "-f","lavfi","-i","anullsrc=r=44100:cl=stereo",
               "-filter_complex", f"[0:v]scale={W}:{H},format=yuv420p,fade=t=in:st=0:d=0.35,fade=t=out:st={afade_out:.2f}:d=0.4[v];[1:a]atrim=0:{duration},asetpts=PTS-STARTPTS[a]",
               "-map","[v]","-map","[a]","-t",str(duration),"-r",str(fps),"-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-shortest","-movflags","+faststart",str(out)]
        subprocess.run(cmd, capture_output=True, text=True)
        try: bg_path.unlink()
        except Exception: pass
    return out
