from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import wave
from pathlib import Path

import numpy as np

from amv_studio.utils import dump_json, ensure_dir, ffmpeg, run


def _decode_mono(audio: Path, sr: int, out_wav: Path) -> np.ndarray:
    cmd = [ffmpeg(), "-y", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", str(sr), str(out_wav)]
    run(cmd)
    with wave.open(str(out_wav), "rb") as wf:
        n = wf.getnframes()
        data = np.frombuffer(wf.readframes(n), dtype=np.int16)
    if data.size == 0:
        raise SystemExit("decoded audio is empty")
    return data.astype(np.float32) / 32768.0


def _low_band(y: np.ndarray, sr: int, lo: float = 30.0, hi: float = 150.0) -> np.ndarray:
    spec = np.fft.rfft(y)
    freqs = np.fft.rfftfreq(len(y), 1 / sr)
    mask = (freqs >= lo) & (freqs <= hi)
    out = np.zeros_like(spec)
    out[mask] = spec[mask]
    return np.fft.irfft(out, n=len(y)).astype(np.float32)


def _rms_env(y: np.ndarray, hop: int) -> np.ndarray:
    frames = len(y) // hop
    if frames <= 0:
        raise SystemExit("audio too short")
    y = y[: frames * hop].reshape(frames, hop)
    return np.sqrt(np.mean(y * y, axis=1) + 1e-9)


def _smooth(x: np.ndarray, k: int = 3) -> np.ndarray:
    if k <= 1:
        return x
    pad = k // 2
    xp = np.pad(x, (pad, pad), mode="edge")
    return np.convolve(xp, np.ones(k) / k, mode="valid")


def _estimate_bpm(env: np.ndarray, hop_s: float) -> float:
    # autocorrelation over plausible BPM range 70-180
    x = env - np.mean(env)
    if np.allclose(x, 0):
        return 120.0
    ac = np.correlate(x, x, mode="full")[len(x) - 1 :]
    ac = ac / (ac[0] + 1e-9)
    lo = int(round(60 / 180 / hop_s))
    hi = int(round(60 / 70 / hop_s))
    hi = min(hi, len(ac) - 1)
    if hi <= lo:
        return 120.0
    lag = lo + int(np.argmax(ac[lo : hi + 1]))
    bpm = 60.0 / (lag * hop_s)
    # fold to common range
    while bpm < 80:
        bpm *= 2
    while bpm > 180:
        bpm /= 2
    return float(round(bpm, 2))


def _pick_peaks(env: np.ndarray, hop_s: float, min_gap_s: float, threshold: float) -> list[int]:
    peaks: list[int] = []
    last = -10**9
    min_gap = max(1, int(round(min_gap_s / hop_s)))
    for i in range(1, len(env) - 1):
        if env[i] < threshold:
            continue
        if env[i] >= env[i - 1] and env[i] >= env[i + 1]:
            if i - last >= min_gap:
                peaks.append(i)
                last = i
            elif peaks and env[i] > env[peaks[-1]]:
                peaks[-1] = i
                last = i
    return peaks


def analyze(audio: Path, workdir: Path, min_gap: float = 0.22) -> dict:
    sr = 22050
    hop = 220  # 10ms
    hop_s = hop / sr
    ensure_dir(workdir)
    y = _decode_mono(audio, sr, workdir / "_decode.wav")
    low = _low_band(y, sr)
    env = _smooth(_rms_env(low, hop), 3)
    full = _smooth(_rms_env(y, hop), 3)

    # normalize robustly
    def norm(x: np.ndarray) -> np.ndarray:
        s = np.percentile(x, 99)
        return np.clip(x / (s + 1e-9), 0, 1)

    kick_env = norm(env)
    energy_env = norm(full)
    bpm = _estimate_bpm(kick_env, hop_s)

    # strong kick peaks
    kthr = float(max(0.25, np.percentile(kick_env, 75) * 0.85))
    kick_peaks = _pick_peaks(kick_env, hop_s, min_gap, kthr)

    # beat grid from BPM, then snap to nearest strong onset within 80ms
    period = 60.0 / bpm
    # phase: pick offset that maximizes kick energy on grid
    best_phase, best_score = 0.0, -1.0
    phase_step = 0.01
    p = 0.0
    while p < period:
        score = 0.0
        t = p
        while t < len(kick_env) * hop_s:
            idx = int(round(t / hop_s))
            if 0 <= idx < len(kick_env):
                score += float(kick_env[idx])
            t += period
        if score > best_score:
            best_score, best_phase = score, p
        p += phase_step

    grid = []
    t = best_phase
    dur = len(kick_env) * hop_s
    while t < dur:
        grid.append(round(t, 4))
        t += period

    # snap grid points to nearby kick peaks (<=80ms) for "cuts land on hits"
    snapped = []
    for g in grid:
        gi = int(round(g / hop_s))
        window = int(round(0.08 / hop_s))
        best_i, best_v = gi, -1.0
        for i in range(max(0, gi - window), min(len(kick_env), gi + window + 1)):
            if kick_env[i] > best_v:
                best_v, best_i = float(kick_env[i]), i
        snapped_t = round(best_i * hop_s, 4)
        snapped.append({"grid_s": g, "snap_s": snapped_t, "err_ms": round((snapped_t - g) * 1000, 2), "env": round(float(kick_env[best_i]), 4)})

    # recommended cut points: snapped beats that are strong enough, min gap enforced
    cuts = []
    last = -999.0
    for row in snapped:
        t = row["snap_s"]
        if row["env"] < 0.18:
            continue
        if t - last < min_gap:
            continue
        cuts.append(t)
        last = t

    # fallback: if too few cuts, use kick peaks directly
    if len(cuts) < 8:
        cuts = [round(i * hop_s, 4) for i in kick_peaks]

    return {
        "audio": str(audio),
        "sr": sr,
        "hop": hop,
        "duration_s": round(dur, 4),
        "bpm": bpm,
        "period_s": round(period, 4),
        "phase_s": round(best_phase, 4),
        "kick_peaks_s": [round(i * hop_s, 4) for i in kick_peaks],
        "beat_grid_s": grid,
        "snapped_beats": snapped,
        "recommended_cut_s": cuts,
        "energy": {
            "fps": round(1 / hop_s, 3),
            "kick_env": [round(float(x), 4) for x in kick_env[::1]],  # 100fps
            "global_env": [round(float(x), 4) for x in energy_env[::1]],
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Analyze audio for BPM, kick/onset hits, and beat-synced cut points.")
    ap.add_argument("audio", type=Path, help="input audio/video file")
    ap.add_argument("--out", type=Path, required=True, help="output JSON path")
    ap.add_argument("--workdir", type=Path, default=None, help="working dir for temp decode (default: <out>.work)")
    ap.add_argument("--min-gap", type=float, default=0.22, help="minimum seconds between cuts")
    ap.add_argument("--drum-stem", type=Path, default=None, help="use an existing drums stem for tighter kick/snare locking")
    ap.add_argument("--use-drum-stem", action="store_true", help="auto-separate stems with Demucs and analyze drums.wav")
    ap.add_argument("--demucs-model", default="htdemucs")
    ap.add_argument("--demucs-device", default="cpu")
    args = ap.parse_args()
    workdir = args.workdir or args.out.with_suffix(".work")
    analysis_audio = args.audio
    if args.drum_stem:
        analysis_audio = args.drum_stem
    elif args.use_drum_stem:
        from amv_studio.stems import separate_stems
        stems = separate_stems(args.audio, workdir / "stems", model=args.demucs_model, device=args.demucs_device, two_stems="drums")
        drums = stems.get("stems", {}).get("drums")
        if not drums:
            # htdemucs may name differently when not two-stems
            drums = next((v for k, v in stems.get("stems", {}).items() if "drum" in k.lower()), None)
        if not drums:
            raise SystemExit("demucs did not produce a drums stem; pass --drum-stem manually")
        analysis_audio = Path(drums)
    result = analyze(analysis_audio, workdir, min_gap=args.min_gap)
    result["source_audio"] = str(args.audio)
    result["analysis_audio"] = str(analysis_audio)
    dump_json(args.out, result)
    print(f"bpm={result['bpm']} period={result['period_s']}s cuts={len(result['recommended_cut_s'])} duration={result['duration_s']}s -> {args.out}")


if __name__ == "__main__":
    main()



