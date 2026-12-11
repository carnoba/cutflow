from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse

# 25+ named VFX/transition presets (FFmpeg filter snippets / builders)

TRANSITIONS = {
    "whip_left": "xfade=transition=wipeleft:duration=0.12:offset={offset}",
    "whip_right": "xfade=transition=wiperight:duration=0.12:offset={offset}",
    "whip_up": "xfade=transition=slideup:duration=0.12:offset={offset}",
    "whip_down": "xfade=transition=slidedown:duration=0.12:offset={offset}",
    "zoom_crash_in": "xfade=transition=zoomin:duration=0.18:offset={offset}",
    "zoom_crash_out": "xfade=transition=smoothleft:duration=0.18:offset={offset}",
    "flash_white": "drawbox=x=0:y=0:w=iw:h=ih:color=white@0.35:t=fill:enable='lt(n,2)'",
    "flash_invert": "negate=enable='lt(n,2)'",
    "rgb_glitch": "rgbashift=rh=6:bh=-6:gv=0:enable='lt(n,4)'",
    "dissolve": "xfade=transition=fade:duration=0.25:offset={offset}",
    "wipe_circle": "xfade=transition=circleopen:duration=0.25:offset={offset}",
    "slide_push": "xfade=transition=slideleft:duration=0.20:offset={offset}",
    "film_burn": "curves=preset=lighter:enable='lt(n,3)',drawbox=x=0:y=0:w=iw:h=ih:color=orange@0.18:t=fill:enable='lt(n,3)'",
}

FILTERS = {
    "halation_glow": "split=2[a][b];[b]gblur=sigma=18,eq=brightness=0.06,colorbalance=rs=0.2:gs=-0.05:bs=-0.1[b2];[a][b2]blend=all_mode=screen:all_opacity=0.35",
    "chromatic_aberration": "rgbashift=rh=3:bh=-3:gv=1",
    "vhs_retro": "noise=alls=18:allf=t+u,eq=saturation=0.85:contrast=1.1,drawgrid=w=iw:h=2:t=1:c=black@0.15",
    "cinema_bars": "drawbox=x=0:y=0:w=iw:h=ih*0.12:color=black:t=fill,drawbox=x=0:y=ih*0.88:w=iw:h=ih*0.12:color=black:t=fill",
    "vignette_heavy": "vignette=PI/3",
    "radial_focus_blur": "split=2[a][b];[b]gblur=sigma=8[b2];[a][b2]blend=all_expr='if(gt(sqrt((X-W/2)^2+(Y-H/2)^2),min(W,H)/4),B,A)'",
    "motion_blur_directional": "tblend=all_mode=average:all_opacity=0.7",
    "vertical_bg_blur": "split=2[bg][fg];[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=20[bg2];[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fg2];[bg2][fg2]overlay=(W-w)/2:(H-h)/2",
    "grain": "noise=alls=10:allf=t+u",
}

SPEED_RAMPS = {
    "speed_ramp_drop": "setpts='if(lt(T,0.25),1.6*PTS,0.75*PTS)'",
    "slow_mo_smooth": "setpts=1.5*PTS",
    "ken_burns_in": "zoompan=z='min(1.08,1+0.0008*on)':d=1:s={w}x{h}",
    "ken_burns_out": "zoompan=z='if(eq(on,1),1.08,max(1,zoom-0.0008))':d=1:s={w}x{h}",
}

LAYOUTS = {
    "split_2_vertical": "split=2[l][r];[l]crop=iw/2:ih:0:0,scale={w}/2:{h}[l2];[r]crop=iw/2:ih:iw/2:0,scale={w}/2:{h}[r2];[l2][r2]hstack",
    "split_2_horizontal": "split=2[t][b];[t]crop=iw:ih/2:0:0,scale={w}:{h}/2[t2];[b]crop=iw:ih/2:0:ih/2,scale={w}:{h}/2[b2];[t2][b2]vstack",
    "split_3_manga": "split=3[a][b][c];[a]crop=iw/2:ih:0:0,scale={w}/2:{h}[a2];[b]crop=iw/2:ih/2:iw/2:0,scale={w}/2:{h}/2[b2];[c]crop=iw/2:ih/2:iw/2:ih/2,scale={w}/2:{h}/2[c2];[b2][c2]vstack[right];[a2][right]hstack",
    "pip_corner": "[1:v]scale=iw*0.28:-1[pip];[0:v][pip]overlay=W-w-40:H-h-40",
}

ALL_PRESETS = {**TRANSITIONS, **FILTERS, **SPEED_RAMPS, **LAYOUTS}


def get_preset(name: str, **kwargs) -> str:
    if name not in ALL_PRESETS:
        raise ValueError(f"unknown VFX preset: {name}")
    val = ALL_PRESETS[name]
    if kwargs:
        try:
            return val.format(**kwargs)
        except Exception:
            return val
    return val


def list_presets() -> dict[str, list[str]]:
    return {
        "transitions": sorted(TRANSITIONS),
        "filters": sorted(FILTERS),
        "speed_ramps": sorted(SPEED_RAMPS),
        "layouts": sorted(LAYOUTS),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="List/print VFX presets.")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--name", default=None)
    ap.add_argument("--offset", type=float, default=0.0)
    args = ap.parse_args()
    if args.list or not args.name:
        import json
        print(json.dumps(list_presets(), indent=2))
        return
    print(get_preset(args.name, offset=args.offset, w=1080, h=1920))


if __name__ == "__main__":
    main()

