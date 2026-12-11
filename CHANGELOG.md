# Changelog

## v1.0.0 — 2026-12-12

### Highlights
- **cutflow** — autonomous AI video editing studio + MCP server for YouTube vlogs, explainers, Shorts/Reels, and beat-synced montages.

### Added
- **Long-form chunked engine**: normalize segments (CFR/yuv420p/setsar/even dims) + concat assembly + finishing pass for 15–45 min vlogs/podcasts without OOM/cmd-length blowups.
- **YouTube chapters export**: auto `chapters.txt` (`00:00 Intro`, etc.) from plan sections/acts.
- **Vlog/talking-head tools**: silence/dead-air jump-cuts (FFmpeg silencedetect, padded) and A-roll + B-roll cutaway assembly.
- **Beat-sync & Demucs stems**: onset/BPM grid, optional Demucs drum-stem lock, vocal/drum/bass/other separation (optional).
- **Procedural SFX**: zero-sample whoosh/sub_drop/riser/glitch_zap/ui_pop + auto-mix cues.
- **3D LUTs & color**: 13 presets + procedural `.cube` LUT generator, FFmpeg grading pipeline.
- **Kinetic multilingual subtitles**: edge-tts VO + BGM ducking; Whisper/SRT/text → styled `.ass` (Hormozi/karaoke/clean).
- **VFX library**: 25+ transitions/filters/speed ramps/layouts wired into render/plan.
- **Editor's Eye visual QA**: QA contact sheet PNG from rendered video for agent review (legibility/framing/transitions).
- **Vision (optional)**: face-aware 9:16 smart crop (mediapipe) with graceful fallback.
- **MCP + Skill**: FastMCP server (`cutflow-mcp`) and agent skill (`cutflow`) with CLI parity.
- **CI**: GitHub Actions smoke tests (compile, pytest, demo render, VFX/SFX/subs pipeline).

### Safety
- Local-first, zero paid APIs required. No copyrighted media bundled. Media/temp outputs gitignored.
