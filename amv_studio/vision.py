from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
from pathlib import Path

from amv_studio.utils import ffmpeg, probe, video_stream, display_size


def detect_face_center(video: Path, sample_t: float = 1.0) -> tuple[float, float] | None:
    """Return normalized (x,y) face center or None. Optional mediapipe."""
    try:
        import mediapipe as mp  # type: ignore
    except Exception:
        return None
    # extract one frame
    import subprocess, tempfile
    import numpy as np
    w, h = 640, 360
    with tempfile.NamedTemporaryFile(suffix=".rgb", delete=False) as tmp:
        tmp_path = tmp.name
    cmd = [ffmpeg(), "-v", "error", "-ss", str(sample_t), "-i", str(video), "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", tmp_path]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        return None
    data = Path(tmp_path).read_bytes()
    try:
        Path(tmp_path).unlink()
    except Exception:
        pass
    if len(data) < w * h * 3:
        return None
    frame = np.frombuffer(data[:w*h*3], dtype=np.uint8).reshape(h, w, 3)
    with mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.4) as fd:
        res = fd.process(frame)
        if not res.detections:
            return None
        box = res.detections[0].location_data.relative_bounding_box
        cx = box.xmin + box.width / 2
        cy = box.ymin + box.height / 2
        return (float(cx), float(cy))


def smart_crop_filter(video: Path, target_aspect: str = "9:16", sample_t: float = 1.0) -> str:
    """Return ffmpeg crop filter that keeps subject near center. Fallback: center crop."""
    info = probe(video)
    vs = video_stream(info)
    w, h = display_size(vs)
    if target_aspect == "9:16":
        target_w = int(h * 9 / 16)
        target_h = h
    elif target_aspect == "16:9":
        target_w = w
        target_h = int(w * 9 / 16)
    else:
        return "null"
    target_w = min(target_w, w)
    target_h = min(target_h, h)
    center = detect_face_center(video, sample_t=sample_t)
    if center:
        cx, cy = center
        x = int(cx * w - target_w / 2)
        y = int(cy * h - target_h / 2)
    else:
        x = int((w - target_w) / 2)
        y = int((h - target_h) / 2)
    x = max(0, min(x, w - target_w))
    y = max(0, min(y, h - target_h))
    # ensure even
    x -= x % 2; y -= y % 2; target_w -= target_w % 2; target_h -= target_h % 2
    return f"crop={target_w}:{target_h}:{x}:{y}"


def main() -> None:
    ap = argparse.ArgumentParser(description="Vision helpers (face-aware crop). Optional mediapipe.")
    ap.add_argument("video", type=Path)
    ap.add_argument("--aspect", default="9:16")
    ap.add_argument("--sample-t", type=float, default=1.0)
    args = ap.parse_args()
    print(smart_crop_filter(args.video, target_aspect=args.aspect, sample_t=args.sample_t))


if __name__ == "__main__":
    main()

