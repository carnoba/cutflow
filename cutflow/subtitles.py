from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from cutflow.core.captions import DEFAULT_STYLE, STYLE_NAMES, segments_to_ass as _ass
from cutflow.utils import dump_json, ensure_dir, ffmpeg

ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def _require_faster_whisper():
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        raise SystemExit(
            "faster-whisper is not installed. Install optional subtitle support:\n"
            "  pip install faster-whisper\n"
            "Then rerun. (CPU int8 works without GPU.)"
        )


def _load_audio_16k(media: Path) -> np.ndarray:
    """Decode any container to 16kHz mono float32 through FFmpeg (avoids PyAV decode).

    faster-whisper's own decoder goes through PyAV, which breaks on newer/older
    container demuxers; extracting a plain WAV here keeps `cutflow subtitles` working.
    """
    with tempfile.TemporaryDirectory(prefix="cutflow_asr_") as td:
        wav = Path(td) / "asr.wav"
        p = subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(media),
                            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                           capture_output=True)
        if p.returncode != 0 or not wav.exists():
            raise SystemExit(f"could not decode audio from {media}: "
                             f"{(p.stderr or b'').decode('utf-8', 'replace')[-800:]}")
        with wave.open(str(wav), "rb") as w:
            raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(media: Path, model: str = "small", language: str | None = None,
               initial_prompt: str | None = None) -> dict:
    """Transcribe audio/video to word-timed segments.

    `initial_prompt` gives Whisper context (names, jargon) so proper nouns are
    spelled correctly. Example: "FaZe Rug, Brawadis, Twitch".
    """
    _require_faster_whisper()
    from faster_whisper import WhisperModel

    audio = _load_audio_16k(Path(media))
    model_obj = WhisperModel(model, device="cpu", compute_type="int8")
    kwargs: dict = {"language": language, "word_timestamps": True}
    if initial_prompt:
        kwargs["initial_prompt"] = initial_prompt
    segments, info = model_obj.transcribe(audio, **kwargs)
    out_segments = []
    for seg in segments:
        words = [{"word": w.word.strip(), "start": float(w.start), "end": float(w.end)}
                 for w in (seg.words or [])]
        out_segments.append({"start": float(seg.start), "end": float(seg.end),
                             "text": seg.text.strip(), "words": words})
    return {"language": info.language,
            "duration": float(getattr(info, "duration", 0.0) or 0.0),
            "segments": out_segments, "initial_prompt": initial_prompt or ""}


def segments_to_ass(segments: list[dict], aspect: str = "9:16", style: str = DEFAULT_STYLE) -> str:
    width, height = ASPECTS.get(aspect, ASPECTS["9:16"])
    return _ass(segments, width, height, style)


def srt_to_segments(srt_path: Path) -> list[dict]:
    raw = srt_path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\n\s*\n", raw.strip())
    segs = []
    ts_re = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")

    def to_s(h, m, s, ms):
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

    for b in blocks:
        m = ts_re.search(b)
        if not m:
            continue
        start, end = to_s(*m.group(1, 2, 3, 4)), to_s(*m.group(5, 6, 7, 8))
        lines = [ln for ln in b.splitlines() if ln.strip() and not ln.strip().isdigit() and "-->" not in ln]
        text = " ".join(lines).strip()
        if not text:
            continue
        tokens = text.split()
        step = max(0.12, (end - start) / max(1, len(tokens)))
        words = [{"word": tok, "start": start + i * step, "end": min(end, start + (i + 1) * step)}
                 for i, tok in enumerate(tokens)]
        segs.append({"start": start, "end": end, "text": text, "words": words})
    return segs


def main() -> None:
    ap = argparse.ArgumentParser(description="Transcribe/SRT/text to libass ASS subtitles.")
    ap.add_argument("--media", type=Path, default=None, help="audio/video to transcribe (requires faster-whisper)")
    ap.add_argument("--srt", type=Path, default=None)
    ap.add_argument("--text-file", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--json-out", type=Path, default=None)
    ap.add_argument("--aspect", default="9:16", choices=list(ASPECTS))
    ap.add_argument("--caption-style", "--style", dest="style", default=DEFAULT_STYLE,
                    help=f"caption preset: {', '.join(STYLE_NAMES)} (aliases: pop,clean,hormozi,karaoke)")
    ap.add_argument("--model", default="small")
    ap.add_argument("--language", default=None)
    ap.add_argument("--whisper-prompt", default=None,
                    help="context prompt for proper nouns, e.g. 'FaZe Rug, Brawadis, Twitch'")
    ap.add_argument("--duration", type=float, default=20.0)
    args = ap.parse_args()

    if args.media:
        result = transcribe(args.media, model=args.model, language=args.language,
                            initial_prompt=args.whisper_prompt)
        segments = result["segments"]
        if args.json_out:
            dump_json(args.json_out, result)
    elif args.srt:
        segments = srt_to_segments(args.srt)
    elif args.text_file:
        text = args.text_file.read_text(encoding="utf-8").strip()
        words = text.split()
        dur = max(1.0, args.duration)
        step = dur / max(1, len(words))
        segments = []
        line, line_words, line_start = [], [], 0.0
        for i, w in enumerate(words):
            ws, we = i * step, (i + 1) * step
            if not line_words:
                line_start = ws
            line_words.append({"word": w, "start": ws, "end": we})
            line.append(w)
            if len(line) >= 6 or i == len(words) - 1:
                segments.append({"start": line_start, "end": we, "text": " ".join(line),
                                 "words": line_words})
                line, line_words = [], []
    else:
        raise SystemExit("provide --media, --srt, or --text-file")

    ass = segments_to_ass(segments, aspect=args.aspect, style=args.style)
    ensure_dir(args.out.parent)
    args.out.write_text(ass, encoding="utf-8")
    print(f"subtitles={len(segments)} style={args.style} aspect={args.aspect} -> {args.out}")


if __name__ == "__main__":
    main()
