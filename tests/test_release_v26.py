import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_package_version_matches_pyproject():
    from cutflow.cli import package_version
    import tomllib
    expected = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert package_version() == expected


def test_cli_version_flag_prints_package_version():
    r = subprocess.run([sys.executable, "-m", "cutflow.cli", "--version"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert "cutflow " in (r.stdout + r.stderr)


def test_filter_complex_args_picks_supported_flag():
    from cutflow.core import probe
    args = probe.filter_complex_args(Path("graph.txt"))
    assert len(args) == 2
    assert args[0] in {"-filter_complex_script", "-/filter_complex"}
    if probe.supports_flag("filter_complex_script"):
        assert args[0] == "-filter_complex_script"


def test_bundled_assets_are_inside_the_package():
    from cutflow.core.captions import fonts_dir
    from cutflow.core.reframe import MODEL
    assert (fonts_dir() / "Montserrat-Bold.ttf").exists()
    assert MODEL.exists()
    assert "cutflow" in str(fonts_dir()) and "cutflow" in str(MODEL)


def test_caption_text_segments():
    from cutflow.captions_cli import _text_segments
    segs = _text_segments("one two three four five six", 6.0)
    assert segs and segs[0]["start"] == 0.0
    assert all(s["end"] >= s["start"] for s in segs)
    assert " ".join(w["word"] for s in segs for w in s["words"]).split() == \
        "one two three four five six".split()


def test_captions_cli_lists_presets():
    r = subprocess.run([sys.executable, "-m", "cutflow.cli", "captions", "--list"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert "tiktok_pop" in r.stdout and "active_pill" in r.stdout


def test_captions_cli_previews_one_style():
    r = subprocess.run([sys.executable, "-m", "cutflow.cli", "captions", "--style", "tiktok_pop"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    assert "style=tiktok_pop" in r.stdout


def test_wheel_contains_bundled_assets(tmp_path=None):
    """Built wheel carries the caption font and the YuNet model."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        r = subprocess.run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps",
                            "--no-build-isolation", "-w", str(out)], cwd=ROOT,
                           capture_output=True, text=True)
        if r.returncode != 0:
            import pytest
            pytest.skip("wheel build unavailable: " + (r.stderr or r.stdout)[-300:])
        wheels = list(out.glob("cutflow-*.whl"))
        assert wheels, "no wheel built"
        with zipfile.ZipFile(wheels[0]) as z:
            names = z.namelist()
        assert any(n.endswith("assets/fonts/Montserrat-Bold.ttf") for n in names)
        assert any(n.endswith("assets/models/face_detection_yunet_2023mar.onnx") for n in names)
