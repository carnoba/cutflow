"""Timeline v2: one validated description of an edit, in output time.

Every module that renders consumes this shape and nothing else. Times are
seconds; `normalize()` snaps all durations to whole frames so video and audio
can be built independently and still land on the same clock.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# xfade transition names that exist in FFmpeg 7+. Anything else is rejected
# instead of silently turned into a fade from black.
XFADE_TYPES = frozenset({
    "fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight",
    "wipeup", "wipedown", "slideleft", "slideright", "slideup", "slidedown",
    "circlecrop", "rectcrop", "circleopen", "circleclose", "vertopen",
    "vertclose", "horzopen", "horzclose", "radial", "pixelize", "diagtl",
    "diagtr", "diagbl", "diagbr", "hlslice", "hrslice", "vuslice", "vdslice",
    "smoothleft", "smoothright", "smoothup", "smoothdown", "squeezeh",
    "squeezev", "zoomin", "distance", "hblur", "fadegrays", "wipetl",
    "wipetr", "wipebl", "wipebr",
})
JL_MODES = frozenset({"cut", "J", "L"})
DEFAULT_ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


class TimelineError(ValueError):
    pass


LAYOUTS = frozenset({"fullscreen", "split_top_card", "pip_bottom_left"})


@dataclass
class Segment:
    src: Path
    src_in: float
    dur: float
    transition_type: str | None = None
    transition_dur: float = 0.0
    punch: float = 1.0
    reframe: str = "center"
    gain_db: float = 0.0
    jl: str = "cut"
    label: str = ""
    layout: str = "fullscreen"
    card_src: Path | None = None   # split_top_card: top card media
    pip_src: Path | None = None    # pip_bottom_left: speaker inset
    start: float = 0.0       # filled by layout()
    audio_start: float = 0.0  # filled by layout()
    src_audio_in: float = 0.0
    audio_dur: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "src": str(self.src), "src_in": self.src_in, "dur": self.dur,
            "transition": ({"type": self.transition_type, "dur": self.transition_dur}
                           if self.transition_type and self.transition_dur > 0 else None),
            "punch": self.punch, "reframe": self.reframe, "gain_db": self.gain_db,
            "jl": self.jl, "label": self.label, "layout": self.layout,
            "card_src": str(self.card_src) if self.card_src else None,
            "pip_src": str(self.pip_src) if self.pip_src else None,
            "start": round(self.start, 3), "audio_start": round(self.audio_start, 3),
        }


@dataclass
class Timeline:
    segments: list[Segment]
    width: int
    height: int
    fps: int
    music: dict[str, Any] | None = None
    captions_path: Path | None = None
    caption_events: list[dict] = field(default_factory=list)
    caption_source_events: list[dict] = field(default_factory=list)
    caption_style: str = "clean_outline"
    overlays: list[dict] = field(default_factory=list)
    sfx: list[dict] = field(default_factory=list)
    loudness_target: float = -14.0
    true_peak: float = -1.5
    intro: dict | None = None
    outro: dict | None = None

    # ---- geometry -----------------------------------------------------
    @property
    def frame_seconds(self) -> float:
        return 1.0 / float(self.fps)

    @property
    def duration(self) -> float:
        if not self.segments:
            return 0.0
        last = self.segments[-1]
        return last.start + last.dur

    # ---- serialization ------------------------------------------------
    def as_dict(self) -> dict[str, Any]:
        return {
            "version": 2, "width": self.width, "height": self.height, "fps": self.fps,
            "duration": round(self.duration, 3),
            "segments": [{**s.as_dict(),
                          "start_frames": int(round(s.start * self.fps)),
                          "dur_frames": int(round(s.dur * self.fps))} for s in self.segments],
            "music": self.music,
            "captions": (str(self.captions_path) if self.captions_path else
                         ({"events": self.caption_events, "style": self.caption_style}
                          if self.caption_events else {"style": self.caption_style})),
            "overlays": self.overlays, "sfx": self.sfx,
            "loudness": {"target": self.loudness_target, "true_peak": self.true_peak},
        }


def _f(x: Any, name: str, lo: float | None = None, hi: float | None = None) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise TimelineError(f"{name} must be a number, got {x!r}")
    if v != v:  # NaN
        raise TimelineError(f"{name} must be a number, got NaN")
    if lo is not None and v < lo:
        raise TimelineError(f"{name} must be >= {lo}, got {v}")
    if hi is not None and v > hi:
        raise TimelineError(f"{name} must be <= {hi}, got {v}")
    return v


def _snap(seconds: float, fps: int) -> float:
    return max(1, int(round(seconds * fps))) / float(fps)


def _resolve(path: str | Path, base: Path | None) -> Path:
    p = Path(str(path)).expanduser()
    if not p.is_absolute() and base:
        p = base / p
    return p.resolve()


def load(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TimelineError(f"invalid timeline JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise TimelineError("timeline JSON must be an object")
    return data


def from_dict(data: dict[str, Any], base_dir: str | Path | None = None) -> Timeline:
    base = Path(base_dir).resolve() if base_dir else None
    fps = int(_f(data.get("fps", 30), "fps", 1, 120))
    width = int(_f(data.get("width", 1920), "width", 16, 7680))
    height = int(_f(data.get("height", 1080), "height", 16, 4320))
    width -= width % 2
    height -= height % 2
    if width < 16 or height < 16:
        raise TimelineError("width/height too small")
    raw = data.get("segments")
    if not isinstance(raw, list) or not raw:
        raise TimelineError("timeline.segments must be a non-empty list")

    segs: list[Segment] = []
    for i, row in enumerate(raw):
        if not isinstance(row, dict):
            raise TimelineError(f"segment {i} must be an object")
        if not row.get("src"):
            raise TimelineError(f"segment {i} is missing src")
        src = _resolve(row["src"], base)
        if not src.exists():
            raise TimelineError(f"segment {i} source not found: {src}")
        dur = _snap(_f(row.get("dur"), f"segments[{i}].dur", 0.04, 3600.0), fps)
        src_in = max(0.0, _f(row.get("src_in", 0.0), f"segments[{i}].src_in", 0.0))
        tr = row.get("transition")
        tr_type, tr_dur = None, 0.0
        if tr:
            if not isinstance(tr, dict):
                raise TimelineError(f"segments[{i}].transition must be an object")
            tr_type = str(tr.get("type") or "").strip().lower()
            if tr_type not in XFADE_TYPES:
                raise TimelineError(f"segments[{i}].transition '{tr_type}' is not a real xfade type")
            tr_dur = _snap(_f(tr.get("dur", 0.4), f"segments[{i}].transition.dur", 0.04, 2.0), fps)
            if i == 0:
                tr_type, tr_dur = None, 0.0
        punch = _f(row.get("punch", 1.0), f"segments[{i}].punch", 1.0, 1.30)
        reframe = str(row.get("reframe", "center")).lower()
        if reframe not in {"center", "face"}:
            raise TimelineError(f"segments[{i}].reframe must be center or face")
        jl = str(row.get("jl", "cut")).upper()
        if jl not in {"CUT", "J", "L"}:
            raise TimelineError(f"segments[{i}].jl must be cut, J or L")
        layout_mode = str(row.get("layout", "fullscreen")).lower()
        if layout_mode not in LAYOUTS:
            raise TimelineError(f"segments[{i}].layout must be one of {sorted(LAYOUTS)}")
        card_src = _resolve(row["card_src"], base) if row.get("card_src") else None
        pip_src = _resolve(row["pip_src"], base) if row.get("pip_src") else None
        for name, p in (("card_src", card_src), ("pip_src", pip_src)):
            if p and not p.exists():
                raise TimelineError(f"segment {i} {name} not found: {p}")
        segs.append(Segment(
            src=src, src_in=src_in, dur=dur, transition_type=tr_type,
            transition_dur=tr_dur, punch=punch, reframe=reframe,
            gain_db=_f(row.get("gain_db", 0.0), f"segments[{i}].gain_db", -60.0, 24.0),
            jl=jl.lower(), label=str(row.get("label") or ""), layout=layout_mode,
            card_src=card_src, pip_src=pip_src,
        ))

    # Transitions may not eat more than half of either neighbour.
    for i, s in enumerate(segs):
        if s.transition_type and s.transition_dur > 0:
            cap = 0.5 * min(segs[i - 1].dur, s.dur)
            if s.transition_dur > cap:
                s.transition_dur = max(1.0 / fps, round(cap * fps) / fps)
            if s.transition_dur * fps < 1:
                s.transition_type, s.transition_dur = None, 0.0

    captions_path = data.get("captions_path")
    caption_events = data.get("caption_events") or []
    caption_source_events = data.get("caption_source_events") or []
    caption_style = str(data.get("caption_style") or "clean_outline")
    if isinstance(data.get("captions"), dict):
        captions_path = data["captions"].get("path", captions_path)
        caption_events = data["captions"].get("events", caption_events)
        caption_source_events = data["captions"].get("source_events", caption_source_events)
        caption_style = str(data["captions"].get("style", caption_style))
    if captions_path:
        captions_path = _resolve(captions_path, base)
        if not captions_path.exists():
            raise TimelineError(f"captions file not found: {captions_path}")
    if caption_events and not isinstance(caption_events, list):
        raise TimelineError("captions.events must be a list")

    overlays = []
    for i, ov in enumerate(data.get("overlays") or []):
        if not isinstance(ov, dict) or (not ov.get("path") and not ov.get("kind")):
            raise TimelineError(f"overlays[{i}] needs a path or kind")
        p = _resolve(ov["path"], base) if ov.get("path") else None
        if p and not p.exists():
            raise TimelineError(f"overlays[{i}] file not found: {p}")
        row = {
            "path": p, "start": max(0.0, _f(ov.get("start", 0), f"overlays[{i}].start", 0.0)),
            "end": _f(ov.get("end", 3.0), f"overlays[{i}].end", 0.05),
            "x": str(ov.get("x", "center")), "y": str(ov.get("y", "bottom")),
            "slide": bool(ov.get("slide", True)),
        }
        # pass through motion-card fields
        for k in ("kind", "items", "text", "subtext", "label", "header", "start_value", "end_value",
                  "row_times", "width", "height", "sfx"):
            if k in ov:
                row[k] = ov[k]
        overlays.append(row)

    tl = Timeline(
        segments=segs, width=width, height=height, fps=fps,
        music=data.get("music") or None,
        captions_path=captions_path, caption_events=list(caption_events),
        caption_source_events=list(caption_source_events), caption_style=caption_style,
        overlays=overlays, sfx=list(data.get("sfx") or []),
        loudness_target=_f((data.get("loudness") or {}).get("target", -14.0), "loudness.target", -30.0, -5.0),
        true_peak=_f((data.get("loudness") or {}).get("true_peak", -1.5), "loudness.true_peak", -9.0, 0.0),
        intro=data.get("intro") or None, outro=data.get("outro") or None,
    )
    if tl.music:
        mp = _resolve(tl.music["path"], base)
        if not mp.exists():
            raise TimelineError(f"music not found: {mp}")
        tl.music = {**tl.music, "path": mp,
                    "gain_db": _f(tl.music.get("gain_db", -18.0), "music.gain_db", -60.0, 6.0),
                    "duck_db": _f(tl.music.get("duck_db", -12.0), "music.duck_db", -40.0, 0.0)}
    layout(tl)
    return tl


def layout(tl: Timeline) -> None:
    """Assign picture start, audio boundary and source audio window per segment.

    Picture start S_i moves earlier by each xfade. Audio boundary A_i moves by
    the J/L offset: J = audio 0.3 s before the picture, L = 0.3 s after it.
    """
    fps = tl.fps
    start = 0.0
    a_boundaries: list[float] = [0.0]
    for i, s in enumerate(tl.segments):
        if i and s.transition_type and s.transition_dur > 0:
            start = max(0.0, start - s.transition_dur)
        s.start = start
        start += s.dur
        if i:
            shift = -0.30 if s.jl == "j" else (0.30 if s.jl == "l" else 0.0)
            a_boundaries.append(s.start + shift)
    total = start
    a_boundaries.append(total)
    # Monotonic audio boundaries with a minimum audible window.
    for i in range(1, len(a_boundaries)):
        a_boundaries[i] = max(a_boundaries[i], a_boundaries[i - 1] + 0.10)
    a_boundaries[-1] = max(total, a_boundaries[-2] + 0.10)
    # Recompute total from picture, then trim audio to it where possible.
    for i, s in enumerate(tl.segments):
        s.audio_start = a_boundaries[i]
        s.audio_dur = max(0.10, a_boundaries[i + 1] - a_boundaries[i])
        s.src_audio_in = max(0.0, s.src_in + (s.audio_start - s.start))
    # Video duration is authoritative: last audio window cannot exceed it.
    if tl.segments:
        last = tl.segments[-1]
        over = (last.audio_start + last.audio_dur) - total
        if over > 0:
            last.audio_dur = max(0.10, last.audio_dur - over)
