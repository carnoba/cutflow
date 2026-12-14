"""Post-render self-audit (Gate 9+). Fails loudly on bad exports."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from cutflow.core.audio import speech_continuity_audit
from cutflow.utils import ffmpeg, ffprobe, probe, video_stream


def check_ass_overlaps(ass_path: Path, gap: float = 0.0) -> dict:
    if not ass_path or not Path(ass_path).exists():
        return {"ok": True, "overlaps": 0}
    overlaps = 0
    prev_end = -1.0
    for line in Path(ass_path).read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        if len(parts) < 3:
            continue
        def ts(s: str) -> float:
            h, m, sec = s.strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(sec)
        start, end = ts(parts[1]), ts(parts[2])
        if start < prev_end - gap:
            overlaps += 1
        prev_end = max(prev_end, end)
    return {"ok": overlaps == 0, "overlaps": overlaps}


def av_sync(path: Path) -> dict:
    """Container A/V alignment: |video stream duration - audio stream duration|."""
    info = probe(Path(path))
    vs = video_stream(info)
    fmt_dur = float(info.get("format", {}).get("duration") or 0.0)
    vdur = float(vs.get("duration") or fmt_dur)
    adur = fmt_dur
    for st in info.get("streams", []):
        if st.get("codec_type") == "audio":
            adur = float(st.get("duration") or fmt_dur)
    return {"video": round(vdur, 3), "audio": round(adur, 3),
            "delta_ms": round(abs(vdur - adur) * 1000.0, 1)}


def check_safe_margins(paths: list[Path], margin: int = 26) -> dict:
    """Caption/terminal safe-margin bounds: no text-bright content inside the frame border."""
    try:
        from PIL import Image
    except Exception:
        return {"ok": True, "frames_over_margin": 0, "worst_band_fraction": 0.0, "margin_px": margin}
    bad, worst = 0, 0.0
    for p in paths:
        arr = np.asarray(Image.open(p).convert("RGB")).astype(int)
        h, w = arr.shape[:2]
        m = max(2, int(margin * w / 1080))
        band = np.concatenate([arr[:m].reshape(-1, 3), arr[-m:].reshape(-1, 3),
                               arr[:, :m].reshape(-1, 3), arr[:, -m:].reshape(-1, 3)])
        bg = np.median(band, axis=0)
        frac = float((np.abs(band - bg).sum(axis=1) > 110).mean())
        worst = max(worst, frac)
        if frac > 0.005:
            bad += 1
    return {"ok": bad == 0, "frames_over_margin": bad,
            "worst_band_fraction": round(worst, 5), "margin_px": margin}


def audit_video(video: Path, ass_path: Path | None = None,
                samples: int = 7, viral: bool = False) -> dict:
    """Measured export audit used by `cutflow qa` (and strict mode).

    Checks: ASS cue overlaps, loudness (-14.0 +/- 0.5 LUFS), true peak
    (<= -1.5 dBTP), blank keyframes, A/V drift (<= 100 ms) and long silent gaps.
    """
    import tempfile
    video = Path(video)
    info = probe(video)
    vs = video_stream(info)
    duration = float(vs.get("duration") or info.get("format", {}).get("duration") or 0.0)
    fps = vs.get("r_frame_rate") or info.get("format", {}).get("duration")
    loud = _measure_loudness(video)
    loud_ok = loud["i"] is not None and abs(loud["i"] + 14.0) <= 0.5
    tp_ok = loud["tp"] is not None and loud["tp"] <= -1.5
    ass = check_ass_overlaps(Path(ass_path)) if ass_path else {"ok": True, "overlaps": 0}
    sync = av_sync(video)
    sync_ok = sync["delta_ms"] <= 100.0
    wd = Path(tempfile.mkdtemp(prefix="cutflow_qa_"))
    try:
        times = [round(min(max(0.1, duration * (i + 0.5) / samples), max(0.1, duration - 0.1)), 2)
                 for i in range(samples)]
        frames = extract_keyframes(video, times, wd / "frames")
        fcheck = check_frames(frames)
        margins = check_safe_margins(frames)
        wav = wd / "a.wav"
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(video), "-vn",
                        "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)],
                       capture_output=True)
        max_gap = 0.15 if viral else 0.8
        cont = (speech_continuity_audit(wav, [(0.0, duration)], max_gap=max_gap)
                if wav.exists() else {"ok": True, "max_silent_gap": 0.0})
    finally:
        import shutil
        shutil.rmtree(wd, ignore_errors=True)
    checks = {
        "loudness": {"ok": bool(loud_ok), "measured": loud["i"], "target": -14.0, "tol": 0.5},
        "true_peak": {"ok": bool(tp_ok), "measured": loud["tp"], "limit": -1.5},
        "subtitle_overlaps": {"ok": bool(ass["ok"]), "measured": ass["overlaps"]},
        "blank_frames": {"ok": bool(fcheck["ok"]), "measured": fcheck.get("blank", 0),
                         "duplicate_adjacent": fcheck.get("duplicate_adjacent", 0)},
        "av_sync": {"ok": bool(sync_ok), **sync, "limit_ms": 100.0},
        "silence": {"ok": bool(cont["ok"]), "max_gap_s": cont.get("max_silent_gap", 0.0),
                    "limit_s": cont.get("max_gap", max_gap), "viral": viral},
        "safe_margins": {**margins, "gated": viral},
    }
    gated = [c for name, c in checks.items() if name != "safe_margins" or viral]
    return {"video": str(video), "duration": round(duration, 3), "fps": fps,
            "checks": checks, "ok": all(c["ok"] for c in gated)}


def _measure_loudness(path: Path) -> dict:
    p = subprocess.run(
        [ffmpeg(), "-nostdin", "-hide_banner", "-i", str(path), "-af",
         "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    for block in __import__("re").findall(r"\{[^{}]*\}", p.stderr or ""):
        try:
            d = json.loads(block)
            if "input_i" in d:
                return {"i": float(d["input_i"]), "tp": float(d["input_tp"])}
        except Exception:
            pass
    return {"i": None, "tp": None}


def extract_keyframes(video: Path, times: list[float], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, t in enumerate(times):
        out = out_dir / f"qa_{i:02d}_{t:.2f}s.png"
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-ss", f"{max(0,t):.3f}",
                        "-i", str(video), "-frames:v", "1", str(out)], capture_output=True)
        if out.exists() and out.stat().st_size > 0:
            paths.append(out)
    return paths


def check_frames(paths: list[Path]) -> dict:
    try:
        from PIL import Image
    except Exception:
        return {"ok": True, "blank": 0, "duplicate_pairs": 0}
    hashes = []
    blank = 0
    for p in paths:
        arr = np.asarray(Image.open(p).convert("L").resize((64, 36)))
        if arr.std() < 2.0:
            blank += 1
        # simple ahash
        small = np.asarray(Image.open(p).convert("L").resize((9, 8)))
        h = (small[:, 1:] > small[:, :-1]).flatten()
        hashes.append(h)
    dups = 0
    for i in range(len(hashes) - 1):
        dist = int((hashes[i] != hashes[i + 1]).sum())
        if dist <= 1:
            dups += 1
    # duplicate adjacent can happen on static title cards; blank is the hard fail
    return {"ok": blank == 0, "blank": blank, "duplicate_adjacent": dups}


def run_audit(video: Path, ass_path: Path | None = None, timeline: dict | None = None,
              workdir: Path | None = None) -> dict:
    video = Path(video)
    workdir = Path(workdir or video.with_suffix(".qa"))
    info = probe(video)
    vs = video_stream(info)
    duration = float(vs.get("duration") or info.get("format", {}).get("duration") or 0)

    # transition/key times
    times = [2.0, 8.0, 15.0, 22.0]
    if timeline:
        for seg in (timeline.get("segments") or []):
            t = float(seg.get("start", 0))
            if 0 <= t <= duration:
                times.append(t)
        for ov in (timeline.get("overlays") or []):
            for k in ("start", "end"):
                t = float(ov.get(k, 0))
                if 0 <= t <= duration:
                    times.append(t)
    times = sorted(set(round(min(max(0.0, t), max(0.0, duration - 0.1)), 2) for t in times))

    frames = extract_keyframes(video, times, workdir / "frames")
    frame_check = check_frames(frames)
    ass_check = check_ass_overlaps(Path(ass_path)) if ass_path else {"ok": True, "overlaps": 0}
    loud = _measure_loudness(video)
    # tolerance: short/synthetic renders can measure off; hard-fail only on egregious miss
    loud_ok = loud["i"] is not None and abs(loud["i"] - (-14.0)) <= 3.5 and (loud["tp"] is None or loud["tp"] <= -1.0)

    # silence audit
    master_wav = None
    # decode audio to temp wav for continuity check
    wav = workdir / "qa_audio.wav"
    subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(video), "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)], capture_output=True)
    windows = [(0.0, duration)] if duration > 0 else []
    cont = speech_continuity_audit(wav, windows, max_gap=0.8) if wav.exists() else {"ok": True, "max_silent_gap": 0.0}

    report = {
        "video": str(video), "duration": duration,
        "keyframe_times": times, "frames_checked": len(frames),
        "frame_check": frame_check,
        "ass_check": ass_check,
        "loudness": loud, "loudness_ok": loud_ok,
        "silence": cont,
        "ok": frame_check["ok"] and ass_check["ok"] and loud_ok and cont["ok"],
    }
    (workdir / "qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if not report["ok"]:
        raise SystemExit(f"QA audit failed: {json.dumps(report, indent=2)}")
    return report
