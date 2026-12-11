from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def eprint(*a: object) -> None:
    print(*a, file=sys.stderr)


def which(name: str) -> str | None:
    return shutil.which(name)


def require_bin(name: str, hint: str | None = None) -> str:
    p = which(name)
    if p:
        return p
    msg = f"required binary not found: {name}"
    if hint:
        msg += f" ({hint})"
    raise SystemExit(msg)


def ffmpeg() -> str:
    return require_bin("ffmpeg", "install FFmpeg and ensure it is on PATH")


def ffprobe() -> str:
    return require_bin("ffprobe", "install FFmpeg (includes ffprobe) and ensure it is on PATH")


def run(cmd: list[str], check: bool = True, capture: bool = True) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(cmd, text=True, capture_output=capture, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        tail = ((p.stderr or "") + "\n" + (p.stdout or ""))[-2000:]
        raise SystemExit(f"command failed ({p.returncode}): {' '.join(cmd[:6])}...\n{tail}")
    return p


def probe(path: Path) -> dict[str, Any]:
    cmd = [
        ffprobe(), "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(path),
    ]
    return json.loads(run(cmd).stdout or "{}")


def video_stream(info: dict[str, Any]) -> dict[str, Any]:
    for s in info.get("streams", []):
        if s.get("codec_type") == "video":
            return s
    raise SystemExit("no video stream found")


def audio_stream(info: dict[str, Any]) -> dict[str, Any] | None:
    for s in info.get("streams", []):
        if s.get("codec_type") == "audio":
            return s
    return None


def duration_s(info: dict[str, Any], stream: dict[str, Any] | None = None) -> float:
    for src in (stream or {}, info.get("format", {})):
        v = src.get("duration")
        if v is not None:
            try:
                return float(v)
            except ValueError:
                pass
    raise SystemExit("could not determine duration")


def rotation_deg(stream: dict[str, Any]) -> int:
    # ffprobe may expose rotation as side_data_list[].rotation or tags.rotate
    for sd in stream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                return int(round(float(sd["rotation"]))) % 360
            except Exception:
                pass
    tags = stream.get("tags") or {}
    if "rotate" in tags:
        try:
            return int(round(float(tags["rotate"]))) % 360
        except Exception:
            pass
    return 0


def display_size(stream: dict[str, Any]) -> tuple[int, int]:
    w = int(stream["width"])
    h = int(stream["height"])
    rot = abs(rotation_deg(stream)) % 360
    if rot in (90, 270):
        return h, w
    return w, h


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_media(folder: Path) -> list[Path]:
    if folder.is_file():
        return [folder]
    files = [p for p in sorted(folder.iterdir()) if p.suffix.lower() in VIDEO_EXTS]
    if not files:
        raise SystemExit(f"no video files found in {folder}")
    return files

