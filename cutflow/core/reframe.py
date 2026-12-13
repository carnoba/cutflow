"""Sampled face-box reframe. Cheap enough for libx264 on a 4-thread CPU.

Two frames per segment, YuNet detection, EMA across segments. No per-frame
matting, no rotoscoping: that is not viable on this hardware and pretending
otherwise is how the old face-aware-crop claim became a lie.
"""
from __future__ import annotations

from pathlib import Path

from cutflow.core.timeline import Timeline

MODEL = Path(__file__).resolve().parents[1] / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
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
    return [d["center"] if d else None for d in detect_detail(src, times)]


def detect_detail(src: Path, times: list[float]) -> list[dict | None]:
    try:
        import cv2
    except Exception:
        return [None] * len(times)
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        return [None] * len(times)
    out: list[dict | None] = []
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
            box = max(faces, key=lambda f: float(f[2]) * float(f[3]))
            cx = (float(box[0]) + float(box[2]) / 2.0) / width
            cy = (float(box[1]) + float(box[3]) / 2.0) / height
            score = float(box[14]) if len(box) > 14 else 1.0
            out.append({"center": (min(1.0, max(0.0, cx)), min(1.0, max(0.0, cy))), "score": score})
    finally:
        cap.release()
    return out


def plan(tl: Timeline) -> list[dict]:
    """Return one {x, y, found, confidence} per segment, damped left-to-right."""
    results: list[dict] = []
    prev = (0.5, 0.5)
    for seg in tl.segments:
        if seg.reframe != "face":
            results.append({"x": 0.5, "y": 0.5, "found": False, "confidence": 0.0})
            continue
        details = detect_detail(seg.src, [seg.src_in + seg.dur * 0.25, seg.src_in + seg.dur * 0.75])
        found = [d for d in details if d]
        if not found:
            x, y = prev[0] + (0.5 - prev[0]) * 0.5, prev[1] + (0.5 - prev[1]) * 0.5
            results.append({"x": x, "y": y, "found": False, "confidence": 0.0})
            prev = (x, y)
            continue
        cx = sum(d["center"][0] for d in found) / len(found)
        cy = sum(d["center"][1] for d in found) / len(found)
        conf = max(float(d["score"]) for d in found)
        x = prev[0] + (cx - prev[0]) * EMA_ALPHA
        y = prev[1] + (cy - prev[1]) * EMA_ALPHA
        results.append({"x": x, "y": y, "found": True, "confidence": conf})
        prev = (x, y)
    return results


def face_gate(src: Path, t: float = 0.5, min_conf: float = 0.70) -> dict:
    d = detect_detail(src, [t])
    hit = d[0] if d else None
    conf = float(hit["score"]) if hit else 0.0
    return {"found": bool(hit and conf >= min_conf), "confidence": conf}


def dhash_distance(a: Path, b: Path, t: float = 0.5) -> int:
    """Perceptual dHash distance (0..64). Higher = more different."""
    try:
        import cv2
        import numpy as np
    except Exception:
        return 64
    def grab(p: Path):
        cap = cv2.VideoCapture(str(p))
        if not cap.isOpened():
            return None
        frame = _grab(cap, t)
        cap.release()
        if frame is None:
            return None
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
        diff = gray[:, 1:] > gray[:, :-1]
        return diff.flatten()
    ha, hb = grab(a), grab(b)
    if ha is None or hb is None:
        return 64
    return int((ha != hb).sum())
