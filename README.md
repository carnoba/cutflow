
<div align="center">

<img src="assets/logo.svg" width="320" alt="cutflow logo" />

# 🎬 cutflow

**Your AI agent is now a full-stack video editor.**  
Vlogs. Explainers. Shorts. Montages. AMVs. — locally, for free.


[![M8ven Score](https://m8ven.ai/badge/mcp/carnoba-cutflow-87cs98?v=cda1ce103f490b21625bd873533a7dca)](https://m8ven.ai/mcp/carnoba-cutflow-87cs98?s=readme)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-required-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![MCP Ready](https://img.shields.io/badge/MCP-ready-0A7A5B)](mcp_server.py)
[![M8ven Score](https://m8ven.ai/badge/github/carnoba/cutflow.svg)](https://m8ven.ai/servers/carnoba/cutflow)
[![Zero Paid APIs](https://img.shields.io/badge/Zero%20Paid%20APIs-FFmpeg%20%2B%20Python-black)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>





https://github.com/user-attachments/assets/1d5138bc-579c-484d-afaa-9500e5813dad






An **all-in-one autonomous video editing studio** for AI agents. Direct, cut, beat-sync, separate stems, synthesize SFX, grade with 3D LUTs, and render kinetic multilingual captions — with FFmpeg + Python. One validated `timeline.json` feeds one render core; picture is encoded once. No CapCut. No Premiere. No paid APIs.

**What runs locally:** video rendering, compositing, Whisper transcription and QA run on your machine via FFmpeg/PIL. Optional narration in `cutflow explainer` uses `edge-tts` (Microsoft's online TTS service); local pre-recorded audio is fully supported offline.

## Universal Video-to-DOM (why agents read DOM, not raw MP4)
Raw video is a binary playback format. cutflow indexes it into `video_dom.json` (bounded RAM) so agents query structure, not pixels.

| | 5s Short / AMV / Reel | 5h Raw Vlog / Podcast (80GB) |
|---|---|---|
| Index | 100ms motion curve, `peak_impact_ts`, 3-frame micro-filmstrip | scdet cuts, silencedetect dead-air, 1Hz audio energy, chunked VAD speech |
| Agent reads | impact nodes + peak timestamps | dialogue/highlight/dead_air nodes + pacing |
| Agent peeks | start/peak/end strip with safe-zone grid | fast-seek keyframe peek at `03:42:10` in ms |
| RAM | < 250MB | < 250MB (streaming, no frame load) |
| Result | beat-locked cuts on real impacts | jump-cuts/chapters/B-roll plan without scrubbing |

```bash
python -m cutflow.cli index raw.mp4 --out work/video_dom.json
python -m cutflow.cli query work/video_dom.json --type impact_shot --min-motion 4
python -m cutflow.cli peek raw.mp4 --ts 12.4 --mode strip --out work/peek.jpg
```

## What it edits

| Genre | What the studio does |
|---|---|
| **YouTube Vlogs & Talking-Head** | Auto jump-cuts (silence/dead-air trim), A-roll/B-roll cutaways, chapter cards, BGM ducking |
| **Clean Explainers & SaaS Demos** | Neural voiceover, kinetic `.ass` captions, lower-thirds, callouts, crisp grade |
| **Shorts, Reels & TikToks** | Face-box 9:16 smart crop, Hormozi captions, fast hooks |
| **Action Montages & AMVs** | Demucs drum-stem beat lock, speed ramps, 3D LUTs, procedural 808/whoosh SFX |

## One timeline, one encode

Every path builds the same validated `timeline.json` (segments, source in-points,
real `xfade`, punch, J/L audio windows, captions, overlays, loudness target).
The core encodes picture once per memory batch, stream-copies the batches
together, assembles audio separately (numpy speech + ducked music + SFX), and
muxes with `-c:v copy`. Captions are libass; overlay alpha is `qtrle`/`argb`.

```bash
python -m cutflow.cli render-timeline --timeline work/timeline.json --out out/final.mp4
```

The render report records `encode_passes`, `transitions`, `punch_ins`,
`jl_windows`, and measured LUFS/true peak. A duration mismatch, missing audio
stream, or non-`argb` overlay fails loudly.

## Visual Demo Showcase
The flagship demo reel is built with the explainer engine; its full config lives in
[`examples/cutflow_demo_reel/`](examples/cutflow_demo_reel/) so you can reproduce it:

```bash
python -m cutflow.cli explainer --config examples/cutflow_demo_reel/demo_reel.json --out demo_reel.mp4
```

Explainer presets: five themes (`keynote_light`, `emerald_gold`, `obsidian_indigo`,
`sunset_graphite`, `monochrome_pro`) and four mascots (`director_bot`, `cyber_orb`,
`pixel_fox`, `keycap_classic`) - list them with `cutflow themes`.

Generate a synthetic demo in one command:
```bash
python -m cutflow.cli demo --out demo_assets && python -m cutflow.cli render --clips demo_assets/clips --audio demo_assets/demo_beat.wav --out demo_assets/demo.mp4 --aspect 9:16 --preset phonk --color-preset teal_orange --auto-sfx
```

## Captions & QA CLI

```bash
python -m cutflow.cli captions --list                          # 9 libass presets
python -m cutflow.cli captions --style tiktok_pop              # live style preview
python -m cutflow.cli captions --style tiktok_pop --text "hello world" --out work/captions.ass
python -m cutflow.cli captions --media clip.mp4 --style active_pill --out captioned.mp4
python -m cutflow.cli qa out/final.mp4 --strict                # overlaps, LUFS, dBTP, blank frames, A/V sync
```

## 1-Command Plug-and-Play

### Agent Skill (OpenCode / Claude Code / Cursor)
```bash
npx skills add carnoba/cutflow
```

### FastMCP Server
```bash
uvx --from git+https://github.com/carnoba/cutflow cutflow-mcp
```

<details><summary><b>opencode.json</b></summary>

```json
{"mcp":{"cutflow":{"type":"local","command":["uvx","--from","git+https://github.com/carnoba/cutflow","cutflow-mcp"],"enabled":true}}}
```
</details>

<details><summary><b>claude_desktop_config.json / .cursor/mcp.json</b></summary>

```json
{"mcpServers":{"cutflow":{"command":"uvx","args":["--from","git+https://github.com/carnoba/cutflow","cutflow-mcp"]}}}
```
</details>

### Optional extras
```bash
pip install -e ".[voice,audio,motion,vision]"
# voice=edge-tts+faster-whisper | audio=demucs | motion=pillow | vision=opencv (face-box reframe; center crop without it)
```

## 8-Role Studio Architecture

| # | Role | What it does | CLI/MCP |
|---|---|---|---|
| 1 | Showrunner | 4-act Director's Cut plan (beat/vlog/explainer) | `plan` / `create_edit_plan` |
| 2 | Beat/Audio | Onset grid + optional Demucs drum-stem lock | `beats` / `stems` |
| 3 | Curator | dHash dedup + motion score + contact sheet | `curate` |
| 4 | Voice/Caption | edge-tts VO + ducking; Whisper/SRT kinetic `.ass` | `voice` / `subtitles` |
| 5 | Finish/Color | Real `xfade` at act boundaries, held punch-ins, 3D LUTs | `render --transition --color-preset --lut` |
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
python -m cutflow.cli jumpcut --input aroll.mp4 --out work/aroll_cut.mp4
python -m cutflow.cli vlog --aroll work/aroll_cut.mp4 --broll broll/ --out out/vlog.mp4
python -m cutflow.cli inspect out/vlog.mp4 --visual-qa --out work/qa.json
```

### Explainer / SaaS Demo (voice + kinetic captions)
```bash
python -m cutflow.cli voice --text-file script.txt --voice en-US-AriaNeural --bgm music.mp3 --out work/vo.m4a
python -m cutflow.cli subtitles --media work/vo.m4a --style hormozi --aspect 9:16 --out work/subs.ass
python -m cutflow.cli render --clips broll/ --audio work/vo.m4a --subtitles work/subs.ass --out out/demo.mp4 --aspect 9:16 --color-preset saas_crisp
```

### Shorts/Reels/TikTok (9:16 + captions)
```bash
python -m cutflow.cli render --clips clips/ --audio track.mp3 --out out/short.mp4 --aspect 9:16 --preset phonk --color-preset teal_orange --auto-sfx
```

### AMV / Action Montage (Demucs + 3D LUT + SFX)
```bash
python -m cutflow.cli stems track.mp3 --out work/stems --model htdemucs --two-stems drums
python -m cutflow.cli beats track.mp3 --drum-stem work/stems/htdemucs/track/drums.wav --out work/beats.json
python -m cutflow.cli render --clips clips/ --audio track.mp3 --plan work/plan.json --auto-sfx --color-preset cyberpunk_neon --out out/amv.mp4
```

## Safety / legal
Use only media you own or are licensed to use. No copyrighted assets bundled. Demo generator makes synthetic royalty-free assets locally.

MIT — [LICENSE](LICENSE)



