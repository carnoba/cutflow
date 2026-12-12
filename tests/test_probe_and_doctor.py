import subprocess
from pathlib import Path

from cutflow.core.probe import capabilities
from cutflow.doctor import check


def test_filter_parser_sees_libass_and_xfade():
    c = capabilities()
    assert c["filters"]["ass"] is True
    assert c["filters"]["subtitles"] is True
    assert c["filters"]["xfade"] is True
    assert c["filters"]["loudnorm"] is True
    assert c["encoder"]["name"] == "libx264" or c["encoder"]["hardware"]


def test_doctor_reports_truthfully():
    report = check()
    assert report["capabilities"]["subtitles"] is True
    assert report["capabilities"]["xfade"] is True
    assert report["encoders"]["libx264"] is True


def test_ass_filter_really_executes(tmp_path: Path):
    ass = tmp_path / "a.ass"
    ass.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 320\nPlayResY: 180\n\n"
        "[V4+ Styles]\n"
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
        "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
        "Alignment,MarginL,MarginR,MarginV,Encoding\n"
        "Style: Default,DejaVu Sans,24,&H00FFFFFF,&H000000FF,&H66000000,&H00000000,-1,0,0,0,"
        "100,100,0,0,4,8,0,2,20,20,20,1\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
        "Dialogue: 0,0:00:00.00,0:00:00.45,Default,,0,0,0,,libass works\n",
        encoding="utf-8")
    out = tmp_path / "ass.mp4"
    ass_arg = ass.as_posix().replace(":", "\\:")
    p = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "color=c=gray:s=320x180:r=30:d=0.5", "-vf",
                        f"ass=filename='{ass_arg}'", "-pix_fmt", "yuv420p", str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-800:]
    assert out.exists() and out.stat().st_size > 1000


def test_xfade_really_executes(tmp_path: Path):
    out = tmp_path / "xf.mp4"
    p = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=1",
                        "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=1",
                        "-filter_complex", "[0:v][1:v]xfade=transition=fade:duration=0.3:offset=0.7[v]",
                        "-map", "[v]", "-pix_fmt", "yuv420p", str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-800:]
    assert out.exists() and out.stat().st_size > 1000
