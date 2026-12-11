from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import json
import re
import subprocess
from pathlib import Path

from amv_studio.utils import dump_json, ffmpeg, ffprobe, probe, video_stream, audio_stream, duration_s, display_size, rotation_deg


def _run_text(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (p.stdout or "") + "\n" + (p.stderr or "")


def _blackdetect(path: Path) -> list[dict]:
    out = _run_text([ffmpeg(), "-v", "info", "-i", str(path), "-vf", "blackdetect=d=0.08:pix_th=0.10", "-an", "-f", "null", "-"])
    segs = []
    for m in re.finditer(r"black_start:(?P<s>[0-9.]+)\s+black_end:(?P<e>[0-9.]+)\s+black_duration:(?P<d>[0-9.]+)", out):
        segs.append({"start": float(m["s"]), "end": float(m["e"]), "duration": float(m["d"])})
    return segs


def _freezedetect(path: Path) -> list[dict]:
    out = _run_text([ffmpeg(), "-v", "info", "-i", str(path), "-vf", "freezedetect=n=-50dB:d=0.5", "-an", "-f", "null", "-"])
    segs = []
    for m in re.finditer(r"freeze_start:(?P<s>[0-9.]+).*?freeze_end:(?P<e>[0-9.]+)\s+freeze_duration:(?P<d>[0-9.]+)", out, re.S):
        segs.append({"start": float(m["s"]), "end": float(m["e"]), "duration": float(m["d"])})
    # simpler line-based parse
    if not segs:
        starts = [float(x) for x in re.findall(r"freeze_start: ([0-9.]+)", out)]
        ends = [float(x) for x in re.findall(r"freeze_end: ([0-9.]+)", out)]
        durs = [float(x) for x in re.findall(r"freeze_duration: ([0-9.]+)", out)]
        for s, e, d in zip(starts, ends, durs):
            segs.append({"start": s, "end": e, "duration": d})
    return segs


def _silencedetect(path: Path) -> list[dict]:
    out = _run_text([ffmpeg(), "-v", "info", "-i", str(path), "-af", "silencedetect=n=-35dB:d=0.5", "-vn", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    durs = [float(x) for x in re.findall(r"silence_duration: ([0-9.]+)", out)]
    segs = []
    for i in range(min(len(starts), len(ends), len(durs))):
        segs.append({"start": starts[i], "end": ends[i], "duration": durs[i]})
    return segs


def _astats(path: Path) -> dict:
    out = _run_text([ffmpeg(), "-v", "info", "-i", str(path), "-af", "astats=metadata=1:reset=0", "-vn", "-f", "null", "-"])
    # grab overall RMS/peak if present
    rms = re.findall(r"RMS level dB: ([-0-9.inf]+)", out)
    peak = re.findall(r"Peak level dB: ([-0-9.inf]+)", out)
    def _f(vals):
        for v in vals:
            if v not in ("-inf", "inf"):
                try:
                    return float(v)
                except ValueError:
                    pass
        return None
    return {"rms_db": _f(rms[-2:]) if rms else None, "peak_db": _f(peak[-2:]) if peak else None}


def _scene_count(path: Path, threshold: float = 0.30) -> int:
    out = _run_text([ffmpeg(), "-v", "info", "-i", str(path), "-vf", f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-"])
    return len(re.findall(r"Parsed_showinfo", out))


def inspect(video: Path, expect_aspect: str | None = None) -> dict:
    info = probe(video)
    vs = video_stream(info)
    au = audio_stream(info)
    dur = duration_s(info, vs)
    w, h = display_size(vs)
    rot = rotation_deg(vs)

    black = _blackdetect(video)
    freeze = _freezedetect(video)
    silence = _silencedetect(video) if au else []
    ast = _astats(video) if au else {}
    scenes = _scene_count(video)

    fps_raw = vs.get("avg_frame_rate", "0/1")
    try:
        num, den = fps_raw.split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except Exception:
        fps = 0.0

    issues = []
    if not au:
        issues.append("missing_audio_stream")
    if w % 2 or h % 2:
        issues.append("odd_dimensions")
    if abs(rot) % 360 not in (0,):
        # after encode should be normalized; metadata rotation left is a warning
        issues.append("rotation_metadata_present")
    if black:
        issues.append("black_segments_detected")
    if freeze:
        issues.append("freeze_segments_detected")
    if dur <= 0.1:
        issues.append("duration_too_short")
    if fps <= 0:
        issues.append("invalid_fps")

    if expect_aspect:
        aw, ah = (int(x) for x in expect_aspect.split(":"))
        expected = aw / ah
        actual = w / h if h else 0
        if abs(actual - expected) > 0.03:
            issues.append(f"aspect_mismatch_expected_{expect_aspect}")

    verdict = "PASS" if not issues else "WARN" if all(i in {"rotation_metadata_present","black_segments_detected","freeze_segments_detected"} for i in issues) else "FAIL"
    # simpler: hard fails only for fatal issues
    hard = {"missing_audio_stream", "duration_too_short", "invalid_fps"}
    verdict = "FAIL" if any(i in hard or i.startswith("aspect_mismatch") for i in issues) else ("WARN" if issues else "PASS")

    return {
        "file": str(video),
        "verdict": verdict,
        "duration_s": round(dur, 3),
        "width": w,
        "height": h,
        "fps": round(fps, 3),
        "fps_raw": fps_raw,
        "rotation_metadata_deg": rot,
        "has_audio": bool(au),
        "audio_codec": (au or {}).get("codec_name"),
        "video_codec": vs.get("codec_name"),
        "bit_rate": info.get("format", {}).get("bit_rate"),
        "black_segments": black,
        "freeze_segments": freeze,
        "silence_segments": silence,
        "audio_stats": ast,
        "scene_change_count": scenes,
        "issues": issues,
    }


def write_report_md(report: dict, out: Path) -> None:
    lines = [
        f"# Inspect Report: {Path(report['file']).name}",
        "",
        f"- Verdict: **{report['verdict']}**",
        f"- Duration: {report['duration_s']}s",
        f"- Resolution: {report['width']}x{report['height']} @ {report['fps']} fps ({report['fps_raw']})",
        f"- Video codec: {report['video_codec']} | Audio: {report['audio_codec']} | Bitrate: {report['bit_rate']}",
        f"- Rotation metadata: {report['rotation_metadata_deg']}Â°",
        f"- Scene changes: {report['scene_change_count']}",
        f"- Black segments: {len(report['black_segments'])} | Freeze segments: {len(report['freeze_segments'])} | Silence segments: {len(report['silence_segments'])}",
        f"- Issues: {', '.join(report['issues']) if report['issues'] else 'none'}",
        "",
        "## Details (JSON)",
        "```json",
        json.dumps(report, indent=2, ensure_ascii=False),
        "```",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Inspect a rendered video for common edit/render failures.")
    ap.add_argument("video", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="write JSON report")
    ap.add_argument("--md", type=Path, default=None, help="write Markdown report")
    ap.add_argument("--expect-aspect", default=None, help="e.g. 9:16 or 16:9")
    ap.add_argument("--strict", action="store_true", help="exit 2 on WARN/FAIL")
    args = ap.parse_args()

    report = inspect(args.video, expect_aspect=args.expect_aspect)
    if args.out:
        dump_json(args.out, report)
    if args.md:
        write_report_md(report, args.md)
    print(json.dumps({"verdict": report["verdict"], "issues": report["issues"], "duration_s": report["duration_s"], "resolution": f"{report['width']}x{report['height']}", "scene_changes": report["scene_change_count"]}, ensure_ascii=False))
    if args.strict and report["verdict"] != "PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    main()


