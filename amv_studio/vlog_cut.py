from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import re
import subprocess
from pathlib import Path

from amv_studio.utils import ensure_dir, ffmpeg, probe, duration_s, video_stream


def _silence_intervals(input_path: Path, noise_db: float = -30.0, min_silence: float = 0.35) -> list[tuple[float, float]]:
    cmd = [ffmpeg(), "-hide_banner", "-i", str(input_path), "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}", "-vn", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stderr or "") + "\n" + (p.stdout or "")
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    # some ffmpeg outputs silence_end without duration in same match; handle pairs
    pairs = []
    for i in range(min(len(starts), len(ends))):
        if ends[i] > starts[i]:
            pairs.append((starts[i], ends[i]))
    return pairs


def trim_silence(input_path: Path, out_path: Path, noise_db: float = -30.0, min_silence: float = 0.35, pad_ms: int = 120) -> dict:
    """Remove dead air while keeping speech padding. Returns kept segments."""
    input_path = Path(input_path)
    info = probe(input_path)
    dur = duration_s(info, video_stream(info))
    silences = _silence_intervals(input_path, noise_db=noise_db, min_silence=min_silence)
    pad = pad_ms / 1000.0

    # compute speech segments as inverse of silence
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
    # merge tiny gaps
    merged = []
    for s, e in keep:
        if e - s < 0.15:
            continue
        if merged and s - merged[-1][1] < 0.05:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    if not merged:
        merged = [(0.0, dur)]

    ensure_dir(out_path.parent)
    # build trim+concat filter (audio+video)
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
    return {"input": str(input_path), "out": str(out_path), "kept_segments": len(merged), "segments": [{"start": round(s,3), "end": round(e,3)} for s,e in merged]}


def assemble_aroll_broll(aroll: Path, broll_dir: Path, out: Path, broll_every: float = 8.0, broll_dur: float = 3.0) -> dict:
    """Keep A-roll audio continuous and overlay B-roll cutaways at intervals."""
    from amv_studio.utils import list_media
    aroll = Path(aroll)
    broll = list_media(Path(broll_dir))
    if not broll:
        raise SystemExit("no b-roll clips found")
    info = probe(aroll)
    dur = duration_s(info, video_stream(info))
    ensure_dir(out.parent)

    # build B-roll overlay inputs
    cmd = [ffmpeg(), "-y", "-i", str(aroll)]
    for b in broll:
        cmd += ["-i", str(b)]
    filters = []
    # keep a-roll video as base and a-roll audio
    filters.append("[0:v]setpts=PTS-STARTPTS[base]")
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
    v = sub.add_parser("vlog")
    v.add_argument("--aroll", type=Path, required=True)
    v.add_argument("--broll", type=Path, required=True)
    v.add_argument("--out", type=Path, required=True)
    v.add_argument("--broll-every", type=float, default=8.0)
    v.add_argument("--broll-dur", type=float, default=3.0)
    args = ap.parse_args()
    if args.cmd == "jumpcut":
        r = trim_silence(args.input, args.out, noise_db=args.noise_db, min_silence=args.min_silence, pad_ms=args.pad_ms)
        print(r)
    else:
        r = assemble_aroll_broll(args.aroll, args.broll, args.out, broll_every=args.broll_every, broll_dur=args.broll_dur)
        print(r)


if __name__ == "__main__":
    main()

