from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import importlib.util
import platform
import shutil
import subprocess
from pathlib import Path

from cutflow.utils import dump_json


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _ffmpeg_hint() -> str:
    s = platform.system().lower()
    if "windows" in s:
        return "winget install Gyan.FFmpeg  (or: choco install ffmpeg)"
    if "darwin" in s:
        return "brew install ffmpeg"
    return "sudo apt-get update && sudo apt-get install -y ffmpeg"


def _filter_names() -> frozenset[str]:
    """Parse `ffmpeg -filters`. The flag column is 2-3 chars ('..', 'T.', 'TS').

    v1 required 3 chars, which dropped every 2-char flag and falsely reported
    `subtitles` and `xfade` as missing. Match the name + signature columns.
    """
    import re
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return frozenset()
    try:
        p = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=20)
    except Exception:
        return frozenset()
    text = (p.stdout or "") + "\n" + (p.stderr or "")
    return frozenset(m.group(1) for m in re.finditer(
        r"^\s*[A-Z.|]{2,3}\s+(\S+)\s+\S+->\S+", text, re.MULTILINE))


def _encoder_works(name: str, args: list[str]) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    try:
        p = subprocess.run(
            [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1",
             "-frames:v", "1", "-c:v", name] + args + ["-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
        return p.returncode == 0
    except Exception:
        return False


def check() -> dict:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    filters = _filter_names()
    required_filters = ("ass", "subtitles", "xfade", "overlay", "alphamerge", "loudnorm", "zoompan")
    optional = {
        "numpy": _has_module("numpy"),
        "faster_whisper": _has_module("faster_whisper"),
        "edge_tts": _has_module("edge_tts"),
        "PIL": _has_module("PIL"),
        "opencv": _has_module("cv2"),
        "demucs": _has_module("demucs"),
    }
    encoders = {
        "libx264": bool(ffmpeg) and _encoder_works("libx264", ["-preset", "veryfast", "-crf", "20"]),
        "h264_nvenc": bool(ffmpeg) and _encoder_works("h264_nvenc", ["-preset", "p5", "-rc", "constqp", "-qp", "20"]),
        "h264_qsv": bool(ffmpeg) and _encoder_works("h264_qsv", ["-global_quality", "20"]),
        "h264_amf": bool(ffmpeg) and _encoder_works("h264_amf", ["-quality", "balanced", "-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]),
        "qtrle": bool(ffmpeg) and _encoder_works("qtrle", ["-pix_fmt", "argb"]),
    }
    capabilities = {name: name in filters for name in required_filters}
    hints = []
    if not ffmpeg or not ffprobe:
        hints.append(f"Install FFmpeg: {_ffmpeg_hint()}")
    if not optional["edge_tts"]:
        hints.append("Voiceover (optional): pip install edge-tts")
    if not optional["faster_whisper"]:
        hints.append("Local subtitles/transcription (optional): pip install faster-whisper")
    if not optional["PIL"]:
        hints.append("Overlay graphics (required for intros/overlays): pip install pillow")
    if not optional["opencv"]:
        hints.append("Face-box reframe (optional): pip install opencv-python-headless; center crop is used without it")
    if not optional["demucs"]:
        hints.append("Stem separation (optional): pip install demucs")
    missing_filters = [k for k, v in capabilities.items() if not v]
    if ffmpeg and missing_filters:
        hints.append(f"FFmpeg build missing filters: {', '.join(missing_filters)} — upgrade to a full build")
    if ffmpeg and not encoders["libx264"]:
        hints.append("libx264 is not working; there is no valid fallback encoder")
    hardware = [k for k in ("h264_nvenc", "h264_qsv", "h264_amf") if encoders[k]]
    return {
        "ok": bool(ffmpeg and ffprobe and encoders["libx264"] and not missing_filters),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "required": {"ffmpeg": ffmpeg, "ffprobe": ffprobe},
        "capabilities": capabilities,
        "encoders": encoders,
        "preferred_encoder": hardware[0] if hardware else ("libx264" if encoders["libx264"] else None),
        "optional": optional,
        "hints": hints,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Check cutflow dependencies, filters and encoders.")
    ap.add_argument("--json", type=Path, default=None, help="write JSON report")
    args = ap.parse_args()
    report = check()
    if args.json:
        dump_json(args.json, report)
    status = "OK" if report["ok"] else "MISSING REQUIRED"
    print(f"[{status}] ffmpeg={report['required']['ffmpeg'] or 'MISSING'} "
          f"ffprobe={report['required']['ffprobe'] or 'MISSING'}")
    print(f"  encoder: {report['preferred_encoder']}")
    for k, v in report["capabilities"].items():
        print(f"  filter {k}: {'yes' if v else 'NO'}")
    for k, v in report["optional"].items():
        print(f"  optional {k}: {'yes' if v else 'no'}")
    for h in report["hints"]:
        print(f"  hint: {h}")
    if not report["ok"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
