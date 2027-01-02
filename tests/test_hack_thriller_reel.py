from pathlib import Path

from cutflow.explainer.hack_thriller_reel import plan_timeline, spring, ease_out_back, ease_in_out_cubic, ease_out_expo


def test_hack_thriller_easing_helpers():
    assert abs(spring(0.0)) < 0.01
    v = spring(0.6, stiffness=180, damping=14)
    assert 0.9 < v < 1.15
    for fn in (ease_out_back, ease_in_out_cubic, ease_out_expo):
        assert abs(fn(0.0)) < 1e-6
        assert abs(fn(1.0) - 1.0) < 1e-6


def test_hack_thriller_tts_duration_guards():
    metas = [{"act":i, "tts_dur":3.0 + i*0.2, "spoken":"x", "wav":"x.wav"} for i in range(7)]
    planned, total = plan_timeline(metas)
    assert len(planned) == 7
    for m in planned:
        # never truncate: act duration covers full tts + breathing room
        assert m["dur"] >= m["tts"] + 0.25
    assert 30.0 < total < 60.0
    src = Path("cutflow/explainer/hack_thriller_reel.py").read_text(encoding="utf-8")
    assert "stop_periods=1" not in src
    assert "start_periods=1" in src
