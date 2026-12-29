from pathlib import Path

def test_prompt_list_reel_tts_not_truncated():
    # source-level guard: no stop_periods=1 truncation
    src = Path("cutflow/explainer/prompt_list_reel.py").read_text(encoding="utf-8")
    assert "stop_periods=1" not in src, "silenceremove must not cut audio at first pause (stop_periods=1)"

    from cutflow.explainer.prompt_list_reel import plan_timeline

    # synthetic metadata covering hook + 12 prompts + outro
    meta = [{"kind":"hook","tts_dur":3.2,"spoken":"hook"}]
    for i in range(12):
        meta.append({"kind":"prompt","i":i,"tts_dur":2.0 + i*0.2,"spoken":f"p{i}"})
    meta.append({"kind":"outro","tts_dur":2.8,"spoken":"outro"})

    planned, total = plan_timeline(meta)
    assert len(planned) == 14
    for seg in planned:
        tts = float(seg["tts_dur"])
        beat = float(seg["dur"])
        # never truncate: beat must cover full tts + padding
        assert beat >= tts + 0.09, (seg["kind"], tts, beat)
        if seg["kind"] == "hook":
            assert tts >= 0.0 and beat >= 1.8
        elif seg["kind"] == "outro":
            assert beat >= 2.0
        else:
            assert beat >= 1.6


def test_prompt_list_reel_motion_helpers():
    from cutflow.explainer.prompt_list_reel import spring, ease_out_back, ease_in_out_cubic, ease_out_expo, anticipation_scale, cam_shake
    assert 0.9 < spring(0.6, stiffness=180, damping=14) < 1.1
    assert abs(spring(0.0)) < 0.01
    for fn in (ease_out_back, ease_in_out_cubic, ease_out_expo):
        assert abs(fn(0.0) - 0.0) < 1e-6
        assert abs(fn(1.0) - 1.0) < 1e-6
    sx, sy = anticipation_scale(0.32, impact_t=0.35, pre=0.08)
    assert sx > 1.0 and sy < 1.0
    sx2, sy2 = anticipation_scale(1.0, impact_t=0.35, pre=0.08)
    assert abs(sx2 - 1.0) < 0.15
    dx, dy = cam_shake(0.1, impact_t=0.05, dur=0.18, mag=6)
    assert abs(dx) > 0 or abs(dy) > 0
    dx2, dy2 = cam_shake(0.5, impact_t=0.05, dur=0.18, mag=6)
    assert dx2 == 0.0 and dy2 == 0.0
