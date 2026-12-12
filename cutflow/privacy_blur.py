from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

from cutflow.utils import ensure_dir, ffmpeg, safe_media_path

SENSITIVE_WORDS = {
    "password", "passcode", "otp", "pin", "cvv", "card", "bank", "account",
    "address", "phone", "number", "email", "secret", "code", "id", "ssn", "license",
}


def detect_sensitive_speech(transcript_segments: list[dict]) -> list[dict]:
    flags = []
    for seg in transcript_segments or []:
        text = str(seg.get("text", ""))
        low = text.lower()
        hits = [w for w in SENSITIVE_WORDS if re.search(rf"\b{re.escape(w)}\b", low)]
        if hits:
            flags.append({
                "type": "speech_sensitive",
                "start": round(float(seg.get("start", 0.0)), 3),
                "end": round(float(seg.get("end", 0.0)), 3),
                "reason": f"speech contains: {', '.join(sorted(set(hits)))}",
                "text_preview": text[:120],
                "suggested_action": "review_and_blur_or_mute",
            })
    return flags


def detect_sensitive_visuals(video: Path, sample_every: float = 15.0, max_samples: int = 24) -> list[dict]:
    """Lightweight heuristic: flag frames with screen/card-like bright rectangular regions."""
    try:
        import numpy as np
        from PIL import Image
    except Exception:
        return []
    video = safe_media_path(video)
    # get duration via ffprobe
    from cutflow.utils import probe, video_stream, duration_s
    info = probe(video)
    dur = duration_s(info, video_stream(info))
    times = []
    t = 5.0
    while t < max(5.0, dur - 2.0) and len(times) < max_samples:
        times.append(t)
        t += sample_every
    flags = []
    for ts in times:
        # extract frame
        cmd = [ffmpeg(), "-v", "error", "-ss", str(max(0, ts-0.5)), "-i", str(video), "-ss", "0.5", "-frames:v", "1", "-vf", "scale=320:-2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        p = subprocess.run(cmd, capture_output=True)
        if p.returncode != 0 or not p.stdout:
            continue
        # infer dimensions from a probe-like fallback: try common width 320
        # decode by trying to find height
        raw = p.stdout
        w = 320
        if len(raw) % (w*3) != 0:
            continue
        h = len(raw) // (w*3)
        arr = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        gray = arr.mean(axis=2)
        bright = gray > 210
        frac = float(bright.mean())
        # look for bright rectangular-ish region
        if frac > 0.08 and frac < 0.65:
            ys, xs = np.where(bright)
            if len(xs) < 50:
                continue
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            bw, bh = x1-x0, y1-y0
            if bw < 40 or bh < 30:
                continue
            aspect = bw / max(1, bh)
            rectangular = 0.4 <= aspect <= 3.5
            area = (bw*bw)/(w*h)
            if rectangular and 0.03 < (bw*bh)/(w*h) < 0.7:
                # save preview
                flags.append({
                    "type": "visual_sensitive_candidate",
                    "start": round(max(0.0, ts-1.0), 3),
                    "end": round(min(dur, ts+2.0), 3),
                    "reason": "bright rectangular screen/card-like region detected",
                    "suggested_box": {"x": round(x0/w,4), "y": round(y0/h,4), "w": round(bw/w,4), "h": round(bh/h,4)},
                    "suggested_action": "review_and_blur",
                })
    # de-dup overlapping
    merged = []
    for f in flags:
        if merged and f["start"] <= merged[-1]["end"] + 1.0:
            merged[-1]["end"] = max(merged[-1]["end"], f["end"])
        else:
            merged.append(f)
    return merged[:12]


def scan_sensitive_moments(video: Path, transcript_segments: list[dict] | None = None) -> list[dict]:
    flags = []
    flags.extend(detect_sensitive_speech(transcript_segments or []))
    flags.extend(detect_sensitive_visuals(video))
    return flags


def _blur_filter(box: dict, W: int, H: int) -> str:
    x = box.get("x", 0.0); y = box.get("y", 0.0); w = box.get("w", 0.2); h = box.get("h", 0.2)
    # support normalized (0-1) or pixels
    if 0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1:
        px, py, pw, ph = int(x*W), int(y*H), int(w*W), int(h*H)
    else:
        px, py, pw, ph = int(x), int(y), int(w), int(h)
    px = max(0, min(px, W-2)); py = max(0, min(py, H-2))
    pw = max(2, min(pw, W-px)); ph = max(2, min(ph, H-py))
    style = box.get("style", "gaussian")
    start = float(box.get("start", 0.0)); end = float(box.get("end", 999999.0))
    enable = f"between(t,{start:.3f},{end:.3f})"
    if style == "pixelate":
        return f"[0:v]split=2[base][tmp];[tmp]crop={pw}:{ph}:{px}:{py},scale=iw/20:ih/20:flags=neighbor,scale={pw}:{ph}:flags=neighbor[blurred];[base][blurred]overlay={px}:{py}:enable='{enable}'"
    # gaussian blur
    return f"[0:v]split=2[base][tmp];[tmp]crop={pw}:{ph}:{px}:{py},boxblur=20:2[blurred];[base][blurred]overlay={px}:{py}:enable='{enable}'"


def apply_blur_regions(input_video: Path, out_video: Path, blur_regions: list[dict], width: int | None = None, height: int | None = None) -> dict:
    input_video = safe_media_path(input_video)
    out_video = Path(out_video); ensure_dir(out_video.parent)
    # probe size
    from cutflow.utils import probe, video_stream, display_size
    info = probe(input_video)
    vs = video_stream(info)
    W, H = display_size(vs)
    if not blur_regions:
        # no-op copy
        cmd = [ffmpeg(), "-y", "-i", str(input_video), "-c", "copy", str(out_video)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise SystemExit((p.stderr or p.stdout)[-800:])
        return {"out": str(out_video), "regions": 0}

    # chain overlays sequentially
    cmd = [ffmpeg(), "-y", "-i", str(input_video)]
    filter_parts = []
    last = "[0:v]"
    for i, box in enumerate(blur_regions):
        x = box.get("x", 0.0); y = box.get("y", 0.0); w = box.get("w", 0.2); h = box.get("h", 0.2)
        if 0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1:
            px, py, pw, ph = int(x*W), int(y*H), int(w*W), int(h*H)
        else:
            px, py, pw, ph = int(x), int(y), int(w), int(h)
        px = max(0, min(px, W-2)); py = max(0, min(py, H-2))
        pw = max(2, min(pw, W-px)); ph = max(2, min(ph, H-py))
        style = box.get("style", "gaussian")
        start = float(box.get("start", 0.0)); end = float(box.get("end", 999999.0))
        enable = f"between(t,{start:.3f},{end:.3f})"
        base = f"base{i}"; tmp = f"tmp{i}"; blur = f"blur{i}"; outl = f"v{i}"
        if style == "pixelate":
            filt = f"scale=iw/20:ih/20:flags=neighbor,scale={pw}:{ph}:flags=neighbor"
        else:
            filt = "boxblur=10:1"
        filter_parts.append(f"{last}split=2[{base}][{tmp}];[{tmp}]crop={pw}:{ph}:{px}:{py},{filt}[{blur}];[{base}][{blur}]overlay={px}:{py}:enable='{enable}'[{outl}]")
        last = f"[{outl}]"
    cmd += ["-filter_complex", ";".join(filter_parts), "-map", last, "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", str(out_video)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit((p.stderr or p.stdout)[-1200:])
    return {"out": str(out_video), "regions": len(blur_regions)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Scan/apply privacy blur regions.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("video", type=Path)
    s.add_argument("--out", type=Path, default=None)
    b = sub.add_parser("blur")
    b.add_argument("video", type=Path)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--blur", action="append", default=[], help="start=..,end=..,x=..,y=..,w=..,h=..,style=gaussian|pixelate")
    args = ap.parse_args()
    if args.cmd == "scan":
        flags = scan_sensitive_moments(args.video)
        if args.out:
            args.out.write_text(json.dumps(flags, indent=2), encoding="utf-8")
        print(json.dumps({"count": len(flags), "flags": flags}, ensure_ascii=False))
    else:
        regions = []
        for spec in args.blur:
            d = {}
            for part in spec.split(","):
                if "=" in part:
                    k,v = part.split("=",1); d[k.strip()] = v.strip()
            for k in ("start","end","x","y","w","h"):
                if k in d: d[k] = float(d[k])
            d.setdefault("style","gaussian")
            regions.append(d)
        res = apply_blur_regions(args.video, args.out, regions)
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
