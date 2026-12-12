# Preset Recipes (v2)

All renders go through one timeline and one encode pass. The adapters
(`render`, `longform`, `render-timeline`) only build that timeline.

## A) Beat-synced action / phonk / AMV
```bash
python -m cutflow.cli beats track.mp3 --out work/beats.json
python -m cutflow.cli curate clips/ --out work/curation.json --target-count 24
python -m cutflow.cli plan --mode beat_sync --aspect 9:16 --beats-json work/beats.json --curation-json work/curation.json --out work/plan.json
python -m cutflow.cli render --clips clips/ --audio track.mp3 --out out.mp4 \
  --aspect 9:16 --preset phonk --color-preset phonk_dark --fps 30 --min-cut 0.2 --max-cut 0.9 --plan work/plan.json
python -m cutflow.cli inspect out.mp4 --expect-aspect 9:16
```
Pacing: hard cuts, held 108% punch-ins on climax rows, optional `--auto-sfx`.
No shake, no fake transition names.

## B) Multilingual talking/product demo (voice + libass + BGM ducking)
```bash
python -m cutflow.cli plan --mode voice_explainer --aspect 9:16 --script-text "script.txt" --out work/plan.json
python -m cutflow.cli voice --text-file script.txt --voice en-US-AriaNeural --bgm music.mp3 --out work/vo_mix.m4a
python -m cutflow.cli subtitles --media work/vo_mix.m4a --style pop --aspect 9:16 --out work/subs.ass
python -m cutflow.cli render --clips broll/ --audio work/vo_mix.m4a --out demo.mp4 \
  --aspect 9:16 --preset clean --color-preset saas_crisp --subtitles work/subs.ass
```
Voices (edge-tts): `en-US-AriaNeural`, `ur-PK-AsadNeural`, `hi-IN-MadhurNeural`, `ar-SA-HamedNeural`, `es-MX-JorgeNeural`, `fr-FR-HenriNeural`.

## C) Long-form vlog (J/L cuts, one encode per batch, chapters)
```bash
python -m cutflow.cli longform --segments-json work/segments.json --out out/vlog.mp4 \
  --aspect 16:9 --resolution 1920x1080 --fps 30 --jl auto --punch-every 0 \
  --captions-json work/transcript.json --lufs -14
```

## D) Clean aesthetic / vlog
`--preset clean --color-preset saas_crisp --min-cut 0.8 --max-cut 2.5`.

## E) Car / cinematic
`--preset cinematic --color-preset cinema_moody --min-cut 0.35 --max-cut 1.4`.

## F) Gaming montage
`--aspect 16:9 --preset phonk --fps 60 --min-cut 0.25 --max-cut 1.0`.

## Color presets
`phonk_dark`, `anime_vivid`, `anime_halation`, `teal_orange`, `cyberpunk_neon`,
`kodak_warm`, `bleach_bypass`, `noir_contrast`, `vhs_90s`, `saas_crisp`,
`moody_forest`, `golden_hour`, `neutral`; custom `--lut path/to/look.cube`.

## Subtitle styles (.ass, rendered by libass)
- `pop` / `hormozi` - word-pop highlight, 9:16 safe margins
- `clean` - minimal lower-third

## Safety
Rotation metadata normalized; crop to the final aspect (no stretch); dedup
before render; QA before delivery. Use only media you own.
