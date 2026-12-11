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

from amv_studio.utils import dump_json


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _ffmpeg_hint() -> str:
    s = platform.system().lower()
    if "windows" in s:
        return "winget install Gyan.FFmpeg  (or: choco install ffmpeg)"
    if "darwin" in s:
        return "brew install ffmpeg"
    return "sudo apt-get update && sudo apt-get install -y ffmpeg"


def _ffmpeg_filters() -> set[str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return set()
    try:
        import subprocess
        p = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        names = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and len(parts[0]) >= 3:
                names.add(parts[1])
        return names
    except Exception:
        return set()


def check() -> dict:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    missing_required = [n for n, p in [("ffmpeg", ffmpeg), ("ffprobe", ffprobe)] if not p]
    filters = _ffmpeg_filters()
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
    capabilities = {
        "xfade": "xfade" in filters,
        "subtitles": "subtitles" in filters,
        "lut3d": "lut3d" in filters,
        "zoompan": "zoompan" in filters,
    }
    if ffmpeg and filters and not capabilities["subtitles"]:
        hints.append("FFmpeg build missing 'subtitles' filter (libass). Subtitles burn-in may fail.")
    if ffmpeg and filters and not capabilities["xfade"]:
        hints.append("FFmpeg build missing 'xfade' filter; transitions may be limited.")
    return {
        "ok": len(missing_required) == 0,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "required": {"ffmpeg": ffmpeg, "ffprobe": ffprobe},
        "capabilities": capabilities,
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


