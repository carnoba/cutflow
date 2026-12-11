# Preset Recipes (Edit / VFX / Color / Subtitles)

## A) Beat-synced action / phonk / AMV
```bash
python -m amv_studio.cli beats track.mp3 --out work/beats.json
python -m amv_studio.cli curate clips/ --out work/curation.json --target-count 24
python -m amv_studio.cli render --clips clips/ --audio track.mp3 --out out.mp4 \
  --aspect 9:16 --preset phonk --color-preset phonk_dark --fps 30 --min-cut 0.2 --max-cut 0.9 --fit crop
python -m amv_studio.cli inspect out.mp4 --expect-aspect 9:16
```
VFX: beat-energy zoom punch, white flash on strong hits, shake, optional `--stabilize deshake|vidstab`.

## B) Multilingual talking/product demo (voice + kinetic subs + BGM ducking)
```bash
python -m amv_studio.cli plan --mode voice_explainer --aspect 9:16 --script-text "script.txt" --out work/plan.json
python -m amv_studio.cli voice --text-file script.txt --voice en-US-AriaNeural --bgm music.mp3 --out work/vo_mix.m4a
python -m amv_studio.cli subtitles --media work/vo_mix.m4a --style hormozi --aspect 9:16 --out work/subs.ass
python -m amv_studio.cli render --clips broll/ --audio work/vo_mix.m4a --out demo.mp4 \
  --aspect 9:16 --preset clean --color-preset saas_crisp --fit pad --subtitles work/subs.ass
```
Voices (edge-tts): `en-US-AriaNeural`, `ur-PK-AsadNeural`, `hi-IN-MadhurNeural`, `ar-SA-HamedNeural`, `es-MX-JorgeNeural`, `fr-FR-HenriNeural`.

## C) Car edit
`--preset cinematic --color-preset cinema_moody --stabilize vidstab --min-cut 0.35 --max-cut 1.4` (crop, 9:16/16:9).

## D) Gaming montage
`--aspect 16:9 --preset phonk --fps 60 --min-cut 0.25 --max-cut 1.0` (no stabilize).

## E) Clean aesthetic / vlog
`--preset clean --color-preset saas_crisp --stabilize deshake --fit pad --min-cut 0.8 --max-cut 2.5`.

## VFX / filter recipes (FFmpeg)
- **Flash burst:** `drawbox=...:color=white@0.35:t=fill:enable='lt(n,2)'`
- **Zoom punch:** `zoompan` z-expression ramp over first third, settle to 1.0
- **Shake:** `zoompan` x/y sine offsets (small px, beat-scaled)
- **RGB split:** `rgbashift=rh=4:bh=-4:gv=0:enable='lt(n,3)'`
- **Motion blur:** `tblend=all_mode=average` (short enable window)
- **Bg blur for vertical fit:** split -> blurred scaled bg + sharp fg overlay (no stretch)
- **Transitions:** `xfade=transition=fade|wipeleft|zoomin:duration=0.25:offset=...`
- **Vignette/grain:** `vignette=PI/5`, `noise=alls=8:allf=t+u`

## Color presets
- `phonk_dark` (contrast/S-curve/sat pop), `anime_vivid`, `saas_crisp`, `cinema_moody`, `neutral`
- Custom: `--lut path/to/look.cube`

## Subtitle styles (.ass)
- `hormozi` â€” big centered word-pop highlight (9:16 safe margins)
- `karaoke` â€” `\k` fill timing
- `clean` â€” minimal lower-third

## Safety
Rotation metadata normalized; aspect crop/pad only (no stretch); dedup before render; QA before delivery. Use only media you own.

