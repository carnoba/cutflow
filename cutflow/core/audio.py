"""Audio craft: J/L cuts, ducked music, two-pass loudnorm, limiter.

Speech is assembled in numpy from per-segment source windows so audio cuts can
sit ahead of or behind picture cuts. The video pass never touches audio.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from cutflow.core.timeline import Timeline
from cutflow.utils import ffmpeg

SR = 44100
_FADE = int(SR * 0.006)


def _decode(path: Path, start: float, dur: float, sr: int = SR) -> np.ndarray:
    cmd = [ffmpeg(), "-nostdin", "-v", "error",
           "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.01, dur):.3f}",
           "-i", str(path), "-vn", "-ac", "2", "-ar", str(sr),
           "-f", "s16le", "pipe:1"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return np.zeros((0, 2), dtype=np.float32)
    raw = p.stdout[: len(p.stdout) - (len(p.stdout) % 4)]
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0


def _fit(a: np.ndarray, n: int) -> np.ndarray:
    if len(a) >= n:
        return a[:n].copy()
    out = np.zeros((n, 2), dtype=np.float32)
    out[: len(a)] = a
    return out


def _fade_edges(a: np.ndarray) -> np.ndarray:
    n = min(_FADE, len(a) // 2)
    if n > 0:
        ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
        a[:n] *= ramp
        a[-n:] *= ramp[::-1]
    return a


def _db(x: float) -> float:
    return 10.0 ** (x / 20.0)


def build_speech(tl: Timeline) -> tuple[np.ndarray, int]:
    """Continuous speech: always sourced from the speaker (seg.src).

    Layout changes (split/PiP/B-roll) affect video only. This prevents B-roll
    visual switches from muting the speaker's voice.
    """
    total = int(round(tl.duration * SR))
    speech = np.zeros((total, 2), dtype=np.float32)
    jl = 0
    for seg in tl.segments:
        n = int(round(seg.audio_dur * SR))
        if n <= 0:
            continue
        chunk = _decode(seg.src, seg.src_audio_in, seg.audio_dur + 0.02)
        chunk = _fit(chunk, n)
        if seg.gain_db:
            chunk *= _db(seg.gain_db)
        if abs(seg.audio_start - seg.start) > 0.01:
            jl += 1
        start = int(round(seg.audio_start * SR))
        end = min(total, start + n)
        if end > start:
            speech[start:end] += _fade_edges(chunk[: end - start])
    return speech, jl


def _music_bed(tl: Timeline, total: int) -> np.ndarray:
    if not tl.music:
        return np.zeros((total, 2), dtype=np.float32)
    bed = _decode(Path(tl.music["path"]), 0.0, tl.duration + 0.1)
    if len(bed) == 0:
        raise SystemExit(f"music has no decodable audio: {tl.music['path']}")
    reps = int(math.ceil(total / len(bed)))
    bed = np.tile(bed, (reps, 1))[:total]
    return bed * _db(float(tl.music.get("gain_db", -18.0)))


def _duck(music: np.ndarray, speech: np.ndarray, duck_db: float) -> np.ndarray:
    """Frame-wise speech activity -> smoothed gain curve, applied per sample."""
    hop = int(SR * 0.05)
    mono = speech.mean(axis=1)
    frames = max(1, len(mono) // hop)
    rms = np.sqrt(np.mean(mono[: frames * hop].reshape(frames, hop) ** 2, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-9)
    target = np.where(db > -38.0, _db(duck_db), 1.0).astype(np.float32)
    gain = np.ones(frames, dtype=np.float32)
    attack = 1.0 - math.exp(-0.05 / 0.08)
    release = 1.0 - math.exp(-0.05 / 0.35)
    for i in range(1, frames):
        coef = attack if target[i] < gain[i - 1] else release
        gain[i] = gain[i - 1] + (target[i] - gain[i - 1]) * coef
    curve = np.repeat(gain, hop)
    if len(curve) < len(music):
        curve = np.pad(curve, (0, len(music) - len(curve)), mode="edge")
    return music * curve[: len(music), None]


def _sfx_bed(tl: Timeline, total: int) -> np.ndarray:
    bed = np.zeros((total, 2), dtype=np.float32)
    if not tl.sfx:
        return bed
    from cutflow import sfx_engine
    generators = dict(getattr(sfx_engine, "GENERATORS", {}))
    generators.setdefault("pop", generators.get("ui_pop"))
    for cue in tl.sfx:
        kind = str(cue.get("kind") or cue.get("type") or "").lower()
        if kind not in generators or generators[kind] is None:
            raise SystemExit(f"unknown sfx kind: {kind}")
        fn = generators[kind]
        dur = cue.get("duration")
        chunk = (fn(duration=float(dur), sr=SR) if dur else fn(sr=SR)).astype(np.float32)
        gain = cue.get("gain_db")
        if gain is not None:
            chunk = chunk * _db(float(gain))
        start = int(round(float(cue.get("t", 0.0)) * SR))
        end = min(total, start + len(chunk))
        if end <= start:
            continue
        bed[start:end, 0] += chunk[: end - start]
        bed[start:end, 1] += chunk[: end - start]
    return bed


def _write_wav(path: Path, audio: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(audio, -1.0, 1.0)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((pcm * 32767.0).astype(np.int16).tobytes())
    return path


def speech_continuity_audit(master_wav: Path, windows: list[tuple[float, float]],
                            max_gap: float = 1.2, floor_db: float = -45.0) -> dict:
    """Gate 9: fail if captioned/speech windows contain a long silent hole."""
    with wave.open(str(master_wav), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
        ch = max(1, w.getnchannels())
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32).reshape(-1, ch) / 32768.0
    mono = audio.mean(axis=1)
    hop = max(1, int(sr * 0.05))
    frames = len(mono) // hop
    if frames == 0:
        return {"ok": True, "max_silent_gap": 0.0}
    rms = np.sqrt(np.mean(mono[: frames * hop].reshape(frames, hop) ** 2, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-9)
    worst = 0.0
    for start_s, end_s in windows:
        s = max(0, int(start_s / 0.05))
        e = min(frames, int(end_s / 0.05))
        if e <= s:
            continue
        gap = 0.0
        for i in range(s, e):
            if db[i] < floor_db:
                gap += 0.05
                worst = max(worst, gap)
            else:
                gap = 0.0
    return {"ok": worst <= max_gap, "max_silent_gap": round(worst, 3), "max_gap": max_gap}


def measure_loudness(path: Path, target: float = -14.0, tp: float = -1.5) -> dict:
    p = subprocess.run(
        [ffmpeg(), "-nostdin", "-hide_banner", "-i", str(path), "-af",
         f"loudnorm=I={target}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if p.returncode != 0:
        raise SystemExit(f"loudnorm analysis failed: {(p.stderr or '')[-800:]}")
    for block in re.findall(r"\{[^{}]*\}", p.stderr or ""):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if "input_i" in data:
            return data
    raise SystemExit("loudnorm analysis produced no JSON")


def loudnorm(src: Path, out: Path, target: float = -14.0, tp: float = -1.5) -> dict:
    """Two-pass loudnorm + alimiter. No silent bypass: measurement must parse.

    A linear loudnorm pass to the exact target then a peak limiter lands ~0.5 LU
    quiet, because the limiter shaves the loudest transients. Aim the linear pass
    hot so the delivered master lands on target; if the limiter still eats more
    than 0.8 LU (transient-heavy music beds), redo the pass in dynamic mode,
    which compresses instead of clipping its way back to the target.
    """
    aim = target + 0.7
    m = measure_loudness(src, aim, tp)
    limit = min(1.0, 10.0 ** ((tp - 0.25) / 20.0))
    meas = (f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
            f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
            f"offset={m.get('target_offset', '0.0')}")
    af = f"loudnorm=I={aim}:TP={tp}:LRA=11:{meas}:linear=true,alimiter=limit={limit:.4f}:level=false"
    p = subprocess.run(
        [ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", af,
         "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if p.returncode != 0:
        raise SystemExit(f"loudnorm apply failed: {(p.stderr or '')[-800:]}")
    got = measure_loudness(out, target, tp)
    if abs(float(got["input_i"]) - target) > 0.8:
        # Transient-heavy mix: linear gain gets eaten by the limiter. Compress
        # first, then make the gain up (iterate until it lands on target).
        comp = "acompressor=threshold=0.05:ratio=8:attack=5:release=150"
        tmp = out.with_name(out.stem + "_comp.wav")
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", comp,
                        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp)], check=True)
        gain = target - float(measure_loudness(tmp, target, tp)["input_i"])
        for _ in range(4):
            af2 = f"{comp},volume={gain:.2f}dB,alimiter=limit={limit:.4f}:level=false"
            subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(src), "-af", af2,
                            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out)],
                           capture_output=True)
            g2 = measure_loudness(out, target, tp)
            i2, tp2 = float(g2["input_i"]), float(g2["input_tp"])
            if abs(i2 - target) <= 0.3 and tp2 <= tp:
                break
            gain += target - i2
        tmp.unlink(missing_ok=True)
    return m


def build(tl: Timeline, workdir: Path) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    total = int(round(tl.duration * SR))
    speech, jl = build_speech(tl)
    speech = speech[:total]
    music = _music_bed(tl, total)
    if tl.music:
        music = _duck(music, speech, float(tl.music.get("duck_db", -12.0)))
    sfx = _sfx_bed(tl, total)
    mix = speech + music + sfx
    mix = mix[:total]
    raw = _write_wav(workdir / "mix_raw.wav", mix)
    master = workdir / "master.wav"
    stats = loudnorm(raw, master, tl.loudness_target, tl.true_peak)
    return {
        "master": str(master), "seconds": round(total / SR, 3),
        "jl_windows": jl, "music": bool(tl.music), "sfx": len(tl.sfx),
        "measured_input": stats,
    }
