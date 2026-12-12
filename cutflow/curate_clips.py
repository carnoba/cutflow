from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import math
import subprocess
from pathlib import Path

import numpy as np

from cutflow.utils import display_size, dump_json, duration_s, ffmpeg, list_media, probe, rotation_deg, video_stream


def sample_frames(path: Path, n: int = 5, w: int = 160, h: int = 90) -> np.ndarray:
    """Sample n frames at deterministic timestamps. Returns (n,h,w,3) uint8."""
    info = probe(path)
    vs = video_stream(info)
    dur = duration_s(info, vs)
    if dur <= 0.05:
        raise SystemExit(f"clip too short: {path}")
    frames = []
    for i in range(n):
        t = dur * (i + 1) / (n + 1)
        cmd = [
            ffmpeg(), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path),
            "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=area",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        p = subprocess.run(cmd, capture_output=True)
        if p.returncode != 0 or len(p.stdout) < w * h * 3:
            # fallback: first decodable frame
            cmd = [ffmpeg(), "-v", "error", "-i", str(path), "-frames:v", "1",
                   "-vf", f"scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
            p = subprocess.run(cmd, capture_output=True)
        if len(p.stdout) < w * h * 3:
            raise SystemExit(f"failed to sample frames from {path}")
        frames.append(np.frombuffer(p.stdout[: w * h * 3], dtype=np.uint8).reshape(h, w, 3))
    return np.stack(frames, axis=0)


def dhash(frame_rgb: np.ndarray, size: int = 8) -> int:
    g = (0.299 * frame_rgb[..., 0] + 0.587 * frame_rgb[..., 1] + 0.114 * frame_rgb[..., 2]).astype(np.float32)
    h, w = g.shape
    ys = np.linspace(0, h - 1, size).astype(int)
    xs = np.linspace(0, w - 1, size + 1).astype(int)
    small = g[np.ix_(ys, xs)]
    diff = small[:, 1:] > small[:, :-1]
    bits = 0
    for bit in diff.flatten():
        bits = (bits << 1) | int(bit)
    return bits


def hamming64(a: int, b: int) -> int:
    return int((int(a) ^ int(b)).bit_count())


def motion_score(frames: np.ndarray) -> float:
    g = (0.299 * frames[..., 0] + 0.587 * frames[..., 1] + 0.114 * frames[..., 2]).astype(np.float32)
    diffs = np.abs(np.diff(g, axis=0))
    return float(np.mean(diffs)) if diffs.size else 0.0


def sharpness_score(frame_rgb: np.ndarray) -> float:
    g = (0.299 * frame_rgb[..., 0] + 0.587 * frame_rgb[..., 1] + 0.114 * frame_rgb[..., 2]).astype(np.float32)
    pad = np.pad(g, 1, mode="edge")
    lap = (pad[0:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, 0:-2] + pad[1:-1, 2:] - 4 * pad[1:-1, 1:-1])
    return float(np.var(lap))


def brightness_score(frame_rgb: np.ndarray) -> float:
    g = 0.299 * frame_rgb[..., 0] + 0.587 * frame_rgb[..., 1] + 0.114 * frame_rgb[..., 2]
    return float(np.mean(g))


def energy_tag(motion: float, sharpness: float) -> str:
    score = motion + min(sharpness, 2000) / 400.0
    if score >= 18:
        return "high_action"
    if score >= 8:
        return "medium"
    return "calm"


def analyze_clip(path: Path) -> dict:
    info = probe(path)
    vs = video_stream(info)
    dur = duration_s(info, vs)
    w, h = display_size(vs)
    frames = sample_frames(path, n=5)
    mid = frames[len(frames) // 2]
    motion = round(motion_score(frames), 4)
    sharp = round(sharpness_score(mid), 2)
    return {
        "path": str(path),
        "duration_s": round(dur, 4),
        "width": w,
        "height": h,
        "source_width": int(vs.get("width", w)),
        "source_height": int(vs.get("height", h)),
        "rotation_deg": rotation_deg(vs),
        "fps": vs.get("avg_frame_rate", "0/1"),
        "motion": motion,
        "sharpness": sharp,
        "brightness": round(brightness_score(mid), 2),
        "energy": energy_tag(motion, sharp),
        "dhashes": [format(dhash(frames[i]), "016x") for i in range(len(frames))],
    }


def _too_similar(a: dict, b: dict, max_hamming: int) -> tuple[bool, str]:
    ah = [int(x, 16) for x in a["dhashes"]]
    bh = [int(x, 16) for x in b["dhashes"]]
    min_d = min(hamming64(x, y) for x in ah for y in bh)
    if min_d <= max_hamming:
        return True, f"dhash_min={min_d}<={max_hamming}"
    if abs(a["motion"] - b["motion"]) < 0.15 and abs(a["brightness"] - b["brightness"]) < 2.0 and min_d <= max_hamming + 4:
        return True, f"motion/brightness close, dhash_min={min_d}"
    return False, ""



def _trim_static_edges(path: Path, dur: float, threshold: float = 1.2, min_keep: float = 0.8) -> tuple[float, float]:
    """Trim static/empty head/tail where subject/motion drops out."""
    start = 0.0
    end = dur
    def motion_at(t: float, window: float = 0.8) -> float:
        t = max(0.0, min(t, max(0.0, dur - window)))
        cmd = [ffmpeg(), "-v", "info", "-ss", f"{t:.3f}", "-i", str(path), "-t", f"{window:.2f}",
               "-vf", "signalstats,metadata=print:file=-", "-f", "null", "-"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
            out = (r.stderr or "") + "\n" + (r.stdout or "")
            ydifs = [float(x) for x in re.findall(r"lavfi\\.signalstats\\.YDIF=([0-9.]+)", out)]
            return max(ydifs) if ydifs else 99.0
        except Exception:
            return 99.0
    if dur > threshold + min_keep and motion_at(max(0.0, dur - threshold)) < 1.5:
        end = max(min_keep, dur - threshold)
    if end - start > threshold + min_keep and motion_at(0.0) < 1.5:
        start = min(end - min_keep, threshold)
    return (round(start,3), round(max(min_keep, end-start),3))

def curate(paths: list[Path], target_count: int, dedup_hamming: int = 10) -> dict:
    clips = [analyze_clip(p) for p in paths]
    max_motion = max((c["motion"] for c in clips), default=1.0) or 1.0
    max_sharp = max((c["sharpness"] for c in clips), default=1.0) or 1.0
    for c in clips:
        motion_n = c["motion"] / max_motion
        sharp_n = min(c["sharpness"] / max_sharp, 1.0)
        bright_n = 1.0 - min(abs(c["brightness"] - 110) / 110, 1.0)
        c["score"] = round(0.55 * motion_n + 0.30 * sharp_n + 0.15 * bright_n, 5)

    ranked = sorted(clips, key=lambda c: (-c["score"], c["path"]))
    selected: list[dict] = []
    rejected: list[dict] = []
    for c in ranked:
        if len(selected) >= target_count:
            rejected.append({**c, "reject_reason": "target_count_reached"})
            continue
        reason = None
        for s in selected:
            dup, why = _too_similar(c, s, dedup_hamming)
            if dup:
                reason = f"near-duplicate of {Path(s['path']).name}: {why}"
                break
        if reason:
            rejected.append({**c, "reject_reason": reason})
        else:
            selected.append(c)

    # fill if over-pruned (keep unique paths only)
    if len(selected) < min(target_count, len(clips)):
        used = {s["path"] for s in selected}
        for c in ranked:
            if c["path"] in used:
                continue
            selected.append({**c, "dedup_relaxed": True})
            used.add(c["path"])
            if len(selected) >= min(target_count, len(clips)):
                break

    return {
        "input_count": len(clips),
        "selected_count": len(selected),
        "rejected_count": len(rejected),
        "dedup_hamming_threshold": dedup_hamming,
        "selected": selected,
        "rejected": rejected,
    }


def make_contact_sheet(clips: list[dict], out: Path, cols: int = 4, thumb_w: int = 320, thumb_h: int = 180) -> Path:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as e:
        raise SystemExit("Contact sheet requires Pillow. Install: pip install pillow") from e
    rows_n = max(1, math.ceil(len(clips) / cols))
    pad = 10
    label_h = 56
    W = cols * thumb_w + (cols + 1) * pad
    H = rows_n * (thumb_h + label_h) + (rows_n + 1) * pad
    sheet = Image.new("RGB", (W, H), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None
    for idx, clip in enumerate(clips):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (thumb_h + label_h + pad)
        # grab frame
        try:
            frame = sample_frames(Path(clip["path"]), n=1, w=thumb_w, h=thumb_h)[0]
            img = Image.fromarray(frame)
        except Exception:
            img = Image.new("RGB", (thumb_w, thumb_h), (40, 40, 40))
        sheet.paste(img, (x, y))
        label = f"#{idx} {Path(clip['path']).name[:18]} | {clip['duration_s']:.1f}s | m={clip['motion']:.1f} | {clip.get('energy','') }"
        draw.rectangle([x, y + thumb_h, x + thumb_w, y + thumb_h + label_h], fill=(30, 30, 36))
        draw.text((x + 4, y + thumb_h + 6), label[:52], fill=(240, 240, 240), font=font)
        draw.text((x + 4, y + thumb_h + 24), f"bri={clip.get('brightness',0):.0f} sharp={clip.get('sharpness',0):.0f}", fill=(180, 220, 180), font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Score, rank, and perceptually dedupe video clips for editing.")
    ap.add_argument("input", type=Path, help="video file or folder of clips")
    ap.add_argument("--out", type=Path, required=True, help="output JSON plan")
    ap.add_argument("--target-count", type=int, default=24, help="max clips to select")
    ap.add_argument("--dedup-hamming", type=int, default=10, help="dHash distance <= threshold is duplicate")
    ap.add_argument("--contact-sheet", type=Path, default=None, help="optional storyboard contact sheet PNG")
    args = ap.parse_args()
    result = curate(list_media(args.input), target_count=args.target_count, dedup_hamming=args.dedup_hamming)
    if args.contact_sheet:
        sheet = make_contact_sheet(result["selected"], args.contact_sheet)
        result["contact_sheet"] = str(sheet)
    dump_json(args.out, result)
    print(f"selected={result['selected_count']}/{result['input_count']} rejected={result['rejected_count']} -> {args.out}")


if __name__ == "__main__":
    main()




