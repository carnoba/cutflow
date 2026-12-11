# VFX / SFX / LUT Library

## Transitions (25+ total presets in `amv_studio/vfx_engine.py`)
`whip_left`, `whip_right`, `whip_up`, `whip_down`, `zoom_crash_in`, `zoom_crash_out`, `flash_white`, `flash_invert`, `rgb_glitch`, `dissolve`, `wipe_circle`, `slide_push`, `film_burn`

## Filters / overlays
`halation_glow`, `chromatic_aberration`, `vhs_retro`, `cinema_bars` (2.39:1), `vignette_heavy`, `radial_focus_blur`, `motion_blur_directional`, `vertical_bg_blur`, `grain`

## Speed ramps / keyframes
`speed_ramp_drop`, `slow_mo_smooth`, `ken_burns_in`, `ken_burns_out`  
(render also supports per-cut `speed_ramp`: `normal|slow_mo|ramp_in|ramp_out|ken_burns`)

## Multi-panel layouts
`split_2_vertical`, `split_2_horizontal`, `split_3_manga`, `pip_corner`

## Procedural SFX (zero samples, `amv_studio/sfx_engine.py`)
- `whoosh` â€” bandpass noise sweep (whip pans/cuts)
- `sub_drop` â€” 808 sine pitch-drop + saturation (drops/impacts)
- `riser` â€” exponential tension sweep (pre-drop)
- `glitch_zap` â€” bit-crushed burst (glitch transitions)
- `ui_pop` â€” tactile click (subtitles/callouts)

```bash
python -m amv_studio.cli sfx whoosh --out work/whoosh.wav
python -m amv_studio.cli sfx sub_drop --out work/drop.wav --duration 0.8
```
Render integration: `--auto-sfx` mixes plan SFX cues automatically.

## 3D LUT / Color presets (`amv_studio/color_grade.py`)
Presets: `phonk_dark`, `anime_vivid`, `anime_halation`, `teal_orange`, `cyberpunk_neon`, `kodak_warm`, `bleach_bypass`, `noir_contrast`, `vhs_90s`, `saas_crisp`, `moody_forest`, `golden_hour`, `neutral`.

Generate `.cube`:
```bash
python -m amv_studio.color_grade --preset teal_orange --generate-cube work/teal_orange.cube
```
Use in render: `--color-preset teal_orange` or `--lut work/teal_orange.cube`.

