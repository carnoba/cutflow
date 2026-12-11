<div align="center">

# 🎬 amv-studio-team

**Your AI agent is now a full-stack video editor.**  
Vlogs. Explainers. Shorts. Montages. AMVs. — locally, for free.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-required-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![MCP Ready](https://img.shields.io/badge/MCP-ready-0A7A5B)](mcp_server.py)
[![Zero Paid APIs](https://img.shields.io/badge/Zero%20Paid%20APIs-100%25%20local-black)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

An **all-in-one autonomous video editing studio** for AI agents. Direct, cut, beat-sync, separate stems, synthesize SFX, grade with 3D LUTs, and render kinetic multilingual captions — with FFmpeg + Python. No CapCut. No Premiere. No paid APIs.

> **What’s an AMV?** An *Anime Music Video* (AMV) is a fan-edited music-synced video. This repo fully supports AMVs **and** every other genre: vlogs, talking-heads, explainers, SaaS demos, Shorts/Reels/TikTok, gaming/action montages.

## What it edits

| Genre | What the studio does |
|---|---|
| **YouTube Vlogs & Talking-Head** | Auto jump-cuts (silence/dead-air trim), A-roll/B-roll cutaways, chapter cards, BGM ducking |
| **Clean Explainers & SaaS Demos** | Neural voiceover, kinetic `.ass` captions, lower-thirds, callouts, crisp grade |
| **Shorts, Reels & TikToks** | Face-aware 9:16 smart crop, Hormozi captions, vertical bg blur, fast hooks |
| **Action Montages & AMVs** | Demucs drum-stem beat lock, speed ramps, 3D LUTs, procedural 808/whoosh SFX |

## Visual Demo Showcase
> Drop your render at `assets/demo-preview.gif` (placeholder). Generate a demo in one command:
```bash
python -m amv_studio.cli demo --out demo_assets && python -m amv_studio.cli render --clips demo_assets/clips --audio demo_assets/demo_beat.wav --out demo_assets/demo.mp4 --aspect 9:16 --preset phonk --color-preset teal_orange --auto-sfx
```

## 1-Command Plug-and-Play

### Agent Skill (OpenCode / Claude Code / Cursor)
```bash
npx skills add carnoba/amv-studio-team
```

### FastMCP Server
```bash
uvx --from git+https://github.com/carnoba/amv-studio-team video-studio-mcp
```

<details><summary><b>opencode.json</b></summary>

```json
{"mcp":{"amv-studio":{"type":"local","command":["uvx","--from","git+https://github.com/carnoba/amv-studio-team","video-studio-mcp"],"enabled":true}}}
```
</details>

<details><summary><b>claude_desktop_config.json / .cursor/mcp.json</b></summary>

```json
{"mcpServers":{"amv-studio":{"command":"uvx","args":["--from","git+https://github.com/carnoba/amv-studio-team","video-studio-mcp"]}}}
```
</details>

### Optional extras
```bash
pip install -e ".[voice,audio,motion,vision]"
# voice=edge-tts+faster-whisper | audio=demucs | motion=pillow | vision=mediapipe/rembg (optional)
```

## 8-Role Studio Architecture

| # | Role | What it does | CLI/MCP |
|---|---|---|---|
| 1 | Showrunner | 4-act Director's Cut plan (beat/vlog/explainer) | `plan` / `create_edit_plan` |
| 2 | Beat/Audio | Onset grid + optional Demucs drum-stem lock | `beats` / `stems` |
| 3 | Curator | dHash dedup + motion score + contact sheet | `curate` |
| 4 | Voice/Caption | edge-tts VO + ducking; Whisper/SRT kinetic `.ass` | `voice` / `subtitles` |
| 5 | VFX/Color | 25+ transitions/filters/ramps/layouts, 3D LUTs | `render --vfx --transition --layout` |
| 6 | SFX | Procedural whoosh/sub_drop/riser/glitch_zap/ui_pop | `sfx` / `--auto-sfx` |
| 7 | Editor's Eye QA | ffprobe + black/freeze/silence + visual QA contact sheet | `inspect --visual-qa` |
| 8 | Delivery | Rendered MP4 + QA report | `render` |

```mermaid
flowchart LR
  A[Plan] --> B[Beats/Stems]
  A --> C[Curate/Contact Sheet]
  B --> D[Render\nVFX+LUT+SFX+Subs]
  C --> D
  D --> E[QA + Visual Sheet]
  E -->|PASS| F[Ship]
  E -->|fix (max 2)| D
```

## Recipes

### YouTube Vlog / Talking-Head (jump cuts + B-roll)
```bash
python -m amv_studio.cli jumpcut --input aroll.mp4 --out work/aroll_cut.mp4
python -m amv_studio.cli vlog --aroll work/aroll_cut.mp4 --broll broll/ --audio music.mp3 --out out/vlog.mp4 --aspect 16:9
python -m amv_studio.cli inspect out/vlog.mp4 --visual-qa --out work/qa.json
```

### Explainer / SaaS Demo (voice + kinetic captions)
```bash
python -m amv_studio.cli voice --text-file script.txt --voice en-US-AriaNeural --bgm music.mp3 --out work/vo.m4a
python -m amv_studio.cli subtitles --media work/vo.m4a --style hormozi --aspect 9:16 --out work/subs.ass
python -m amv_studio.cli render --clips broll/ --audio work/vo.m4a --subtitles work/subs.ass --out out/demo.mp4 --aspect 9:16 --fit pad --color-preset saas_crisp
```

### Shorts/Reels/TikTok (9:16 + captions)
```bash
python -m amv_studio.cli render --clips clips/ --audio track.mp3 --out out/short.mp4 --aspect 9:16 --preset phonk --color-preset teal_orange --auto-sfx
```

### AMV / Action Montage (Demucs + 3D LUT + SFX)
```bash
python -m amv_studio.cli stems track.mp3 --out work/stems --model htdemucs --two-stems drums
python -m amv_studio.cli beats track.mp3 --drum-stem work/stems/htdemucs/track/drums.wav --out work/beats.json
python -m amv_studio.cli render --clips clips/ --audio track.mp3 --plan work/plan.json --auto-sfx --color-preset cyberpunk_neon --vfx halation_glow --out out/amv.mp4
```

## Safety / legal
Use only media you own or are licensed to use. No copyrighted assets bundled. Demo generator makes synthetic royalty-free assets locally.

MIT — [LICENSE](LICENSE)
