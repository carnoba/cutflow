from pathlib import Path

from cutflow.core.graphics import make_title
from cutflow.policy_guard import scan_policy_and_copyright


def test_policy_and_music_flags():
    dom = {"nodes": [
        {"start": 0, "end": 20, "duration": 20, "transcript": "", "audio_energy_db": -18.0, "node_type": "motion_flow"},
        {"start": 20, "end": 25, "duration": 5, "transcript": "this is fine", "audio_energy_db": -20.0, "node_type": "dialogue"},
    ]}
    transcript = [{"start": 21, "end": 24, "text": "what the fuck is this"}]
    res = scan_policy_and_copyright(dom, transcript_segments=transcript)
    assert len(res["copyright_music_flags"]) >= 1
    assert len(res["platform_policy_flags"]) >= 1


def test_title_card_renders(tmp_path: Path):
    out = tmp_path / "outro.mp4"
    make_title("Thanks for watching", "Subscribe for more", out, width=640, height=360,
               dur=1.0, fps=24)
    assert out.exists() and out.stat().st_size > 1000
