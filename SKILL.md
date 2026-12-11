---
name: amv-studio-team
description: "Manual invocation only â€” load ONLY when the user explicitly runs /amv-studio-team or asks to load amv-studio-team. End-to-end video studio: beat-synced edits, talking-head/product reels, subtitles, voiceover, VFX, 3D LUTs, procedural SFX."
disable-model-invocation: true
metadata:
  opencode/autoinvoke: false
---

# AMV Studio Team â€” Studio Director

One skill + one MCP. Full post-production (CapCut/AE/DaVinci-style) over a local procedural engine. Measure, render, verify.

## Safety / engine
- Explicit invocation only. Never overwrite user media; write only to user-named job/output dirs. No copyrighted assets in repo.
- Canonical: **Python + FFmpeg/ffprobe + NumPy** (`PATH` discovery). Optional: `edge-tts`, `faster-whisper`, `Pillow`, `demucs`.
- **If MCP tools are available, use MCP tools; otherwise run `video-studio` CLI commands.** QA retry loop: max 2 fix attempts, then report failing gate. If no vision for contact sheet, use JSON/text curation summary.

## Unified interface
- CLI: `python -m amv_studio.cli <doctor|plan|beats|curate|voice|subtitles|sfx|stems|render|inspect|demo>`
- MCP: `check_studio_environment`, `create_edit_plan`, `analyze_beat_grid`, `curate_and_dedupe_clips`, `generate_voiceover`, `generate_kinetic_subtitles`, `generate_procedural_sfx`, `separate_audio_stems`, `render_beat_synced_edit`, `inspect_output_video`

## 6-role assembly line
| # | Role | Command | Output |
|---|---|---|---|
| 1 | Showrunner/Planner | `cli plan --mode beat_sync|voice_explainer|hybrid --beats-json ... --curation-json ... --out plan.json` | Director's Cut JSON (per-cut act/role/speed/VFX/SFX) |
| 2 | Beat Architect | `cli beats <audio> --out work/beats.json [--use-drum-stem]` | beat grid/cuts (optional Demucs drums) |
| 3 | Curator/Deduper | `cli curate <clips> --out work/curation.json --contact-sheet work/sheet.png` | scored deduped plan + storyboard sheet |
| 4 | Voice/Audio | `cli voice --text-file script.txt --voice en-US-AriaNeural --bgm music.mp3 --out work/vo.m4a` | VO + ducked mix |
| 5 | SFX/VFX/Color/Subs/Render | `cli sfx sub_drop --out work/drop.wav` ; `cli render ... --plan plan.json --auto-sfx --color-preset teal_orange --subtitles work/subs.ass` | styled mp4 |
| 6 | QA Inspector | `cli inspect out.mp4 --expect-aspect 9:16 --out work/inspect.json` | PASS/WARN/FAIL |

## Master Editor rules (load `references/editor-brain.md`)
- 4-act curve: **Hook** (1.5s punch) â†’ **Build** â†’ **Pre-Drop Breath** (hold/slow-mo+riser) â†’ **Climax Drop** (rapid beat cuts+FX+sub_drop) â†’ **Outro**.
- Shot contrast: alternate wide/close; match motion direction; never repeat similar angle/brightness.
- Agent may edit plan JSON, then render with `--plan`.

## Libraries (load only when needed)
- VFX/SFX/LUT: `references/vfx-library.md` (25+ VFX, 5 procedural SFX, 13 color presets + `.cube` LUT gen)
- Presets/recipes: `references/presets.md`
- Overlays/bridge: `references/overlays.md` | MCP: `references/mcp.md`

## Guards
- Doctor preflight. Rotation/aspect normalized (crop/pad, no stretch). Perceptual dedup with reject reasons.
- Beat sync via low-band onset envelope + local-peak snap. Auto-SFX cues from plan. QA fail-loud.

## 10s demo
```bash
python -m amv_studio.cli demo --out demo_assets
python -m amv_studio.cli render --clips demo_assets/clips --audio demo_assets/demo_beat.wav --out demo_assets/demo.mp4 --aspect 16:9 --preset phonk --color-preset phonk_dark --auto-sfx
python -m amv_studio.cli inspect demo_assets/demo.mp4 --expect-aspect 16:9
```

