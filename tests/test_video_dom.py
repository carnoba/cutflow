import json, subprocess
from pathlib import Path

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout+r.stderr)[-800:]
    return r

def make_video(path: Path, dur=2):
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","lavfi","-i",f"testsrc2=size=320x180:rate=30:duration={dur}","-f","lavfi","-i",f"sine=frequency=440:duration={dur}","-shortest","-pix_fmt","yuv420p",str(path)])

def test_index_query_peek_short_clip(tmp_path: Path):
    src = tmp_path/"clip.mp4"
    make_video(src, dur=2)
    dom_path = tmp_path/"video_dom.json"
    r = run(["python","-m","cutflow.cli","index",str(src),"--out",str(dom_path)])
    dom = json.loads(dom_path.read_text(encoding="utf-8"))
    assert dom["source"]["mode"] == "short_fine"
    assert len(dom["nodes"]) >= 1
    # has peak_impact_ts
    assert any(n.get("peak_impact_ts") is not None for n in dom["nodes"])

    # query
    r = run(["python","-m","cutflow.cli","query",str(dom_path),"--limit","10"])
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["count"] >= 1

    # peek strip with safe-zone grid
    peek = tmp_path/"peek.jpg"
    r = run(["python","-m","cutflow.cli","peek",str(src),"--ts","0.5","--mode","strip","--out",str(peek)])
    assert peek.exists() and peek.stat().st_size > 500

def test_peek_fast_seek_longer(tmp_path: Path):
    src = tmp_path/"long.mp4"
    make_video(src, dur=3)
    out = tmp_path/"frame.jpg"
    run(["python","-m","cutflow.cli","peek",str(src),"--ts","2.0","--mode","single","--out",str(out)])
    assert out.exists() and out.stat().st_size > 500
