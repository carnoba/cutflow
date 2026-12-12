from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
from pathlib import Path

from cutflow.analyze_beats import analyze as analyze_beats
from cutflow.core import render as core_render
from cutflow.core.timeline import DEFAULT_ASPECTS, XFADE_TYPES, Segment
from cutflow.curate_clips import curate
from cutflow.utils import dump_json, ensure_dir, list_media, load_json, probe, duration_s, video_stream


def _build_timeline(beats: dict, target_dur: float, min_cut: float = 0.25,
                    max_cut: float = 1.2) -> list[dict]:
    cuts = sorted({round(float(t), 3) for t in beats.get("recommended_cut_s", [])
                   if t < target_dur - 0.1})
    if not cuts or cuts[0] > 0.05:
        cuts = [0.0] + cuts
    merged = [cuts[0]]
    for t in cuts[1:]:
        if t - merged[-1] >= min_cut:
            merged.append(t)
    final = []
    for i, t in enumerate(merged):
        end = merged[i + 1] if i + 1 < len(merged) else target_dur
        final.append(t)
        cur = t + max_cut
        while cur < end - min_cut:
            final.append(round(cur, 3))
            cur += max_cut
    final = sorted(set(final))
    out = []
    for i, t in enumerate(final):
        end = final[i + 1] if i + 1 < len(final) else target_dur
        dur = round(end - t, 3)
        if dur >= 0.15:
            out.append({"t": round(t, 3), "dur": dur})
    return out or [{"t": 0.0, "dur": target_dur}]


def _energy_at(beats: dict, t: float) -> float:
    env = beats.get("energy", {}).get("kick_env", [])
    fps = float(beats.get("energy", {}).get("fps", 100))
    if not env:
        return 0.0
    i = max(0, min(len(env) - 1, int(round(t * fps))))
    return float(max(env[max(0, i - 3): i + 4]))


def _src_in(src: Path, dur: float, i: int) -> float:
    try:
        info = probe(src)
        total = duration_s(info, video_stream(info))
    except SystemExit:
        return 0.0
    return round(min(max(0.0, (total - dur) / 2 + (i % 5) * 0.12), max(0.0, total - dur)), 3)


def render_edit(
    clips: list[Path], audio: Path, out: Path, workdir: Path,
    aspect: str = "9:16", fps: int = 30, preset: str = "phonk",
    max_duration: float | None = None, min_cut: float | None = None,
    max_cut: float | None = None, color_preset: str = "neutral",
    lut: str | None = None, subtitles: str | None = None,
    overlay: str | None = None, plan_path: str | None = None,
    auto_sfx: bool = False, transition: str | None = None,
) -> dict:
    if aspect not in DEFAULT_ASPECTS:
        raise SystemExit(f"unsupported aspect {aspect}. choose from {list(DEFAULT_ASPECTS)}")
    if preset not in {"phonk", "clean", "cinematic"}:
        raise ValueError(f"unknown preset: {preset}")
    # The preset sets pacing; explicit min/max overrides win.
    preset_pacing = {"phonk": (0.25, 1.2), "clean": (0.8, 2.5), "cinematic": (0.6, 2.0)}
    base_min, base_max = preset_pacing[preset]
    min_cut = base_min if min_cut is None else float(min_cut)
    max_cut = base_max if max_cut is None else float(max_cut)
    if transition and transition not in XFADE_TYPES:
        raise ValueError(f"unknown xfade transition: {transition}")

    W, H = DEFAULT_ASPECTS[aspect]
    ensure_dir(workdir)
    ensure_dir(out.parent)

    beats = analyze_beats(audio, workdir / "beats")
    dump_json(workdir / "beats.json", beats)
    curation = curate(clips, target_count=max(24, len(clips)))
    dump_json(workdir / "curation.json", curation)
    selected = curation["selected"] or curation["rejected"]
    if not selected:
        raise SystemExit("no usable clips found")
    pool = sorted(selected, key=lambda c: -c["score"])

    target_dur = min(float(beats["duration_s"]), float(max_duration)) if max_duration else float(beats["duration_s"])

    plan = load_json(Path(plan_path)) if plan_path else None
    rows = []
    if plan and isinstance(plan.get("timeline"), list) and plan["timeline"]:
        for row in plan["timeline"]:
            dur = float(row.get("dur", 0))
            t = float(row.get("t", 0))
            if dur < 0.15 or t >= target_dur:
                continue
            rows.append({**row, "dur": min(dur, target_dur - t)})
    base = rows or _build_timeline(beats, target_dur, min_cut, max_cut)

    segments: list[Segment] = []
    sfx = []
    last_path = None
    for i, row in enumerate(base):
        pick = None
        if row.get("clip_path"):
            pick = next((c for c in selected if c["path"] == row["clip_path"]), None)
        if pick is None:
            pick = pool[i % len(pool)]
            if last_path is not None and pick["path"] == last_path and len(pool) > 1:
                pick = pool[(i + 1) % len(pool)]
        src = Path(pick["path"])
        dur = round(float(row["dur"]) * fps) / fps
        src_in = float(row["src_in"]) if row.get("src_in") is not None else _src_in(src, dur, i)
        tr = row.get("transition_in")
        if isinstance(tr, dict):
            tr_type, tr_dur = tr.get("type"), float(tr.get("dur", 0.3))
        elif transition:
            tr_type, tr_dur = transition, 0.30
        else:
            tr_type, tr_dur = None, 0.0
        energy = _energy_at(beats, float(row.get("t", 0)))
        punch = float(row.get("punch", 1.0))
        if punch <= 1.0 and energy > 0.55 and i % 3 == 0:
            punch = 1.08
        segments.append(Segment(
            src=src, src_in=src_in, dur=dur,
            transition_type=tr_type, transition_dur=tr_dur,
            punch=punch, reframe="center",
            gain_db=-12.0, jl=str(row.get("jl", "cut")).lower(),
            label=str(row.get("act") or ""),
        ))
        last_path = pick["path"]
        cue = row.get("sfx_cue")
        if cue:
            sfx.append({"kind": cue, "t": float(row.get("t", 0)), "gain_db": -10.0})

    if auto_sfx and not sfx:
        pass  # filled after layout, when segment starts are known

    overlays = []
    if overlay:
        overlays.append({"path": Path(overlay), "start": 0.0,
                         "end": min(3.0, max(0.5, sum(s.dur for s in segments))),
                         "x": "0", "y": "0", "slide": False})

    data = {
        "version": 2, "width": W, "height": H, "fps": fps,
        "segments": [{
            "src": s.src, "src_in": s.src_in, "dur": s.dur,
            "transition": ({"type": s.transition_type, "dur": s.transition_dur}
                           if s.transition_type else None),
            "punch": s.punch, "reframe": s.reframe, "gain_db": s.gain_db,
            "jl": s.jl, "label": s.label,
        } for s in segments],
        "music": {"path": Path(audio), "gain_db": 0.0, "duck_db": 0.0},
        "captions": {"path": Path(subtitles)} if subtitles else None,
        "overlays": overlays,
        "sfx": sfx,
    }
    from cutflow.core import timeline as tl_mod
    tl = tl_mod.from_dict(data)
    if auto_sfx and not sfx:
        tl.sfx = []
        for i, seg in enumerate(tl.segments):
            if i == 0:
                tl.sfx.append({"kind": "sub_drop", "t": seg.start, "gain_db": -6.0})
            elif i % 5 == 0:
                tl.sfx.append({"kind": "whoosh", "t": seg.start, "gain_db": -12.0})
    report = core_render.render(tl, out, workdir=workdir, color_preset=color_preset,
                                lut=lut, preset="veryfast", crf=20)
    report["mode"] = "edit"
    report["clips_used"] = len({s.src for s in segments})
    dump_json(workdir / "render_report.json", report)
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Render a beat-synced edit through the v2 core.")
    ap.add_argument("--clips", type=Path, required=True, help="folder/file of video clips")
    ap.add_argument("--audio", type=Path, required=True, help="music/voice track")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--aspect", default="9:16", choices=list(DEFAULT_ASPECTS))
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--preset", default="phonk", choices=["phonk", "clean", "cinematic"])
    ap.add_argument("--max-duration", type=float, default=None)
    ap.add_argument("--min-cut", type=float, default=None, help="override preset pacing")
    ap.add_argument("--max-cut", type=float, default=None, help="override preset pacing")
    ap.add_argument("--color-preset", "--color", dest="color_preset", default="neutral")
    ap.add_argument("--lut", default=None)
    ap.add_argument("--subtitles", default=None, help=".ass captions to burn in")
    ap.add_argument("--overlay", default=None, help="PNG overlay (true alpha)")
    ap.add_argument("--plan", default=None, help="timeline v2 plan JSON")
    ap.add_argument("--auto-sfx", action="store_true")
    ap.add_argument("--transition", default=None, help="real xfade name, e.g. fade")
    args = ap.parse_args()

    workdir = args.workdir or args.out.with_suffix(".work")
    report = render_edit(
        clips=list_media(args.clips), audio=args.audio, out=args.out, workdir=workdir,
        aspect=args.aspect, fps=args.fps, preset=args.preset,
        max_duration=args.max_duration, min_cut=args.min_cut, max_cut=args.max_cut,
        color_preset=args.color_preset, lut=args.lut,
        subtitles=args.subtitles, overlay=args.overlay, plan_path=args.plan,
        auto_sfx=args.auto_sfx, transition=args.transition,
    )
    print(f"rendered {report['segments']} cuts / {report['clips_used']} clips -> {report['out']}")


if __name__ == "__main__":
    main()
