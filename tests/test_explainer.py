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


def test_mouth_shape_maps_all_five():
    from cutflow.explainer import mascot
    assert mascot.mouth_shape(0.0) == "closed_smile"
    assert mascot.mouth_shape(0.2) == "small_o"
    assert mascot.mouth_shape(0.4) == "mid_open"
    assert mascot.mouth_shape(0.7) == "wide_ah"
    assert mascot.mouth_shape(0.95) == "excited_grin"
    assert len(mascot.MOUTH_SHAPES) == 5


def test_lip_levels_follow_audio_energy():
    import numpy as np
    sr = 8000
    dur = 2.0
    t = np.arange(int(dur * sr)) / sr
    sig = np.zeros_like(t, dtype=np.float32)
    tone = (0.4 * np.sin(2 * np.pi * 180 * t)).astype(np.float32)
    sig[int(0.5 * sr):int(1.2 * sr)] = tone[int(0.5 * sr):int(1.2 * sr)]
    track = np.stack([sig, sig], axis=1)
    levels = reel.lip_levels(track, [0.55, 0.9], fps=60, dur=dur, sr=sr)
    assert len(levels) == int(dur * 60)
    quiet = levels[: int(0.3 * 60)].max()
    loud = levels[int(0.7 * 60): int(1.0 * 60)].max()
    assert loud > 0.4
    assert quiet < 0.1
    assert loud > quiet * 4


def test_caption_at_switches_on_timed_subcaptions():
    scene = {
        "start": 23.0,
        "captions": [
            {"at": 0.0, "lines": [[["Free on", "white"]], [["every OS", "pink"]]]},
            {"at": 3.338, "lines": [[["Follow", "pink"]], [["for more", "white"]]]},
        ],
    }
    assert reel.caption_at(scene, 1.0)[0] == [[["Free on", "white"]], [["every OS", "pink"]]]
    lines, at = reel.caption_at(scene, 3.5)
    assert lines[0][0][0] == "Follow"
    assert abs(at - 26.338) < 1e-6


def test_camera_push_in_and_shake():
    zoom, dx, dy = reel.camera_at(CFG, 0.0)
    assert abs(zoom - 1.0) < 1e-6
    zoom, _, _ = reel.camera_at(CFG, 2.5)
    assert 1.0 < zoom <= 1.15 + 1e-6  # scene push + 1.6s dopamine punch, capped by safe bounds
    sc = dict(CFG)
    sc["scenes"] = [{"start": 0.0, "end": 4.0, "events": [{"t": 1.0, "kind": "speed_pill"}]}]
    _, dx, dy = reel.camera_at(sc, 1.02)
    assert dx != 0 or dy != 0  # micro-shake right after 5x SPEED


def test_keyboard_layout_has_spacebar_and_unique_keys():
    keys = reel.keyboard_keys(1080, 1920)
    chars = [k["char"] for k in keys]
    assert " " in chars
    assert len(chars) == len(set(chars))
    assert all(len(k["rect"]) == 4 for k in keys)
