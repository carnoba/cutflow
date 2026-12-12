import json, subprocess
from pathlib import Path

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout + r.stderr)[-800:]
    return r

def test_chunked_longform_and_chapters(tmp_path: Path):
    clips = tmp_path / "clips"
    clips.mkdir()
    audio = tmp_path / "a.wav"
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc2=size=320x180:rate=30","-t","1","-pix_fmt","yuv420p",str(clips/"c1.mp4")])
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","lavfi","-i","sine=frequency=440:duration=2","-ar","44100","-ac","2",str(audio)])
    plan = {
        "sections": [{"title":"Intro","t":0},{"title":"Setup","t":1}],
        "timeline": [
            {"act":"hook","clip_path":str(clips/"c1.mp4"),"src_in":0,"dur":1.0,"t":0},
            {"act":"build","clip_path":str(clips/"c1.mp4"),"src_in":0,"dur":1.0,"t":1.0},
        ]
    }
    plan_path = tmp_path/"plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    out = tmp_path/"out.mp4"
    r = run(["python","-m","cutflow.cli","longform","--segments-json",str(plan_path),"--audio",str(audio),"--out",str(out),"--aspect","16:9","--resolution","320x180","--fps","30"])
    assert out.exists() and out.stat().st_size > 1000
    chapters = out.with_suffix('.chapters.txt')
    assert chapters.exists()
    txt = chapters.read_text(encoding='utf-8')
    assert "00:00 Intro" in txt
    assert "Setup" in txt
