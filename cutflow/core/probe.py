from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path

from cutflow.utils import ffmpeg

# FFmpeg prints a 2-3 character flag column before each filter name
# (` .. subtitles`, ` T. xfade`, ` TS overlay`). Parsing by token length is the
# bug that made v1 think libass and xfade were missing; match the `V->V` column
# instead so the flag field cannot be mistaken for the name.
_FILTER_RE = re.compile(r"^\s*[A-Z.|]{2,3}\s+(\S+)\s+(\S+->\S+)", re.MULTILINE)

# A candidate must prove it can encode a frame. Presence in `-encoders` is not
# proof: this machine lists h264_nvenc and every invocation fails.
_ENCODERS: list[tuple[str, list[str]]] = [
    ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "20"]),
    ("h264_qsv", ["-c:v", "h264_qsv", "-global_quality", "20"]),
    ("h264_amf", ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]),
    ("libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]),
]

REQUIRED_FILTERS = ("ass", "subtitles", "xfade", "overlay", "alphamerge", "loudnorm")


def _run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=timeout,
    )


@lru_cache(maxsize=1)
def filter_names() -> frozenset[str]:
    p = _run([ffmpeg(), "-hide_banner", "-filters"])
    out = (p.stdout or "") + "\n" + (p.stderr or "")
    return frozenset(m.group(1) for m in _FILTER_RE.finditer(out))


@lru_cache(maxsize=1)
def best_encoder() -> dict[str, object]:
    for name, args in _ENCODERS:
        try:
            p = _run(
                [ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1",
                 "-frames:v", "1"] + args + ["-f", "null", "-"],
                timeout=25,
            )
            if p.returncode == 0:
                return {"name": name, "args": args, "hardware": name != "libx264"}
        except Exception:
            continue
    raise RuntimeError("no working H.264 encoder found (tested nvenc, qsv, amf, libx264)")


@lru_cache(maxsize=1)
def ffmpeg_version() -> tuple[int, int, int]:
    """Parsed FFmpeg version, e.g. (6, 1, 1) on Ubuntu 24.04 or (9, 1, 0) on Windows."""
    p = _run([ffmpeg(), "-version"])
    text = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"ffmpeg version\s+n?(\d+)\.(\d+)(?:\.(\d+))?", text, re.IGNORECASE)
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


@lru_cache(maxsize=1)
def supported_flags() -> frozenset[str]:
    """Global/demuxer option names reported by `ffmpeg -h full`."""
    p = _run([ffmpeg(), "-hide_banner", "-h", "full"])
    text = (p.stdout or "") + "\n" + (p.stderr or "")
    return frozenset(re.findall(r"(?m)^\s*-([A-Za-z0-9_]+)", text))


def supports_flag(flag: str) -> bool:
    """True when this FFmpeg build accepts `flag` (e.g. 'filter_complex_script')."""
    return flag.lstrip("-").replace("-", "_") in supported_flags()


def filter_complex_args(script_path) -> list[str]:
    """Filter graph from a script file across FFmpeg versions.

    FFmpeg 6.x (Ubuntu 24.04) supports ``-filter_complex_script``; FFmpeg 8/9
    dropped it in favour of the generic ``-/filter_complex file`` syntax.
    """
    p = Path(script_path)
    if supports_flag("filter_complex_script"):
        return ["-filter_complex_script", str(p)]
    return ["-/filter_complex", str(p)]


def capabilities() -> dict[str, object]:
    filters = filter_names()
    enc = best_encoder()
    return {
        "ffmpeg": ffmpeg(),
        "ffmpeg_version": ".".join(map(str, ffmpeg_version())),
        "encoder": enc,
        "filters": {name: name in filters for name in REQUIRED_FILTERS},
        "filter_count": len(filters),
    }


def has_filter(name: str) -> bool:
    return name in filter_names()
