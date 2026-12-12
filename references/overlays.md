# Overlays (true alpha)

## Generate an RGBA PNG
`cutflow.core.graphics` draws lower-thirds with Pillow. The render core converts
each PNG to a `qtrle`/`argb` MOV and composites it with `overlay`; there is no
`colorkey` and no chroma-key halo.

```bash
python -c "from pathlib import Path; from cutflow.core.graphics import make_lower_third; make_lower_third('Product Demo', 'Clean captions', Path('work/lower.png'), 1080, 1920)"
```

Any RGBA PNG works (logo, callout, title card). Transparent regions stay
transparent.

## Timeline usage
```json
{
  "overlays": [
    {"path": "work/lower.png", "start": 0.4, "end": 4.0,
     "x": "left", "y": "bottom", "slide": true}
  ]
}
```
`x`: `left|center|right|<px>`. `y`: `top|center|bottom|<px>`.

## Baked intro/outro cards
Timeline `intro` / `outro` objects render a titled card from the first frame of
the first clip. Captions use libass ASS, never PNG/colorkey.

## Removed in v2
The Playwright/HTML overlay bridge and `motion_graphics` CLI are gone. Bring your
own RGBA PNG or use `core.graphics`.
