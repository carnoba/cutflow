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

SFX_TYPES = ["sub_drop", "glitch_zap", "ui_pop", "pop", "click", "tick", "ding",
             "sub_bass_thump", "keystroke_burst", "glitch_beep", "censor_bleep",
             "scan_ping", "tick_click", "lock_click"]

# subtle studio SFX: no harsh >600Hz beeps
_DBFS = 10.0 ** (-24.0 / 20.0)  # ~0.063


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


def sub_drop(duration: float = 0.7, sr: int = 44100) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    freq = 70 * (0.45 ** (t / max(duration, 1e-3))) + 38
    phase = 2 * math.pi * np.cumsum(freq) / sr
    sig = np.sin(phase).astype(np.float32) * np.exp(-4.0 * t).astype(np.float32)
    return _norm(sig) * _DBFS * 1.2


def glitch_zap(duration: float = 0.12, sr: int = 44100) -> np.ndarray:
    # soft digital blip, not a harsh zap
    n = int(duration * sr)
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 220 * t) * np.exp(-28 * t)
    sig += 0.3 * np.sin(2 * math.pi * 440 * t) * np.exp(-35 * t)
    return _norm(sig.astype(np.float32)) * _DBFS


def ui_pop(duration: float = 0.09, sr: int = 44100) -> np.ndarray:
    return pop(duration=duration, sr=sr)


def pop(duration: float = 0.10, sr: int = 44100) -> np.ndarray:
    """Warm low-frequency damped bubble/wood pop."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 140 * t) * np.exp(-42 * t)
    sig += 0.35 * np.sin(2 * math.pi * 220 * t) * np.exp(-55 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 1.3


def click(duration: float = 0.04, sr: int = 44100) -> np.ndarray:
    """Soft mechanical tick/click."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = 0.7 * np.sin(2 * math.pi * 950 * t) * np.exp(-180 * t)
    sig += 0.25 * np.sin(2 * math.pi * 180 * t) * np.exp(-120 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 0.9


def tick(duration: float = 0.05, sr: int = 44100) -> np.ndarray:
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 220 * t) * np.exp(-90 * t)
    sig += 0.2 * np.sin(2 * math.pi * 600 * t) * np.exp(-110 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 0.9


def ding(duration: float = 0.18, sr: int = 44100) -> np.ndarray:
    """Soft warm confirmation tone (no harsh high beep)."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 330 * t) * np.exp(-12 * t)
    sig += 0.35 * np.sin(2 * math.pi * 495 * t) * np.exp(-14 * t)
    sig += 0.08 * np.sin(2 * math.pi * 660 * t) * np.exp(-18 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 1.2


def sub_bass_thump(duration: float = 0.20, sr: int = 44100) -> np.ndarray:
    """Clean low thump for punch zooms - pitched sine, zero noise."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    freq = 74 * np.exp(-9 * t) + 42
    phase = 2 * math.pi * np.cumsum(freq) / sr
    sig = np.sin(phase) * np.exp(-14 * t) + 0.25 * np.sin(2 * phase) * np.exp(-20 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 1.6


def keystroke_burst(duration: float = 0.055, sr: int = 44100) -> np.ndarray:
    """Crisp mechanical key tick - stacked decaying tones, zero noise."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 1900 * t) * np.exp(-220 * t)
    sig += 0.5 * np.sin(2 * math.pi * 900 * t) * np.exp(-160 * t)
    sig += 0.2 * np.sin(2 * math.pi * 300 * t) * np.exp(-120 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 0.8


def glitch_beep(duration: float = 0.12, sr: int = 44100) -> np.ndarray:
    """Tonal error/easter-egg blip (alternating pitched beep, zero noise)."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    freq = np.where((t * 24).astype(int) % 2 == 0, 1180.0, 1560.0)
    phase = 2 * math.pi * np.cumsum(freq) / sr
    sig = (np.sign(np.sin(phase)) * 0.6 + np.sin(phase) * 0.4) * np.exp(-16 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 0.9


def lock_click(duration: float = 0.09, sr: int = 44100) -> np.ndarray:
    """Comedic latch: high tick then a low thunk (tonal, zero noise)."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 1800 * t) * np.exp(-160 * t)
    sig += 0.6 * np.sin(2 * math.pi * 240 * t) * np.exp(-30 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 1.1


def scan_ping(duration: float = 0.22, sr: int = 44100) -> np.ndarray:
    """Forensic scanner ping: clean high sine pair with a fast decay."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 1320 * t) * np.exp(-16 * t)
    sig += 0.4 * np.sin(2 * math.pi * 1980 * t) * np.exp(-22 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 0.8


def tick_click(duration: float = 0.045, sr: int = 44100) -> np.ndarray:
    """Crisp mechanical tick (pen tap / shredder snap), all tonal."""
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 2400 * t) * np.exp(-260 * t)
    sig += 0.5 * np.sin(2 * math.pi * 1200 * t) * np.exp(-200 * t)
    return _norm(sig.astype(np.float32)) * _DBFS * 0.7


def censor_bleep(duration: float = 0.18, sr: int = 44100, level: float = 0.138) -> np.ndarray:
    """TV-style 1000 Hz censor tone with a 10ms fade in/out (never clicks).

    ``level`` puts the tone around -19.5 LUFS (a 1 kHz sine at 0.138 amplitude is
    ~-19.5 LUFS under K-weighting) so it reads comedic, not harsh.
    """
    n = max(1, int(duration * sr))
    t = np.arange(n) / sr
    sig = np.sin(2 * math.pi * 1000.0 * t).astype(np.float32)
    fade = min(n // 2, max(1, int(0.010 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
    env[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return (sig * env * level).astype(np.float32)


GENERATORS = {
    "sub_drop": sub_drop,
    "glitch_zap": glitch_zap,
    "ui_pop": ui_pop,
    "pop": pop,
    "click": click,
    "tick": tick,
    "ding": ding,
    "sub_bass_thump": sub_bass_thump,
    "keystroke_burst": keystroke_burst,
    "glitch_beep": glitch_beep,
    "censor_bleep": censor_bleep,
    "scan_ping": scan_ping,
    "tick_click": tick_click,
    "lock_click": lock_click,
    # reel vocabulary aliases (same tonal generators, product-facing names)
    "chip_tick": tick_click,
    "radar_ping": scan_ping,
    "verified_chime": ding,
    # presentation vocabulary aliases
    "soft_pop": pop, "mouse_click": click, "keycap_tap": tick_click,
    "sub_thump": sub_bass_thump, "toggle_snap": lock_click,
    "subtle_alert_chime": ding,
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
        kind = cue.get("type") or cue.get("kind")
        t = float(cue.get("t", 0.0))
        vol = float(cue.get("volume", 1.0))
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
