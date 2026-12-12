"""Sampled face-box reframe. Cheap enough for libx264 on a 4-thread CPU.

Two frames per segment, YuNet detection, EMA across segments. No per-frame
matting, no rotoscoping: that is not viable on this hardware and pretending
otherwise is how the old face-aware-crop claim became a lie.
"""
from __future__ import annotations

from pathlib import Path

from cutflow.core.timeline import Timeline

MODEL = Path(__file__).resolve().parents[2] / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
EMA_ALPHA = 0.4


def _detector(width: int, height: int):
    import cv2  # optional; absence means honest center crop
    if not MODEL.exists():
        return None
    return cv2.FaceDetectorYN.create(str(MODEL), "", (width, height), 0.6, 0.3, 5000)


def _grab(cap, seconds: float):
    cap.set(4, seconds * 1000.0)  # CAP_PROP_POS_MSEC
    ok, frame = cap.read()
    return frame if ok else None


def detect(src: Path, times: list[float]) -> list[tuple[float, float] | None]:
    try:
        import cv2
    except Exception:
        return [None] * len(times)
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        return [None] * len(times)
    out: list[tuple[float, float] | None] = []
    try:
        width = int(cap.get(3)) or 640
        height = int(cap.get(4)) or 360
        det = _detector(width, height)
        for t in times:
            frame = _grab(cap, max(0.0, t))
            if frame is None or det is None:
                out.append(None)
                continue
            try:
                _, faces = det.detect(frame)
            except Exception:
                out.append(None)
                continue
            if faces is None or len(faces) == 0:
                out.append(None)
                continue
            # largest face wins
            box = max(faces, key=lambda f: float(f[2]) * float(f[3]))
            cx = (float(box[0]) + float(box[2]) / 2.0) / width
            cy = (float(box[1]) + float(box[3]) / 2.0) / height
            out.append((min(1.0, max(0.0, cx)), min(1.0, max(0.0, cy))))
    finally:
        cap.release()
    return out


def plan(tl: Timeline) -> list[dict]:
    """Return one {x, y, found} per segment, damped left-to-right."""
    results: list[dict] = []
    prev = (0.5, 0.5)
    for seg in tl.segments:
        if seg.reframe != "face":
            results.append({"x": 0.5, "y": 0.5, "found": False})
            continue
        samples = detect(seg.src, [seg.src_in + seg.dur * 0.25, seg.src_in + seg.dur * 0.75])
        found = [s for s in samples if s]
        if not found:
            x, y = prev[0] + (0.5 - prev[0]) * 0.5, prev[1] + (0.5 - prev[1]) * 0.5
            results.append({"x": x, "y": y, "found": False})
            prev = (x, y)
            continue
        cx = sum(s[0] for s in found) / len(found)
        cy = sum(s[1] for s in found) / len(found)
        x = prev[0] + (cx - prev[0]) * EMA_ALPHA
        y = prev[1] + (cy - prev[1]) * EMA_ALPHA
        results.append({"x": x, "y": y, "found": True})
        prev = (x, y)
    return results
