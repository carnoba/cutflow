from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
_BAD_PROTO = ("http://", "https://", "file:", "pipe:", "concat:", "fd:", "tcp:", "udp:", "rtmp:", "rtsp:")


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

_ENC_CACHE: list[str] | None = None

def detect_best_encoder() -> list[str]:
    """Return ffmpeg encoder args for best available working H264 encoder."""
    global _ENC_CACHE
    if _ENC_CACHE is not None:
        return list(_ENC_CACHE)
    try:
        p = subprocess.run([ffmpeg(), "-hide_banner", "-encoders"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        out = (p.stdout or "") + (p.stderr or "")
    except Exception:
        out = ""
    candidates = []
    for enc in ("h264_nvenc", "h264_qsv", "h264_amf", "h264_videotoolbox"):
        if enc in out:
            candidates.append(["-c:v", enc])
    candidates.append(["-c:v", "libx264", "-preset", "veryfast"])
    for args in candidates:
        try:
            t = subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1", "-frames:v", "1"] + args + ["-f", "null", "-"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
            if t.returncode == 0:
                _ENC_CACHE = list(args)
                return list(args)
        except Exception:
            continue
    _ENC_CACHE = ["-c:v", "libx264", "-preset", "veryfast"]
    return list(_ENC_CACHE)



def safe_media_path(value: str | Path, must_exist: bool = True) -> Path:
    s = str(value).strip()
    low = s.lower()
    if any(low.startswith(p) for p in _BAD_PROTO):
        raise SystemExit(f"unsafe media path/protocol rejected: {s}")
    p = Path(s).expanduser().resolve()
    if must_exist and not p.exists():
        raise SystemExit(f"file not found: {p}")
    if must_exist and not p.is_file():
        raise SystemExit(f"not a file: {p}")
    return p


def run(cmd: list[str], check: bool = True, capture: bool = True, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(
        cmd, text=True, capture_output=capture, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=timeout,
    )
    if check and p.returncode != 0:
        tail = ((p.stderr or "") + "\n" + (p.stdout or ""))[-2000:]
        raise SystemExit(f"command failed ({p.returncode}): {' '.join(cmd[:8])}...\n{tail}")
    return p


def run_ffmpeg(args: list[str], check: bool = True, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    cmd = [ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error"] + args
    return run(cmd, check=check, capture=True, timeout=timeout)


def run_ffprobe(args: list[str], check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    cmd = [ffprobe(), "-v", "error"] + args
    return run(cmd, check=check, capture=True, timeout=timeout)


def probe(path: Path) -> dict[str, Any]:
    path = safe_media_path(path)
    cmd = [ffprobe(), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    out = run(cmd, timeout=60).stdout or "{}"
    return json.loads(out)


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
    folder = Path(folder)
    if folder.is_file():
        return [safe_media_path(folder)]
    if not folder.exists():
        raise SystemExit(f"clips path not found: {folder}")
    files = [safe_media_path(p) for p in sorted(folder.iterdir()) if p.suffix.lower() in VIDEO_EXTS]
    if not files:
        raise SystemExit(f"no video files found in {folder}")
    return files
