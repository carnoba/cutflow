"""The only renderer. One timeline in, one encoded master out.

Video is encoded exactly once (per memory batch), then stream-copied. Audio is
assembled separately and muxed without re-encoding picture.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from cutflow.core import captions, graphics, reframe
from cutflow.core import audio as audio_core
from cutflow.core import layouts as layouts_core
from cutflow.core import probe as probe_core
from cutflow.core import timeline as tl_mod
from cutflow.core.timeline import Segment, Timeline
from cutflow.utils import duration_s, ffmpeg, probe, video_stream


def _ff_path(p: Path) -> str:
    return Path(p).resolve().as_posix().replace(":", "\\:")


def _rotation_filter(rot: int) -> str:
    r = rot % 360
    return {90: "transpose=1,", 180: "transpose=1,transpose=1,", 270: "transpose=2,"}.get(r, "")


def _source_dims(src: Path) -> tuple[int, int, int]:
    info = probe(src)
    vs = video_stream(info)
    rot = 0
    for sd in vs.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rot = int(round(float(sd["rotation"]))) % 360
            except Exception:
                rot = 0
    w, h = int(vs["width"]), int(vs["height"])
    if abs(rot) in (90, 270):
        w, h = h, w
    return w, h, rot


def _run(cmd: list[str], what: str) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = ((p.stderr or "") + "\n" + (p.stdout or ""))[-1600:]
        raise SystemExit(f"{what} failed:\n{tail}")
    return p


def _batch_ranges(tl: Timeline, batch_size: int) -> list[list[int]]:
    batches: list[list[int]] = []
    cur: list[int] = []
    for i, seg in enumerate(tl.segments):
        if cur and len(cur) >= max(1, batch_size) and not (seg.transition_type and seg.transition_dur > 0):
            batches.append(cur)
            cur = []
        cur.append(i)
    if cur:
        batches.append(cur)
    return batches


def _overlay_pos(ov: dict, width: int, height: int) -> str:
    x = str(ov.get("x", "center"))
    y = str(ov.get("y", "bottom"))
    return {
        "center": "(W-w)/2", "left": str(int(width * 0.05)),
        "right": f"W-w-{int(width * 0.05)}", "0": "0",
    }.get(x, x) + ":" + {
        "bottom": f"(H-h)-{int(height * 0.06)}", "top": str(int(height * 0.06)),
        "center": "(H-h)/2", "0": "0",
    }.get(y, y)


def _segment_chain(i: int, seg: Segment, tl: Timeline, ref: dict, rot: int) -> str:
    W, H = tl.width, tl.height
    chain = f"[{i}:v]setpts=PTS-STARTPTS,fps={tl.fps}"
    rot_f = _rotation_filter(rot)
    if rot_f:
        chain += "," + rot_f
    cx = 0.5 if rot_f else ref["x"]
    cy = 0.5 if rot_f else ref["y"]
    chain += (
        f",scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H}:x='min(max({cx:.5f}*iw-{W}/2,0),iw-{W})'"
        f":y='min(max({cy:.5f}*ih-{H}/2,0),ih-{H})',setsar=1,format=yuv420p"
    )
    if seg.punch > 1.0001:
        frames = max(1, int(round(seg.dur * tl.fps)) - 1)
        z = f"min(1+{seg.punch - 1.0:.5f}*on/{frames},{seg.punch:.5f})"
        chain += (f",zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d=1:s={W}x{H}:fps={tl.fps}")
    chain += f",tpad=stop_mode=clone:stop_duration=1,trim=duration={seg.dur:.6f},setpts=PTS-STARTPTS[v{i}]"
    return chain


def _render_batch(tl: Timeline, idxs: list[int], out_path: Path, workdir: Path,
                  refs: list[dict], dims: dict[int, tuple[int, int, int]],
                  captions_path: Path | None, preset: str, crf: int,
                  color_filter: str | None) -> dict:
    batch_start = tl.segments[idxs[0]].start
    batch_end = tl.segments[idxs[-1]].start + tl.segments[idxs[-1]].dur
    batch_dur = batch_end - batch_start
    inputs: list[str] = []
    graph: list[str] = []
    local = {g: j for j, g in enumerate(idxs)}

    # main inputs
    for g in idxs:
        seg = tl.segments[g]
        inputs += ["-ss", f"{seg.src_in:.3f}", "-t", f"{seg.dur + 0.75:.3f}", "-i", str(seg.src)]

    # extra inputs for layouts (card/pip sources), indexed after mains
    extra: dict[int, int] = {}
    for g in idxs:
        seg = tl.segments[g]
        src2 = seg.card_src if seg.layout == "split_top_card" else (seg.pip_src if seg.layout == "pip_bottom_left" else None)
        if src2:
            extra[g] = len(inputs) // 2  # next input index (each input is 2 tokens before -i? no)
    # rebuild with correct indices
    inputs = []
    for g in idxs:
        seg = tl.segments[g]
        inputs += ["-ss", f"{seg.src_in:.3f}", "-t", f"{seg.dur + 0.75:.3f}", "-i", str(seg.src)]
    extra = {}
    for g in idxs:
        seg = tl.segments[g]
        src2 = seg.card_src if seg.layout == "split_top_card" else (seg.pip_src if seg.layout == "pip_bottom_left" else None)
        if src2:
            extra[g] = len(inputs) // 6 + len(extra)  # wrong; compute directly
    # simpler: count inputs by -i occurrences
    inputs = []
    def add_input(src: Path, ss: float | None = None, t: float | None = None, loop: bool = False) -> int:
        idx = sum(1 for x in inputs if x == "-i")
        is_img = Path(src).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        if loop and is_img:
            inputs.extend(["-loop", "1"])
        elif loop:
            inputs.extend(["-stream_loop", "-1"])
        if ss is not None:
            inputs.extend(["-ss", f"{ss:.3f}"])
        if t is not None:
            inputs.extend(["-t", f"{t:.3f}"])
        inputs.extend(["-i", str(src)])
        return idx

    for g in idxs:
        seg = tl.segments[g]
        local[g] = add_input(seg.src, ss=seg.src_in, t=seg.dur + 0.75)
    for g in idxs:
        seg = tl.segments[g]
        src2 = seg.card_src if seg.layout == "split_top_card" else (seg.pip_src if seg.layout == "pip_bottom_left" else None)
        if src2:
            is_img = Path(src2).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            extra[g] = add_input(Path(src2), ss=None if is_img else 0.0, t=seg.dur + 0.75, loop=True)

    for g in idxs:
        seg = tl.segments[g]
        _w, _h, rot = dims[g]
        rot_f = _rotation_filter(rot)
        if seg.layout == "split_top_card" and g in extra:
            graph.extend(layouts_core.split_top_card_chain(local[g], extra[g], seg, tl.width, tl.height, tl.fps, refs[g], rot_f))
        elif seg.layout == "pip_bottom_left" and g in extra:
            graph.extend(layouts_core.pip_bottom_left_chain(local[g], extra[g], seg, tl.width, tl.height, tl.fps, refs[g], rot_f))
        else:
            graph.append(layouts_core.fullscreen_chain(local[g], seg, tl.width, tl.height, tl.fps, refs[g], rot_f))

    # Runs of hard cuts are concatenated in one filter; xfade only where a
    # transition was actually requested, so a two-hour vlog is not 400 xfades.
    runs: list[list[int]] = [[idxs[0]]]
    for g in idxs[1:]:
        if tl.segments[g].transition_type and tl.segments[g].transition_dur > 0:
            runs.append([g])
        else:
            runs[-1].append(g)

    def run_label(j: int) -> str:
        return f"[run{j}]"

    def run_dur(j: int) -> float:
        return sum(tl.segments[g].dur for g in runs[j])

    for j, group in enumerate(runs):
        if len(group) == 1:
            graph.append(f"[v{local[group[0]]}]null,settb=1/{tl.fps}{run_label(j)}")
        else:
            graph.append("".join(f"[v{local[g]}]" for g in group) +
                         f"concat=n={len(group)}:v=1:a=0,settb=1/{tl.fps}{run_label(j)}")

    cur = run_label(0)
    acc = run_dur(0)
    for j in range(1, len(runs)):
        seg = tl.segments[runs[j][0]]
        t = seg.transition_dur
        offset = max(0.0, acc - t)
        graph.append(f"{cur}{run_label(j)}xfade=transition={seg.transition_type}"
                     f":duration={t:.6f}:offset={offset:.6f}[x{j}]")
        acc = acc + run_dur(j) - t
        cur = f"[x{j}]"
    graph.append(f"{cur}trim=duration={batch_dur:.6f},setpts=PTS-STARTPTS[pic]")
    cur = "[pic]"
    if color_filter:
        graph.append(f"{cur}{color_filter}[vgrade]")
        cur = "[vgrade]"

    overlay_input_count = sum(1 for x in inputs if x == "-i")
    used_overlays = 0
    for ov in tl.overlays:
        if ov["end"] <= batch_start or ov["start"] >= batch_end:
            continue
        inputs += ["-stream_loop", "-1", "-i", str(ov["path"])]
        ov_idx = sum(1 for x in inputs if x == "-i") - 1
        ls = max(0.0, ov["start"] - batch_start)
        le = min(batch_dur, ov["end"] - batch_start)
        pos = _overlay_pos(ov, tl.width, tl.height)
        xexpr, yexpr = pos.split(":", 1)
        if ov.get("slide", True) and xexpr not in ("0", "(W-w)/2"):
            xexpr = (f"if(lt(t,{ls:.3f}),W,if(lt(t,{ls + 0.55:.3f}),"
                     f"W+(({xexpr})-W)*(t-{ls:.3f})/0.55,({xexpr})))")
        graph.append(f"{cur}[{ov_idx}:v]overlay=x='{xexpr}':y='{yexpr}'"
                     f":enable='between(t,{ls:.3f},{le:.3f})'[vov{used_overlays}]")
        cur = f"[vov{used_overlays}]"
        used_overlays += 1
    del overlay_input_count

    if captions_path:
        ass = (f"ass=filename='{_ff_path(captions_path)}':fontsdir='{_ff_path(captions.fonts_dir())}'")
        if batch_start > 0.001:
            graph.append(f"{cur}setpts=PTS+{batch_start:.6f}/TB,{ass},"
                         f"setpts=PTS-{batch_start:.6f}/TB[vout]")
        else:
            graph.append(f"{cur}{ass}[vout]")
        cur = "[vout]"
    if cur != "[vout]":
        graph.append(f"{cur}null[vout]")

    script = workdir / f"filter_{out_path.stem}.txt"
    script.write_text(";\n".join(graph), encoding="utf-8")
    cmd = [ffmpeg(), "-nostdin", "-v", "error", "-y"] + inputs + probe_core.filter_complex_args(script) + [
        "-map", "[vout]", "-an",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(tl.fps), "-t", f"{batch_dur:.6f}",
        "-movflags", "+faststart", str(out_path),
    ]
    _run(cmd, f"video batch {out_path.name}")
    return {"segments": len(idxs), "seconds": round(batch_dur, 3), "overlays": used_overlays}


def _concat(parts: list[Path], out: Path, workdir: Path) -> Path:
    if len(parts) == 1:
        return parts[0]
    listing = workdir / "concat.txt"
    listing.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in parts) + "\n",
                       encoding="utf-8")
    _run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0",
          "-i", str(listing), "-c", "copy", str(out)], "concat")
    return out


def _measure_final(path: Path) -> dict:
    p = subprocess.run(
        [ffmpeg(), "-nostdin", "-hide_banner", "-i", str(path), "-filter_complex",
         "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    text = (p.stderr or "")
    integrated = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", text)
    peak = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", text)
    return {"i_lufs": float(integrated[-1]) if integrated else None,
            "peak_dbfs": float(peak[-1]) if peak else None}


def _add_slates(tl: Timeline, workdir: Path) -> None:
    W, H, fps = tl.width, tl.height, tl.fps
    if tl.intro:
        dur = max(1.0, float(tl.intro.get("dur", 3.0)))
        bg = graphics.frame_at(tl.segments[0].src, tl.segments[0].src_in + 0.1,
                               workdir / "intro_bg.png")
        path = graphics.make_intro(str(tl.intro.get("title", "")), str(tl.intro.get("subtitle", "")),
                                   bg, workdir / "intro.mp4", W, H, dur, fps)
        tl.segments.insert(0, Segment(src=path, src_in=0.0, dur=round(dur * fps) / fps,
                                      jl="cut", label="intro"))
    if tl.outro:
        dur = max(1.0, float(tl.outro.get("dur", 3.5)))
        path = graphics.make_title(str(tl.outro.get("title", "")), str(tl.outro.get("subtitle", "")),
                                   workdir / "outro.mp4", W, H, dur, fps)
        tl.segments.append(Segment(src=path, src_in=0.0, dur=round(dur * fps) / fps,
                                   jl="cut", label="outro"))
    tl_mod.layout(tl)


def render(tl_in: Timeline | dict | str | Path, out: Path, workdir: Path | None = None,
           preset: str = "veryfast", crf: int = 20, batch_size: int = 24,
           color_preset: str = "neutral", lut: str | None = None,
           caption_style: str | None = None,
           clean: bool = True) -> dict:
    if isinstance(tl_in, Timeline):
        tl = tl_in
    elif isinstance(tl_in, dict):
        tl = tl_mod.from_dict(tl_in)
    else:
        tl = tl_mod.from_dict(tl_mod.load(tl_in))
    out = Path(out).resolve()
    protected = {Path(s.src).resolve() for s in tl.segments}
    if tl.music:
        protected.add(Path(tl.music["path"]).resolve())
    if out in protected:
        raise SystemExit(f"refusing to overwrite a source file: {out}")
    workdir = Path(workdir or out.with_suffix(".work")).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)

    _add_slates(tl, workdir)
    refs = reframe.plan(tl)
    # layout guard: PiP/split only when speaker is face-verified and visually distinct
    for i, seg in enumerate(tl.segments):
        secondary = seg.card_src if seg.layout == "split_top_card" else (seg.pip_src if seg.layout == "pip_bottom_left" else None)
        if not secondary:
            continue
        if secondary.resolve() == seg.src.resolve():
            raise SystemExit(f"{seg.layout} requires a distinct secondary source (got same file as speaker)")
        gate = reframe.face_gate(seg.src, max(0.2, seg.src_in + seg.dur * 0.25), min_conf=0.70)
        dist = reframe.dhash_distance(seg.src, secondary, max(0.2, seg.src_in + seg.dur * 0.25))
        if not gate["found"] or dist < 12:
            # safe fallback: no face -> never put hands/notebook in speaker PiP
            seg.layout = "fullscreen"
            seg.card_src = None
            seg.pip_src = None
            refs[i] = {"x": 0.5, "y": 0.5, "found": False, "confidence": gate.get("confidence", 0.0)}

    dims: dict[int, tuple[int, int, int]] = {}
    for i, seg in enumerate(tl.segments):
        if seg.label in {"intro", "outro"}:
            dims[i] = (tl.width, tl.height, 0)
        else:
            try:
                dims[i] = _source_dims(seg.src)
            except SystemExit:
                dims[i] = (tl.width, tl.height, 0)

    captions_path = tl.captions_path
    style = caption_style or tl.caption_style or captions.DEFAULT_STYLE
    if not captions_path and tl.caption_source_events:
        tl.caption_events = captions.remap_source_events(tl, tl.caption_source_events)
    if not captions_path and tl.caption_events:
        captions_path = captions.write_ass(tl.caption_events, workdir / "captions.ass",
                                           tl.width, tl.height, style)

    # materialize generated motion cards (true-alpha qtrle)
    from cutflow.core import cards as cards_core
    for ov in tl.overlays:
        if ov.get("kind") and not ov.get("path"):
            kind = str(ov["kind"])
            # CTA must not overlap PiP layout
            if kind == "cta_overlay":
                for seg in tl.segments:
                    if seg.layout == "pip_bottom_left" and not (float(ov.get("end",0)) <= seg.start or float(ov.get("start",0)) >= seg.start + seg.dur):
                        raise SystemExit("cta_overlay overlaps pip_bottom_left; place CTA on fullscreen only")
                # enforce safe Y above captions
                try:
                    y = float(ov.get("y", 0))
                    max_y = tl.height * 0.72
                    if y > max_y:
                        ov["y"] = str(int(max_y))
                except Exception:
                    pass
            dur = max(0.2, float(ov.get("end", 2.0)) - float(ov.get("start", 0.0)))
            mov = workdir / f"card_{kind}_{len(list(workdir.glob('card_*.mov')))}.mov"
            kw = {k: v for k, v in ov.items() if k not in {"kind", "path", "start", "end", "x", "y", "slide", "sfx"}}
            # avoid collision with overlay time window
            if "start_value" in kw:
                kw["start"] = kw.pop("start_value")
            if "end_value" in kw:
                kw["end"] = kw.pop("end_value")
            kw.setdefault("dur", dur)
            kw.setdefault("fps", tl.fps)
            if "width" not in kw:
                kw["width"] = min(tl.width - 120, 900) if tl.width <= 1200 else 900
            if "height" not in kw:
                kw["height"] = 520 if kind == "checklist_card" else (220 if kind == "counter_pop" else 160)
            cards_core.make_card(kind, mov, **kw)
            ov["path"] = mov
            if ov.get("sfx", True):
                sfx_kind = "tick" if kind == "checklist_card" else "pop"
                tl.sfx.append({"kind": sfx_kind, "t": float(ov.get("start", 0.0))})
        if not ov.get("path"):
            continue
        if Path(ov["path"]).suffix.lower() in {".png", ".webp"}:
            dur = max(0.2, ov["end"] - ov["start"])
            mov = workdir / f"overlay_{len(list(workdir.glob('overlay_*.mov')))}.mov"
            graphics.make_alpha_mov(Path(ov["path"]), mov, dur, tl.fps)
            info = probe(mov)
            pix = str(video_stream(info).get("pix_fmt", ""))
            if pix != "argb":
                raise SystemExit(f"alpha overlay is not argb: {mov} -> {pix}")
            ov["path"] = mov

    if color_preset and color_preset != "neutral":
        from cutflow.color_grade import grade_filter
        color_filter = grade_filter(color_preset, lut)
    elif lut:
        from cutflow.color_grade import grade_filter
        color_filter = grade_filter("neutral", lut)
    else:
        color_filter = None

    ranges = _batch_ranges(tl, batch_size)
    parts: list[Path] = []
    batch_reports = []
    for b, idxs in enumerate(ranges):
        part = workdir / f"batch_{b:03d}.mp4"
        batch_reports.append(_render_batch(tl, idxs, part, workdir, refs, dims,
                                           captions_path, preset, crf, color_filter))
        parts.append(part)
    assembled = _concat(parts, workdir / "assembled.mp4", workdir)

    audio_report = audio_core.build(tl, workdir)

    master = out
    # `-shortest` undercounts a stream-copied video and drops its tail frames,
    # so cut the mux to the probed picture duration instead (video is authoritative).
    pic_dur = duration_s(probe(assembled), video_stream(probe(assembled)))
    _run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(assembled),
          "-i", audio_report["master"], "-map", "0:v:0", "-map", "1:a:0",
          "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
          "-movflags", "+faststart", "-t", f"{pic_dur:.6f}", str(master)], "mux")

    info = probe(master)
    got = duration_s(info, video_stream(info))
    expected = tl.duration
    if abs(got - expected) > max(0.15, 2.0 / tl.fps):
        raise SystemExit(f"duration mismatch: expected {expected:.3f}s, got {got:.3f}s")
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        raise SystemExit("final master has no audio stream")

    loud = _measure_final(master)
    # true-peak safety: AAC can overshoot the sample limiter - re-limit and remux (max 2 passes)
    for _ in range(2):
        if loud.get("peak_dbfs") is None or float(loud["peak_dbfs"]) <= -1.6:
            break
        over = float(loud["peak_dbfs"]) + 1.75  # overshoot above the master limiter ceiling
        lim = 10 ** (max(-9.0, -1.7 - over) / 20.0)
        safe = workdir / "master_tp.wav"
        _run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", audio_report["master"], "-af",
              f"alimiter=limit={lim:.5f}:level=false", "-ar", "44100", str(safe)], "audio-tp")
        _run([ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(assembled),
              "-i", str(safe), "-map", "0:v:0", "-map", "1:a:0",
              "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
              "-movflags", "+faststart", "-t", f"{pic_dur:.6f}", str(master)], "mux-tp")
        loud = _measure_final(master)
    face_count = sum(1 for r in refs if r["found"])
    # Gate 9: speech continuity (no long silence during captioned speech)
    speech_windows = [(float(e["start"]), float(e["end"])) for e in (tl.caption_events or []) if "start" in e and "end" in e]
    if not speech_windows:
        speech_windows = [(s.audio_start, s.audio_start + s.audio_dur) for s in tl.segments]
    cont = audio_core.speech_continuity_audit(Path(audio_report["master"]), speech_windows)
    if not cont["ok"]:
        raise SystemExit(f"speech continuity gate failed: max silent gap {cont['max_silent_gap']}s > {cont['max_gap']}s")
    report = {
        "out": str(master), "duration": round(got, 3), "expected": round(expected, 3),
        "width": tl.width, "height": tl.height, "fps": tl.fps,
        "segments": len(tl.segments), "batches": len(parts),
        "encode_passes": len(parts), "transitions": sum(1 for s in tl.segments if s.transition_type),
        "punch_ins": sum(1 for s in tl.segments if s.punch > 1.0001),
        "jl_windows": audio_report["jl_windows"],
        "captions": str(captions_path) if captions_path else None,
        "caption_style": style if captions_path else None,
        "face_reframed": face_count,
        "audio": {"lufs": loud["i_lufs"], "true_peak_dbfs": loud["peak_dbfs"],
                  "target": tl.loudness_target, "speech_continuity": cont},
        "batches_detail": batch_reports, "workdir": str(workdir),
    }
    (workdir / "render_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    # post-render self-audit
    from cutflow.core import qa as qa_mod
    qa_report = qa_mod.run_audit(master, ass_path=captions_path, timeline=tl.as_dict(), workdir=workdir / "qa")
    report["qa"] = {"ok": qa_report["ok"], "frames_checked": qa_report["frames_checked"], "keyframe_times": qa_report["keyframe_times"]}

    if clean:
        for p in parts:
            p.unlink(missing_ok=True)
        if assembled != parts[0]:
            assembled.unlink(missing_ok=True)
        (workdir / "concat.txt").unlink(missing_ok=True)
        for p in workdir.glob("mix_raw.wav"):
            p.unlink(missing_ok=True)
        for p in workdir.glob("master.wav"):
            p.unlink(missing_ok=True)
        shutil.rmtree(workdir / "chunks", ignore_errors=True)
    return report
