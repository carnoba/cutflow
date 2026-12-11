<div align="center">

# 🎬 amv-studio-team

**Your AI agent is now a full-stack video editor.**  
Beat-sync. Cut. Grade. Stem-split. Caption. Render. — locally, for free.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-required-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![MCP Ready](https://img.shields.io/badge/MCP-ready-0A7A5B)](mcp_server.py)
[![Zero Paid APIs](https://img.shields.io/badge/Zero%20Paid%20APIs-100%25%20local-black)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

AI agents can now direct, cut, beat-sync, separate audio stems, synthesize SFX, grade with 3D LUTs, and render kinetic multilingual captions locally for free.  
No CapCut. No Premiere. No After Effects. No paid APIs.

## Visual Demo Showcase

> Drop your 10s render at `assets/demo-preview.gif` (placeholder path).  
> Generate a demo clip in one command:
```bash
python -m amv_studio.cli demo --out demo_assets && python -m amv_studio.cli render --clips demo_assets/clips --audio demo_assets/demo_beat.wav --out demo_assets/demo.mp4 --aspect 9:16 --preset phonk --color-preset teal_orange --auto-sfx
```

`assets/demo-preview.gif` <!-- replace with your render -->

## 1-Command Plug-and-Play

### Agent Skill (OpenCode / Claude Code / Cursor)
```bash
npx skills add carnoba/amv-studio-team
```

### FastMCP Server
```bash
uvx --from git+https://github.com/carnoba/amv-studio-team video-studio-mcp
```

<details>
<summary><b>opencode.json</b></summary>

```json
{
  "mcp": {
    "amv-studio": {
      "type": "local",
      "command": ["uvx", "--from", "git+https://github.com/carnoba/amv-studio-team", "video-studio-mcp"],
      "enabled": true
    }
  }
}
```
</details>

<details>
<summary><b>claude_desktop_config.json</b></summary>

```json
{
  "mcpServers": {
    "amv-studio": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/carnoba/amv-studio-team", "video-studio-mcp"]
    }
  }
}
```
</details>

<details>
<summary><b>.cursor/mcp.json</b></summary>

```json
{
  "mcpServers": {
    "amv-studio": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/carnoba/amv-studio-team", "video-studio-mcp"]
    }
  }
}
```
</details>

### Optional extras
```bash
pip install "amv-studio[voice,audio,motion]"
# voice = edge-tts + faster-whisper | audio = demucs | motion = pillow (overlays)
```

## 8-Role Studio Architecture

| # | Role | What it does | Tool/CLI |
|---|---|---|---|
| 1 | Showrunner / Planner | 4-act pacing curve, per-cut Director's Cut JSON | `create_edit_plan` / `cli plan` |
| 2 | Audio & Beat Architect | Low-band onset grid, BPM snap, optional Demucs drum-stem lock | `analyze_beat_grid` / `cli beats` |
| 3 | Stem Engineer | Demucs vocal/drum/bass/other separation (local) | `separate_audio_stems` / `cli stems` |
| 4 | Clip Curator & Deduper | Motion/sharpness/brightness score + dHash dedup + contact sheet | `curate_and_dedupe_clips` / `cli curate` |
| 5 | Voice & Caption | edge-tts multilingual VO + BGM ducking; whisper/SRT kinetic `.ass` | `generate_voiceover` / `generate_kinetic_subtitles` |
| 6 | VFX / Color / Motion | 25+ transitions/filters/ramps/layouts, 13 3D LUT presets, overlays | `cli render --vfx --transition --layout --color-preset` |
| 7 | SFX Designer | Procedural whoosh/sub_drop/riser/glitch_zap/ui_pop (zero samples) | `generate_procedural_sfx` / `cli sfx` |
| 8 | QA Inspector | ffprobe + black/freeze/silence/scene/audio/aspect verdict | `inspect_output_video` / `cli inspect` |

```mermaid
flowchart LR
  A[Showrunner Plan] --> B[Beat Architect]
  A --> C[Stem Engineer / Demucs]
  C --> B
  B --> D[Curator + Contact Sheet]
  D --> E[Render Engine\nVFX + LUT + SFX + Subs]
  C --> F[Voice/Caption]
  F --> E
  E --> G[QA Inspector]
  G -->|PASS| H[Ship MP4 + Report]
  G -->|fix smallest cause| E
```

## Copy-Paste Recipes

### A) AMV / Phonk Beat-Sync Edit
```bash
python -m amv_studio.cli doctor
python -m amv_studio.cli beats track.mp3 --out work/beats.json
python -m amv_studio.cli curate clips/ --out work/curation.json --contact-sheet work/sheet.png
python -m amv_studio.cli plan --mode beat_sync --aspect 9:16 --beats-json work/beats.json --curation-json work/curation.json --out work/plan.json
python -m amv_studio.cli render --clips clips/ --audio track.mp3 --out out/amv.mp4 --plan work/plan.json --auto-sfx --color-preset teal_orange --vfx halation_glow --transition rgb_glitch --aspect 9:16
python -m amv_studio.cli inspect out/amv.mp4 --expect-aspect 9:16 --strict
```

### B) Demucs Stem Remix + 3D LUT
```bash
python -m amv_studio.cli stems track.mp3 --out work/stems --model htdemucs --two-stems drums
python -m amv_studio.cli beats track.mp3 --drum-stem work/stems/htdemucs/track/drums.wav --out work/beats.json
python -m amv_studio.color_grade --preset cyberpunk_neon --generate-cube work/cyberpunk_neon.cube
python -m amv_studio.cli render --clips clips/ --audio track.mp3 --out out/remix.mp4 --lut work/cyberpunk_neon.cube --aspect 16:9 --preset cinematic
```

### C) Multilingual Reels/SaaS Demo (Kinetic Captions + Procedural SFX)
```bash
python -m amv_studio.cli voice --text-file script.txt --voice en-US-AriaNeural --bgm music.mp3 --out work/vo_mix.m4a
python -m amv_studio.cli subtitles --media work/vo_mix.m4a --style hormozi --aspect 9:16 --out work/subs.ass
python -m amv_studio.cli sfx ui_pop --out work/ui_pop.wav
python -m amv_studio.cli render --clips broll/ --audio work/vo_mix.m4a --out out/demo.mp4 --aspect 9:16 --preset clean --color-preset saas_crisp --fit pad --subtitles work/subs.ass
python -m amv_studio.cli inspect out/demo.mp4 --expect-aspect 9:16
```

## What makes it real
- **Zero paid APIs** — FFmpeg + NumPy + optional local models (Demucs/Whisper/edge-tts).
- **Deterministic guards** — rotation/aspect normalization, perceptual dedup, beat-snap cuts, QA fail-loud.
- **Procedural library** — SFX synthesized (no samples), 3D LUTs generated (`.cube`), 25+ VFX presets.
- **Agent-native** — one Skill + one MCP server, same engine.

## Repo layout
```text
SKILL.md  mcp_server.py  pyproject.toml  requirements.txt
amv_studio/  cli doctor plan beats stems curate voice subtitles sfx vfx_engine motion_graphics color_grade render_edit inspect generate_demo_assets utils
references/ editor-brain presets vfx-library overlays mcp
.github/workflows/ci.yml
```

## Safety / legal
Use only media you own or are licensed to use. No copyrighted assets bundled. Demo generator makes synthetic royalty-free assets locally.

MIT — [LICENSE](LICENSE)


