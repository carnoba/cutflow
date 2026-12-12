from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import json
import subprocess
from pathlib import Path

from cutflow.utils import ensure_dir, ffmpeg, probe, duration_s, video_stream, safe_media_path, detect_best_encoder, display_size


def export_chapters(plan: dict, out_path: Path) -> Path | None:
    """Export YouTube-ready chapters from plan sections/acts."""
    sections = plan.get("sections") or []
    if not sections:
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


def _merge_adjacent_segments(segments: list[dict], gap: float = 0.35) -> list[dict]:
    if not segments:
        return []
    merged = [dict(segments[0])]
    for s in segments[1:]:
        a = merged[-1]
        same_src = str(a.get("src")) == str(s.get("src"))
        a_end = float(a.get("start", 0.0)) + float(a.get("dur", 0.0))
        s_start = float(s.get("start", 0.0))
        if same_src and 0 <= (s_start - a_end) <= gap:
            a["dur"] = round(float(s_start) + float(s.get("dur", 0.0)) - float(a.get("start", 0.0)), 3)
        else:
            merged.append(dict(s))
    return merged


def render_chunked(segments: list[dict], clips: list[Path], audio: Path, out: Path, workdir: Path,
                   aspect: str = "16:9", fps: int = 30, crf: int = 20, preset: str = "veryfast",
                   resolution: str = "1920x1080", batch_size: int = 25) -> dict:
    """Chunked render: accurate hybrid-seek segments, batched assembly, then mux audio."""
    segments = _merge_adjacent_segments(segments, gap=0.35)
    if not segments:
        raise SystemExit("no segments to render")

    if aspect == "9:16":
        W, H = 1080, 1920
    elif aspect == "1:1":
        W, H = 1080, 1080
    elif resolution == "source":
        info0 = probe(Path(segments[0]["src"]))
        W, H = display_size(video_stream(info0))
        W -= W % 2; H -= H % 2
    else:
        W, H = 1920, 1080

    ensure_dir(workdir)
    chunks_dir = ensure_dir(workdir / "chunks")
    enc_args = detect_best_encoder()
    batch_files = []

    for b, i0 in enumerate(range(0, len(segments), batch_size)):
        batch = segments[i0:i0 + batch_size]
        out_batch = chunks_dir / f"batch_{b:04d}.mp4"
        cmd = [ffmpeg(), "-y"]
        filter_parts = []
        concat_inputs = []
        for j, seg in enumerate(batch):
            src = str(Path(seg["src"]).resolve())
            start = float(seg.get("start", 0.0))
            dur = max(0.05, float(seg["dur"]))
            # hybrid seek: coarse pre-input, exact post-input trim + PTS reset (prevents repeat/stutter)
            seek_base = max(0.0, start - 2.0)
            in_ss = start - seek_base
            cmd += ["-ss", f"{seek_base:.3f}", "-i", src]
            filter_parts.append(
                f"[{j}:v]trim=start={in_ss:.3f}:duration={dur:.3f},setpts=PTS-STARTPTS,"
                f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p[v{j}]"
            )
            filter_parts.append(f"[{j}:a]atrim=start={in_ss:.3f}:duration={dur:.3f},asetpts=PTS-STARTPTS[a{j}]")
            concat_inputs.append(f"[v{j}][a{j}]")
        filter_parts.append("".join(concat_inputs) + f"concat=n={len(batch)}:v=1:a=1[v][a]")
        cmd += ["-filter_complex", ";".join(filter_parts), "-map", "[v]", "-map", "[a]"] + enc_args + ["-crf", str(crf), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_batch)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            # fallback: per-segment render (more robust for mixed/problem inputs)
            for j, seg in enumerate(batch):
                src = str(Path(seg["src"]).resolve())
                start = float(seg.get("start", 0.0)); dur = max(0.05, float(seg["dur"]))
                seek_base = max(0.0, start - 2.0); in_ss = start - seek_base
                chunk = chunks_dir / f"chunk_{i0+j:04d}.mp4"
                vf = (f"trim=start={in_ss:.3f}:duration={dur:.3f},setpts=PTS-STARTPTS,"
                      f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")
                af = f"atrim=start={in_ss:.3f}:duration={dur:.3f},asetpts=PTS-STARTPTS"
                cmd2 = [ffmpeg(), "-y", "-ss", f"{seek_base:.3f}", "-i", src, "-vf", vf, "-af", af] + enc_args + ["-crf", str(crf), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(chunk)]
                r2 = subprocess.run(cmd2, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if r2.returncode != 0:
                    raise SystemExit(f"segment {i0+j} failed:\n{((r2.stderr or '')+(r2.stdout or ''))[-1200:]}")
                batch_files.append(chunk)
            continue
        batch_files.append(out_batch)

    # concat batches
    concat_txt = workdir / "concat.txt"
    concat_txt.write_text("\n".join([f"file '{c.as_posix()}'" for c in batch_files]) + "\n", encoding="utf-8")
    assembled = workdir / "assembled.mp4"
    cmd = [ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(assembled)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        cmd = [ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-c:a", "aac", "-b:a", "160k", str(assembled)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise SystemExit(f"concat failed:\n{((p.stderr or '')+(p.stdout or ''))[-1200:]}")

    # final mux with supplied audio track (keeps A-roll / pre-mixed bed)
    ensure_dir(out.parent)
    cmd = [ffmpeg(), "-y", "-i", str(assembled), "-i", str(audio), "-map", "0:v", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit(f"mux failed:\n{((p.stderr or '')+(p.stdout or ''))[-1200:]}")

    for c in batch_files:
        try: c.unlink()
        except Exception: pass
    for pth in [concat_txt, assembled]:
        try: pth.unlink()
        except Exception: pass
    return {"out": str(out), "chunks": len(batch_files), "segments": len(segments), "workdir": str(workdir)}


def _append_slate(video: Path, slate: Path, out: Path) -> None:
    cmd = [ffmpeg(), "-y", "-i", str(video), "-i", str(slate), "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","160k","-movflags","+faststart", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        # fallback copy attempt
        import shutil; shutil.copyfile(video, out)


def main() -> None:
    ap = argparse.ArgumentParser(description="Chunked long-form render (normalize segments + concat + mux).")
    ap.add_argument("--segments-json", type=Path, required=True, help="JSON list [{src,start,dur}] or plan with timeline")
    ap.add_argument("--audio", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--aspect", default="16:9")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--resolution", default="1920x1080", help="WxH or 'source'")
    ap.add_argument("--batch-size", type=int, default=25)
    ap.add_argument("--max-source-minutes", type=float, default=None, help="keep only segments whose start is within first N source minutes")
    ap.add_argument("--intro-title", default=None)
    ap.add_argument("--intro-subtitle", default="")
    ap.add_argument("--outro-title", default=None)
    ap.add_argument("--outro-subtitle", default="")
    args = ap.parse_args()

    data = json.loads(args.segments_json.read_text(encoding="utf-8"))
    chapters = None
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
        segments = data

    if not segments:
        raise SystemExit("no segments to render")
    workdir = args.workdir or args.out.with_suffix(".work")
    res = render_chunked(segments, [Path(s["src"]) for s in segments], args.audio, args.out, workdir, aspect=args.aspect, fps=args.fps, resolution=args.resolution, batch_size=args.batch_size)
    if chapters:
        res["chapters"] = str(chapters)
    # optional intro/outro slates
    from cutflow.motion_graphics import render_title_slate_video
    from cutflow.utils import probe, video_stream, display_size
    final = Path(res["out"])
    try:
        _vs = video_stream(probe(final)); _W,_H = display_size(_vs)
    except Exception:
        _W,_H = (1920,1080)
    if args.intro_title:
        slate = workdir / "intro_slate.mp4"
        render_title_slate_video(args.intro_title, args.intro_subtitle or "", slate, width=_W, height=_H, duration=3.5, fps=args.fps, kind="intro")
        tmp = workdir / "with_intro.mp4"
        cmd = [ffmpeg(), "-y", "-i", str(slate), "-i", str(final), "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","160k","-movflags","+faststart", str(tmp)]
        pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if pr.returncode == 0 and tmp.exists():
            tmp.replace(final)
    if args.outro_title:
        slate = workdir / "outro_slate.mp4"
        render_title_slate_video(args.outro_title, args.outro_subtitle or "", slate, width=_W, height=_H, duration=3.5, fps=args.fps, kind="outro")
        tmp = workdir / "with_outro.mp4"
        _append_slate(final, slate, tmp)
        if tmp.exists() and tmp.stat().st_size > 1000:
            tmp.replace(final)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
