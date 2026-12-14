import json


def test_keyboard_off_by_default():
    from cutflow.explainer import reel
    assert reel.keyboard_enabled({}) is False
    assert reel.keyboard_enabled({"keyboard": True}) is True
    x, y, w, h = reel._terminal_rect({})
    assert h >= 1200  # full-frame terminal when the keyboard is hidden
    assert reel._terminal_rect({"keyboard": True})[3] == 760


def test_silence_cuts_strip_dead_air():
    import numpy as np
    from cutflow.explainer import reel
    sr = 44100
    a = np.zeros((sr, 2), dtype=np.float32)
    a[1000:3000] = 0.2    # short blip
    a[20000:22000] = 0.2
    cuts = reel._silence_cuts(a, sr, max_gap=0.14, keep=0.06)
    # 0.386s gap and 0.5s tail are cut; the 0.023s lead run is under the gate
    assert len(cuts) == 2
    a0, b0 = cuts[0]
    assert 3000 <= a0 <= 6000 and 17000 <= b0 <= 20000
    assert b0 - a0 > 0.2 * sr


def test_silence_cuts_keep_intentional_pauses():
    import numpy as np
    from cutflow.explainer import reel
    sr = 44100
    a = np.zeros((sr, 2), dtype=np.float32)
    a[0:2000] = 0.2
    a[2000:30000] = 0.0    # 0.635s comedic pause
    a[30000:32000] = 0.2
    protected = [(0.05, 0.63)]
    cuts = reel._silence_cuts(a, sr, max_gap=0.14, keep=0.06, protected=protected)
    assert cuts
    assert not any(p0 < (b0 / sr) and (a0 / sr) < p1 for a0, b0 in cuts for p0, p1 in protected)


def test_split_pauses_never_reaches_tts():
    from cutflow.explainer import reel
    assert reel.split_pauses("right? Right? [pause: 0.65s] ...WRONG!") == [
        ("right? Right?", 0.65), ("...WRONG!", 0.0)]
    assert reel.split_pauses("no tags here") == [("no tags here", 0.0)]


def test_caption_layer_is_mutually_exclusive():
    from cutflow.explainer import reel
    voice = {"beats": [{"start": 0.0, "words": [{"word": "hi", "start": 0.0, "dur": 0.2}]}]}
    assert reel.use_kinetic({"kinetic_captions": True}, voice) is True
    assert reel.use_kinetic({"kinetic_captions": False}, voice) is False
    assert reel.use_kinetic({"kinetic_captions": True}, None) is False


def test_terminal_viewport_is_left_anchored():
    from cutflow.explainer import dopamine_director as dd
    z = dd.viewport_zoom(10, 1.10)
    assert 1.0 < z <= 1.10
    x0, y0 = dd.viewport_crop(1000, 1000, active_y=900, z=z)
    assert x0 == 0          # left text margin never cropped
    assert 0 <= y0 <= int(1000 * z) - 1000


def test_word_burst_spring_captions():
    from cutflow.explainer import kinetic_captions as kc
    groups = kc.bursts([("one", 0.0), ("two", 0.3), ("three", 0.6), ("four", 0.9)])
    assert len(groups) == 2 and len(groups[0]["words"]) == 3
    assert kc.spring_scale(0.0) == 1.0
    assert abs(kc.spring_scale(0.03) - 1.24) < 0.01
    assert kc.spring_scale(0.1) == 1.0
    assert kc.word_color("PROD") == kc.COL_POWER_YELLOW
    assert kc.word_color("CRASH") == kc.COL_POWER_RED
    assert kc.word_color("sudo") == kc.COL_CODE
    assert kc.word_color("PSYCHOPATH") == kc.COL_POWER_RED
    assert kc.word_color("PRODUCTION") == kc.COL_POWER_YELLOW
    assert kc.word_color("brew") == kc.COL_CODE


def test_burst_words_have_horizontal_spacing():
    import numpy as np
    from PIL import Image, ImageFont
    from cutflow.explainer import kinetic_captions as kc, reel
    font = ImageFont.truetype(str(reel.package_font("Montserrat-Bold.ttf")), 86)

    def ink_width(words):
        im = Image.new("RGB", (1080, 300), (0, 0, 0))
        assert kc.draw(im, {"caption": font}, words, 0.07, 100) is True
        a = np.asarray(im.convert("L")) > 40
        xs = np.where(a.any(axis=0))[0]
        return int(xs.max() - xs.min() + 1)

    one = ink_width([("watching", 0.0)])
    two = ink_width([("watching", 0.0), ("the", 0.2)])
    space_w = max(24, int(round(font.getlength(" "))))
    assert two >= one + font.getlength("the") + space_w - 3  # explicit gap, not glued


def test_bursts_split_at_protected_pauses():
    from cutflow.explainer import kinetic_captions as kc
    words = [("right?", 10.0), ("Right?", 10.4), ("DEAD", 11.2), ("WRONG!", 11.5)]
    groups = kc.bursts(words, pauses=[(10.9, 11.2)])
    assert [[w for w, _ in g["words"]] for g in groups] == [["right?", "Right?"], ["DEAD", "WRONG!"]]
    # without the pause the same words pack into 3-word bursts
    assert len(kc.bursts(words)[0]["words"]) == 3


def test_loop_mode_drops_outro():
    from cutflow.explainer.viral_presets import enforce_loop
    cfg = {"loop": True,
           "scenes": [
               {"caption": [[["Made with cutflow", "white"]]],
                "captions": [{"at": 0, "lines": [[["Follow", "pink"]]]},
                             {"at": 1, "lines": [[["on GitHub", "white"]]]}],
                "tts_text": "Made with cutflow."},
               {"caption": [[["Follow", "pink"]]], "tts_text": "Follow for more!"}]}
    out = enforce_loop(cfg)
    assert len(out["scenes"]) == 1
    assert out["scenes"][0]["caption"] is not None  # not a sign-off
    assert len(out["scenes"][0]["captions"]) == 1
    assert out["voice"]["tail"] == 0.0


def test_visual_resets_every_1_5_to_1_8s():
    from cutflow.explainer import dopamine_director as dd
    resets = dd.reset_times(20.0)
    gaps = [b - a for a, b in zip(resets, resets[1:])]
    assert resets and all(1.5 <= g <= 1.8 for g in gaps)
    assert dd.punch(resets[0], resets) < 0.05
    assert dd.punch(resets[0] + 0.2, resets) > 0.1
    assert dd.safe_zoom(1080, 1920, (100, 150, 980, 1700)) <= 1.15


def test_viral_mode_defaults():
    from cutflow.explainer.viral_presets import apply_viral_mode, viral_demo_config
    cfg = apply_viral_mode({})
    assert cfg["viral"] is True and cfg["loop"] is True and cfg["dopamine"] is True
    assert cfg["voice"]["tts_rate"] == "+5%" and cfg["voice"]["tts_pitch"] == "+10Hz"
    assert cfg["voice"]["max_gap"] == 0.14  # only accidental dead air, not [pause] tags
    assert cfg["voice"]["lead"] == 0.0 and cfg["voice"]["tail"] == 0.0
    demo = viral_demo_config()
    assert demo["loop"] is True and len(demo["scenes"]) == 5
    assert all(sc.get("tts_text") for sc in demo["scenes"])
    assert any("[pause: 0.65s]" in sc["tts_text"] for sc in demo["scenes"])
    assert any("DEAD WRONG" in sc["tts_text"] for sc in demo["scenes"])
    assert "motherfucker" not in json.dumps(demo)
    assert sum(1 for sc in demo["scenes"] for e in sc["events"] if e["kind"] == "flash") >= 3
    assert "Follow for more" not in json.dumps(demo)


def test_explain_and_viral_assets_present():
    from cutflow.explainer import viral_presets
    assert viral_presets.VIRAL_EASTER_EGGS
