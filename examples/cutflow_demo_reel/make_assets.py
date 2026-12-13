"""Regenerate the demo reel narration and timing.

Usage:  python make_assets.py

Requires `edge-tts` (online Microsoft TTS) and ffmpeg. Produces media/voice_*.wav,
media/voice_meta.json, then patches the scene starts / beat starts / duration in
demo_reel.json so the reel stays in sync. Pre-recorded narration can be used
instead: drop media/voice_0.wav ... media/voice_5.wav + media/voice_meta.json and
skip the synthesis step (see README.md).
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MEDIA = HERE / "media"
VOICE = "en-US-AndrewMultilingualNeural"
RATE = "+12%"
PITCH = "+8Hz"
SR = 44100
KEEP = 0.07
MAX_GAP = 0.14
GAP = 0.16

LINES = [
    "Stop letting AI tools ruin your edits! Meet cutflow - even THIS entire reel was made 100% by cutflow itself!",
    "One command line: check the build, then preview every boxless caption style.",
    "Run strict QA on any export - real loudness, true peak, overlaps, blank frames, A/V sync.",
    "Five studio themes and four presenter mascots, from keynote light to obsidian indigo.",
    "Real before and after: raw footage on the left, graded, reframed and captioned by cutflow on the right - in a single pass.",
    "Every frame, caption, and cut you just watched was rendered by cutflow - free and open-source on GitHub! Star carnoba slash cutflow and follow for more!",
]


async def _synth_one(i: int, text: str) -> list[dict]:
    import edge_tts
    for attempt in range(6):
        try:
            com = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH, boundary="WordBoundary")
            mp3 = MEDIA / f"voice_{i}.mp3"
            words = []
            with open(mp3, "wb") as fh:
                async for chunk in com.stream():
                    if chunk["type"] == "audio":
                        fh.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        words.append({"word": chunk["text"], "start": chunk["offset"] / 1e7,
                                      "dur": chunk["duration"] / 1e7})
            return words
        except Exception as exc:  # service hiccups are common; retry with backoff
            print(f"voice {i}: retry {attempt} ({type(exc).__name__})")
            await asyncio.sleep(4 + attempt * 3)
    raise SystemExit(f"voice {i} failed")


def _decode(path: Path) -> np.ndarray:
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-f", "f32le",
                          "-ac", "2", "-ar", str(SR), "pipe:1"], capture_output=True)
    return np.frombuffer(out.stdout, dtype=np.float32).reshape(-1, 2).copy()


def _write_wav(path: Path, audio: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


def _trim(audio: np.ndarray, words: list[dict]) -> tuple[np.ndarray, list[dict]]:
    cuts = []
    first = words[0]["start"]
    if first - 0.03 > 0.1:
        cuts.append((0, int((first - 0.03) * SR)))
    prev_end = first
    for i, w in enumerate(words):
        s, e = w["start"], w["start"] + w["dur"]
        if i > 0 and s - prev_end > MAX_GAP:
            cuts.append((int((prev_end + KEEP) * SR), int((s - KEEP) * SR)))
        prev_end = e
    last_end = words[-1]["start"] + words[-1]["dur"]
    if len(audio) / SR - last_end > 0.25:
        cuts.append((int((last_end + 0.12) * SR), len(audio)))
    keep = np.ones(len(audio), dtype=bool)
    for cs, ce in cuts:
        keep[max(0, cs):min(len(audio), ce)] = False
    trimmed = audio[keep]

    def new_t(t: float) -> float:
        removed = 0
        for cs, ce in cuts:
            if ce <= t * SR:
                removed += ce - cs
            elif cs < t * SR:
                removed += t * SR - cs
        return (t * SR - removed) / SR

    out_words = []
    for w in words:
        w2 = dict(w)
        w2["start"] = round(new_t(w["start"]), 4)
        w2["dur"] = round(max(0.05, new_t(w["start"] + w["dur"]) - w2["start"]), 4)
        out_words.append(w2)
    return trimmed, out_words


def main() -> None:
    MEDIA.mkdir(exist_ok=True)
    cfg_path = HERE / "demo_reel.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    meta = []
    durations = []
    for i, line in enumerate(LINES):
        words = asyncio.run(_synth_one(i, line))
        audio = _decode(MEDIA / f"voice_{i}.mp3")
        trimmed, words = _trim(audio, words)
        wav = MEDIA / f"voice_{i}.wav"
        _write_wav(wav, trimmed)
        meta.append({"i": i, "text": line, "mp3": str(wav), "words": words})
        durations.append(round(words[-1]["start"] + words[-1]["dur"] + 0.10, 3))
        print(f"beat {i}: {len(trimmed) / SR:.2f}s")
    (MEDIA / "voice_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    starts, t = [], 0.25
    for dur in durations:
        starts.append(round(t, 3))
        t += dur + GAP
    duration = round(round((t - GAP + 0.30) * 60) / 60, 3)
    # keep the 4s hold after the before/after beat and snap to the 60fps frame grid
    starts[5] = round(starts[5] + 4.0, 3)
    duration = round(duration + 4.0, 3)
    duration = round(round(duration * 60) / 60, 3)
    starts = [round(s, 3) for s in starts]
    print("beat starts:", starts, "duration:", duration)

    for i, sc in enumerate(cfg["scenes"]):
        if i < len(starts):
            sc["start"] = starts[i]
    cfg["voice"]["beat_starts"] = starts
    cfg["duration"] = duration
    # re-time the beat-6 sub-caption switch on the word "Star"
    for w in meta[5]["words"]:
        if w["word"].lower().startswith("star"):
            for entry in cfg["scenes"][5].get("captions", []):
                if entry.get("lines", [[[""]]])[0][0][0] == "Star & follow":
                    entry["at"] = round(w["start"], 3)
            break
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("patched", cfg_path)


if __name__ == "__main__":
    main()
