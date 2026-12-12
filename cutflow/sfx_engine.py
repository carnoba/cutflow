from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import math
import wave
from pathlib import Path

import numpy as np

from cutflow.utils import ensure_dir

SFX_TYPES = ["whoosh", "sub_drop", "riser", "glitch_zap", "ui_pop"]


def _norm(x: np.ndarray) -> np.ndarray:
    m = float(np.max(np.abs(x))) if x.size else 1.0
    return x / (m + 1e-9)


def _env(n: int, attack: int, release: int) -> np.ndarray:
    e = np.ones(n, dtype=np.float32)
    if attack > 0:
        e[:attack] *= np.linspace(0, 1, attack, dtype=np.float32)
    if release > 0:
        e[-release:] *= np.linspace(1, 0, release, dtype=np.float32)
    return e


def _write_wav(path: Path, audio: np.ndarray, sr: int = 44100) -> Path:
    ensure_dir(path.parent)
    audio = np.clip(audio, -1.0, 1.0)
    pcm = (audio * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def whoosh(duration: float = 0.45, sr: int = 44100) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    noise = np.random.default_rng(7).standard_normal(n).astype(np.float32)
    # simple sweep by modulating sine carrier + filtered noise mix
    sweep = np.sin(2 * math.pi * (200 + 1800 * (t / duration) ** 2) * t)
    sig = 0.7 * noise * np.sin(math.pi * t / duration) + 0.3 * sweep * np.sin(math.pi * t / duration)
    return _norm(sig) * _env(n, int(0.02 * sr), int(0.08 * sr))


def sub_drop(duration: float = 0.7, sr: int = 44100) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    freq = 90 * (0.35 ** (t / duration)) + 35
    phase = 2 * math.pi * np.cumsum(freq) / sr
    sig = np.sin(phase) + 0.25 * np.sin(2 * phase)
    sig = np.tanh(2.2 * sig)  # saturation
    return _norm(sig.astype(np.float32)) * np.exp(-4.5 * t).astype(np.float32)


def riser(duration: float = 1.2, sr: int = 44100) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    freq = 120 * (8 ** (t / duration))
    phase = 2 * math.pi * np.cumsum(freq) / sr
    noise = np.random.default_rng(9).standard_normal(n).astype(np.float32) * (t / duration) * 0.35
    sig = (0.6 * np.sin(phase) + noise).astype(np.float32)
    return _norm(sig) * _env(n, int(0.02 * sr), int(0.02 * sr)) * (t / duration).astype(np.float32)


def glitch_zap(duration: float = 0.18, sr: int = 44100) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(11)
    steps = rng.choice([120, 220, 440, 880, 1600], size=n)
    sig = np.sign(np.sin(2 * math.pi * steps * t))
    crush = (np.round(sig * 4) / 4).astype(np.float32)
    noise = rng.standard_normal(n).astype(np.float32) * 0.2
    return _norm(crush + noise) * np.exp(-18 * t).astype(np.float32)


def ui_pop(duration: float = 0.08, sr: int = 44100) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 900 * t) * np.exp(-55 * t) + 0.3 * np.sin(2 * math.pi * 1800 * t) * np.exp(-90 * t)
    return _norm(sig.astype(np.float32))


GENERATORS = {
    "whoosh": whoosh,
    "sub_drop": sub_drop,
    "riser": riser,
    "glitch_zap": glitch_zap,
    "ui_pop": ui_pop,
}


def generate_sfx(kind: str, out: Path, duration: float | None = None, sr: int = 44100) -> Path:
    if kind not in GENERATORS:
        raise SystemExit(f"unknown sfx type: {kind}. choices={SFX_TYPES}")
    fn = GENERATORS[kind]
    audio = fn(duration=duration, sr=sr) if duration is not None else fn(sr=sr)
    return _write_wav(out, audio, sr=sr)


def build_sfx_timeline(cues: list[dict], total_dur: float, sr: int = 44100) -> np.ndarray:
    """Mix SFX cues into a single stereo-ready mono track."""
    n = max(1, int(total_dur * sr))
    mix = np.zeros(n, dtype=np.float32)
    for cue in cues:
        kind = cue.get("type")
        t = float(cue.get("t", 0.0))
        vol = float(cue.get("volume", 0.7))
        dur = cue.get("duration")
        if kind not in GENERATORS:
            continue
        audio = GENERATORS[kind](duration=dur, sr=sr) if dur else GENERATORS[kind](sr=sr)
        start = int(round(t * sr))
        end = min(n, start + len(audio))
        if start < 0 or start >= n:
            continue
        mix[start:end] += audio[: end - start] * vol
    return np.clip(mix, -1.0, 1.0)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate procedural SFX (zero samples) or build an SFX timeline.")
    ap.add_argument("kind", nargs="?", choices=SFX_TYPES, help="SFX type")
    ap.add_argument("--out", type=Path, required=True, help="output wav")
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--sr", type=int, default=44100)
    ap.add_argument("--cues-json", type=Path, default=None, help="JSON list of cues [{type,t,volume,duration}]")
    ap.add_argument("--total-duration", type=float, default=None)
    args = ap.parse_args()

    if args.cues_json:
        import json
        cues = json.loads(args.cues_json.read_text(encoding="utf-8"))
        total = args.total_duration or max((float(c.get("t", 0)) + float(c.get("duration", 1.0)) for c in cues), default=1.0)
        audio = build_sfx_timeline(cues, total_dur=total, sr=args.sr)
        _write_wav(args.out, audio, sr=args.sr)
        print(f"sfx_timeline cues={len(cues)} dur={total:.2f}s -> {args.out}")
    else:
        if not args.kind:
            raise SystemExit("provide kind or --cues-json")
        generate_sfx(args.kind, args.out, duration=args.duration, sr=args.sr)
        print(f"sfx {args.kind} -> {args.out}")


if __name__ == "__main__":
    main()




def make_pulse_bed(duration: float, out: Path, bpm: float = 120.0, volume_db: float = -18.0) -> Path:
    """Subtle procedural pulse/beat bed for reels (duck under speech externally)."""
    sr = 44100
    n = int(duration * sr)
    t = np.arange(n) / sr
    beat = 60.0 / max(60.0, bpm)
    # soft kick pulse + hat tick
    sig = np.zeros(n, dtype=np.float32)
    for i in range(int(duration / beat) + 1):
        pos = int(i * beat * sr)
        if pos >= n: break
        ln = min(int(0.12*sr), n-pos)
        tt = np.arange(ln)/sr
        env = np.exp(-28*tt)
        sig[pos:pos+ln] += (np.sin(2*np.pi*70*tt)*env*0.6).astype(np.float32)
        # hat
        hp = pos + int(beat*0.5*sr)
        if hp < n:
            hl = min(int(0.03*sr), n-hp)
            sig[hp:hp+hl] += ((np.random.default_rng(i).standard_normal(hl))*np.exp(-120*np.arange(hl)/sr)*0.08).astype(np.float32)
    # low volume
    gain = 10 ** (volume_db / 20.0)
    sig = (sig * gain).astype(np.float32)
    _write_wav(out, sig, sr)
    return out
