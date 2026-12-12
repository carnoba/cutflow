from cutflow.core.brief import parse_user_brief
from cutflow.subtitles import transcribe


def test_parse_user_brief_maps_common_requests():
    b = parse_user_brief("clean text without black box, warm cinematic, tight cuts with punch-in zooms, keep voice 100% untouched, blur phone screen at 01:20")
    assert b["caption_style"] == "clean_outline"
    assert b["captions_enabled"] is True
    assert b["color_preset"] == "kodak_warm"
    assert b["pacing"] == "tight"
    assert b["punch_ins"] is True
    assert b["voice"]["keep_untouched"] is True
    assert b["blur_regions"][0]["start"] == 80.0
    assert b["blur_regions"][0]["label"] in {"phone", "phone screen"}


def test_parse_user_brief_urdu_and_menu():
    b = parse_user_brief("saaf captions bina box, garam rang, tez cuts, awaaz jaisi hai waise rakho")
    assert b["caption_style"] == "clean_outline"
    assert b["color_preset"] == "kodak_warm"
    assert b["pacing"] == "tight"
    assert b["voice"]["keep_untouched"] is True

    menu = parse_user_brief("1, a")
    assert menu["caption_style"] == "clean_outline"
    assert menu["intro"]["enabled"] is True


def test_transcribe_accepts_initial_prompt_kwarg():
    # signature/kwarg contract only; we don't run the model here
    assert "initial_prompt" in transcribe.__code__.co_varnames
