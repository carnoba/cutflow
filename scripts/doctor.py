from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import importlib.util
import platform
import shutil
from pathlib import Path

from scripts.utils import dump_json


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _ffmpeg_hint() -> str:
    s = platform.system().lower()
    if "windows" in s:
        return "winget install Gyan.FFmpeg  (or: choco install ffmpeg)"
    if "darwin" in s:
        return "brew install ffmpeg"
    return "sudo apt-get update && sudo apt-get install -y ffmpeg"


def check() -> dict:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    missing_required = [n for n, p in [("ffmpeg", ffmpeg), ("ffprobe", ffprobe)] if not p]
    optional = {
        "numpy": _has_module("numpy"),
        "faster_whisper": _has_module("faster_whisper"),
        "edge_tts": _has_module("edge_tts"),
        "playwright": _has_module("playwright"),
        "PIL": _has_module("PIL"),
        "demucs": _has_module("demucs"),
    }
    hints = []
    if missing_required:
        hints.append(f"Install FFmpeg: {_ffmpeg_hint()}")
    if not optional["edge_tts"]:
        hints.append("Voiceover (optional): pip install edge-tts")
    if not optional["faster_whisper"]:
        hints.append("Local subtitles/transcription (optional): pip install faster-whisper")
    if not optional["playwright"]:
        hints.append("HTML motion-graphics bridge (optional): pip install playwright && playwright install chromium")
    if not optional["PIL"]:
        hints.append("Overlay graphics (optional): pip install pillow")
    if not optional["demucs"]:
        hints.append("Stem separation (optional): pip install demucs")
    return {
        "ok": len(missing_required) == 0,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "required": {"ffmpeg": ffmpeg, "ffprobe": ffprobe},
        "optional": optional,
        "missing_required": missing_required,
        "hints": hints,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Check AMV Studio dependencies and print install hints.")
    ap.add_argument("--json", type=Path, default=None, help="write JSON report")
    args = ap.parse_args()
    report = check()
    if args.json:
        dump_json(args.json, report)
    status = "OK" if report["ok"] else "MISSING REQUIRED"
    print(f"[{status}] ffmpeg={report['required']['ffmpeg'] or 'MISSING'} ffprobe={report['required']['ffprobe'] or 'MISSING'}")
    for k, v in report["optional"].items():
        print(f"  optional {k}: {'yes' if v else 'no'}")
    for h in report["hints"]:
        print(f"  hint: {h}")
    if not report["ok"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

