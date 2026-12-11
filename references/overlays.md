# Motion Graphics & Overlay Bridge

## Native (default, no browser)
Use `amv_studio/motion_graphics.py` to generate transparent PNG overlays (PIL):
```bash
python -m amv_studio.motion_graphics lower-third --text "Product Demo" --subtext "Clean captions" --out work/lower.png
python -m amv_studio.motion_graphics title --text "Launch Day" --subtext "v2.0" --out work/title.png
python -m amv_studio.motion_graphics callout --text "Auto-ducked voiceover" --out work/callout.png --width 900 --height 220
```
Composite during render with `--overlay work/lower.png` or via ffmpeg overlay filters.

## FFmpeg-native text/graphics
- Lower third: `drawbox` + `drawtext` (font on system)
- Progress bar: `drawbox` full + filled width by `t/duration`
- Safe margins: keep text inside 8-10% frame margin (extra for 9:16)

## Optional HTML/CSS/GSAP bridge (experimental)
For complex kinetic typography or SaaS UI callouts:
1. Install optional deps: `pip install playwright pillow && playwright install chromium`
2. Render an HTML overlay to transparent PNG/WEBM frames (headless Chromium), then composite with FFmpeg.
3. If Playwright/Chromium is not installed, skip cleanly and use native overlays.

This bridge is optional; the canonical pipeline remains FFmpeg + Python.

