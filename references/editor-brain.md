# Editor Brain (Director Logic)

## 4-Act Pacing Curve
- **Hook (0Ã¢â‚¬â€œ1.5s):** highest-motion/hero shot, immediate punch (flash/zoom/rgb split), optional `sub_drop`.
- **Build-Up:** accelerating cadence, alternate wide/close, rising energy; whoosh on motion cuts.
- **Pre-Drop Breath:** brief hold or slow-mo (0.4Ã¢â‚¬â€œ1.2s), tension riser; reduce cuts, let viewer anticipate.
- **Climax Drop:** beat-locked rapid cuts, strongest motion shots, heavy FX (`flash_white`, `rgb_glitch`, `zoom_crash_in`), `sub_drop`/`whoosh` SFX.
- **Outro:** clean resolve, slower cadence, `dissolve`/`ken_burns`, logo/callout.

## Shot Contrast Rule
- Alternate **wide/establishing** with **tight close-up/detail**.
- Match motion direction across cuts (left-to-right momentum continuity; avoid random reversals).
- Never place two similar-angle, similar-brightness shots back-to-back.
- Use `energy` tags from curation: `calm` for breath/outro, `high_action` for hook/drop.

## Director's Cut JSON
`plan_edit.py` outputs `timeline[]` rows with: `t,dur,act,shot_role,clip_path,energy,speed_ramp,transition_in,vfx_stack,sfx_cue`.
Agent may edit this JSON (reorder clips, change ramps/VFX/SFX) then pass to:
```bash
python -m cutflow.cli render --clips clips/ --audio track.mp3 --out out.mp4 --plan work/plan.json --auto-sfx
```

## Speed ramps
- `slow_mo` (1.35x pts) for breath/impact
- `ramp_in` (fast then snap) for drop entries
- `ramp_out` (snap then settle) for hook
- `ken_burns` for outro/stills


