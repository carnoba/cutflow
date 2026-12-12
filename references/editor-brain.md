# Editor Brain (Director Logic)

## 4-Act Pacing Curve
- **Hook (0-1.5s):** highest-motion/hero shot, immediate punch (held zoom, sub_drop).
- **Build-Up:** accelerating cadence, alternate wide/close; whoosh on motion cuts.
- **Pre-Drop Breath:** brief hold (0.4-1.2s), fewer cuts, tension riser.
- **Climax Drop:** beat-locked rapid cuts, strongest motion shots, punch-ins, sub_drop/whoosh.
- **Outro:** slower cadence, dissolve at the section boundary, logo/callout.

## Shot Contrast Rule
- Alternate **wide/establishing** with **tight close-up/detail**.
- Match motion direction across cuts; avoid random reversals.
- Never place two similar-angle, similar-brightness shots back-to-back.
- Use `energy` tags from curation: `calm` for breath/outro, `high_action` for hook/drop.

## Director's Cut JSON (timeline v2 rows)
`plan_edit.py` emits rows with:
`t, dur, act, shot_role, clip_path, src_in, punch, transition_in, jl`.

Agents may edit the JSON (reorder clips, change `src_in`, set a real xfade name,
raise/lower `punch`) and render it:
```bash
python -m cutflow.cli render --clips clips/ --audio track.mp3 --out out.mp4 --plan work/plan.json --auto-sfx
```
Or bypass the adapter and render the timeline directly:
```bash
python -m cutflow.cli render-timeline --timeline work/timeline.json --out out.mp4
```

## Removed in v2
`speed_ramp`, `vfx_stack`, and `sfx_cue` plan fields were never implemented;
they are no longer emitted. Pacing comes from cut duration, held punch-ins, and
real transitions at act boundaries.
