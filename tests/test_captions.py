from pathlib import Path

from cutflow.core.captions import STYLE_NAMES, remap_source_events, segments_to_ass
from cutflow.core.timeline import from_dict


def test_default_clean_outline_is_boxless():
    ass = segments_to_ass([{"start": 0.0, "end": 1.0, "text": "hello world",
                            "words": [{"word": "hello", "start": 0.0, "end": 0.4},
                                      {"word": "world", "start": 0.4, "end": 1.0}]}],
                          1080, 1920)
    style = next(line for line in ass.splitlines() if line.startswith("Style:"))
    # BorderStyle=1 (outline+shadow), not 3/4 (box). Outline 2.2, Shadow 1.5.
    assert ",1,2.2,1.5," in style
    assert "colorkey" not in ass.lower()
    assert "Dialogue:" in ass


def test_nine_caption_styles_render():
    segs = [{"start": 0.0, "end": 1.2, "text": "hello there world now",
             "words": [{"word": "hello", "start": 0.0, "end": 0.3},
                       {"word": "there", "start": 0.3, "end": 0.6},
                       {"word": "world", "start": 0.6, "end": 0.9},
                       {"word": "now", "start": 0.9, "end": 1.2}]}]
    assert len(STYLE_NAMES) == 9
    for name in STYLE_NAMES:
        ass = segments_to_ass(segs, 1920, 1080, name)
        assert "Dialogue:" in ass
        assert "colorkey" not in ass.lower()
    boxed = segments_to_ass(segs, 1920, 1080, "boxed_classic")
    assert ",3," in next(line for line in boxed.splitlines() if line.startswith("Style:"))
    pill = segments_to_ass(segs, 1920, 1080, "soft_pill")
    assert ",4," in next(line for line in pill.splitlines() if line.startswith("Style:"))
    active = segments_to_ass(segs, 1920, 1080, "active_pill")
    assert ",4," in next(line for line in active.splitlines() if line.startswith("Style:"))
    assert "Dialogue:" in active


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
