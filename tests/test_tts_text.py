def test_beat_voice_text_prefers_tts_text():
    from cutflow.explainer import reel
    assert reel.beat_voice_text({"text": "on screen", "tts_text": "spoken"}) == "spoken"
    assert reel.beat_voice_text({"text": "on screen"}) == "on screen"
    assert reel.beat_voice_text({}) == ""


def test_tts_settings_and_provider(monkeypatch):
    from cutflow.explainer import reel
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert reel.resolve_tts_provider({"voice": {"tts_provider": "auto"}}) == "edge"
    s = reel.tts_settings({})
    assert s["voice"] == "en-US-GuyNeural"
    assert s["fallbacks"] == ["en-US-DavisNeural"]
    assert s["rate"] == "+13%" and s["pitch"] == "+13Hz"
    assert reel.tts_settings({"voice": {"tts_voice": "en-US-AriaNeural"}})["voice"] == "en-US-AriaNeural"
