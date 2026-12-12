import json
import subprocess
from pathlib import Path

import pytest

from cutflow.core import render as core_render
from cutflow.core.graphics import make_alpha_mov, make_lower_third
from cutflow.utils import probe, video_stream


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, (p.stdout + p.stderr)[-1200:]
    return p


def make_clip(path: Path, freq: int, seconds: float = 1.4):
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=24:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
         "-ar", "44100", "-ac", "2", "-pix_fmt", "yuv420p", "-shortest", str(path)])


def test_full_core_render(tmp_path: Path):
    c1, c2 = tmp_path / "c1.mp4", tmp_path / "c2.mp4"
    make_clip(c1, 440)
    make_clip(c2, 660)
    music = tmp_path / "music.wav"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
         "-i", "sine=frequency=220:duration=5", "-ar", "44100", "-ac", "2", str(music)])

    lt_png = tmp_path / "lt.png"
    make_lower_third("Brandon", "Host", lt_png, 320, 180)
    ass_events = [
        {"start": 0.2, "end": 0.9, "text": "hello world",
         "words": [{"word": "hello", "start": 0.2, "end": 0.5},
                   {"word": "world", "start": 0.5, "end": 0.9}]},
        {"start": 1.4, "end": 2.0, "text": "second line",
         "words": [{"word": "second", "start": 1.4, "end": 1.7},
                   {"word": "line", "start": 1.7, "end": 2.0}]},
    ]
    data = {
        "version": 2, "width": 320, "height": 180, "fps": 24,
        "segments": [
            {"src": str(c1), "src_in": 0.0, "dur": 1.0},
            {"src": str(c2), "src_in": 0.0, "dur": 1.0, "jl": "J", "punch": 1.08,
             "transition": {"type": "fade", "dur": 0.2}},
            {"src": str(c1), "src_in": 0.2, "dur": 1.0, "jl": "L"},
        ],
        "captions": {"events": ass_events},
        "overlays": [{"path": str(lt_png), "start": 0.3, "end": 1.2,
                      "x": "0", "y": "0", "slide": False}],
        "music": {"path": str(music), "gain_db": -20.0, "duck_db": -12.0},
        "loudness": {"target": -14.0, "true_peak": -1.5},
        "intro": {"title": "Proof", "subtitle": "core render", "dur": 0.6},
    }
    out = tmp_path / "render.mp4"
    report = core_render.render(data, out, workdir=tmp_path / "work")

    assert out.exists() and out.stat().st_size > 5000
    assert report["encode_passes"] == 1
    assert report["transitions"] == 1
    assert report["punch_ins"] == 1
    assert report["jl_windows"] >= 2
    assert report["captions"]
    assert Path(report["captions"]).exists()
    assert report["audio"]["lufs"] is not None
    assert abs(report["audio"]["lufs"] - (-14.0)) < 2.0

    info = probe(out)
    assert any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    vs = video_stream(info)
    assert (int(vs["width"]), int(vs["height"])) == (320, 180)
    v_dur = float(vs["duration"])
    a_dur = max(float(s["duration"]) for s in info["streams"] if s.get("codec_type") == "audio")
    assert abs(v_dur - a_dur) < 0.1

    movs = list((tmp_path / "work").glob("overlay_*.mov"))
    assert movs, "alpha overlay intermediate missing"
    mov_stream = video_stream(probe(movs[0]))
    assert mov_stream["pix_fmt"] == "argb"


def test_alpha_mov_is_argb(tmp_path: Path):
    png = tmp_path / "lt.png"
    make_lower_third("Test", "Alpha", png, 320, 180)
    mov = make_alpha_mov(png, tmp_path / "lt.mov", 0.5, 24)
    assert video_stream(probe(mov))["pix_fmt"] == "argb"


def test_refuses_to_overwrite_source(tmp_path: Path):
    c1 = tmp_path / "c1.mp4"
    make_clip(c1, 440)
    data = {"width": 320, "height": 180, "fps": 24,
            "segments": [{"src": str(c1), "dur": 1.0}]}
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        core_render.render(data, c1)


def test_zoompan_plus_xfade_timebase(tmp_path: Path):
    c1, c2 = tmp_path / "c1.mp4", tmp_path / "c2.mp4"
    make_clip(c1, 440)
    make_clip(c2, 660)
    data = {"width": 320, "height": 180, "fps": 24, "segments": [
        {"src": str(c1), "dur": 1.0},
        {"src": str(c2), "dur": 1.0},
        {"src": str(c1), "src_in": 0.2, "dur": 1.0, "punch": 1.08,
         "transition": {"type": "fade", "dur": 0.2}},
    ]}
    out = tmp_path / "xfade_punch.mp4"
    report = core_render.render(data, out, workdir=tmp_path / "w")
    assert report["encode_passes"] == 1
    assert report["transitions"] == 1
    assert report["punch_ins"] == 1
    assert out.stat().st_size > 5000
