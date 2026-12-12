from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import os
import re
import subprocess
from pathlib import Path

from cutflow.utils import ensure_dir, ffmpeg, probe, duration_s, video_stream


def _silence_intervals(input_path: Path, noise_db: float = -30.0, min_silence: float = 0.35) -> list[tuple[float, float]]:
    cmd = [ffmpeg(), "-hide_banner", "-i", str(input_path), "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}", "-vn", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stderr or "") + "\n" + (p.stdout or "")
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    pairs = []
    for i in range(min(len(starts), len(ends))):
        if ends[i] > starts[i]:
            pairs.append((starts[i], ends[i]))
    return pairs


def _norm_text(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower()).strip()


def _similar(a: str, b: str) -> float:
    A = set(_norm_text(a).split()); B = set(_norm_text(b).split())
    if not A or not B:
        return 0.0
    return len(A & B) / max(1, len(A | B))


def dedupe_retakes(segments: list[dict], transcript_segments: list[dict] | None = None, sim_threshold: float = 0.72) -> list[dict]:
    """Drop earlier repeated takes when nearby segments have highly similar text."""
    if not transcript_segments:
        return segments
    enriched = []
    for s in segments:
        t0, t1 = float(s["start"]), float(s["end"])
        texts = [t.get("text", "") for t in transcript_segments if not (float(t.get("end", 0)) < t0 or float(t.get("start", 0)) > t1)]
        enriched.append({**s, "text": " ".join(texts).strip()})
    keep = []
    i = 0
    while i < len(enriched):
        cur = enriched[i]
        j = i + 1
        dropped = False
        while j < len(enriched) and float(enriched[j]["start"]) - float(cur["end"]) < 45.0:
            if _similar(cur.get("text", ""), enriched[j].get("text", "")) >= sim_threshold and len(_norm_text(cur.get("text", ""))) >= 12:
                dropped = True
                break
            j += 1
        if not dropped:
            keep.append({k: v for k, v in cur.items() if k != "text"})
        i += 1
    return keep or segments


def snap_to_silence(segments: list[dict], silences: list[tuple[float, float]], window: float = 0.4) -> list[dict]:
    """Snap boundaries to silence valleys to avoid mid-word cuts."""
    edges = sorted(set([x for s, e in silences for x in (s, e)]))
    def snap(x: float) -> float:
        for e in edges:
            if abs(e - x) <= window:
                return max(0.0, e)
        return max(0.0, x)
    out = []
    for seg in segments:
        s = snap(float(seg["start"]))
        e = snap(float(seg["end"]))
        if e - s >= 0.2:
            out.append({"start": round(s, 3), "end": round(e, 3)})
    return out or segments


def select_by_budget(segments: list[dict], target_seconds: float | None = None) -> list[dict]:
    """Keep highest-value segments to fit target duration, preserving chronology."""
    if not target_seconds or target_seconds <= 0:
        return segments
    total = sum(float(s["end"]) - float(s["start"]) for s in segments)
    if total <= target_seconds:
        return segments
    scored = []
    n = len(segments)
    for i, s in enumerate(segments):
        dur = float(s["end"]) - float(s["start"])
        pos = i / max(1, n - 1)
        narrative = 1.0 - abs(pos - 0.45)
        score = dur * (0.8 + 0.6 * narrative)
        scored.append((score, i, s))
    keep_idx = set()
    acc = 0.0
    for score, i, s in sorted(scored, key=lambda x: (-x[0], x[1])):
        dur = float(s["end"]) - float(s["start"])
        if acc < target_seconds or not keep_idx:
            keep_idx.add(i); acc += dur
        if acc >= target_seconds:
            break
    keep_idx.add(0)
    out = [s for i, s in enumerate(segments) if i in keep_idx]
    acc = 0.0; trimmed = []
    for s in out:
        dur = float(s["end"]) - float(s["start"])
        if acc + dur <= target_seconds * 1.05:
            trimmed.append(s); acc += dur
    return trimmed or out


def _auto_transcribe(input_path: Path) -> list[dict] | None:
    """Auto-run faster-whisper when available (chunked VAD). Returns segments or None."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception:
        return None
    try:
        model = WhisperModel(os.environ.get("CUTFLOW_WHISPER_MODEL","base"), device="cpu", compute_type="int8")
        import numpy as _np, subprocess as _sp, tempfile as _tf, os as _os
        from cutflow.utils import ffmpeg as _ff
        tmpwav = _tf.NamedTemporaryFile(suffix='.wav', delete=False); tmpwav.close()
        try:
            _sp.run([_ff(), '-y','-v','error','-i',str(input_path),'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',tmpwav.name], capture_output=True, text=True)
            audio = _np.fromfile(tmpwav.name, dtype=_np.int16)[44:].astype(_np.float32)/32768.0
        finally:
            try: _os.unlink(tmpwav.name)
            except Exception: pass
        segs, _info = model.transcribe(audio, vad_filter=True)
        out = []
        for seg in segs:
            txt = (seg.text or "").strip()
            if txt:
                out.append({"start": float(seg.start), "end": float(seg.end), "text": txt})
        return out or None
    except Exception:
        return None


def trim_silence(input_path: Path, out_path: Path, noise_db: float = -30.0, min_silence: float = 0.35, pad_ms: int = 120,
                 target_minutes: float | None = None, transcript_segments: list[dict] | None = None, auto_transcribe: bool = True) -> dict:
    """Remove dead air while keeping speech padding. Returns kept segments."""
    input_path = Path(input_path)
    info = probe(input_path)
    dur = duration_s(info, video_stream(info))
    silences = _silence_intervals(input_path, noise_db=noise_db, min_silence=min_silence)
    pad = pad_ms / 1000.0

    keep = []
    cur = 0.0
    for s, e in silences:
        s2 = max(0.0, s + pad)
        e2 = min(dur, e - pad)
        if s2 > cur:
            keep.append((cur, s2))
        cur = max(cur, e2)
    if cur < dur:
        keep.append((cur, dur))

    merged = []
    for s, e in keep:
        if e - s < 0.15:
            continue
        if merged and s - merged[-1][1] < 0.35:  # merge adjacent <0.35s to avoid stutter
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    if not merged:
        merged = [(0.0, dur)]

    snapped = snap_to_silence([{"start": s, "end": e} for s, e in merged], silences, window=0.4)
    if transcript_segments is None and auto_transcribe:
        transcript_segments = _auto_transcribe(input_path)
    # snap to whisper sentence/phrase boundaries (never cut mid-speech)
    if transcript_segments:
        bounds = sorted(set([float(t.get("start",0.0)) for t in transcript_segments] + [float(t.get("end",0.0)) for t in transcript_segments]))
        snapped2 = []
        for seg in snapped:
            s0,e0 = float(seg["start"]), float(seg["end"])
            for b in bounds:
                if abs(b-s0) <= 0.6: s0 = b; break
            for b in bounds:
                if abs(b-e0) <= 0.6: e0 = b; break
            if e0-s0 >= 0.3:
                snapped2.append({"start": round(max(0,s0),3), "end": round(e0,3)})
        snapped = snapped2 or snapped
    snapped = dedupe_retakes(snapped, transcript_segments=transcript_segments)
    target_seconds = (target_minutes * 60.0) if target_minutes else None
    snapped = select_by_budget(snapped, target_seconds=target_seconds)
    merged = [(float(s["start"]), float(s["end"])) for s in snapped]

    ensure_dir(out_path.parent)
    parts_v = []
    parts_a = []
    for i, (s, e) in enumerate(merged):
        parts_v.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts_a.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{i}]")
    concat_v = "".join(f"[v{i}]" for i in range(len(merged)))
    concat_a = "".join(f"[a{i}]" for i in range(len(merged)))
    fc = ";".join(parts_v + parts_a + [f"{concat_v}concat=n={len(merged)}:v=1:a=0[v]", f"{concat_a}concat=n={len(merged)}:v=0:a=1[a]"])
    cmd = [ffmpeg(), "-y", "-i", str(input_path), "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(out_path)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = ((p.stderr or "") + (p.stdout or ""))[-1500:]
        raise SystemExit(f"jumpcut failed:\n{tail}")
    return {"input": str(input_path), "out": str(out_path), "kept_segments": len(merged), "segments": [{"start": round(s, 3), "end": round(e, 3)} for s, e in merged]}


def assemble_aroll_broll(aroll: Path, broll_dir: Path, out: Path, broll_every: float = 8.0, broll_dur: float = 3.0) -> dict:
    """Keep A-roll audio continuous and overlay B-roll cutaways at intervals."""
    from cutflow.utils import list_media
    aroll = Path(aroll)
    broll = list_media(Path(broll_dir))
    if not broll:
        raise SystemExit("no b-roll clips found")
    info = probe(aroll)
    dur = duration_s(info, video_stream(info))
    ensure_dir(out.parent)

    cmd = [ffmpeg(), "-y", "-i", str(aroll)]
    for b in broll:
        cmd += ["-i", str(b)]
    filters = ["[0:v]setpts=PTS-STARTPTS[base]"]
    last = "[base]"
    t = broll_every
    idx = 0
    n_b = len(broll)
    overlays = 0
    while t + 0.2 < dur and overlays < 30:
        bi = 1 + (idx % n_b)
        end = min(dur - 0.1, t + broll_dur)
        filters.append(f"[{bi}:v]trim=0:{end-t:.3f},setpts=PTS+{t:.3f}/{1},scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1[b{idx}]")
        filters.append(f"{last}[b{idx}]overlay=0:0:enable='between(t,{t:.3f},{end:.3f})'[v{idx}]")
        last = f"[v{idx}]"
        t += broll_every + broll_dur
        idx += 1
        overlays += 1
    fc = ";".join(filters) + (f";{last}copy[vout]" if last != "[base]" else ";[base]copy[vout]")
    cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = ((p.stderr or "") + (p.stdout or ""))[-1500:]
        raise SystemExit(f"vlog assembly failed:\n{tail}")
    return {"out": str(out), "aroll": str(aroll), "broll_clips": len(broll), "cutaways": overlays}


def main() -> None:
    ap = argparse.ArgumentParser(description="Jump-cut silence trimming and A-roll/B-roll assembly.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("jumpcut")
    j.add_argument("--input", type=Path, required=True)
    j.add_argument("--out", type=Path, required=True)
    j.add_argument("--noise-db", type=float, default=-30.0)
    j.add_argument("--min-silence", type=float, default=0.35)
    j.add_argument("--pad-ms", type=int, default=120)
    j.add_argument("--target-minutes", type=float, default=None, help="compress to target duration (e.g. 12)")
    v = sub.add_parser("vlog")
    v.add_argument("--aroll", type=Path, required=True)
    v.add_argument("--broll", type=Path, required=True)
    v.add_argument("--out", type=Path, required=True)
    v.add_argument("--broll-every", type=float, default=8.0)
    v.add_argument("--broll-dur", type=float, default=3.0)
    args = ap.parse_args()
    if args.cmd == "jumpcut":
        r = trim_silence(args.input, args.out, noise_db=args.noise_db, min_silence=args.min_silence, pad_ms=args.pad_ms, target_minutes=args.target_minutes)
        print(r)
    else:
        r = assemble_aroll_broll(args.aroll, args.broll, args.out, broll_every=args.broll_every, broll_dur=args.broll_dur)
        print(r)


if __name__ == "__main__":
    main()
