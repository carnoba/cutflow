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
