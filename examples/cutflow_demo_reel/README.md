# cutflow demo reel (reproducible)

The config behind the flagship `cutflow` demo reel: **1080x1920, 60fps**, the
`keynote_light` theme, the `director_bot` mascot, real CLI commands, and a real
moving BEFORE/AFTER comparison.

Everything in this folder is self-contained: `demo_reel.json` only uses paths
relative to this directory.

## What you need

- Python 3.10+ and `ffmpeg` on `PATH`
- `pip install -e ".[voice,motion,vision]"` (edge-tts for narration, Pillow, OpenCV)
- Optional: two clips for the BEFORE/AFTER card

## 1. Narration + timing

```bash
python make_assets.py
```

It synthesizes the 6 narration beats with `en-US-AndrewMultilingualNeural`
(rate `+12%`, pitch `+8Hz`), trims dead air, writes `media/voice_meta.json`, and
re-times the scene starts in `demo_reel.json`.

`edge-tts` uses Microsoft's online TTS. For a fully offline run, drop
pre-recorded `media/voice_0.wav` ... `media/voice_5.wav` plus
`media/voice_meta.json` (same schema) and skip this step.

## 2. Optional: BEFORE/AFTER footage

Put two clips covering the same window at `media/before.mp4` and
`media/after.mp4` (portrait works best). Without them the comparison panels
render as neutral placeholders - the rest of the reel is unchanged.

## 3. Render

```bash
python -m cutflow.cli explainer --config demo_reel.json --out demo_reel.mp4
```

## Notes

- Swap the look or the character: `cutflow themes` lists the 5 themes and 4 mascots.
- The reel is entirely cutflow-generated: terminal stage, kinetic captions,
  true-alpha cards and the mascot are drawn by `cutflow.explainer`; the audio is
  narration + a procedural lo-fi bed + Foley, mastered to -14 LUFS.
