import json, subprocess
from pathlib import Path

from cutflow.plan_edit import parse_brief
from cutflow.privacy_blur import detect_sensitive_speech, apply_blur_regions
from cutflow.core.graphics import make_lower_third


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout + r.stderr)[-800:]
    return r


def test_parse_brief_maps_instructions():
    b = parse_brief("cut 45 min down to 12 min highlight, keep voice untouched, smooth transitions, clean captions, cool intro/outro, warm filter, blur card at 04:15")
    assert b["target_seconds"] == 12 * 60
    assert b["subtitles"] is True
    assert b["intro"] is True
    assert b["outro"] is True
    assert b["color_preset"] == "warm"
    assert b["transition_style"] == "dissolve"
    assert len(b["blur_regions"]) == 1
    assert b["blur_regions"][0]["start"] == 255


def test_detect_sensitive_speech_flags():
    flags = detect_sensitive_speech([{"start": 10, "end": 12, "text": "my password is hunter2"}])
    assert flags and flags[0]["type"] == "speech_sensitive"
    assert "password" in flags[0]["reason"]


def test_blur_regions_gaussian_and_pixelate(tmp_path: Path):
    src = tmp_path / "src.mp4"
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc2=size=320x180:rate=30","-t","1","-pix_fmt","yuv420p",str(src)])
    out1 = tmp_path / "g.mp4"
    out2 = tmp_path / "p.mp4"
    apply_blur_regions(src, out1, [{"start":0.1,"end":0.8,"x":0.2,"y":0.2,"w":0.3,"h":0.3,"style":"gaussian"}])
    apply_blur_regions(src, out2, [{"start":0.1,"end":0.8,"x":0.2,"y":0.2,"w":0.3,"h":0.3,"style":"pixelate"}])
    assert out1.exists() and out1.stat().st_size > 1000
    assert out2.exists() and out2.stat().st_size > 1000


def test_lower_third_alpha_png(tmp_path: Path):
    out = tmp_path / "lt.png"
    make_lower_third("HELLO WORLD", "alpha overlay", out, width=640, height=360)
    assert out.exists() and out.stat().st_size > 1000
    from PIL import Image
    assert Image.open(out).mode == "RGBA"
