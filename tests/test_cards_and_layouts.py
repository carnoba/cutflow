from pathlib import Path

from cutflow.core.captions import segments_to_ass
from cutflow.core import layouts
from cutflow.core.timeline import Segment, from_dict
from cutflow.sfx_engine import GENERATORS, click, ding, pop, tick


def _seg(**kw):
    base = dict(src=Path("dummy.mp4"), src_in=0.0, dur=2.0)
    base.update(kw)
    return Segment(**base)


def test_layout_chains_emit_expected_filters():
    ref = {"x": 0.5, "y": 0.4, "found": False}
    seg = _seg()
    fs = layouts.fullscreen_chain(0, seg, 1080, 1920, 30, ref, "")
    assert "[v0]" in fs and "scale=1080:1920" in fs

    split = layouts.split_top_card_chain(0, 1, _seg(layout="split_top_card"), 1080, 1920, 30, ref, "")
    joined = ";".join(split)
    assert "overlay=x=0:y=" in joined and "[v0]" in joined and "color=c=0x0E121B" in joined

    pip = layouts.pip_bottom_left_chain(0, 1, _seg(layout="pip_bottom_left"), 1080, 1920, 30, ref, "")
    joined = ";".join(pip)
    assert "overlay=x=" in joined and "[v0]" in joined and "0xFFD400" in joined


def test_timeline_accepts_layout_fields(tmp_path: Path):
    a = tmp_path / "a.mp4"
    b = tmp_path / "b.mp4"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    tl = from_dict({"width": 1080, "height": 1920, "fps": 30, "segments": [
        {"src": str(a), "dur": 1.0, "layout": "split_top_card", "card_src": str(b)},
        {"src": str(a), "dur": 1.0, "layout": "pip_bottom_left", "pip_src": str(b)},
    ]})
    assert tl.segments[0].layout == "split_top_card"
    assert tl.segments[1].layout == "pip_bottom_left"
    assert tl.segments[0].card_src == b.resolve()


def test_motion_card_renders_argb_mov(tmp_path: Path):
    from cutflow.core.cards import make_card
    from cutflow.utils import probe, video_stream

    out = tmp_path / "check.mov"
    make_card("checklist_card", out, items=["Hook", "Proof", "CTA"], width=640, height=420, dur=0.6, fps=24,
              row_times=[0.1, 0.25, 0.4])
    v = video_stream(probe(out))
    assert v["codec_name"] == "qtrle"
    assert v["pix_fmt"] == "argb"


def test_active_pill_and_ui_sfx():
    ass = segments_to_ass([{"start": 0, "end": 1, "text": "hello world",
                            "words": [{"word": "hello", "start": 0, "end": 0.5}, {"word": "world", "start": 0.5, "end": 1.0}]}],
                          1080, 1920, "active_pill")
    assert "Style: ActivePill" in ass
    assert "Dialogue:" in ass
    for name in ("pop", "click", "tick", "ding", "ui_pop"):
        assert name in GENERATORS
    assert "whoosh" not in GENERATORS and "riser" not in GENERATORS
    assert len(pop()) > 100
    assert len(click()) > 100
    assert len(tick()) > 100
    assert len(ding()) > 100
