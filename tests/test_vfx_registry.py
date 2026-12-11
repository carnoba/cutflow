import json
import subprocess
from pathlib import Path

import pytest

from amv_studio.vfx_engine import ALL_PRESETS, get_preset
from amv_studio.render_edit import TRANSITION_ENTRY, SIMPLE_VFX, LAYOUTS


def test_unknown_vfx_raises():
    with pytest.raises(ValueError):
        get_preset("not_a_real_vfx")


def test_registry_has_expected_minimum():
    # 25+ named presets in registry
    assert len(ALL_PRESETS) >= 25
    for k in ["whip_left", "flash_white", "rgb_glitch", "halation_glow", "split_2_vertical", "ken_burns_in"]:
        assert k in ALL_PRESETS


def test_transition_and_layout_maps_cover_registry():
    for name in ["whip_left","whip_right","whip_up","whip_down","zoom_crash_in","zoom_crash_out","flash_white","flash_invert","rgb_glitch","dissolve","wipe_circle","slide_push","film_burn"]:
        assert name in TRANSITION_ENTRY
    for name in ["split_2_vertical","split_2_horizontal","split_3_manga","pip_corner"]:
        assert name in LAYOUTS


def test_render_rejects_unknown_name(tmp_path: Path):
    # build tiny synthetic inputs
    clips = tmp_path / "clips"
    clips.mkdir()
    audio = tmp_path / "a.wav"
    # make assets via ffmpeg
    def run(cmd):
        r = subprocess.run(cmd, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-500:]
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc2=size=320x180:rate=30","-t","1","-pix_fmt","yuv420p",str(clips/"c1.mp4")])
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","lavfi","-i","sine=frequency=440:duration=1","-ar","44100","-ac","2",str(audio)])
    cmd = ["python","-m","amv_studio.cli","render","--clips",str(clips),"--audio",str(audio),"--out",str(tmp_path/"o.mp4"),"--max-duration","1","--vfx","totally_fake_vfx"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode != 0
    assert "unknown vfx" in (r.stdout + r.stderr).lower()
