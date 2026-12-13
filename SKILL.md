---
name: cutflow
description: "Manual invocation only - load ONLY when the user explicitly runs /cutflow or asks to load cutflow. All-in-one video studio: vlogs, talking-heads, explainers, Shorts/Reels, AMVs/montages. Uses Video DOM for any raw footage."
disable-model-invocation: true
metadata:
  opencode/autoinvoke: false
---

# Cutflow - Studio Director

All-in-one autonomous video editing studio (vlogs, explainers/SaaS, Shorts/Reels/TikTok, AMVs/action montages). Measure, render, verify. v2 renders every path through one validated timeline and one encode core.

## Mandatory loop (ANY raw footage: 5s to 5h)
1. `index` raw media -> `video_dom.json` (bounded RAM, includes `sensitive_flags[]`). 2. `query` DOM nodes (type/keyword/motion/energy/time). 3. `peek` only shortlisted frames (fast-seek strip + safe-zone grid). 4. `plan` & `render` / `longform` / `render-timeline`. 5. `inspect --visual-qa` (+ fix max 2).

## Pre-Edit Client Discovery Gate (when user gives footage but not full instructions)
- First run `index` silently, then act like a hired human editor and ask a crisp checklist (user may reply "you decide"):
  1. **Target runtime & format:** state raw duration (e.g. "45 min raw") and ask final length (2-min highlight / 12-min YouTube / 30s 9:16 Reel).
  2. **Keep vs cut:** list main detected scenes/topics; ask what MUST stay, what to cut (boring/retakes/walking), keep voice untouched?
  3. **Style:** transitions (clean cuts/dissolve/whip), intro/outro, captions on/off, color mood.
  4. **Privacy/secret alert:** if `sensitive_flags[]` found screen/card/ID/address/spoken secret, list timestamps and ask "blur these? anything else?" before render.

## Safety / engine
- Explicit invocation only. Never overwrite user media; write only to user-named job/output dirs. No copyrighted assets in repo.
- Canonical: **Python + FFmpeg/ffprobe + NumPy**. Optional: `edge-tts`, `faster-whisper`, `Pillow`, `demucs`, `opencv-python-headless` (face-box reframe; center crop without it). Rendering, Whisper transcription and QA run locally; `edge-tts` narration is Microsoft's online TTS (pre-recorded local audio works offline).
- **If MCP tools are available, use MCP tools; otherwise run `cutflow` / `python -m cutflow.cli` commands.** QA retry max 2; if no vision, use JSON/text DOM summary.

## Unified interface
- CLI: `python -m cutflow.cli <doctor|index|query|peek|plan|brief|beats|curate|voice|subtitles|captions|sfx|stems|jumpcut|vlog|longform|render|render-timeline|explainer|qa|inspect|demo>`
- MCP: `check_studio_environment`, `index_video_dom`, `query_video_dom`, `peek_frame`, `create_edit_plan`, `analyze_beat_grid`, `curate_and_dedupe_clips`, `generate_voiceover`, `generate_kinetic_subtitles`, `generate_procedural_sfx`, `separate_audio_stems`, `render_beat_synced_edit`, `render_timeline`, `render_longform`, `inspect_output_video`

## Plain-language control
- Parse a brief: `python -m cutflow.cli brief "clean text without black box, warm cinematic, tight cuts, keep voice untouched"`
- Examples map to timeline: "split screen top card", "PiP corner mode", "add sweeping checklist card", "active pill captions", "UI pop sound effects".
- Show options menu: `python -m cutflow.cli brief --menu`

## Workflow by genre
- **Short/AMV/Action (5s+):** index (fine 100ms peaks) -> query impact_shot/highlight -> peek strip -> plan (lock cuts to beat grid) -> render (punch-ins/LUT/SFX).
- **Vlog/Talking-head (long):** index (scdet/silence/energy/VAD) -> query dead_air/dialogue/highlight -> jumpcut/longform single-pass batches + `chapters.txt` -> inspect `--visual-qa`.
- **Explainer/SaaS:** voiceover -> libass `.ass` -> render/lower-thirds -> inspect. **Shorts/Reels:** 9:16 face-box crop + captions (default `clean_outline`, no black box).
- **Caption styles (pick by name):** `clean_outline` (default), `minimal_shadow`, `tiktok_pop`, `hormozi_bold`, `karaoke_glow`, `cinematic_serif`, `soft_pill`, `boxed_classic`, `active_pill`. Use `--whisper-prompt "Name, Name"` to spell proper nouns correctly.
- **Layouts (timeline.json per-segment `layout`):** `fullscreen` (default), `split_top_card` (top UI/screen card + speaker bottom), `pip_bottom_left` (full B-roll/screen + speaker PiP).
- **Motion cards (true-alpha qtrle overlays):** `checklist_card`, `progress_bar`, `counter_pop`, `floating_pill`, `cta_overlay`. UI SFX (`pop/click/tick/whoosh/ding`) can be timed in `sfx` cues.
- **Explainer presets:** `cutflow themes` lists 5 themes (`keynote_light`, `emerald_gold`, `obsidian_indigo`, `sunset_graphite`, `monochrome_pro`) and 4 mascots (`director_bot`, `cyber_orb`, `pixel_fox`, `keycap_classic`). Reproducible demo: `examples/cutflow_demo_reel/`.

## Core guards
- Bounded RAM/indexing (<~250MB target), hybrid pre-input fast seek. Picture is encoded once per batch and stream-copied; audio is assembled separately and muxed with `-c:v copy`.
- Rotation/aspect normalized; perceptual dedup; beat sync via onset envelope+snap; J/L cuts keep speech padding.
- Captions are libass; overlay alpha is `qtrle`/`argb` + `overlay` (never colorkey). Unknown transition/color names raise errors (no silent ignore).
- Audio masters to -14 LUFS with a limiter; render fails loudly on A/V duration mismatch.

## References (load only when needed)
- `references/editor-brain.md` · `references/vfx-library.md` · `references/presets.md` · `references/overlays.md` · `references/mcp.md`

## 10s demo
```bash
python -m cutflow.cli demo --out demo_assets
python -m cutflow.cli render --clips demo_assets/clips --audio demo_assets/demo_beat.wav --out demo_assets/demo.mp4 --aspect 16:9 --preset phonk --color-preset phonk_dark --auto-sfx
python -m cutflow.cli inspect demo_assets/demo.mp4 --expect-aspect 16:9 --visual-qa
```
