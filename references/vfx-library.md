# Transitions, Color, SFX (v2)

## Transitions: real `xfade` only
Default is a hard cut. A transition exists only where the timeline says so, and
only names from `cutflow/core/timeline.py::XFADE_TYPES` are accepted:

`fade`, `fadeblack`, `fadewhite`, `dissolve`, `wipeleft/right/up/down`,
`slideleft/right/up/down`, `circlecrop`, `rectcrop`, `circleopen/close`,
`vertopen/close`, `horzopen/close`, `radial`, `pixelize`, `diagtl/tr/bl/br`,
`hlslice`, `hrslice`, `vuslice`, `vdslice`, `smoothleft/right/up/down`,
`squeezeh/v`, `zoomin`, `distance`, `hblur`, `fadegrays`, `wipetl/tr/bl/br`.

Unknown names raise `TimelineError`; they are never silently turned into a fade
from black. Use transitions at act/section boundaries, not on every cut.

## Punch-ins
Per-segment `punch` (1.0 - 1.30) is a held zoom, not a sine-wave shake. The core
uses a single `zoompan` ramp and holds the final scale.

## Color (`cutflow/color_grade.py`)
Presets: `phonk_dark`, `anime_vivid`, `anime_halation`, `teal_orange`,
`cyberpunk_neon`, `kodak_warm`, `bleach_bypass`, `noir_contrast`, `vhs_90s`,
`saas_crisp`, `moody_forest`, `golden_hour`, `neutral`.

```bash
python -m cutflow.cli render-timeline --timeline work/timeline.json --out out.mp4 --color-preset teal_orange
python -m cutflow.color_grade --preset teal_orange --generate-cube work/teal_orange.cube
```
Use a `.cube` with `--lut`.

## Procedural SFX (`cutflow/sfx_engine.py`)
- `whoosh` - band-passed noise sweep
- `sub_drop` - 808 sine pitch drop
- `riser` - exponential tension sweep
- `glitch_zap` - bit-crushed burst
- `ui_pop` - tactile click

```bash
python -m cutflow.cli sfx whoosh --out work/whoosh.wav
python -m cutflow.cli sfx sub_drop --out work/drop.wav --duration 0.8
```
`--auto-sfx` schedules them from timeline segment starts.

## Removed in v2 (do not advertise)
`vfx_engine.py`, `vision.py`, `motion_graphics.py`, and the old filter/layout
presets are gone. There is no `--vfx`, `--layout`, `--fit`, or `--stabilize`.
