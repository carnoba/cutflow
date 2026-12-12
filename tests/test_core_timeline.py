import subprocess
from pathlib import Path

import pytest

from cutflow.core.timeline import TimelineError, from_dict


def clip(tmp_path: Path, name: str = "c.mp4") -> Path:
    p = tmp_path / name
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "testsrc2=size=160x90:rate=30", "-t", "2", "-pix_fmt", "yuv420p", str(p)],
                   check=True)
    return p


def test_rejects_unknown_transition(tmp_path: Path):
    p = clip(tmp_path)
    with pytest.raises(TimelineError):
        from_dict({"segments": [{"src": str(p), "dur": 1},
                                {"src": str(p), "dur": 1,
                                 "transition": {"type": "whip_left", "dur": 0.2}}]})


def test_frame_snaps_and_caps_transition(tmp_path: Path):
    p = clip(tmp_path)
    tl = from_dict({"fps": 30, "segments": [
        {"src": str(p), "dur": 1.01},
        {"src": str(p), "dur": 0.3, "transition": {"type": "fade", "dur": 1.5}},
    ]})
    assert tl.segments[0].dur == pytest.approx(1.0)
    assert tl.segments[1].transition_dur <= 0.15 + 1e-9


def test_jl_moves_audio_boundary(tmp_path: Path):
    p = clip(tmp_path)
    tl = from_dict({"segments": [
        {"src": str(p), "dur": 1.0},
        {"src": str(p), "dur": 1.0, "jl": "J"},
        {"src": str(p), "dur": 1.0, "jl": "L"},
    ]})
    assert tl.segments[1].audio_start < tl.segments[1].start
    assert tl.segments[2].audio_start > tl.segments[2].start
    assert tl.duration == pytest.approx(3.0)


def test_hard_cut_has_no_overlap_and_xfade_shortens(tmp_path: Path):
    p = clip(tmp_path)
    hard = from_dict({"segments": [{"src": str(p), "dur": 1.0}, {"src": str(p), "dur": 1.0}]})
    xf = from_dict({"segments": [{"src": str(p), "dur": 1.0},
                                 {"src": str(p), "dur": 1.0,
                                  "transition": {"type": "fade", "dur": 0.4}}]})
    assert hard.duration == pytest.approx(2.0)
    assert xf.duration == pytest.approx(1.6)
    assert xf.segments[1].start == pytest.approx(0.6)


def test_missing_source_fails_loudly(tmp_path: Path):
    with pytest.raises(TimelineError, match="not found"):
        from_dict({"segments": [{"src": str(tmp_path / "nope.mp4"), "dur": 1}]})
