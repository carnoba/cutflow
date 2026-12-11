---
name: cutflow
description: "Manual invocation only â€” load ONLY when the user explicitly runs /cutflow or asks to load cutflow. All-in-one video studio: vlogs, talking-heads, explainers, Shorts/Reels, AMVs/montages."
disable-model-invocation: true
metadata:
  opencode/autoinvoke: false
---

# AMV Studio Team â€” Studio Director

All-in-one autonomous video editing studio (vlogs, explainers/SaaS, Shorts/Reels/TikTok, AMVs/action montages). Measure, render, verify.

## Safety / engine
- Explicit invocation only. Never overwrite user media; write only to user-named job/output dirs. No copyrighted assets in repo.
- Canonical: **Python + FFmpeg/ffprobe + NumPy** (`PATH` discovery). Optional: `edge-tts`, `faster-whisper`, `Pillow`, `demucs`, `mediapipe/rembg`.
- **If MCP tools are available, use MCP tools; otherwise run `cutflow` / `python -m cutflow.cli` commands.** QA retry loop: max 2 fix attempts, then report failing gate. If no vision for contact sheet, use JSON/text curation summary.

## Unified interface
- CLI: `python -m cutflow.cli <doctor|plan|beats|curate|voice|subtitles|sfx|stems|jumpcut|vlog|longform|render|inspect|demo>`
- MCP: `check_studio_environment`, `create_edit_plan`, `analyze_beat_grid`, `curate_and_dedupe_clips`, `generate_voiceover`, `generate_kinetic_subtitles`, `generate_procedural_sfx`, `separate_audio_stems`, `render_beat_synced_edit`, `inspect_output_video`

## Workflow by genre
- **Vlog/Talking-head:** `jumpcut` (silencedetect trim, keep pad) -> A-roll+B-roll cutaways -> `longform` chunked render (15-45min safe) + `chapters.txt` -> inspect `--visual-qa`.
- **Explainer/SaaS:** voiceover -> kinetic `.ass` (Hormozi/karaoke/clean) -> render with lower-thirds/callouts -> inspect.
- **Shorts/Reels/TikTok:** 9:16 face-aware smart crop (vision optional) + vertical bg blur + Hormozi captions + hook.
- **AMV/Action (AMV = Anime Music Video):** beats (optional Demucs drum stem) -> curate + contact sheet -> Director's Cut plan -> render with speed ramps/3D LUT/VFX/auto-SFX.

## Editor's Eye (closed-loop QA)
- After render, run `inspect --visual-qa` to produce `qa_contact_sheet.png` (key frames across cuts/sub timestamps).
- Agent MUST inspect it for text legibility, face framing, transitions. If text overlaps face or frames clipped: adjust crop/sub position and re-render (max 2 retries).

## Core guards
- Rotation/aspect normalized (crop/pad, no stretch). Perceptual dedup with reject reasons.
- Beat sync via low-band onset envelope + local-peak snap. Jump-cuts keep speech padding. Long-form uses chunked normalize+concat+mux; auto-exports YouTube chapters.
- Unknown VFX/transition/layout names raise errors (no silent ignore).
- Doctor probes ffmpeg/ffprobe + filter capabilities + optional deps.

## References (load only when needed)
- `references/editor-brain.md` (pacing/shot contrast) Â· `references/vfx-library.md` (VFX/SFX/LUT) Â· `references/presets.md` Â· `references/overlays.md` Â· `references/mcp.md`

## 10s demo
```bash
python -m cutflow.cli demo --out demo_assets
python -m cutflow.cli render --clips demo_assets/clips --audio demo_assets/demo_beat.wav --out demo_assets/demo.mp4 --aspect 16:9 --preset phonk --color-preset phonk_dark --auto-sfx
python -m cutflow.cli inspect demo_assets/demo.mp4 --expect-aspect 16:9 --visual-qa
```



