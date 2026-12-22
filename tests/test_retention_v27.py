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


def test_profanity_caption_masking():
    from cutflow.explainer import kinetic_captions as kc
    assert kc.mask_word("fucking") == "f*cking"
    assert kc.mask_word("fuck!") == "f*ck!"
    assert kc.mask_word("Shit") == "Sh*t"
    assert kc.mask_word("DUMBASS") == "D*MBASS"
    assert kc.mask_word("motherfucker") == "m*therf*cker"
    assert kc.mask_word("bitch") == "b*tch"
    assert kc.mask_word("asshole") == "a**hole"
    assert kc.mask_word("sudo") == "sudo"
    assert kc.mask_word("fuck", mask=False) == "fuck"
    assert kc.mask_word("win-get") == "winget"


def test_censor_bleep_is_tonal_and_faded():
    import numpy as np
    from cutflow import sfx_engine
    a = sfx_engine.censor_bleep(duration=0.2)
    assert len(a) == int(0.2 * 44100)
    assert abs(a[0]) < 1e-3 and abs(a[-1]) < 1e-3   # 10ms fade in/out: no click
    assert abs(float(np.abs(a).max()) - 0.138) < 0.01  # -19.5 LUFS level
    spec = np.abs(np.fft.rfft(a))
    fr = np.fft.rfftfreq(len(a), 1 / 44100)
    assert abs(fr[int(np.argmax(spec))] - 1000) < 5   # TV-style 1 kHz tone
    assert "censor_bleep" in sfx_engine.GENERATORS


def test_partial_onset_keeps_consonants():
    from cutflow.explainer import reel
    a, b = reel.partial_onset_window(10.0, 10.6)      # long word: exact 65/35
    assert abs(a - 10.065) < 1e-6 and abs(b - 10.565) < 1e-6
    a, b = reel.partial_onset_window(10.0, 10.1)      # short word: core >= 55%
    assert b - a >= 0.1 * 0.55 - 1e-6
    assert a > 10.0 and b < 10.1                      # some onset/tail still audible


def test_trailing_word_survives_loop_trim():
    import numpy as np
    from cutflow.explainer import reel
    sr = 44100
    a = np.zeros((sr, 2), dtype=np.float32)
    a[5000:15000] = 0.2      # final word body
    a[15000:18000] = 0.001   # decay below the quiet floor
    word_end = 18000 / sr
    cuts = reel._silence_cuts(a, sr, max_gap=0.14, keep=0.06, tail_floor=word_end + 0.12)
    assert cuts and cuts[-1][1] == len(a)                       # 0.0s dead silence at the end
    assert cuts[-1][0] >= 18000 + int(0.12 * sr)                # 120ms decay buffer kept
    loose = reel._silence_cuts(a, sr, max_gap=0.14, keep=0.06)  # without the guard cuts earlier
    assert loose[-1][0] < cuts[-1][0]


def test_spoken_profanity_windows(tmp_path):
    import json
    import pytest
    from cutflow.explainer import reel
    meta = [{"i": 0, "text": "x", "mp3": "x", "words": [
        {"word": "What", "start": 0.0, "dur": 0.2},
        {"word": "the", "start": 0.2, "dur": 0.1},
        {"word": "fuck!", "start": 0.3, "dur": 0.25}]}]
    (tmp_path / "voice_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    cfg = {"voice": {"dir": str(tmp_path), "beat_starts": [5.0]}}
    wins = reel.spoken_profanity(cfg)
    assert len(wins) == 1
    assert wins[0][0] == pytest.approx(5.3) and wins[0][1] == pytest.approx(5.55)


def test_arcade_theme_and_raccoon_mascot():
    import numpy as np
    from cutflow.explainer import reel, mascot
    th = reel.theme({"theme": "arcade_obsidian"})
    assert th["bg"] == (11, 16, 27) and th["card_a"] == (253, 246, 227)
    assert th["cyan"] == (0, 245, 212) and th["gold"] == (255, 183, 3)
    assert "cyber_raccoon" in mascot.MASCOT_STYLES
    for state in ("idle", "cool", "amazed", "hacker_shades", "happy"):
        tile = mascot.mascot_tile("cyber_raccoon", 1.2, state, mouth=0.6)
        arr = np.asarray(tile)
        assert arr.shape[:2] == (mascot.TH, mascot.TW)
        assert int(arr[..., 3].max()) > 0


def test_gamified_overlays_render():
    import numpy as np
    from cutflow.explainer import reel
    events = [
        {"t": 0.0, "kind": "kiosk_card", "dur": 4, "stage": "SITE 1 / 3", "title": "1AI API Key"},
        {"t": 0.0, "kind": "stamped_window", "dur": 4, "models": ["DeepSeek V4.1", "GLM 5.3"]},
        {"t": 0.0, "kind": "coin_meter_race", "dur": 4, "values": [3, 1.5, 1],
         "labels": ["1AI", "Inferway", "Malibu"]},
        {"t": 0.0, "kind": "high_score_board", "dur": 4,
         "rows": ["GPT-6 LUNA", "CLAUDE SONNET", "CLAUDE HAIKU", "KIMI K3.1 PRO"]},
        {"t": 0.0, "kind": "vending_slots", "dur": 4,
         "slots": ["DeepSeek V4.1", "GLM 5.3", "Qwen 3.8", "GLM 5.3 Flash"]},
    ]
    cfg = {"theme": "arcade_obsidian", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    for ev in events:
        one = dict(cfg, scenes=[{"start": 0.0, "events": [ev]}])
        frame = stage.copy()
        reel.draw_overlays(frame, one, f, 2.0)
        diff = int(np.abs(np.asarray(frame).astype(int) - np.asarray(stage).astype(int)).sum())
        assert diff > 0, ev["kind"]
        da = np.abs(np.asarray(frame.convert("L")).astype(int) - np.asarray(stage.convert("L")).astype(int))
        xs = np.where((da > 30).any(axis=0))[0]
        assert xs.min() >= 40 and xs.max() <= 1040, ev["kind"]


def test_mascot_anchor_glide_and_lean():
    from cutflow.explainer import reel
    cfg = {"width": 1080, "height": 1920,
           "scenes": [{"start": 0.0, "mascot_anchor": "bottom_center"},
                      {"start": 10.0, "mascot_anchor": "mid_right"},
                      {"start": 20.0, "mascot_anchor": "bottom_left"}]}
    assert reel.mascot_at(cfg, 9.9)[:2] == (540, 1400)
    xm, _, _, hop = reel.mascot_at(cfg, 10.16)          # mid-glide
    assert xm > 540 and hop > 0                          # travelling with a hop arc
    x1, y1, lean1, _ = reel.mascot_at(cfg, 10.5)          # arrived at mid_right
    assert (x1, y1) == (830, 1000)
    assert lean1 > 0                                    # leans toward the centre
    x2, y2, lean2, _ = reel.mascot_at(cfg, 20.5)
    assert (x2, y2) == (240, 1400) and lean2 < 0
    # bottom anchors never reach the caption block
    cfg["scenes"][2]["mascot_anchor"] = [150, 1700]
    assert reel.mascot_at(cfg, 20.5)[1] <= 1460


def test_kiosk_card_starts_below_terminal_header():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "arcade_obsidian", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    one = dict(cfg, scenes=[{"start": 0.0, "events": [
        {"t": 0.0, "kind": "kiosk_card", "dur": 4, "y": 0, "stage": "SITE 1 / 3", "title": "X"}]}])
    frame = stage.copy()
    reel.draw_overlays(frame, one, f, 2.0)
    a = np.asarray(frame.convert("L")).astype(int)
    base = np.asarray(stage.convert("L")).astype(int)
    _, y, _, _ = reel._terminal_rect(cfg)
    assert np.abs(a[y:y + 52] - base[y:y + 52]).sum() == 0   # header untouched


def test_coin_meter_left_padding():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "arcade_obsidian", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    one = dict(cfg, scenes=[{"start": 0.0, "events": [
        {"t": 0.0, "kind": "coin_meter_race", "dur": 4, "x": 110, "y": 820, "w": 860,
         "values": [3.0, 1.5, 1.0], "labels": ["1AI", "Inferway", "Malibu"]}]}])
    frame = stage.copy()
    reel.draw_overlays(frame, one, f, 3.0)
    a = np.asarray(frame.convert("RGB")).astype(int)
    strip = a[840:1200, 130:150]   # 24px inner padding: no coin/label ink touches the border
    gold = ((strip[:, :, 0] > 200) & (strip[:, :, 1] > 140) & (strip[:, :, 2] < 120)).sum()
    assert int(gold) == 0


def test_coin_stack_never_covers_token_label():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "arcade_obsidian", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    one = dict(cfg, scenes=[{"start": 0.0, "events": [
        {"t": 0.0, "kind": "coin_meter_race", "dur": 4, "x": 110, "y": 860, "w": 680,
         "values": [3.0, 1.5, 1.0], "labels": ["1AI", "Inferway", "Malibu"]}]}])
    frame = stage.copy()
    reel.draw_overlays(frame, one, f, 3.0)
    a = np.asarray(frame.convert("RGB")).astype(int)
    label_right = 64 + f["card"].getlength("5.5M")   # total shown at t=3.0
    gold = (a[:, :, 0] > 240) & (a[:, :, 1] > 170) & (a[:, :, 2] < 60)
    below = gold[980:1250]                            # below the label row
    xs = np.where(below.any(axis=0))[0] - (110 - 20)
    assert len(xs) and xs.min() >= label_right + 15   # coins sit right of the number


def test_vending_chips_below_header():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "arcade_obsidian", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    one = dict(cfg, scenes=[{"start": 0.0, "events": [
        {"t": 0.0, "kind": "vending_slots", "dur": 4, "x": 110, "y": 480,
         "slots": ["DeepSeek V4.1", "GLM 5.3", "Qwen 3.8", "GLM 5.3 Flash"]}]}])
    frame = stage.copy()
    reel.draw_overlays(frame, one, f, 3.0)
    a = np.asarray(frame.convert("RGB")).astype(int)
    card_top = 480 - 20 + 16
    head = a[card_top + 10:card_top + 58]
    cyan = ((head[:, :, 0] < 40) & (head[:, :, 1] > 220) & (head[:, :, 2] > 190)).sum()
    assert int(cyan) == 0     # no chip ink over the header title


def test_outer_canvas_steady_when_pulse_disabled():
    from cutflow.explainer import reel
    cfg = {"width": 1080, "height": 1920, "duration": 20.0, "outer_canvas_zoom_pulse": False,
           "camera_max_zoom": 1.15, "scenes": [{"start": 0.0}, {"start": 8.0}]}
    for t in (0.0, 1.0, 1.7, 5.0, 8.4, 15.0):
        z, dx, dy = reel.camera_at(cfg, t)
        assert z == 1.0 and dx == 0 and dy == 0     # rock-steady outer canvas
    cfg.pop("outer_canvas_zoom_pulse")
    assert reel.camera_at(cfg, 3.0)[0] > 1.0        # default still pulses

def test_word_gaps_survive_fit_shrink():
    import numpy as np
    from PIL import Image, ImageFont
    from cutflow.explainer import kinetic_captions as kc, reel
    font = ImageFont.truetype(str(reel.package_font("Montserrat-Bold.ttf")), 86)
    words = [("extraordinarily", 0.0), ("watching", 0.2), ("everything", 0.4)]
    im = Image.new("RGB", (1080, 300), (0, 0, 0))
    assert kc.draw(im, {"caption": font}, words, 0.07, 100) is True
    cols = (np.asarray(im.convert("L")) > 40).any(axis=0)
    runs, start = [], None
    for i, v in enumerate(cols):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i)); start = None
    if start is not None:
        runs.append((start, len(cols)))
    big = [b - a for (_, a), (b, _) in zip(runs, runs[1:]) if b - a >= 20]
    assert len(big) >= 2, big   # both word gaps stay >= 24px even when the line is shrunk



def test_high_scores_rows_do_not_touch_scores():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "arcade_obsidian", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    one = dict(cfg, scenes=[{"start": 0.0, "events": [
        {"t": 0.0, "kind": "high_score_board", "dur": 4, "x": 120, "y": 215, "w": 600, "h": 1000,
         "rows": ["GPT-6 LUNA", "CLAUDE SONNET", "CLAUDE HAIKU", "KIMI K3.1 PRO"],
         "row_times": [0.2, 0.4, 0.6, 0.8]}]}])
    frame = stage.copy()
    reel.draw_overlays(frame, one, f, 3.0)
    a = np.asarray(frame.convert("L")).astype(int)
    # row 2: tile origin (100,195), row y 140 + 1*170 = 310..450 -> frame 505..645
    row = a[505:645, 140:690]
    dark = row < 100
    cols = dark.any(axis=0)
    runs, start = [], None
    for i, v in enumerate(cols):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i)); start = None
    if start is not None:
        runs.append((start, len(cols)))
    gaps = [b - a0 for (_, a0), (b, _) in zip(runs, runs[1:])]
    assert gaps and max(gaps) >= 40   # name block never touches the score

def test_forensic_noir_theme_and_drone():
    import numpy as np
    from cutflow.explainer import reel, mascot
    th = reel.theme({"theme": "forensic_noir"})
    assert th["bg"] == (27, 34, 38) and th["card_a"] == (231, 226, 216)
    assert th["pink"] == (207, 110, 110) and th["gold"] == (216, 166, 94)
    assert th["cyan"] == (110, 184, 168)
    assert "cipher_drone" in mascot.MASCOT_STYLES
    for state in ("curious", "scanning", "shocked", "smirk", "alert"):
        tile = mascot.mascot_tile("cipher_drone", 1.2, state, mouth=0.6)
        arr = np.asarray(tile)
        assert arr.shape[:2] == (mascot.TH, mascot.TW)
        assert int(arr[..., 3].max()) > 0


def test_forensic_overlays_render():
    import numpy as np
    from cutflow.explainer import reel
    events = [
        {"t": 0.0, "kind": "blind_pen_tracker", "dur": 6, "stage": "blind",
         "x": 110, "y": 190, "w": 680, "h": 620},
        {"t": 0.0, "kind": "blind_pen_tracker", "dur": 6, "stage": "track"},
        {"t": 0.0, "kind": "blind_pen_tracker", "dur": 6, "stage": "reveal"},
        {"t": 0.0, "kind": "shredder_rebuild", "dur": 6},
        {"t": 0.0, "kind": "security_threat_board", "dur": 6},
    ]
    cfg = {"theme": "forensic_noir", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    for ev in events:
        one = dict(cfg, scenes=[{"start": 0.0, "events": [ev]}])
        frame = stage.copy()
        reel.draw_overlays(frame, one, f, 4.0)
        diff = int(np.abs(np.asarray(frame).astype(int) - np.asarray(stage).astype(int)).sum())
        assert diff > 0, ev["kind"]
        da = np.abs(np.asarray(frame.convert("L")).astype(int)
                    - np.asarray(stage.convert("L")).astype(int))
        xs = np.where((da > 30).any(axis=0))[0]
        assert xs.min() >= 40 and xs.max() <= 1040, ev["kind"]


def test_forensic_sfx_are_tonal():
    from cutflow import sfx_engine
    for name in ("scan_ping", "tick_click", "lock_click"):
        assert name in sfx_engine.GENERATORS
        a = sfx_engine.GENERATORS[name]()
        assert len(a) > 100

def test_show_terminal_false_omits_chrome_and_widens_cards():
    import numpy as np
    from cutflow.explainer import reel
    assert reel.show_terminal({}) is True
    assert reel.show_terminal({"show_terminal": False}) is False
    assert reel.show_terminal({"show_terminal": False}, {"show_terminal": True}) is True
    cfg = {"theme": "forensic_noir", "width": 1080, "height": 1920,
           "show_terminal": False, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    a = np.asarray(stage.convert("RGB")).astype(int)
    th = reel.theme(cfg)
    assert int((np.abs(a - np.array(th["term_edge"])).sum(axis=2) < 10).sum()) == 0
    red = (np.abs(a - np.array([255, 95, 87])).sum(axis=2) < 20).sum()
    assert int(red) == 0   # no traffic-light header dots
    a2 = np.asarray(reel.make_stage(dict(cfg, show_terminal=True), f).convert("RGB")).astype(int)
    assert int((np.abs(a2 - np.array(th["term_edge"])).sum(axis=2) < 10).sum()) > 0
    ox, oy, cw, chh = reel.card_box(cfg, {}, 540)
    assert cw == 920 and ox == 80
    assert reel.card_box({"show_terminal": True}, {}, 540)[2] == 740

def test_caption_slots_never_collide_at_peak_scale():
    from cutflow.explainer import kinetic_captions as kc
    widths = [210.0, 120.0, 260.0]   # e.g. "watching the whole"
    slots, total = kc.layout_slots(widths, space_w=28)
    assert total > sum(widths)
    for scale in (1.0, 1.05, 1.12, 1.2, 1.24, 1.25):
        boxes = [(x + (sw - wd * scale) / 2, x + (sw - wd * scale) / 2 + wd * scale)
                 for (x, sw), wd in zip(slots, widths)]
        for (a0, b0), (a1, _) in zip(boxes, boxes[1:]):
            assert b0 <= a1 - 20, (scale, boxes)

def test_normalized_reference_crops():
    from cutflow.explainer import reel
    assert reel._crop_px([0.095, 0.380, 0.470, 0.680], 720, 1280) == (68, 486, 270, 384)
    assert reel._crop_px([20, 700, 480, 260], 720, 1280) == (20, 700, 480, 260)
    x, y, w, h = reel._crop_px([0.110, 0.458, 0.850, 0.572], 720, 1280)
    assert x == 79 and y == 586 and w == 533 and h == 146


def test_pen_layout_compact_privacy_strip():
    from cutflow.explainer import reel
    lay = reel.pen_layout(820, track=True)
    assert lay["main_y"] == lay["thumb_y"] + lay["thumb_h"] + 16   # 16px margin
    core = lay["main_h"] - (lay["pane_y0"] - lay["main_y"])
    assert abs(core / lay["main_h"] - 0.22) < 0.01                  # pane = bottom 22%
    lay2 = reel.pen_layout(820, track=False)
    assert lay2["thumb_h"] == 0 and lay2["main_h"] > lay["main_h"]

def test_version_decimal_tokens_never_split():
    from cutflow.explainer import kinetic_captions as kc
    merged = kc.merge_tokens([("GPT-6.", 0.0), ("3", 0.2), ("is", 0.4), ("scary", 0.6)])
    assert merged[0] == ("GPT-6.3", 0.0) and len(merged) == 3
    groups = kc.bursts([("GPT-6.", 0.0), ("3", 0.2), ("is", 0.4)])
    assert groups[0]["words"][0][0] == "GPT-6.3"


def test_stage_c_handwriting_reveal_grows():
    import numpy as np
    from PIL import Image, ImageFont
    from cutflow.explainer import kinetic_captions as kc, reel
    font = ImageFont.truetype(str(reel.package_font("Montserrat-Bold.ttf")), 60)
    ink = []
    for prog in (0.2, 0.6, 1.0):
        tile = Image.new("RGBA", (620, 200), (0, 0, 0, 0))
        reel._rainbow_text(tile, font, "Ai is Scary", prog, (10, 40))
        ink.append(int((np.asarray(tile)[..., 3] > 40).sum()))
    assert ink[0] < ink[1] < ink[2]


def test_overlay_handoff_is_contiguous():
    from cutflow.explainer import reel
    cfg = {"scenes": [
        {"start": 0.0, "events": [{"t": 0.0, "kind": "high_score_board", "dur": 99}]},
        {"start": 5.0, "events": [{"t": 0.0, "kind": "blind_pen_tracker", "dur": 99}]}]}
    for t in (4.98, 5.0, 5.02, 5.4):
        assert reel._badges(cfg, {}, t), t


def test_silicon_vault_theme_and_wafer_bot():
    import numpy as np
    from cutflow.explainer import reel, mascot
    th = reel.theme({"theme": "silicon_vault"})
    assert th["bg"] == (16, 21, 28) and th["card_a"] == (232, 230, 223)
    assert th["cyan"] == (94, 198, 216) and th["gold"] == (200, 138, 75)
    assert th["pink"] == (217, 107, 107)
    assert "wafer_bot" in mascot.MASCOT_STYLES
    for state in ("curious", "scanning", "alert", "proud", "idle", "amazed"):
        tile = mascot.mascot_tile("wafer_bot", 1.2, state, mouth=0.6)
        arr = np.asarray(tile)
        assert arr.shape[:2] == (mascot.TH, mascot.TW)
        assert int(arr[..., 3].max()) > 0


def test_silicon_vault_overlays_render():
    import numpy as np
    from cutflow.explainer import reel
    events = [
        {"t": 0.0, "kind": "bom_xray_graph", "dur": 4, "y": 560, "h": 460},
        {"t": 0.0, "kind": "connector_status_grid", "dur": 4, "y": 520, "h": 520,
         "rows": [{"id": "CNX-003", "what": "DET-01"}, {"id": "CNX-004", "what": "Sanctions"},
                  {"id": "CNX-006", "what": "PCN / EOL / DET-03"},
                  {"id": "CNX-007", "what": "Lead-Times"}, {"id": "CNX-008", "what": "ISO / IATF"}]},
    ]
    cfg = {"theme": "silicon_vault", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    for ev in events:
        one = dict(cfg, scenes=[{"start": 0.0, "events": [ev]}])
        frame = stage.copy()
        reel.draw_overlays(frame, one, f, 2.0)
        diff = int(np.abs(np.asarray(frame).astype(int) - np.asarray(stage).astype(int)).sum())
        assert diff > 0, ev["kind"]


def test_crop_keyframes_and_focus_mapping():
    from cutflow.explainer import reel
    static = (0.2, 0.1, 0.8, 0.9)
    assert reel._crop_at(static, 3.0) == static
    keys = [[0.0, 0.0, 0.0, 0.5, 0.5], [2.0, 0.5, 0.5, 1.0, 1.0]]
    assert reel._crop_at(keys, -1.0) == (0.0, 0.0, 0.5, 0.5)
    assert reel._crop_at(keys, 2.0) == (0.5, 0.5, 1.0, 1.0)
    assert reel._crop_at(keys, 1.0) == (0.25, 0.25, 0.75, 0.75)
    mapped = reel._focus_map((0.25, 0.25, 0.5, 0.5), (0.0, 0.0, 0.5, 0.5),
                             0, 0, 500, 500, (0, 0, 500, 500))
    assert mapped == (250, 250, 500, 500)


def test_token_joining_keeps_technical_tokens():
    from cutflow.explainer import kinetic_captions as kc
    merged = [w for w, _ in kc.merge_tokens(
        [("COV-01", 0.0), ("and", 0.2), ("COV-02", 0.4), ("v1.0.0", 0.6),
         ("DET-03", 0.8), ("BMI088", 1.0), ("STM32H743ZIT6", 1.2)])]
    for tok in ("COV-01", "COV-02", "v1.0.0", "DET-03", "BMI088", "STM32H743ZIT6"):
        assert tok in merged


def test_sfx_reel_aliases():
    from cutflow import sfx_engine
    for name in ("sub_bass_thump", "chip_tick", "radar_ping", "verified_chime", "lock_click"):
        assert name in sfx_engine.GENERATORS


def test_mascot_cubic_glide():
    from cutflow.explainer import reel
    cfg = {"mascot_glide": "cubic", "scenes": [
        {"start": 0.0, "mascot_anchor": [200, 1330]},
        {"start": 1.0, "mascot_anchor": [800, 1330]}]}
    assert reel.mascot_at(cfg, 1.0)[0] == 200
    assert reel.mascot_at(cfg, 1.16)[0] > 500
    assert reel.mascot_at(cfg, 1.32)[0] == 800


def test_caption_punctuation_restored():
    from cutflow.explainer import kinetic_captions as kc
    words = [("BOM", 0.0), ("has", 0.2), ("outage", 0.4), ("Dresden", 0.6), ("unknowns", 0.8)]
    text = "every BOM. has an outage? Dresden? unknowns."
    assert kc.punctuate(words, text) == [
        ("BOM.", 0.0), ("has", 0.2), ("outage?", 0.4), ("Dresden?", 0.6), ("unknowns.", 0.8)]


def test_presentation_16x9_lower_third():
    import numpy as np
    from cutflow.explainer import reel, mascot
    cfg = dict(reel.PRESENTATION_16X9, theme="silicon_vault")
    assert (cfg["width"], cfg["height"], cfg["fps"]) == (1920, 1080, 60)
    assert cfg["caption_style"] == "lower_third" and cfg["show_terminal"] is False
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    assert stage.size == (1920, 1080)
    voice = {"beats": [{"start": 0.0, "words": [
        {"word": "BOM.", "start": 0.0, "dur": 0.2},
        {"word": "COV-01", "start": 0.2, "dur": 0.2},
        {"word": "DET-01", "start": 0.4, "dur": 0.2}]}]}
    frame = stage.copy()
    reel.draw_captions(frame, dict(cfg, scenes=[{"start": 0.0, "caption_y": 990}]), f, 0.6, voice)
    band = np.asarray(frame.crop((0, 976, 1920, 1070)).convert("L")).astype(int)
    rest = np.asarray(stage.crop((0, 976, 1920, 1070)).convert("L")).astype(int)
    assert int(np.abs(band - rest).sum()) > 0
    one = dict(cfg, scenes=[{"start": 0.0, "events": [
        {"t": 0.0, "kind": "title_banner", "dur": 4, "y": 200, "h": 500, "w": 1300},
        {"t": 0.0, "kind": "chapter_pill", "dur": 4, "text": "01 / THE PROBLEM"}]}])
    frame2 = stage.copy()
    reel.draw_overlays(frame2, one, f, 1.0)
    assert np.asarray(frame2).tobytes() != np.asarray(stage).tobytes()
    tile = mascot.mascot_tile("wafer_bot", 1.2, "proud", mouth=0.6, pose="pointing_r")
    assert np.asarray(tile).shape[:2] == (mascot.TH, mascot.TW)
    # vertical defaults untouched by the presentation preset
    assert reel._terminal_rect({})[3] >= 1200
    assert reel.DEFAULT_THEME == "obsidian_indigo"


def test_lower_third_draws_each_word_once():
    from PIL import Image, ImageDraw
    from cutflow.explainer import reel
    seen = []
    orig = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *a, **k):
        seen.append(text)
        return orig(self, xy, text, *a, **k)

    words = [("and", 0.0), ("defense", 0.2), ("robotics", 0.4), ("or", 0.6)]
    f = reel.fonts(reel.PRESENTATION_16X9)
    frame = Image.new("RGB", (1920, 1080), (10, 14, 20))
    ImageDraw.ImageDraw.text = spy
    try:
        reel._lower_third(frame, f, words, 0.8, 990)
    finally:
        ImageDraw.ImageDraw.text = orig
    toks = seen[0].split()
    assert toks == ["and", "defense", "robotics", "or"]
    assert all(a.lower() != b.lower() for a, b in zip(toks, toks[1:]))


def test_trim_edges_strips_tts_padding():
    import numpy as np
    from cutflow.explainer import reel
    sr = 16000
    a = np.zeros((sr, 2), dtype=np.float32)
    a[4000:12000] = 0.2
    out, lead = reel._trim_edges(a, sr=sr, thresh_db=-42, pad=0.025)
    assert abs(lead - (4000 / sr - 0.025)) < 0.01
    assert out.shape[1] == 2 and len(out) < len(a)
    assert abs(len(out) / sr - 0.55) < 0.05
    keep, lead0 = reel._trim_edges(a[4000:12000], sr=sr)
    assert lead0 == 0.0 and len(keep) == 8000


def test_paper_editorial_white_theme_and_mochi_bot():
    import numpy as np
    from cutflow.explainer import reel, mascot
    th = reel.theme({"theme": "paper_editorial_white"})
    assert th["bg"] == (241, 242, 244) and th["center"] == (252, 252, 251)
    assert th["ink"] == (17, 24, 39) and th["cyan"] == (29, 116, 216)
    assert th["gold"] == (234, 88, 12) and th["light"] is True
    cfg = {"theme": "paper_editorial_white", "width": 1080, "height": 1920}
    stage = reel.make_stage(cfg, reel.fonts(cfg))
    assert np.asarray(stage.convert("L")).mean() >= 230
    assert "mochi_bot" in mascot.MASCOT_STYLES
    for state in ("curious", "happy", "shocked", "proud", "idle"):
        tile = mascot.mascot_tile("mochi_bot", 1.2, state, mouth=0.6)
        arr = np.asarray(tile)
        assert arr.shape[:2] == (mascot.TH, mascot.TW)
        assert int(arr[..., 3].max()) > 0


def test_editorial_headline_single_layer():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "paper_editorial_white", "width": 1080, "height": 1920,
           "caption_style": "editorial", "show_terminal": False}
    f = reel.fonts(cfg)
    voice = {"beats": [{"start": 0.0, "words": [
        {"word": "The", "start": 0.0, "dur": 0.2},
        {"word": "code", "start": 0.2, "dur": 0.2},
        {"word": "is", "start": 0.4, "dur": 0.1},
        {"word": "open,", "start": 0.5, "dur": 0.3}]}]}
    frame = reel.make_stage(cfg, f)
    reel.draw_captions(frame, dict(cfg, scenes=[{"start": 0.0, "accent_words": ["open,"]}]),
                       f, 0.9, voice)
    band = np.asarray(frame.crop((0, 150, 1080, 560)).convert("L")).astype(int)
    assert (band < 80).sum() > 500


def test_editorial_ui_components_render():
    import numpy as np
    from cutflow.explainer import reel
    events = [
        {"t": 0.0, "kind": "window_stack", "dur": 4, "y": 420, "h": 430, "not_responding": True},
        {"t": 0.0, "kind": "stopwatch_ring", "dur": 4, "y": 420, "h": 400},
        {"t": 0.0, "kind": "benchmark_pair", "dur": 4, "y": 420, "h": 420},
        {"t": 0.0, "kind": "calendar_30day_grid", "dur": 4, "y": 420, "h": 430},
        {"t": 0.0, "kind": "trash_bounce_card", "dur": 4, "y": 420, "h": 400},
        {"t": 0.0, "kind": "keycap_trio", "dur": 4, "y": 420, "h": 340},
        {"t": 0.0, "kind": "github_star_bar", "dur": 4, "y": 420, "h": 250},
        {"t": 0.0, "kind": "metric_flash", "dur": 4, "y": 420, "h": 320},
        {"t": 0.0, "kind": "logo_burst", "dur": 4, "y": 420, "h": 400},
        {"t": 0.0, "kind": "app_usage_list", "dur": 4, "y": 420, "h": 440, "highlight": 0},
        {"t": 0.0, "kind": "mini_graph_card", "dur": 4, "y": 420, "h": 420},
        {"t": 0.0, "kind": "spike_panel", "dur": 4, "y": 420, "h": 420},
        {"t": 0.0, "kind": "split_choice", "dur": 4, "y": 420, "h": 430},
        {"t": 0.0, "kind": "footnote", "dur": 4, "y": 900, "text": "developer's own test"},
        {"t": 0.0, "kind": "pipeline_4stage_flow", "dur": 4, "y": 200, "h": 540, "w": 1560},
        {"t": 0.0, "kind": "four_source_ingestion_grid", "dur": 4, "y": 200, "h": 560, "w": 1560},
        {"t": 0.0, "kind": "tft_quantile_fan_chart", "dur": 4, "y": 200, "h": 560, "w": 1560},
        {"t": 0.0, "kind": "dual_path_toggle_card", "dur": 4, "y": 210, "h": 430, "w": 1500},
        {"t": 0.0, "kind": "sentiment_gauge", "dur": 4, "y": 420, "h": 250, "w": 1520},
        {"t": 0.0, "kind": "risk_gauge", "dur": 4, "y": 420, "h": 260, "w": 1520},
        {"t": 0.0, "kind": "equity_drawdown_curve", "dur": 4, "y": 420, "h": 330, "w": 1520},
        {"t": 0.0, "kind": "tool_chaos_to_nexly_hook", "dur": 4, "y": 420, "h": 520, "w": 1000},
        {"t": 0.0, "kind": "architecture_flow_3col", "dur": 4, "y": 420, "h": 560, "w": 1000},
        {"t": 0.0, "kind": "excel_automap_morph", "dur": 4, "y": 420, "h": 500, "w": 1000},
        {"t": 0.0, "kind": "auto_tag_visualizer", "dur": 4, "y": 420, "h": 500, "w": 1000},
        {"t": 0.0, "kind": "v1_v5_shuffle_and_catchall", "dur": 4, "y": 420, "h": 540, "w": 1000},
        {"t": 0.0, "kind": "smtp_multi_sender_ring", "dur": 4, "y": 420, "h": 470, "w": 1000},
        {"t": 0.0, "kind": "cloud_vs_local_ram_card", "dur": 4, "y": 420, "h": 560, "w": 1000},
        {"t": 0.0, "kind": "nexly_closing_card", "dur": 4, "y": 420, "h": 560, "w": 1000},
        {"t": 0.0, "kind": "freefall_hook_card", "dur": 4, "y": 420, "h": 720},
        {"t": 0.0, "kind": "demo_stills_montage", "dur": 4, "y": 420, "h": 770},
        {"t": 0.0, "kind": "trust_debate_card", "dur": 4, "y": 420, "h": 640},
        {"t": 0.0, "kind": "loop_question_card", "dur": 4, "y": 420, "h": 520},
        {"t": 0.0, "kind": "demo_flow_3step", "dur": 4, "y": 420, "h": 620},
        {"t": 0.0, "kind": "demo_modes_rows", "dur": 4, "y": 420, "h": 620},
        {"t": 0.0, "kind": "caveat_pill", "dur": 4, "y": 345, "text": "macOS 14+ Apple Silicon"},
    ]
    cfg = {"theme": "paper_editorial_white", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    for ev in events:
        one = dict(cfg, scenes=[{"start": 0.0, "events": [ev]}])
        frame = stage.copy()
        reel.draw_overlays(frame, one, f, 2.0)
        diff = int(np.abs(np.asarray(frame).astype(int) - np.asarray(stage).astype(int)).sum())
        assert diff > 0, ev["kind"]


def test_mascot_cross_cut_never_crosses_center():
    from cutflow.explainer import reel
    cfg = {"mascot_glide": "cubic", "mascot_cross_cut": True, "scenes": [
        {"start": 0.0, "mascot_anchor": [120, 940]},
        {"start": 1.0, "mascot_anchor": [1800, 940]}]}
    xs = [reel.mascot_at(cfg, 1.0 + i * 0.02)[0] for i in range(10)]
    assert all(x in (120, 1800) for x in xs)
    assert reel.mascot_at(cfg, 1.0)[0] == 1800


def test_tft_price_axis_is_upright():
    from cutflow.explainer import reel
    ticks = reel._price_ticks()
    assert ticks[0] == "$4,200" and ticks[-1] == "$3,900"
    vals = [int(t.replace("$", "").replace(",", "")) for t in ticks]
    assert vals == sorted(vals, reverse=True)


def test_initialism_dots_do_not_leak_into_captions():
    from cutflow.explainer import kinetic_captions as kc
    words = [("RMSE", 0.0), ("or", 0.2), ("MAE", 0.4)]
    text = "like R. M. S. E. or M. A. E., Finrix runs"
    assert kc.punctuate(words, text) == [("RMSE", 0.0), ("or", 0.2), ("MAE,", 0.4)]


def test_mint_editorial_theme_and_kumo_bot():
    import numpy as np
    from cutflow.explainer import reel, mascot
    th = reel.theme({"theme": "mint_editorial_white"})
    assert th["bg"] == (253, 254, 254) and th["ink"] == (17, 24, 39)
    assert th["cyan"] == (13, 148, 136) and th["light"] is True
    cfg = {"theme": "mint_editorial_white", "width": 1080, "height": 1920}
    stage = reel.make_stage(cfg, reel.fonts(cfg))
    assert np.asarray(stage.convert("L")).mean() >= 230
    assert "kumo_bot" in mascot.MASCOT_STYLES
    for state in ("curious", "happy", "shocked", "proud", "idle"):
        tile = mascot.mascot_tile("kumo_bot", 1.2, state, mouth=0.6)
        arr = np.asarray(tile)
        assert arr.shape[:2] == (mascot.TH, mascot.TW)
        assert int(arr[..., 3].max()) > 0


def test_mint_ui_components_render():
    import numpy as np
    from cutflow.explainer import reel
    events = [
        {"t": 0.0, "kind": "startup_race_bars", "dur": 4, "y": 520, "h": 420},
        {"t": 0.0, "kind": "memory_fill_compare", "dur": 4, "y": 520, "h": 440},
        {"t": 0.0, "kind": "workspace_trio_card", "dur": 4, "y": 520, "h": 460},
        {"t": 0.0, "kind": "follow_cta_card", "dur": 4, "y": 500, "h": 520},
    ]
    cfg = {"theme": "mint_editorial_white", "width": 1080, "height": 1920, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    for ev in events:
        one = dict(cfg, scenes=[{"start": 0.0, "events": [ev]}])
        frame = stage.copy()
        reel.draw_overlays(frame, one, f, 2.0)
        diff = int(np.abs(np.asarray(frame).astype(int) - np.asarray(stage).astype(int)).sum())
        assert diff > 0, ev["kind"]


def test_karaoke_pill_draws_single_words():
    from PIL import Image
    from cutflow.explainer import reel
    from cutflow.explainer import kinetic_captions as kc
    cfg = {"theme": "mint_editorial_white", "width": 1080, "height": 1920}
    f = reel.fonts(cfg)
    im = Image.new("RGB", (1080, 1920), (253, 254, 254))
    words = [("VS", 0.0), ("Code,", 0.2), ("rebuilt", 0.4), ("in", 0.6), ("Rust.", 0.7)]
    assert kc.draw_karaoke_pill(im, f, words, 0.9, 1665, colors=reel.theme(cfg)) is True


def test_nexly_cards_animate():
    import numpy as np
    from cutflow.explainer import reel
    cfg = {"theme": "paper_editorial_white", "width": 1920, "height": 1080, "scenes": []}
    f = reel.fonts(cfg)
    stage = reel.make_stage(cfg, f)
    cases = [("tool_chaos_to_nexly_hook", {"converge_at": 1.0}),
             ("v1_v5_shuffle_and_catchall", {}),
             ("smtp_multi_sender_ring", {}),
             ("cloud_vs_local_ram_card", {})]
    for kind, extra in cases:
        ev = dict({"t": 0, "kind": kind, "dur": 8, "y": 200, "h": 560, "w": 1560}, **extra)
        one = dict(cfg, scenes=[{"start": 0.0, "events": [ev]}])
        a = stage.copy()
        reel.draw_overlays(a, one, f, 1.0)
        b = stage.copy()
        reel.draw_overlays(b, one, f, 3.0)
        assert np.asarray(a).tobytes() != np.asarray(b).tobytes(), kind


def test_nexly_sidebar_and_copy_hygiene():
    from pathlib import Path
    from PIL import Image, ImageDraw
    from cutflow.explainer import reel
    cfg = {"theme": "mint_editorial_white", "width": 1920, "height": 1080}
    f = reel.fonts(cfg)
    fd = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    for name in ("NEXLY CORE", "Campaign & Folders", "Target Acquisition", "Global Outreach",
                 "Accounts", "Settings"):
        assert fd.textlength(name, font=f["mono_xs"]) <= 320 - 44 - 20
    src = Path(reel.__file__).read_text(encoding="utf-8")
    assert "Risk per trade" not in src
    assert "eemails" not in src
