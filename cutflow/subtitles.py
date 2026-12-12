from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import re
from pathlib import Path

from cutflow.utils import dump_json, ensure_dir


def _require_faster_whisper():
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        raise SystemExit(
            "faster-whisper is not installed. Install optional subtitle support:\n"
            "  pip install faster-whisper\n"
            "Then rerun. (CPU int8 works without GPU.)"
        )


def transcribe(media: Path, model: str = "small", language: str | None = None) -> dict:
    _require_faster_whisper()
    from faster_whisper import WhisperModel

    model_obj = WhisperModel(model, device="cpu", compute_type="int8")
    segments, info = model_obj.transcribe(str(media), language=language, word_timestamps=True)
    out_segments = []
    for seg in segments:
        words = []
        for w in (seg.words or []):
            words.append({"word": w.word.strip(), "start": float(w.start), "end": float(w.end)})
        out_segments.append({
            "start": float(seg.start),
            "end": float(seg.end),
            "text": seg.text.strip(),
            "words": words,
        })
    return {"language": info.language, "duration": float(getattr(info, "duration", 0.0) or 0.0), "segments": out_segments}


def _safe_ass_text(text: str) -> str:
    # prevent ASS override injection / broken lines
    return str(text).replace("{", "(").replace("}", ")").replace("\r", " ").replace("\n", " ").strip()


def _fmt_ass_time(seconds: float) -> str:
    s = max(0.0, float(seconds))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s % 60
    return f"{h}:{m:02d}:{sec:05.2f}"


def _ass_header(playres_x: int, playres_y: int, style: str) -> str:
    # Safe margins for 9:16 and 16:9
    margin_v = 120 if playres_y > playres_x else 55
    margin_lr = 90 if playres_y > playres_x else 80
    styles = {
        "clean": (
            "Style: Default,Arial,52,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
            f"0,0,0,0,100,100,0,0,1,2.5,1.2,2,{margin_lr},{margin_lr},{margin_v},1"
        ),
        "hormozi": (
            "Style: Default,Arial Black,72,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,"
            f"-1,0,0,0,100,100,0,0,1,3.5,1.5,2,{margin_lr},{margin_lr},{margin_v + 40},1\n"
            "Style: Highlight,Arial Black,72,&H0000FFFF,&H000000FF,&H00000000,&H90000000,"
            f"-1,0,0,0,100,100,0,0,1,3.5,1.5,2,{margin_lr},{margin_lr},{margin_v + 40},1"
        ),
        "karaoke": (
            "Style: Default,Arial,58,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,"
            f"0,0,0,0,100,100,0,0,1,2.5,1.0,2,{margin_lr},{margin_lr},{margin_v},1"
        ),
    }
    style_block = styles.get(style, styles["clean"])
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {playres_x}
PlayResY: {playres_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
{style_block}

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def segments_to_ass(segments: list[dict], aspect: str = "9:16", style: str = "hormozi") -> str:
    playres_x, playres_y = (1080, 1920) if aspect == "9:16" else ((1920, 1080) if aspect == "16:9" else (1080, 1080))
    out = [_ass_header(playres_x, playres_y, style)]

    for seg in segments:
        words = seg.get("words") or []
        if style == "hormozi" and words:
            # word-pop: show full line but highlight current word (simple approach)
            for i, w in enumerate(words):
                start = _fmt_ass_time(w["start"])
                end = _fmt_ass_time(w.get("end", w["start"] + 0.25))
                parts = []
                for j, ww in enumerate(words):
                    token = _safe_ass_text(ww["word"])
                    if j == i:
                        parts.append(r"{\c&H00FFFF&\fscx115\fscy115}" + token + r"{\r}")
                    else:
                        parts.append(token)
                text = " ".join(parts)
                out.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
        elif style == "karaoke" and words:
            start = _fmt_ass_time(seg["start"])
            end = _fmt_ass_time(seg["end"])
            chunks = []
            for w in words:
                dur_cs = max(1, int(round((w.get("end", w["start"] + 0.2) - w["start"]) * 100)))
                token = _safe_ass_text(w["word"])
                chunks.append(r"{\k" + str(dur_cs) + "}" + token)
            out.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{' '.join(chunks)}")
        else:
            start = _fmt_ass_time(seg["start"])
            end = _fmt_ass_time(seg["end"])
            text = _safe_ass_text(seg.get("text") or "")
            if text:
                out.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
    return "\n".join(out) + "\n"


def render_eye_comfort_overlay(segments: list[dict], out_video: Path, width: int = 854, height: int = 480, fps: int = 30, max_words: int = 5) -> Path:
    """Eye-comfort kinetic subtitle overlay video (PIL, no libass). Overlay with colorkey=black."""
    from cutflow.motion_graphics import render_subtitle_overlay_video
    return render_subtitle_overlay_video(segments, out_video, width=width, height=height, fps=fps, style="eye_comfort", max_words=max_words)


def srt_to_segments(srt_path: Path) -> list[dict]:
    raw = srt_path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\n\s*\n", raw.strip())
    segs = []
    ts_re = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    def to_s(h, m, s, ms): return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
    for b in blocks:
        m = ts_re.search(b)
        if not m:
            continue
        start = to_s(*m.group(1, 2, 3, 4))
        end = to_s(*m.group(5, 6, 7, 8))
        lines = [l for l in b.splitlines() if l.strip() and not l.strip().isdigit() and "-->" not in l]
        text = " ".join(lines).strip()
        if text:
            words = []
            tokens = text.split()
            if tokens:
                step = max(0.12, (end - start) / max(1, len(tokens)))
                for i, tok in enumerate(tokens):
                    ws = start + i * step
                    words.append({"word": tok, "start": ws, "end": min(end, ws + step)})
            segs.append({"start": start, "end": end, "text": text, "words": words})
    return segs


def main() -> None:
    ap = argparse.ArgumentParser(description="Transcribe/generate kinetic ASS subtitles (Hormozi/karaoke/clean).")
    ap.add_argument("--media", type=Path, default=None, help="audio/video to transcribe (requires faster-whisper)")
    ap.add_argument("--srt", type=Path, default=None, help="existing SRT to convert to ASS")
    ap.add_argument("--text-file", type=Path, default=None, help="plain script text (timed evenly)")
    ap.add_argument("--out", type=Path, required=True, help="output .ass path")
    ap.add_argument("--json-out", type=Path, default=None, help="optional transcript JSON")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--style", default="hormozi", choices=["hormozi", "karaoke", "clean", "eye_comfort"])
    ap.add_argument("--model", default="small", help="faster-whisper model (small/base/medium)")
    ap.add_argument("--language", default=None, help="language code (auto-detect if omitted)")
    ap.add_argument("--duration", type=float, default=20.0, help="duration for --text-file timing")
    args = ap.parse_args()

    if args.media:
        result = transcribe(args.media, model=args.model, language=args.language)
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
                segments.append({"start": line_start, "end": we, "text": " ".join(line), "words": line_words})
                line, line_words = [], []
    else:
        raise SystemExit("provide --media, --srt, or --text-file")

    ass = segments_to_ass(segments, aspect=args.aspect, style=args.style if args.style != "eye_comfort" else "clean")
    ensure_dir(args.out.parent)
    args.out.write_text(ass, encoding="utf-8")
    if args.style == "eye_comfort":
        ov = args.out.with_suffix(".overlay.mp4")
        W,H = (1080,1920) if args.aspect=="9:16" else ((1920,1080) if args.aspect=="16:9" else (1080,1080))
        render_eye_comfort_overlay(segments, ov, width=W, height=H, fps=30, max_words=5)
        print(f"subtitles={len(segments)} style={args.style} aspect={args.aspect} -> {args.out} overlay={ov}")
    else:
        print(f"subtitles={len(segments)} style={args.style} aspect={args.aspect} -> {args.out}")


if __name__ == "__main__":
    main()




