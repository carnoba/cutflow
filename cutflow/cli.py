from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import sys
from pathlib import Path


def package_version() -> str:
    """Real version: local pyproject.toml in a checkout, else installed metadata."""
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if pyproject.exists():
        try:
            import tomllib
            return str(tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"])
        except Exception:
            pass
    try:
        from importlib.metadata import version
        return version("cutflow")
    except Exception:
        return "0.0.0"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="video-studio", description="AMV Studio unified CLI (beats, edit, voice, subtitles, render, QA).")
    ap.add_argument("--version", action="version", version=f"cutflow {package_version()}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("doctor", help="Check ffmpeg/ffprobe and optional deps")
    p.add_argument("--json", type=Path, default=None)

    p = sub.add_parser("plan", help="Create an edit plan JSON")
    p.add_argument("--mode", required=True, choices=["beat_sync", "voice_explainer", "hybrid"])
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    p.add_argument("--audio", default=None)
    p.add_argument("--clips", default=None)
    p.add_argument("--script-text", default=None)
    p.add_argument("--voice", default=None)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--preset", default="phonk")
    p.add_argument("--language", default="en")
    p.add_argument("--beats-json", default=None)
    p.add_argument("--curation-json", default=None)
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("beats", help="Analyze beats/onsets and cut points")
    p.add_argument("audio", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workdir", type=Path, default=None)
    p.add_argument("--min-gap", type=float, default=0.22)
    p.add_argument("--drum-stem", type=Path, default=None)
    p.add_argument("--use-drum-stem", action="store_true")
    p.add_argument("--demucs-model", default="htdemucs")
    p.add_argument("--demucs-device", default="cpu")

    p = sub.add_parser("curate", help="Score and dedupe clips")
    p.add_argument("input", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--target-count", type=int, default=24)
    p.add_argument("--dedup-hamming", type=int, default=10)
    p.add_argument("--contact-sheet", type=Path, default=None)

    p = sub.add_parser("voice", help="Generate voiceover (edge-tts) and optional BGM ducking")
    p.add_argument("--text", default=None)
    p.add_argument("--text-file", type=Path, default=None)
    p.add_argument("--voice", default="en-US-AriaNeural")
    p.add_argument("--rate", default="+0%")
    p.add_argument("--pitch", default="+0Hz")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--bgm", type=Path, default=None)
    p.add_argument("--bgm-volume", type=float, default=0.18)
    p.add_argument("--no-duck", action="store_true")

    p = sub.add_parser("subtitles", help="Transcribe/SRT/text to libass ASS subtitles")
    p.add_argument("--media", type=Path, default=None)
    p.add_argument("--srt", type=Path, default=None)
    p.add_argument("--text-file", type=Path, default=None)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--json-out", type=Path, default=None)
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    p.add_argument("--caption-style", "--style", dest="style", default="clean_outline",
                   help="clean_outline|minimal_shadow|tiktok_pop|hormozi_bold|karaoke_glow|cinematic_serif|soft_pill|boxed_classic")
    p.add_argument("--model", default="small")
    p.add_argument("--language", default=None)
    p.add_argument("--whisper-prompt", default=None, help="name/topic context for Whisper, e.g. 'FaZe Rug, Brawadis, Twitch'")
    p.add_argument("--duration", type=float, default=20.0)

    p = sub.add_parser("render", help="Render a beat-synced edit through the v2 core")
    p.add_argument("--clips", type=Path, required=True)
    p.add_argument("--audio", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workdir", type=Path, default=None)
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--preset", default="phonk", choices=["phonk", "clean", "cinematic"])
    p.add_argument("--max-duration", type=float, default=None)
    p.add_argument("--min-cut", type=float, default=None, help="override preset pacing")
    p.add_argument("--max-cut", type=float, default=None, help="override preset pacing")
    p.add_argument("--color-preset", "--color", dest="color_preset", default="neutral")
    p.add_argument("--lut", default=None)
    p.add_argument("--subtitles", default=None)
    p.add_argument("--overlay", default=None)
    p.add_argument("--plan", default=None)
    p.add_argument("--auto-sfx", action="store_true")
    p.add_argument("--transition", default=None, help="real xfade name, e.g. fade")

    p = sub.add_parser("inspect", help="QA inspect rendered video")
    p.add_argument("video", type=Path)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--md", type=Path, default=None)
    p.add_argument("--expect-aspect", default=None)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--visual-qa", action="store_true")
    p.add_argument("--qa-sheet", type=Path, default=None)

    p = sub.add_parser("sfx", help="Generate procedural SFX (sub_drop/glitch_zap/ui_pop/pop/click/tick/ding)")
    p.add_argument("kind", nargs="?", choices=["sub_drop", "glitch_zap", "ui_pop", "pop", "click", "tick", "ding"])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--cues-json", type=Path, default=None)
    p.add_argument("--total-duration", type=float, default=None)

    p = sub.add_parser("stems", help="Separate audio stems with Demucs (vocals/drums/bass/other)")
    p.add_argument("audio", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", default="htdemucs")
    p.add_argument("--device", default="cpu")
    p.add_argument("--two-stems", default=None)

    p = sub.add_parser("jumpcut", help="Auto-remove dead air/silence from talking-head footage")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--noise-db", type=float, default=-30.0)
    p.add_argument("--min-silence", type=float, default=0.35)
    p.add_argument("--pad-ms", type=int, default=120)

    p = sub.add_parser("vlog", help="Assemble A-roll + B-roll cutaways (vlog/explainer)")
    p.add_argument("--aroll", type=Path, required=True)
    p.add_argument("--broll", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--broll-every", type=float, default=8.0)
    p.add_argument("--broll-dur", type=float, default=3.0)

    p = sub.add_parser("longform", help="Long-form renderer: timeline -> one encode -> chapters")
    p.add_argument("--segments-json", type=Path, required=True)
    p.add_argument("--audio", type=Path, default=None, help="pre-mixed master audio (mutes clip audio)")
    p.add_argument("--music", type=Path, default=None, help="music bed, ducked under speech")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workdir", type=Path, default=None)
    p.add_argument("--aspect", default="16:9", choices=["9:16", "16:9", "1:1"])
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--resolution", default="1920x1080")
    p.add_argument("--batch-size", type=int, default=24)
    p.add_argument("--max-source-minutes", type=float, default=None)
    p.add_argument("--transition", default=None, help="real xfade name at section changes")
    p.add_argument("--jl", default="none", choices=["none", "auto"], help="J/L audio cuts")
    p.add_argument("--punch-every", type=int, default=0)
    p.add_argument("--captions", type=Path, default=None)
    p.add_argument("--captions-json", type=Path, default=None)
    p.add_argument("--caption-style", default="clean_outline", help="caption preset name")
    p.add_argument("--intro-title", default=None)
    p.add_argument("--intro-subtitle", default="")
    p.add_argument("--outro-title", default=None)
    p.add_argument("--outro-subtitle", default="")
    p.add_argument("--lufs", type=float, default=-14.0)

    p = sub.add_parser("render-timeline", help="Render a validated timeline v2 JSON")
    p.add_argument("--timeline", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workdir", type=Path, default=None)
    p.add_argument("--preset", default="veryfast")
    p.add_argument("--crf", type=int, default=20)
    p.add_argument("--batch-size", type=int, default=24)
    p.add_argument("--color-preset", default="neutral")
    p.add_argument("--caption-style", default=None, help="caption preset (overrides timeline)")
    p.add_argument("--lut", default=None)
    p.add_argument("--no-clean", action="store_true")

    p = sub.add_parser("index", help="Index video into Video DOM (video_dom.json)")
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--thumbs-dir", type=Path, default=None)

    p = sub.add_parser("query", help="Query a video_dom.json")
    p.add_argument("dom", type=Path)
    p.add_argument("--type", default=None)
    p.add_argument("--keyword", default=None)
    p.add_argument("--min-motion", type=float, default=None)
    p.add_argument("--min-energy", type=float, default=None)
    p.add_argument("--t-start", type=float, default=None)
    p.add_argument("--t-end", type=float, default=None)
    p.add_argument("--limit", type=int, default=50)

    p = sub.add_parser("peek", help="Fast-seek frame peek (single or start/peak/end strip)")
    p.add_argument("source", type=Path)
    p.add_argument("--ts", type=float, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mode", choices=["single","strip"], default="single")
    p.add_argument("--peak-ts", type=float, default=None)

    p = sub.add_parser("blur", help="Apply timestamped privacy blur/pixelate regions")
    p.add_argument("video", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--blur", action="append", default=[], help="start=..,end=..,x=..,y=..,w=..,h=..,style=gaussian|pixelate")

    p = sub.add_parser("scan-sensitive", help="Scan video for sensitive speech/visual leaks")
    p.add_argument("video", type=Path)
    p.add_argument("--out", type=Path, default=None)

    p = sub.add_parser("brief", help="Parse plain-language edit brief / show interactive option menu")
    p.add_argument("text", nargs="*", help="brief in plain English/Urdu (omit to show menu)")
    p.add_argument("--menu", action="store_true", help="print numbered option menu")
    p.add_argument("--json", type=Path, default=None, help="write resolved brief JSON")

    p = sub.add_parser("captions", help="List, preview or burn boxless caption styles")
    p.add_argument("--list", action="store_true", help="list the available caption presets")
    p.add_argument("--style", default="tiktok_pop", help="caption preset (e.g. tiktok_pop, active_pill)")
    p.add_argument("--text", default=None, help="caption text to preview/stylize (no media needed)")
    p.add_argument("--srt", type=Path, default=None, help="existing SRT to style")
    p.add_argument("--media", type=Path, default=None, help="clip to transcribe and burn captions onto")
    p.add_argument("--out", type=Path, default=None, help="output .ass, or .mp4 when burning --media")
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    p.add_argument("--duration", type=float, default=8.0, help="preview duration for --text")
    p.add_argument("--model", default="small", help="Whisper model for --media")

    p = sub.add_parser("qa", help="Audit a rendered video: overlaps, loudness, true peak, blank frames, A/V sync")
    p.add_argument("video", type=Path)
    p.add_argument("--strict", action="store_true", help="exit non-zero when any gate fails")
    p.add_argument("--ass", type=Path, default=None, help="subtitle file to check for overlapping cues")
    p.add_argument("--viral", action="store_true", help="viral gates: silent gaps <= 0.15s")
    p.add_argument("--json", type=Path, default=None, help="write the measured report as JSON")

    p = sub.add_parser("themes", help="List explainer themes and mascot styles")

    p = sub.add_parser("demo", help="Generate synthetic demo assets")
    p.add_argument("--out", type=Path, default=Path("demo_assets"))
    p.add_argument("--duration", type=float, default=20.0)

    p = sub.add_parser("explainer", help="Render an animated terminal explainer reel from JSON")
    p.add_argument("--config", type=Path, default=None)
    p.add_argument("--viral-mode", action="store_true",
                   help="retention-tuned Shorts/Reels mode (uses a built-in demo script without --config)")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workdir", type=Path, default=None)
    p.add_argument("--no-clean", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "doctor":
        from cutflow.doctor import main as _m
        sys.argv = ["doctor"] + (["--json", str(args.json)] if args.json else [])
        _m()
    elif args.cmd == "plan":
        from cutflow.plan_edit import create_edit_plan
        from cutflow.utils import dump_json
        plan = create_edit_plan(args.mode, args.aspect, args.audio, args.clips, args.script_text, args.voice, args.duration, args.preset, args.language, args.beats_json, args.curation_json)
        dump_json(args.out, plan)
        print(f"plan={plan['mode']} cuts={len(plan.get('timeline',[]))} aspect={plan['aspect']} -> {args.out}")
    elif args.cmd == "beats":
        from cutflow.analyze_beats import main as _m
        sys.argv = ["analyze_beats", str(args.audio), "--out", str(args.out)] + (["--workdir", str(args.workdir)] if args.workdir else []) + ["--min-gap", str(args.min_gap)]
        if args.drum_stem: sys.argv += ["--drum-stem", str(args.drum_stem)]
        if args.use_drum_stem: sys.argv += ["--use-drum-stem"]
        if args.demucs_model: sys.argv += ["--demucs-model", args.demucs_model]
        if args.demucs_device: sys.argv += ["--demucs-device", args.demucs_device]
        _m()
    elif args.cmd == "curate":
        from cutflow.curate_clips import main as _m
        sys.argv = ["curate_clips", str(args.input), "--out", str(args.out), "--target-count", str(args.target_count), "--dedup-hamming", str(args.dedup_hamming)]
        if args.contact_sheet: sys.argv += ["--contact-sheet", str(args.contact_sheet)]
        _m()
    elif args.cmd == "voice":
        from cutflow.voice_audio import main as _m
        sys.argv = ["voice_audio", "--out", str(args.out), "--voice", args.voice, "--rate", args.rate, "--pitch", args.pitch, "--bgm-volume", str(args.bgm_volume)]
        if args.text: sys.argv += ["--text", args.text]
        if args.text_file: sys.argv += ["--text-file", str(args.text_file)]
        if args.bgm: sys.argv += ["--bgm", str(args.bgm)]
        if args.no_duck: sys.argv += ["--no-duck"]
        _m()
    elif args.cmd == "subtitles":
        from cutflow.subtitles import main as _m
        sys.argv = ["subtitles", "--out", str(args.out), "--aspect", args.aspect, "--caption-style", args.style,
                    "--model", args.model, "--duration", str(args.duration)]
        if args.media: sys.argv += ["--media", str(args.media)]
        if args.srt: sys.argv += ["--srt", str(args.srt)]
        if args.text_file: sys.argv += ["--text-file", str(args.text_file)]
        if args.json_out: sys.argv += ["--json-out", str(args.json_out)]
        if args.language: sys.argv += ["--language", args.language]
        if args.whisper_prompt: sys.argv += ["--whisper-prompt", args.whisper_prompt]
        _m()
    elif args.cmd == "sfx":
        from cutflow.sfx_engine import main as _m
        sys.argv = ["sfx_engine", "--out", str(args.out)]
        if args.kind: sys.argv += [args.kind]
        if args.duration is not None: sys.argv += ["--duration", str(args.duration)]
        if args.cues_json: sys.argv += ["--cues-json", str(args.cues_json)]
        if args.total_duration is not None: sys.argv += ["--total-duration", str(args.total_duration)]
        _m()
    elif args.cmd == "stems":
        from cutflow.stems import main as _m
        sys.argv = ["stems", str(args.audio), "--out", str(args.out), "--model", args.model, "--device", args.device]
        if args.two_stems: sys.argv += ["--two-stems", args.two_stems]
        _m()
    elif args.cmd == "jumpcut":
        from cutflow.vlog_cut import trim_silence
        r = trim_silence(args.input, args.out, noise_db=args.noise_db, min_silence=args.min_silence, pad_ms=args.pad_ms)
        print(r)
    elif args.cmd == "vlog":
        from cutflow.vlog_cut import assemble_aroll_broll
        r = assemble_aroll_broll(args.aroll, args.broll, args.out, broll_every=args.broll_every, broll_dur=args.broll_dur)
        print(r)
    elif args.cmd == "longform":
        from cutflow.longform import main as _m
        sys.argv = ["longform", "--segments-json", str(args.segments_json), "--out", str(args.out),
                    "--aspect", args.aspect, "--fps", str(args.fps), "--resolution", args.resolution,
                    "--batch-size", str(args.batch_size), "--jl", args.jl,
                    "--punch-every", str(args.punch_every), "--lufs", str(args.lufs),
                    "--caption-style", args.caption_style]
        if args.audio: sys.argv += ["--audio", str(args.audio)]
        if args.music: sys.argv += ["--music", str(args.music)]
        if args.max_source_minutes: sys.argv += ["--max-source-minutes", str(args.max_source_minutes)]
        if args.workdir: sys.argv += ["--workdir", str(args.workdir)]
        if args.transition: sys.argv += ["--transition", args.transition]
        if args.captions: sys.argv += ["--captions", str(args.captions)]
        if args.captions_json: sys.argv += ["--captions-json", str(args.captions_json)]
        if args.intro_title: sys.argv += ["--intro-title", args.intro_title, "--intro-subtitle", args.intro_subtitle or ""]
        if args.outro_title:
            sys.argv += ["--outro-title", args.outro_title, "--outro-subtitle", args.outro_subtitle or ""]
        _m()
    elif args.cmd == "render-timeline":
        from cutflow.core.render import render as _render
        report = _render(args.timeline, args.out, workdir=args.workdir, preset=args.preset,
                         crf=args.crf, batch_size=args.batch_size,
                         color_preset=args.color_preset, lut=args.lut,
                         caption_style=args.caption_style, clean=not args.no_clean)
        print(f"rendered {report['segments']} segments in {report['encode_passes']} encode pass(es) -> {report['out']}")
    elif args.cmd == "render":
        from cutflow.render_edit import main as _m
        sys.argv = ["render_edit", "--clips", str(args.clips), "--audio", str(args.audio), "--out", str(args.out),
                    "--aspect", args.aspect, "--fps", str(args.fps), "--preset", args.preset,
                    "--color-preset", args.color_preset]
        if args.min_cut is not None: sys.argv += ["--min-cut", str(args.min_cut)]
        if args.max_cut is not None: sys.argv += ["--max-cut", str(args.max_cut)]
        if args.workdir: sys.argv += ["--workdir", str(args.workdir)]
        if args.max_duration is not None: sys.argv += ["--max-duration", str(args.max_duration)]
        if args.lut: sys.argv += ["--lut", args.lut]
        if args.subtitles: sys.argv += ["--subtitles", args.subtitles]
        if args.overlay: sys.argv += ["--overlay", args.overlay]
        if args.plan: sys.argv += ["--plan", args.plan]
        if args.auto_sfx: sys.argv += ["--auto-sfx"]
        if args.transition: sys.argv += ["--transition", args.transition]
        _m()
    elif args.cmd == "inspect":
        from cutflow.inspect_output import main as _m
        sys.argv = ["inspect_output", str(args.video)]
        if args.out: sys.argv += ["--out", str(args.out)]
        if args.md: sys.argv += ["--md", str(args.md)]
        if args.expect_aspect: sys.argv += ["--expect-aspect", args.expect_aspect]
        if args.strict: sys.argv += ["--strict"]
        if args.visual_qa: sys.argv += ["--visual-qa"]
        if args.qa_sheet: sys.argv += ["--qa-sheet", str(args.qa_sheet)]
        _m()
    elif args.cmd == "index":
        from cutflow.indexer import main as _m
        sys.argv = ["indexer", "index", str(args.source), "--out", str(args.out)]
        if args.thumbs_dir: sys.argv += ["--thumbs-dir", str(args.thumbs_dir)]
        _m()
    elif args.cmd == "query":
        from cutflow.indexer import main as _m
        sys.argv = ["indexer", "query", str(args.dom), "--limit", str(args.limit)]
        if args.type: sys.argv += ["--type", args.type]
        if args.keyword: sys.argv += ["--keyword", args.keyword]
        if args.min_motion is not None: sys.argv += ["--min-motion", str(args.min_motion)]
        if args.min_energy is not None: sys.argv += ["--min-energy", str(args.min_energy)]
        if args.t_start is not None: sys.argv += ["--t-start", str(args.t_start)]
        if args.t_end is not None: sys.argv += ["--t-end", str(args.t_end)]
        _m()
    elif args.cmd == "peek":
        from cutflow.indexer import main as _m
        sys.argv = ["indexer", "peek", str(args.source), "--ts", str(args.ts), "--out", str(args.out), "--mode", args.mode]
        if args.peak_ts is not None: sys.argv += ["--peak-ts", str(args.peak_ts)]
        _m()
    elif args.cmd == "blur":
        from cutflow.privacy_blur import main as _m
        sys.argv = ["privacy_blur", "blur", str(args.video), "--out", str(args.out)]
        for b in (args.blur or []):
            sys.argv += ["--blur", b]
        _m()
    elif args.cmd == "scan-sensitive":
        from cutflow.privacy_blur import main as _m
        sys.argv = ["privacy_blur", "scan", str(args.video)]
        if args.out: sys.argv += ["--out", str(args.out)]
        _m()
    elif args.cmd == "brief":
        from cutflow.core.brief import parse_user_brief, menu_text
        if args.menu or not args.text:
            print(menu_text())
        if args.text:
            b = parse_user_brief(" ".join(args.text))
            if args.json:
                from cutflow.utils import dump_json
                dump_json(args.json, b)
            print(__import__("json").dumps(b, indent=2, ensure_ascii=False))
    elif args.cmd == "captions":
        from cutflow.captions_cli import main as _m
        sys.argv = ["captions", "--style", args.style, "--aspect", args.aspect,
                    "--duration", str(args.duration), "--model", args.model]
        if args.list:
            sys.argv += ["--list"]
        if args.text:
            sys.argv += ["--text", args.text]
        if args.srt:
            sys.argv += ["--srt", str(args.srt)]
        if args.media:
            sys.argv += ["--media", str(args.media)]
        if args.out:
            sys.argv += ["--out", str(args.out)]
        _m()
    elif args.cmd == "qa":
        from cutflow.core.qa import audit_video
        rep = audit_video(args.video, ass_path=args.ass, viral=args.viral)
        ch = rep["checks"]

        def _v(x, suffix: str = "") -> str:
            return "n/a" if x is None else f"{x}{suffix}"

        print(f"QA {rep['video']}  ({rep['duration']}s, {rep['fps']} fps)")
        print(f"{'gate':<20}{'measured':<34}{'result'}")
        rows = [
            ("loudness", f"{_v(ch['loudness']['measured'], ' LUFS')} (target -14.0 +/-0.5)"),
            ("true peak", f"{_v(ch['true_peak']['measured'], ' dBTP')} (limit -1.5)"),
            ("subtitle overlaps", str(ch["subtitle_overlaps"]["measured"])),
            ("blank frames", str(ch["blank_frames"]["measured"])),
            ("A/V sync", f"{_v(ch['av_sync']['delta_ms'], ' ms')} (limit 100)"),
            ("silent gaps", f"{_v(ch['silence']['max_gap_s'], ' s')} (limit {ch['silence']['limit_s']})"),
        ]
        if args.viral:
            rows.append(("safe margins",
                         f"{ch['safe_margins']['frames_over_margin']} frames over ({ch['safe_margins']['margin_px']}px)"))
        gates = ["loudness", "true_peak", "subtitle_overlaps", "blank_frames", "av_sync", "silence"]
        if args.viral:
            gates.append("safe_margins")
        for (name, measured), gate in zip(rows, gates):
            print(f"{name:<20}{measured:<34}{'PASS' if ch[gate]['ok'] else 'FAIL'}")
        print("RESULT:", "PASS" if rep["ok"] else "FAIL")
        if args.json:
            from cutflow.utils import dump_json
            dump_json(args.json, rep)
        if args.strict and not rep["ok"]:
            raise SystemExit(1)
    elif args.cmd == "themes":
        from cutflow.explainer.reel import THEMES
        from cutflow.explainer.mascot import MASCOT_STYLES
        print("themes:", " ".join(THEMES))
        print("mascots:", " ".join(MASCOT_STYLES))
    elif args.cmd == "demo":
        from cutflow.generate_demo_assets import main as _m
        sys.argv = ["generate_demo_assets", "--out", str(args.out), "--duration", str(args.duration)]
        _m()
    elif args.cmd == "explainer":
        from cutflow.explainer.reel import main as _m
        sys.argv = ["explainer", "--out", str(args.out)]
        if args.config:
            sys.argv += ["--config", str(args.config)]
        if args.viral_mode:
            sys.argv += ["--viral-mode"]
        if args.workdir:
            sys.argv += ["--workdir", str(args.workdir)]
        if args.no_clean:
            sys.argv += ["--no-clean"]
        _m()


if __name__ == "__main__":
    main()



