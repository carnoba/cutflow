from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import json
from pathlib import Path

from cutflow.core import render as core_render
from cutflow.core import timeline as tl_mod
from cutflow.utils import display_size, dump_json, duration_s, probe, video_stream

ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def export_chapters(plan: dict, out_path: Path) -> Path | None:
    sections = plan.get("sections") or []
    if not sections:
        tl = plan.get("timeline") or []
        seen = set()
        for row in tl:
            act = row.get("act")
            if act and act not in seen:
                seen.add(act)
                sections.append({"title": act.replace("_", " ").title(), "t": float(row.get("t", 0))})
    if not sections:
        return None
    lines = []
    for s in sections:
        t = max(0, int(float(s.get("t", 0))))
        h, m, sec = t // 3600, (t % 3600) // 60, t % 60
        stamp = f"{h:02d}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"
        lines.append(f"{stamp} {str(s.get('title') or 'Section').strip()}")
    if not lines[0].startswith("00:00"):
        lines.insert(0, "00:00 Intro")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def _rows(data: dict | list) -> tuple[list[dict], dict | None]:
    if isinstance(data, dict) and "timeline" in data:
        rows = []
        for row in data["timeline"]:
            src = row.get("clip_path") or row.get("src")
            if not src:
                continue
            src_in = float(row.get("src_in", 0.0))
            dur = float(row.get("dur", 0.0))
            if dur <= 0 and row.get("src_out") is not None:
                dur = float(row["src_out"]) - src_in
            rows.append({**row, "src": src, "src_in": src_in, "dur": dur})
        return rows, data
    return list(data or []), None


def _dims(aspect: str, resolution: str, first_src: Path) -> tuple[int, int]:
    if aspect in {"9:16", "1:1"}:
        return ASPECTS[aspect]
    if resolution == "source":
        w, h = display_size(video_stream(probe(first_src)))
        return w - w % 2, h - h % 2
    try:
        w, h = resolution.lower().split("x")
        return int(w) - int(w) % 2, int(h) - int(h) % 2
    except Exception:
        raise SystemExit(f"--resolution must be WxH or 'source', got {resolution!r}")


def build_timeline(rows: list[dict], width: int, height: int, fps: int,
                   transition: str | None = None, transition_dur: float = 0.35,
                   jl: str = "none", punch_every: int = 0, punch: float = 1.08,
                   mute_segments: bool = False, captions_ass: Path | None = None,
                   caption_events: list[dict] | None = None,
                   caption_style: str = "clean_outline",
                   intro: dict | None = None, outro: dict | None = None,
                   lufs: float = -14.0) -> tl_mod.Timeline:
    segs = []
    for i, row in enumerate(rows):
        tr = row.get("transition_in") or row.get("transition")
        if isinstance(tr, str):
            tr = {"type": tr, "dur": transition_dur}
        if not isinstance(tr, dict):
            tr = {"type": transition, "dur": transition_dur} if transition and i > 0 else None
        row_punch = float(row.get("punch", 0.0) or 0.0)
        if row_punch <= 1.0:
            row_punch = punch if punch_every and i > 0 and i % punch_every == 0 else 1.0
        if jl == "auto" and i > 0:
            jl_mode = "j" if i % 2 else "l"
        else:
            jl_mode = str(row.get("jl", "cut")).lower()
        segs.append({
            "src": row["src"], "src_in": float(row.get("src_in", 0.0)),
            "dur": float(row["dur"]),
            "transition": tr,
            "punch": row_punch,
            "reframe": str(row.get("reframe", "face")),
            "gain_db": -60.0 if mute_segments else float(row.get("gain_db", 0.0)),
            "jl": jl_mode,
            "label": str(row.get("act") or row.get("label") or ""),
        })
    data: dict = {
        "version": 2, "width": width, "height": height, "fps": fps,
        "segments": segs, "loudness": {"target": lufs, "true_peak": -1.5},
        "caption_style": caption_style,
    }
    if captions_ass:
        data["captions"] = {"path": captions_ass}
    elif caption_events:
        data["captions"] = {"source_events": caption_events, "style": caption_style}
    if intro:
        data["intro"] = intro
    if outro:
        data["outro"] = outro
    return tl_mod.from_dict(data)


def main() -> None:
    ap = argparse.ArgumentParser(description="Long-form renderer: timeline -> single-pass encode -> chapters.")
    ap.add_argument("--segments-json", type=Path, required=True)
    ap.add_argument("--audio", type=Path, default=None, help="pre-mixed master audio (mutes clip audio)")
    ap.add_argument("--music", type=Path, default=None, help="music bed; ducked under clip speech")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--aspect", default="16:9", choices=list(ASPECTS))
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--resolution", default="1920x1080", help="WxH or 'source'")
    ap.add_argument("--batch-size", type=int, default=24)
    ap.add_argument("--max-source-minutes", type=float, default=None)
    ap.add_argument("--transition", default=None, help="real xfade name at section changes only")
    ap.add_argument("--transition-dur", type=float, default=0.35)
    ap.add_argument("--jl", default="none", choices=["none", "auto"], help="J/L audio cuts")
    ap.add_argument("--punch-every", type=int, default=0)
    ap.add_argument("--captions", type=Path, default=None, help="existing .ass file")
    ap.add_argument("--captions-json", type=Path, default=None, help="transcript JSON with word timestamps")
    ap.add_argument("--caption-style", default="clean_outline", help="caption preset name")
    ap.add_argument("--intro-title", default=None)
    ap.add_argument("--intro-subtitle", default="")
    ap.add_argument("--outro-title", default=None)
    ap.add_argument("--outro-subtitle", default="")
    ap.add_argument("--lufs", type=float, default=-14.0)
    args = ap.parse_args()

    data = json.loads(args.segments_json.read_text(encoding="utf-8"))
    rows, plan = _rows(data)
    if args.max_source_minutes:
        cap = args.max_source_minutes * 60.0
        rows = [r for r in rows if float(r.get("src_in", 0.0)) < cap]
    if not rows:
        raise SystemExit("no segments to render")
    width, height = _dims(args.aspect, args.resolution, Path(rows[0]["src"]))

    events = None
    if args.captions_json:
        raw = json.loads(args.captions_json.read_text(encoding="utf-8"))
        events = raw.get("segments", []) if isinstance(raw, dict) else raw

    tl = build_timeline(
        rows, width, height, args.fps, transition=args.transition,
        transition_dur=args.transition_dur, jl=args.jl, punch_every=args.punch_every,
        mute_segments=bool(args.audio), captions_ass=args.captions, caption_events=events,
        caption_style=args.caption_style,
        intro=({"title": args.intro_title, "subtitle": args.intro_subtitle} if args.intro_title else None),
        outro=({"title": args.outro_title, "subtitle": args.outro_subtitle} if args.outro_title else None),
        lufs=args.lufs,
    )
    if args.audio:
        tl.music = {"path": args.audio.resolve(), "gain_db": 0.0, "duck_db": 0.0}
    elif args.music:
        tl.music = {"path": args.music.resolve(), "gain_db": -18.0, "duck_db": -12.0}

    workdir = args.workdir or args.out.with_suffix(".work")
    report = core_render.render(tl, args.out, workdir=workdir, batch_size=args.batch_size)
    if plan:
        chapters = export_chapters(plan, args.out.with_suffix(".chapters.txt"))
        if chapters:
            report["chapters"] = str(chapters)
    dump_json(Path(workdir) / "render_report.json", report)
    print(json.dumps({k: report[k] for k in ("out", "duration", "segments", "encode_passes",
                                             "transitions", "jl_windows")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
