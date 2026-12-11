from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import asyncio
import shutil
from pathlib import Path

from amv_studio.utils import ensure_dir, ffmpeg, run


DEFAULT_VOICES = {
    "en": "en-US-AriaNeural",
    "en_male": "en-US-GuyNeural",
    "ur": "ur-PK-AsadNeural",
    "hi": "hi-IN-MadhurNeural",
    "ar": "ar-SA-HamedNeural",
    "es": "es-MX-JorgeNeural",
    "fr": "fr-FR-HenriNeural",
}


def _require_edge_tts():
    if shutil.which("edge-tts"):
        return "cli"
    try:
        import edge_tts  # noqa: F401
        return "py"
    except Exception:
        raise SystemExit(
            "edge-tts is not installed. Install optional voice support:\n"
            "  pip install edge-tts\n"
            "Then rerun. (No API key required.)"
        )


async def _generate_async(text: str, voice: str, out: Path, rate: str = "+0%", pitch: str = "+0Hz") -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out))


def generate_voiceover(text: str, out: Path, voice: str = "en-US-AriaNeural", rate: str = "+0%", pitch: str = "+0Hz") -> Path:
    mode = _require_edge_tts()
    ensure_dir(out.parent)
    if mode == "cli":
        run(["edge-tts", "--voice", voice, "--rate", rate, "--pitch", pitch, "--text", text, "--write-media", str(out)])
    else:
        asyncio.run(_generate_async(text, voice, out, rate, pitch))
    if not out.exists() or out.stat().st_size == 0:
        raise SystemExit("voiceover generation failed (empty output)")
    return out


def mix_voiceover_bgm(voice: Path, bgm: Path, out: Path, bgm_volume: float = 0.18, duck: bool = True) -> Path:
    """Mix BGM under voiceover. If duck=True, sidechain-compress BGM against voice."""
    ensure_dir(out.parent)
    if duck:
        # voice stays full; bgm ducks when voice speaks
        af = (
            f"[1:a]volume={bgm_volume}[bg];"
            f"[0:a]asplit=2[v1][v2];"
            f"[bg][v2]sidechaincompress=threshold=0.02:ratio=8:attack=50:release=400:makeup=1[duck];"
            f"[v1][duck]amix=inputs=2:duration=first:dropout_transition=2[a]"
        )
        cmd = [ffmpeg(), "-y", "-i", str(voice), "-i", str(bgm), "-filter_complex", af, "-map", "[a]", "-c:a", "aac", "-b:a", "192k", str(out)]
    else:
        af = f"[1:a]volume={bgm_volume}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[a]"
        cmd = [ffmpeg(), "-y", "-i", str(voice), "-i", str(bgm), "-filter_complex", af, "-map", "[a]", "-c:a", "aac", "-b:a", "192k", str(out)]
    run(cmd)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate voiceover (edge-tts) and optionally mix under BGM with ducking.")
    ap.add_argument("--text", default=None, help="Text to speak")
    ap.add_argument("--text-file", type=Path, default=None)
    ap.add_argument("--voice", default="en-US-AriaNeural", help="edge-tts voice name or shorthand (en/ur/hi/ar/es/fr)")
    ap.add_argument("--rate", default="+0%")
    ap.add_argument("--pitch", default="+0Hz")
    ap.add_argument("--out", type=Path, required=True, help="output audio file (.mp3/.wav)")
    ap.add_argument("--bgm", type=Path, default=None, help="optional background music to mix under")
    ap.add_argument("--bgm-volume", type=float, default=0.18)
    ap.add_argument("--no-duck", action="store_true")
    args = ap.parse_args()

    text = args.text
    if args.text_file:
        text = args.text_file.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit("provide --text or --text-file")

    voice = DEFAULT_VOICES.get(args.voice, args.voice)
    voice_out = args.out if not args.bgm else args.out.with_suffix(".voice.mp3")
    generate_voiceover(text, voice_out, voice=voice, rate=args.rate, pitch=args.pitch)
    if args.bgm:
        mix_voiceover_bgm(voice_out, args.bgm, args.out, bgm_volume=args.bgm_volume, duck=not args.no_duck)
        print(f"mixed voice+bgm -> {args.out}")
    else:
        print(f"voiceover -> {voice_out}")


if __name__ == "__main__":
    main()


