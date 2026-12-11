from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))


import argparse
import json
import subprocess
from pathlib import Path

from cutflow.utils import ensure_dir, ffmpeg, probe, duration_s, video_stream, safe_media_path, detect_best_encoder


def export_chapters(plan: dict, out_path: Path) -> Path | None:
    """Export YouTube-ready chapters from plan sections/acts."""
    sections = plan.get("sections") or []
    if not sections:
        # derive from timeline acts
        tl = plan.get("timeline") or []
        seen = set()
        for row in tl:
            act = row.get("act")
            if act and act not in seen:
                seen.add(act)
                sections.append({"title": act.replace("_", " ").title(), "t": float(row.get("t", 0))})
    if not sections:
        return None
    lines = []
    for s in sections:
        t = max(0, int(float(s.get("t", 0))))
        h = t // 3600
        m = (t % 3600) // 60
        sec = t % 60
        stamp = f"{h:02d}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"
        title = str(s.get("title") or "Section").strip()
        lines.append(f"{stamp} {title}")
    if not lines or not lines[0].startswith("00:00"):
        lines.insert(0, "00:00 Intro")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def render_chunked(segments: list[dict], clips: list[Path], audio: Path, out: Path, workdir: Path,
                   aspect: str = "16:9", fps: int = 30, crf: int = 20, preset: str = "veryfast") -> dict:
    """Two-stage chunked render: normalize segments then concat-copy, then mux audio."""
    if aspect == "9:16":
        W, H = 1080, 1920
    elif aspect == "1:1":
        W, H = 1080, 1080
    else:
        W, H = 1920, 1080

    ensure_dir(workdir)
    chunks_dir = ensure_dir(workdir / "chunks")
    chunk_files = []
    enc_args = detect_best_encoder()
    for i, seg in enumerate(segments):
        src = Path(seg["src"]).resolve()
        start = float(seg.get("start", 0.0))
        dur = float(seg["dur"])
        chunk = chunks_dir / f"chunk_{i:04d}.mp4"
        vf = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p"
        cmd = [ffmpeg(), "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
               "-vf", vf, "-an"] + enc_args + ["-crf", str(crf),
               "-movflags", "+faststart", str(chunk)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise SystemExit(f"chunk {i} failed:\n{((p.stderr or '')+(p.stdout or ''))[-1200:]}")
        chunk_files.append(chunk)

    # concat demuxer
    concat_txt = workdir / "concat.txt"
    concat_txt.write_text("\n".join([f"file '{c.as_posix()}'" for c in chunk_files]) + "\n", encoding="utf-8")
    silent = workdir / "silent.mp4"
    cmd = [ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(silent)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        # fallback re-encode concat
        cmd = [ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", str(silent)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise SystemExit(f"concat failed:\n{((p.stderr or '')+(p.stdout or ''))[-1200:]}")

    # final mux with audio
    ensure_dir(out.parent)
    cmd = [ffmpeg(), "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit(f"mux failed:\n{((p.stderr or '')+(p.stdout or ''))[-1200:]}")
    # auto-clean normalized chunks
    for c in chunk_files:
        try: c.unlink()
        except Exception: pass
    try: concat_txt.unlink()
    except Exception: pass
    try: silent.unlink()
    except Exception: pass
    return {"out": str(out), "chunks": len(chunk_files), "workdir": str(workdir)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Chunked long-form render (normalize segments + concat + mux).")
    ap.add_argument("--segments-json", type=Path, required=True, help="JSON list [{src,start,dur}] or plan with timeline")
    ap.add_argument("--audio", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--aspect", default="16:9")
    ap.add_argument("--fps", type=int, default=30)
    args = ap.parse_args()

    data = json.loads(args.segments_json.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "timeline" in data:
        plan = data
        segments = []
        for row in plan["timeline"]:
            src = row.get("clip_path") or row.get("src")
            if not src:
                continue
            segments.append({"src": src, "start": float(row.get("src_in", 0.0)), "dur": float(row.get("dur", 0.0))})
        chapters = export_chapters(plan, args.out.with_suffix(".chapters.txt"))
    else:
        plan = None
        segments = data
        chapters = None

    if not segments:
        raise SystemExit("no segments to render")
    workdir = args.workdir or args.out.with_suffix(".work")
    res = render_chunked(segments, [Path(s["src"]) for s in segments], args.audio, args.out, workdir, aspect=args.aspect, fps=args.fps)
    if chapters:
        res["chapters"] = str(chapters)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()

