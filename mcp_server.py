from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from mcp.server.fastmcp import FastMCP
except Exception:  # pragma: no cover
    from fastmcp import FastMCP  # type: ignore

from cutflow.analyze_beats import analyze as _analyze
from cutflow.curate_clips import curate as _curate, list_media
from cutflow.render_edit import render_edit as _render
from cutflow.inspect_output import inspect as _inspect, write_report_md
from cutflow.doctor import check as _doctor
from cutflow.plan_edit import create_edit_plan as _plan
from cutflow.voice_audio import generate_voiceover as _voice, mix_voiceover_bgm as _mix
from cutflow.subtitles import transcribe as _transcribe, segments_to_ass, srt_to_segments
from cutflow.sfx_engine import generate_sfx as _sfx
from cutflow.stems import separate_stems as _stems
from cutflow.utils import dump_json, ensure_dir
from cutflow.indexer import index_media as _index, query_dom as _query, peek_frame as _peek
from cutflow.privacy_blur import scan_sensitive_moments as _scan_sensitive, apply_blur_regions as _apply_blur
from cutflow.plan_edit import parse_brief as _parse_brief

mcp = FastMCP("cutflow")


def _ann(read_only: bool, destructive: bool, open_world: bool,
         idempotent: bool) -> Any:
    """MCP tool annotations: accurate hints instead of the destructive-by-default."""
    kw = {"readOnlyHint": read_only, "destructiveHint": destructive,
          "openWorldHint": open_world, "idempotentHint": idempotent}
    try:
        from mcp.types import ToolAnnotations
        return ToolAnnotations(**kw)
    except Exception:  # pragma: no cover - mcp not installed
        return kw


ANNOTATIONS: dict[str, dict[str, bool]] = {
    "check_studio_environment": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "create_edit_plan": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "query_video_dom": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "peek_frame": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "scan_sensitive_moments_tool": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "parse_edit_brief": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "inspect_output_video": dict(read_only=True, destructive=False, open_world=False, idempotent=True),
    "analyze_beat_grid": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "curate_and_dedupe_clips": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "generate_voiceover": dict(read_only=False, destructive=True, open_world=True, idempotent=False),
    "generate_kinetic_subtitles": dict(read_only=False, destructive=True, open_world=True, idempotent=False),
    "generate_procedural_sfx": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "separate_audio_stems": dict(read_only=False, destructive=True, open_world=True, idempotent=True),
    "index_video_dom": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "apply_privacy_blur": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "render_beat_synced_edit": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "render_timeline": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "render_longform": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "jumpcut_video": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
    "assemble_vlog": dict(read_only=False, destructive=True, open_world=False, idempotent=True),
}


@mcp.tool(annotations=_ann(**ANNOTATIONS["check_studio_environment"]))
def check_studio_environment() -> dict[str, Any]:
    """Verify ffmpeg/ffprobe, real filters, working encoders and optional deps. Returns install hints."""
    return _doctor()


@mcp.tool(annotations=_ann(**ANNOTATIONS["create_edit_plan"]))
def create_edit_plan(mode: str, aspect: str = "9:16", audio: str = "", clips: str = "", script_text: str = "", voice: str = "", duration_s: float = 0.0, preset: str = "phonk", language: str = "en") -> dict[str, Any]:
    """Build a structured edit plan for beat_sync, voice_explainer, or hybrid mode."""
    return _plan(mode=mode, aspect=aspect, audio=audio or None, clips=clips or None, script_text=script_text or None, voice=voice or None, duration_s=(duration_s or None), preset=preset, language=language)


@mcp.tool(annotations=_ann(**ANNOTATIONS["analyze_beat_grid"]))
def analyze_beat_grid(audio_path: str, out_json: str = "", min_gap: float = 0.22) -> dict[str, Any]:
    """Analyze audio for BPM, kick/onset peaks, and beat-synced cut points."""
    audio = Path(audio_path)
    out = Path(out_json) if out_json else audio.with_suffix(".beats.json")
    result = _analyze(audio, out.with_suffix(".work"), min_gap=min_gap)
    dump_json(out, result)
    return {"out_json": str(out), "bpm": result["bpm"], "duration_s": result["duration_s"], "cuts": len(result["recommended_cut_s"])}


@mcp.tool(annotations=_ann(**ANNOTATIONS["curate_and_dedupe_clips"]))
def curate_and_dedupe_clips(input_path: str, out_json: str, target_count: int = 24, dedup_hamming: int = 10, contact_sheet: str = "") -> dict[str, Any]:
    """Score clips for motion/sharpness/brightness and dedupe near-repeats. Optional storyboard contact sheet PNG."""
    from cutflow.curate_clips import make_contact_sheet
    result = _curate(list_media(Path(input_path)), target_count=target_count, dedup_hamming=dedup_hamming)
    if contact_sheet:
        result["contact_sheet"] = str(make_contact_sheet(result["selected"], Path(contact_sheet)))
    dump_json(Path(out_json), result)
    return {"out_json": out_json, "selected": result["selected_count"], "rejected": result["rejected_count"], "contact_sheet": result.get("contact_sheet", "")}


@mcp.tool(annotations=_ann(**ANNOTATIONS["generate_voiceover"]))
def generate_voiceover(text: str, out_path: str, voice: str = "en-US-AriaNeural", rate: str = "+0%", pitch: str = "+0Hz", bgm_path: str = "", bgm_volume: float = 0.18, duck: bool = True) -> dict[str, Any]:
    """Generate voiceover via edge-tts (optional dep) and optionally mix under BGM with sidechain ducking."""
    voice_out = Path(out_path) if not bgm_path else Path(out_path).with_suffix(".voice.mp3")
    _voice(text=text, out=voice_out, voice=voice, rate=rate, pitch=pitch)
    if bgm_path:
        _mix(voice=voice_out, bgm=Path(bgm_path), out=Path(out_path), bgm_volume=bgm_volume, duck=duck)
        return {"out": out_path, "mixed_bgm": True}
    return {"out": str(voice_out), "mixed_bgm": False}


@mcp.tool(annotations=_ann(**ANNOTATIONS["generate_kinetic_subtitles"]))
def generate_kinetic_subtitles(out_ass: str, media_path: str = "", srt_path: str = "", text: str = "", aspect: str = "9:16", style: str = "hormozi", model: str = "small", language: str = "") -> dict[str, Any]:
    """Create styled ASS subtitles. Source: media (faster-whisper), SRT, or plain text."""
    if media_path:
        result = _transcribe(Path(media_path), model=model, language=(language or None))
        segments = result["segments"]
    elif srt_path:
        segments = srt_to_segments(Path(srt_path))
    elif text:
        words = text.split(); step = max(0.2, 20.0 / max(1, len(words)))
        segments, line, lw, ls = [], [], [], 0.0
        for i, w in enumerate(words):
            ws, we = i * step, (i + 1) * step
            if not lw: ls = ws
            lw.append({"word": w, "start": ws, "end": we}); line.append(w)
            if len(line) >= 6 or i == len(words) - 1:
                segments.append({"start": ls, "end": we, "text": " ".join(line), "words": lw}); line, lw = [], []
    else:
        raise ValueError("provide media_path, srt_path, or text")
    ass = segments_to_ass(segments, aspect=aspect, style=style)
    out = Path(out_ass); ensure_dir(out.parent); out.write_text(ass, encoding="utf-8")
    return {"out_ass": str(out), "segments": len(segments), "style": style, "aspect": aspect}


@mcp.tool(annotations=_ann(**ANNOTATIONS["generate_procedural_sfx"]))
def generate_procedural_sfx(kind: str, out_wav: str, duration: float = 0.0) -> dict[str, Any]:
    """Generate royalty-free procedural SFX (whoosh/sub_drop/riser/glitch_zap/ui_pop). Zero samples."""
    out = Path(out_wav)
    _sfx(kind=kind, out=out, duration=(duration or None))
    return {"out": str(out), "kind": kind}


@mcp.tool(annotations=_ann(**ANNOTATIONS["separate_audio_stems"]))
def separate_audio_stems(audio_path: str, out_dir: str, model: str = "htdemucs", device: str = "cpu", two_stems: str = "") -> dict[str, Any]:
    """Separate audio into stems with Demucs (vocals/drums/bass/other). Optional dep; fails with install hint."""
    return _stems(Path(audio_path), Path(out_dir), model=model, device=device, two_stems=(two_stems or None))

@mcp.tool(annotations=_ann(**ANNOTATIONS["index_video_dom"]))
def index_video_dom(source_path: str, out_json: str, thumbs_dir: str = "") -> dict[str, Any]:
    """Index raw video into universal Video DOM JSON (bounded RAM). Works for 5s clips to multi-hour footage."""
    return _index(source_path, out_json, thumbs_dir=(thumbs_dir or None))

@mcp.tool(annotations=_ann(**ANNOTATIONS["query_video_dom"]))
def query_video_dom(dom_path: str, node_type: str = "", keyword: str = "", min_motion: float = -1.0, min_energy: float = -999.0, t_start: float = -1.0, t_end: float = -1.0, limit: int = 50) -> dict[str, Any]:
    """Query video_dom.json nodes by type/keyword/motion/energy/time window."""
    res = _query(dom_path, node_type=(node_type or None), keyword=(keyword or None),
                 min_motion=(None if min_motion < 0 else min_motion), min_energy=(None if min_energy <= -999 else min_energy),
                 t_start=(None if t_start < 0 else t_start), t_end=(None if t_end < 0 else t_end), limit=limit)
    return {"count": len(res), "nodes": res}

@mcp.tool(annotations=_ann(**ANNOTATIONS["peek_frame"]))
def peek_frame(source_path: str, ts: float, out_path: str, mode: str = "single", peak_ts: float = -1.0) -> dict[str, Any]:
    """Fast-seek frame peek (hybrid keyframe seek). mode=single|strip (start/peak/end) with safe-zone grid."""
    return _peek(source_path, ts, out_path, mode=mode, peak_ts=(None if peak_ts < 0 else peak_ts))

@mcp.tool(annotations=_ann(**ANNOTATIONS["scan_sensitive_moments_tool"]))
def scan_sensitive_moments_tool(video_path: str) -> dict[str, Any]:
    """Scan video for sensitive speech/visual leaks. Returns flags with timestamps/suggested boxes."""
    flags = _scan_sensitive(Path(video_path))
    return {"count": len(flags), "flags": flags}

@mcp.tool(annotations=_ann(**ANNOTATIONS["apply_privacy_blur"]))
def apply_privacy_blur(video_path: str, out_path: str, blur_regions_json: str) -> dict[str, Any]:
    """Apply timestamped blur/pixelate regions. blur_regions_json is JSON list of {start,end,x,y,w,h,style}."""
    regions = json.loads(blur_regions_json)
    return _apply_blur(Path(video_path), Path(out_path), regions)

@mcp.tool(annotations=_ann(**ANNOTATIONS["parse_edit_brief"]))
def parse_edit_brief(brief: str) -> dict[str, Any]:
    """Parse plain-language edit brief into deterministic flags."""
    return _parse_brief(brief)



@mcp.tool(annotations=_ann(**ANNOTATIONS["render_beat_synced_edit"]))
def render_beat_synced_edit(clips_path: str, audio_path: str, out_mp4: str, aspect: str = "9:16", preset: str = "phonk", fps: int = 30, max_duration: float = 0.0, color_preset: str = "neutral", subtitles: str = "", overlay: str = "", plan_path: str = "", auto_sfx: bool = False, transition: str = "") -> dict[str, Any]:
    """Render a beat-synced edit: real xfade, punch-ins, libass captions, true-alpha overlay, -14 LUFS."""
    return _render(
        clips=list_media(Path(clips_path)), audio=Path(audio_path), out=Path(out_mp4),
        workdir=Path(out_mp4).with_suffix(".work"), aspect=aspect, fps=fps,
        preset=preset, max_duration=(max_duration or None),
        color_preset=color_preset, subtitles=(subtitles or None), overlay=(overlay or None),
        plan_path=(plan_path or None), auto_sfx=auto_sfx,
        transition=(transition or None),
    )


@mcp.tool(annotations=_ann(**ANNOTATIONS["render_timeline"]))
def render_timeline(timeline_json: str, out_mp4: str, preset: str = "veryfast", crf: int = 20, batch_size: int = 24, color_preset: str = "neutral") -> dict[str, Any]:
    """Render a validated timeline v2 JSON with exactly one video encode pass."""
    from cutflow.core.render import render as _render_tl
    return _render_tl(timeline_json, Path(out_mp4), preset=preset, crf=crf,
                      batch_size=batch_size, color_preset=color_preset)


@mcp.tool(annotations=_ann(**ANNOTATIONS["render_longform"]))
def render_longform(segments_json: str, out_mp4: str, audio_path: str = "", music_path: str = "", aspect: str = "16:9", resolution: str = "1920x1080", fps: int = 30, jl: str = "none", captions_ass: str = "", captions_json: str = "", intro_title: str = "", outro_title: str = "") -> dict[str, Any]:
    """Render a 5-12 minute talking-head timeline: single pass, J/L cuts, ducked music, loudnorm, chapters."""
    import json as _json
    from cutflow.core.render import render as _render_tl
    from cutflow.longform import _dims, _rows, build_timeline
    data = _json.loads(Path(segments_json).read_text(encoding="utf-8"))
    rows, plan = _rows(data)
    if not rows:
        raise ValueError("no segments")
    width, height = _dims(aspect, resolution, Path(rows[0]["src"]))
    events = None
    if captions_json:
        raw = _json.loads(Path(captions_json).read_text(encoding="utf-8"))
        events = raw.get("segments", []) if isinstance(raw, dict) else raw
    tl = build_timeline(rows, width, height, fps, jl=jl, mute_segments=bool(audio_path),
                        captions_ass=(Path(captions_ass) if captions_ass else None),
                        caption_events=events,
                        intro=({"title": intro_title} if intro_title else None),
                        outro=({"title": outro_title} if outro_title else None))
    if audio_path:
        tl.music = {"path": Path(audio_path).resolve(), "gain_db": 0.0, "duck_db": 0.0}
    elif music_path:
        tl.music = {"path": Path(music_path).resolve(), "gain_db": -18.0, "duck_db": -12.0}
    return _render_tl(tl, Path(out_mp4))


@mcp.tool(annotations=_ann(**ANNOTATIONS["jumpcut_video"]))
def jumpcut_video(input_path: str, out_mp4: str, noise_db: float = -30.0, min_silence: float = 0.35, pad_ms: int = 120) -> dict[str, Any]:
    """Remove dead air/silence from talking-head footage."""
    from cutflow.vlog_cut import trim_silence
    return trim_silence(Path(input_path), Path(out_mp4), noise_db=noise_db,
                        min_silence=min_silence, pad_ms=pad_ms)


@mcp.tool(annotations=_ann(**ANNOTATIONS["assemble_vlog"]))
def assemble_vlog(aroll_path: str, broll_dir: str, out_mp4: str, broll_every: float = 8.0, broll_dur: float = 3.0) -> dict[str, Any]:
    """Assemble A-roll with B-roll cutaways."""
    from cutflow.vlog_cut import assemble_aroll_broll
    return assemble_aroll_broll(Path(aroll_path), Path(broll_dir), Path(out_mp4),
                                broll_every=broll_every, broll_dur=broll_dur)


@mcp.tool(annotations=_ann(**ANNOTATIONS["inspect_output_video"]))
def inspect_output_video(video_path: str, out_json: str = "", out_md: str = "", expect_aspect: str = "") -> dict[str, Any]:
    """Inspect rendered video for black/freeze/silence/aspect/fps/audio issues."""
    report = _inspect(Path(video_path), expect_aspect=(expect_aspect or None))
    if out_json: dump_json(Path(out_json), report)
    if out_md: write_report_md(report, Path(out_md))
    return report


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()


