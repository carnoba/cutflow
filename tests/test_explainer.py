import json

from cutflow.explainer import reel


CFG = {
    "duration": 6.0,
    "scenes": [
        {"start": 0.0, "end": 3.0, "events": [
            {"t": 0.5, "kind": "cmd", "text": "genact", "cps": 10},
            {"t": 1.0, "kind": "out", "rate": 2, "lines": [["Compiling a", "green"], ["Building", "cyan"]]},
            {"t": 2.0, "kind": "progress", "prefix": "Building ", "from": 0, "to": 100, "dur": 1.0},
        ]},
        {"start": 3.0, "end": 6.0, "events": [
            {"t": 0.1, "kind": "clear"},
            {"t": 0.2, "kind": "cmd", "text": "genact --speed-factor 5", "cps": 20},
        ]},
    ],
}


def test_events_are_absolute_and_sorted():
    evs = reel._events(CFG)
    assert [e["t"] for e in evs] == sorted(e["t"] for e in evs)
    assert evs[-1]["t"] == 3.2


def test_replay_typing_and_streaming():
    evs = reel._events(CFG)
    lines = reel.replay(evs, 1.6, 20)
    assert lines[0]["kind"] == "cmd"
    assert len(lines) >= 2  # command + at least one streamed output line
    assert any(l.get("text") == "Compiling a" for l in lines)


def test_replay_progress_animates():
    evs = reel._events(CFG)
    pct, bar = reel._progress_text(reel.replay(evs, 2.5, 20)[-1], 2.5)
    assert 0 < pct < 100
    assert "[" in bar and bar.endswith("]")


def test_clear_resets_terminal():
    evs = reel._events(CFG)
    lines = reel.replay(evs, 3.4, 20)
    assert len(lines) == 1
    assert lines[0]["kind"] == "cmd"
    assert lines[0]["text"].startswith("genact --speed")


def test_caption_words_follow_beat_offsets():
    voice = {"beats": [{"start": 4.0, "words": [{"word": "genact", "start": 0.5, "dur": 0.2}]}]}
    words = reel._words_for_scene(CFG, voice, 0)
    assert words == [("genact", 4.5)]
