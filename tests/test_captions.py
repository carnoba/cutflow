import subprocess
from pathlib import Path

from cutflow.core.captions import segments_to_ass
from cutflow.core.timeline import from_dict
from cutflow.core.captions import remap_source_events


def test_ass_uses_libass_box_not_colorkey():
    ass = segments_to_ass([{"start": 0.0, "end": 1.0, "text": "hello world",
                            "words": [{"word": "hello", "start": 0.0, "end": 0.4},
                                      {"word": "world", "start": 0.4, "end": 1.0}]}],
                          1080, 1920, "pop")
    assert "Montserrat" in ass
    assert "BorderStyle" in ass
    assert "colorkey" not in ass.lower()
    assert "Dialogue:" in ass


def test_ass_escapes_injection_and_keeps_safe_margins():
    ass = segments_to_ass([{"start": 0, "end": 1, "text": "{evil} line"}], 1920, 1080, "clean")
    assert "{evil}" not in ass
    assert "(evil)" in ass
    style = next(line for line in ass.splitlines() if line.startswith("Style: Clean"))
    margins = [int(x) for x in style.split(",")[19:21]]
    assert min(margins) >= 100


def test_remap_source_events_follows_jump_cuts(tmp_path: Path):
    p = tmp_path / "a.mp4"
    p.write_bytes(b"x")
    tl = from_dict({"segments": [
        {"src": str(p), "src_in": 10.0, "dur": 2.0},
        {"src": str(p), "src_in": 30.0, "dur": 2.0},
    ]})
    events = [{"start": 10.5, "end": 11.0, "text": "first"},
              {"start": 30.5, "end": 31.0, "text": "second"}]
    out = remap_source_events(tl, events)
    assert out[0]["start"] == 0.5
    assert out[1]["start"] == 2.5
