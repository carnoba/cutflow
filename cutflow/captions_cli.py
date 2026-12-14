"""`cutflow captions`: list, preview and burn libass caption presets."""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from cutflow.core.captions import DEFAULT_STYLE, STYLE_NAMES, STYLES, fonts_dir, segments_to_ass
from cutflow.subtitles import ASPECTS, srt_to_segments, transcribe
from cutflow.utils import ensure_dir, ffmpeg

SAMPLE = "The quick brown fox jumps over the lazy dog"
KINETIC_STYLE = "kinetic_pop"
ALL_STYLE_NAMES = STYLE_NAMES + (KINETIC_STYLE,)


def _text_segments(text: str, duration: float) -> list[dict]:
    words = text.split()
    if not words:
        return []
    step = max(1.0, duration) / len(words)
    segs: list[dict] = []
    line: list[str] = []
    line_words: list[dict] = []
    line_start = 0.0
    for i, wd in enumerate(words):
        ws, we = i * step, (i + 1) * step
        if not line_words:
            line_start = ws
        line_words.append({"word": wd, "start": ws, "end": we})
        line.append(wd)
        if len(line) >= 5 or i == len(words) - 1:
            segs.append({"start": line_start, "end": we, "text": " ".join(line), "words": line_words})
            line, line_words = [], []
    return segs


def _ff_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:")


def _list_styles() -> None:
    print(f"{len(ALL_STYLE_NAMES)} caption presets (libass, no colorkey):")
    for name in STYLE_NAMES:
        st = STYLES[name]
        kind = "boxless outline" if st.border == 1 else f"border={st.border}"
        print(f"  {name:<16} {kind:<16} effect={st.effect:<9} uppercase={st.uppercase}")
    print(f"  {KINETIC_STYLE:<16} {'boxless outline':<16} effect=bursts    uppercase=False")


def _ass_for(segments: list[dict], aspect: str, style: str) -> str:
    """Route to the word-burst kinetic renderer or the classic libass presets."""
    if style == KINETIC_STYLE:
        from cutflow.explainer.kinetic_captions import to_ass
        words = [(str(w["word"]), float(w["start"])) for s in segments for w in s.get("words", [])]
        return to_ass(words, *ASPECTS[aspect])
    return segments_to_ass(segments, *ASPECTS[aspect], style)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="cutflow captions",
                                 description="List, preview or burn libass caption styles.")
    ap.add_argument("--list", action="store_true", help="list the available presets")
    ap.add_argument("--style", default=DEFAULT_STYLE, help="caption preset name")
    ap.add_argument("--text", default=None, help="caption text to preview/stylize")
    ap.add_argument("--srt", type=Path, default=None, help="existing SRT to style")
    ap.add_argument("--media", type=Path, default=None, help="clip to transcribe and burn captions onto")
    ap.add_argument("--out", type=Path, default=None, help="output .ass (or .mp4 when burning --media)")
    ap.add_argument("--aspect", default="9:16", choices=list(ASPECTS))
    ap.add_argument("--duration", type=float, default=8.0)
    ap.add_argument("--model", default="small")
    args = ap.parse_args(argv)

    if args.list:
        _list_styles()
        return
    if args.style not in ALL_STYLE_NAMES:
        raise SystemExit(f"unknown caption style: {args.style}. choices={', '.join(ALL_STYLE_NAMES)}")

    if args.media:
        if not args.out:
            raise SystemExit("--media requires --out (a .mp4 to burn captions into)")
        result = transcribe(args.media, model=args.model)
        ass_text = _ass_for(result["segments"], args.aspect, args.style)
        ass_path = args.out.with_suffix(".ass")
        ensure_dir(ass_path.parent)
        ass_path.write_text(ass_text, encoding="utf-8")
        out = args.out if args.out.suffix.lower() == ".mp4" else args.out.with_suffix(".mp4")
        vf = f"ass=filename='{_ff_path(ass_path)}':fontsdir='{_ff_path(fonts_dir())}'"
        subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(args.media), "-vf", vf,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", str(out)], check=True)
        print(f"captions={len(result['segments'])} style={args.style} ass={ass_path} -> {out}")
        return

    if args.srt:
        segments = srt_to_segments(args.srt)
    elif args.text:
        segments = _text_segments(args.text, args.duration)
    else:
        # bare `cutflow captions --style X`: print a live text preview
        st = STYLES.get(args.style)
        if st is None:  # kinetic_pop
            print(f"style={args.style} bursts=2-3 spring=1.0->1.24->1.0 highlights=neon")
            ev = _ass_for(_text_segments(SAMPLE, 3.0), args.aspect, args.style)
        else:
            sample = SAMPLE.upper() if st.uppercase else SAMPLE
            print(f"style={args.style} border={st.border} effect={st.effect} uppercase={st.uppercase}")
            print(f"preview: {sample}")
            ev = _ass_for(_text_segments(SAMPLE, 3.0), args.aspect, args.style)
        dialogue = [ln for ln in ev.splitlines() if ln.startswith("Dialogue:")]
        if dialogue:
            print(dialogue[0])
        return

    ass_text = _ass_for(segments, args.aspect, args.style)
    out = args.out or Path(f"captions_{args.style}.ass")
    ensure_dir(out.parent)
    out.write_text(ass_text, encoding="utf-8")
    print(f"captions={len(segments)} style={args.style} aspect={args.aspect} -> {out}")


if __name__ == "__main__":
    main()
