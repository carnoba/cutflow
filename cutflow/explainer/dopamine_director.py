"""Retention director: 1.6s visual resets, spring punches, micro-shakes, mascot beats.

Pure math helpers wired into ``cutflow.explainer.reel`` (camera + terminal viewport).
Every helper is deterministic in ``t`` so frames can be rendered out of order.
"""
from __future__ import annotations

import math

RESET_INTERVAL = 1.6      # seconds between visual resets (spec: 1.5-1.8)
PUNCH_ZOOM = 0.15         # 1.0 -> 1.15 spring punch
PUNCH_DECAY = 0.55       # seconds for the spring to settle
SHAKE_AMP = 6.0          # +/- pixels
SHAKE_DUR = 0.18         # seconds

# beat-driven mascot expression swaps (aliases resolve to existing presets)
MASCOT_BEATS = ("neutral", "smug", "panic", "skull", "hype")


def reset_times(duration: float, interval: float = RESET_INTERVAL) -> list[float]:
    """Visual-reset timestamps: one every ``interval`` seconds, offset off zero."""
    interval = max(1.5, min(1.8, float(interval)))
    n = max(1, int(math.ceil(max(0.0, duration) / interval)))
    return [round(interval * (i + 0.5), 3) for i in range(n)]


def _spring(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - math.exp(-5.5 * x) * math.cos(2.0 * math.pi * 1.15 * x)


def punch(t: float, resets: list[float], amount: float = PUNCH_ZOOM) -> float:
    """Extra zoom from the most recent reset (damped spring, 0 .. amount)."""
    z = 0.0
    for r in resets:
        if t < r:
            continue
        x = (t - r) / PUNCH_DECAY
        if x <= 1.6:
            z = max(z, amount * _spring(x))
    return z


def shake(t: float, resets: list[float], amp: float = SHAKE_AMP,
          dur: float = SHAKE_DUR) -> tuple[int, int]:
    """Micro camera shake for ``dur`` seconds after each reset."""
    for r in reversed(resets):
        if r <= t <= r + dur:
            k = (t - r) / dur
            decay = (1.0 - k) ** 2
            return (int(round(amp * decay * math.sin((t - r) * 95.0))),
                    int(round(amp * decay * math.cos((t - r) * 77.0))))
        if r < t - dur:
            break
    return 0, 0


def safe_zoom(frame_w: int, frame_h: int, box: tuple[int, int, int, int],
              cap: float = 1.15) -> float:
    """Largest centred zoom that keeps ``box`` (text bounds) fully on screen."""
    left, top, right, bottom = box
    bw = max(1, right - left)
    bh = max(1, bottom - top)
    return max(1.0, min(cap, frame_w / (bw + 32), frame_h / (bh + 32)))


def focus_offset(frame_h: int, box: tuple[int, int, int, int]) -> int:
    """dy that centres the camera crop on the content box instead of the frame."""
    _, top, _, bottom = box
    return int(round((top + bottom) / 2 - frame_h / 2))


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def viewport_zoom(n_lines: int, zmax: float = 1.10) -> float:
    """Terminal viewport zoom: grows with the amount of content, capped."""
    if zmax <= 1.001:
        return 1.0
    return 1.0 + (zmax - 1.0) * _ease(min(1.0, max(0, n_lines) / 4.0))


def viewport_crop(inner_w: int, inner_h: int, active_y: float, z: float) -> tuple[int, int]:
    """Crop window of the zoomed terminal body.

    The left edge is pinned (``x0 == 0``) so the first character column and the
    left padding are always visible; only the vertical window follows the active
    line. Callers must fit text to ``inner_w / z`` so the right edge never clips.
    """
    if z <= 1.001:
        return 0, 0
    sw, sh = int(inner_w * z), int(inner_h * z)
    y0 = max(0, min(sh - inner_h, int(active_y * z) - inner_h // 2))
    return 0, y0
