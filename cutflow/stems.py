from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from cutflow.utils import ensure_dir


def _has_demucs() -> bool:
    return shutil.which("demucs") is not None or _module_exists("demucs")


def _module_exists(name: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(name) is not None


def separate_stems(audio: Path, out_dir: Path, model: str = "htdemucs", device: str = "cpu", two_stems: str | None = None) -> dict:
    if not _has_demucs():
        raise SystemExit(
            "demucs is not installed. Install optional audio stem separation:\n"
            "  pip install \"cutflow[audio]\"  (or: pip install demucs)\n"
            "Then rerun."
        )
    ensure_dir(out_dir)
    cmd = [sys.executable, "-m", "demucs.separate", "-n", model, "-d", device, "-o", str(out_dir)]
    if two_stems:
        cmd += ["--two-stems", two_stems]  # e.g. vocals or drums
    cmd += [str(audio)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = ((p.stderr or "") + "\n" + (p.stdout or ""))[-2000:]
        raise SystemExit(f"demucs failed:\n{tail}")
    # demucs outputs to out_dir/model/trackname/*.wav
    track = audio.stem
    base = out_dir / model / track
    stems = {p.stem: str(p) for p in base.glob("*.wav")} if base.exists() else {}
    return {"audio": str(audio), "model": model, "device": device, "out_dir": str(base if base.exists() else out_dir), "stems": stems}


def separate_windows(audio: Path, windows: list[tuple[float, float]], out_dir: Path, model: str = "htdemucs", device: str = "cpu", two_stems: str = "vocals") -> list[dict]:
    """Windowed-only Demucs: separate only flagged timestamp intervals (NOT full file)."""
    from cutflow.utils import ffmpeg, run
    ensure_dir(out_dir)
    results = []
    for i, (start, end) in enumerate(windows):
        pad = 0.5
        s = max(0.0, float(start) - pad)
        e = float(end) + pad
        dur = max(0.1, e - s)
        clip = out_dir / f"win_{i:03d}.wav"
        run([ffmpeg(), "-y", "-v", "error", "-ss", f"{s:.3f}", "-t", f"{dur:.3f}", "-i", str(audio), "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(clip)])
        res = separate_stems(clip, out_dir / f"win_{i:03d}", model=model, device=device, two_stems=two_stems)
        results.append({"window": [start, end], "clip": str(clip), "stems": res.get("stems", {})})
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description="Separate audio stems with Demucs (vocals/drums/bass/other).")
    ap.add_argument("audio", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="htdemucs")
    ap.add_argument("--device", default="cpu", help="cpu or cuda")
    ap.add_argument("--two-stems", default=None, help="split into target + no_target (e.g. vocals, drums)")
    args = ap.parse_args()
    res = separate_stems(args.audio, args.out, model=args.model, device=args.device, two_stems=args.two_stems)
    print(res)


if __name__ == "__main__":
    main()



