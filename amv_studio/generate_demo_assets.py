from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import math
import random
import struct
import wave
from pathlib import Path

from amv_studio.utils import ensure_dir, ffmpeg, run


def _write_beat_wav(path: Path, duration_s: float = 20.0, bpm: float = 128.0, sr: int = 44100) -> None:
    """Generate a tiny royalty-free synthetic beat track (kick + bass pulse + hat)."""
    random.seed(7)
    n = int(duration_s * sr)
    period = 60.0 / bpm
    samples = bytearray()
    for i in range(n):
        t = i / sr
        # kick every beat
        beat_pos = (t % period) / period
        kick = math.exp(-beat_pos * 18) * math.sin(2 * math.pi * 58 * t * (1 - beat_pos * 0.35)) if beat_pos < 0.25 else 0.0
        # bass pulse on offbeat
        off = ((t + period / 2) % period) / period
        bass = 0.25 * math.exp(-off * 10) * math.sin(2 * math.pi * 55 * t) if off < 0.3 else 0.0
        # hat on 8th notes
        eighth = ((t % (period / 2)) / (period / 2))
        hat = 0.06 * math.exp(-eighth * 40) * (random.random() * 2 - 1) if eighth < 0.08 else 0.0
        # simple lead stab every 2 bars
        bar = (t % (period * 8))
        lead = 0.0
        if 0.0 < bar < 0.18 or (period * 4) < bar < (period * 4 + 0.18):
            lead = 0.12 * math.exp(-((bar % (period * 4)) * 10)) * math.sin(2 * math.pi * 440 * t)
        v = kick * 0.9 + bass + hat + lead
        v = max(-1.0, min(1.0, v * 0.9))
        samples += struct.pack('<h', int(v * 32767))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(samples))


def _make_clip(out: Path, source: str, duration: float, size: str, fps: int) -> None:
    # lavfi sources with motion; no external media
    cmd = [
        ffmpeg(), "-y", "-v", "error",
        "-f", "lavfi", "-i", source,
        "-t", f"{duration:.2f}",
        "-vf", f"scale={size},fps={fps},format=yuv420p",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        str(out),
    ]
    run(cmd)


def generate(out_dir: Path, duration_s: float = 20.0) -> dict:
    clips_dir = ensure_dir(out_dir / "clips")
    audio = out_dir / "demo_beat.wav"
    _write_beat_wav(audio, duration_s=duration_s, bpm=128.0)

    specs = [
        ("clip_01.mp4", f"testsrc2=size=1280x720:rate=30", 6.0),
        ("clip_02.mp4", f"mandelbrot=size=1280x720:rate=30", 6.0),
        ("clip_03.mp4", f"life=size=1280x720:rate=30:mold=10:ratio=0.1:death_color=#000000:life_color=#00ffcc", 6.0),
        ("clip_04.mp4", f"cellauto=size=1280x720:rate=30:rule=110", 6.0),
        ("clip_05.mp4", f"smptebars=size=1280x720:rate=30", 6.0),
        ("clip_06.mp4", f"testsrc=size=1280x720:rate=30", 6.0),
    ]
    made = []
    for name, src, dur in specs:
        p = clips_dir / name
        _make_clip(p, src, dur, "1280x720", 30)
        made.append(str(p))

    return {"out_dir": str(out_dir), "audio": str(audio), "clips": made, "duration_s": duration_s}


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate royalty-free demo audio + motion clips for an end-to-end test.")
    ap.add_argument("--out", type=Path, default=Path("demo_assets"), help="output directory")
    ap.add_argument("--duration", type=float, default=20.0, help="beat track duration (seconds)")
    args = ap.parse_args()
    result = generate(args.out, duration_s=args.duration)
    print(f"demo assets created in {result['out_dir']}")
    print(f"  audio: {result['audio']}")
    print(f"  clips: {len(result['clips'])}")
    print()
    print("Next (end-to-end):")
    print(f"  python -m amv_studio.analyze_beats {result['audio']} --out {args.out}/beats.json")
    print(f"  python -m amv_studio.curate_clips {args.out}/clips --out {args.out}/curation.json")
    print(f"  python -m amv_studio.render_edit --clips {args.out}/clips --audio {result['audio']} --out {args.out}/demo_edit.mp4 --aspect 16:9 --preset phonk")
    print(f"  python -m amv_studio.inspect_output {args.out}/demo_edit.mp4 --out {args.out}/inspect.json --md {args.out}/inspect.md")


if __name__ == "__main__":
    main()


