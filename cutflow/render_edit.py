from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
import math
import subprocess
from pathlib import Path

import numpy as np

from cutflow.analyze_beats import analyze as analyze_beats
from cutflow.curate_clips import curate
from cutflow.color_grade import grade_filter
from cutflow.vfx_engine import get_preset, FILTERS
from cutflow.sfx_engine import build_sfx_timeline, _write_wav
from cutflow.utils import dump_json, ensure_dir, ffmpeg, ffprobe, list_media, load_json, probe, run, video_stream, duration_s, rotation_deg
def _has_subtitles_filter() -> bool:
    try:
        pr = subprocess.run([ffmpeg(), '-hide_banner', '-filters'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
        out = (pr.stdout or '') + (pr.stderr or '')
        return 'subtitles' in out.split()
    except Exception:
        return False

def _make_hook_title(text: str, out: Path, width: int, height: int) -> Path:
    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new('RGBA', (width, height), (0,0,0,0))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype('arial.ttf', 72)
        except Exception:
            font = ImageFont.load_default()
        text = str(text).replace('{','(').replace('}',')')[:80]
        bbox = draw.textbbox((0,0), text, font=font)
        tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
        x=(width-tw)//2; y=int(height*0.18)
        draw.rectangle([x-24,y-20,x+tw+24,y+th+20], fill=(0,0,0,170))
        draw.text((x,y), text, font=font, fill=(255,230,80,255))
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out)
        return out
    except Exception:
        return out



ASPECTS = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}

PRESETS = {
    "phonk": {"flash": 0.35, "shake": 8, "zoom": 0.06, "speed_pulse": 1.08},
    "clean": {"flash": 0.0, "shake": 0, "zoom": 0.02, "speed_pulse": 1.0},
    "cinematic": {"flash": 0.12, "shake": 3, "zoom": 0.03, "speed_pulse": 1.02},
}

TRANSITION_ENTRY = {
    "flash_white": lambda: "drawbox=x=0:y=0:w=iw:h=ih:color=white@0.35:t=fill:enable='lt(n,3)'",
    "flash_invert": lambda: "negate=enable='lt(n,2)'",
    "rgb_glitch": lambda: "rgbashift=rh=8:bh=-8:gv=0:enable='lt(n,4)'",
    "film_burn": lambda: "eq=brightness=0.12:enable='lt(n,3)',drawbox=x=0:y=0:w=iw:h=ih:color=orange@0.18:t=fill:enable='lt(n,3)'",
    "dissolve": lambda: "fade=t=in:st=0:d=0.20",
    "wipe_circle": lambda: "fade=t=in:st=0:d=0.18",
    "slide_push": lambda: "fade=t=in:st=0:d=0.12",
    "whip_left": lambda: "tblend=all_mode=average:all_opacity=0.7:enable='lt(n,3)',rgbashift=rh=4:bh=-4:enable='lt(n,2)'",
    "whip_right": lambda: "tblend=all_mode=average:all_opacity=0.7:enable='lt(n,3)',rgbashift=rh=-4:bh=4:enable='lt(n,2)'",
    "whip_up": lambda: "tblend=all_mode=average:all_opacity=0.7:enable='lt(n,3)'",
    "whip_down": lambda: "tblend=all_mode=average:all_opacity=0.7:enable='lt(n,3)'",
    "zoom_crash_in": lambda: "drawbox=x=0:y=0:w=iw:h=ih:color=white@0.18:t=fill:enable='lt(n,2)'",
    "zoom_crash_out": lambda: "drawbox=x=0:y=0:w=iw:h=ih:color=white@0.12:t=fill:enable='lt(n,2)'",
}

SIMPLE_VFX = {
    "vignette_heavy": "vignette=PI/3",
    "chromatic_aberration": "rgbashift=rh=3:bh=-3:gv=1",
    "vhs_retro": "noise=alls=18:allf=t+u,eq=saturation=0.85:contrast=1.1",
    "cinema_bars": "drawbox=x=0:y=0:w=iw:h=ih*0.12:color=black:t=fill,drawbox=x=0:y=ih*0.88:w=iw:h=ih*0.12:color=black:t=fill",
    "grain": "noise=alls=10:allf=t+u",
    "motion_blur_directional": "tblend=all_mode=average:all_opacity=0.7",
    "radial_focus_blur": "gblur=sigma=2",
    "vertical_bg_blur": None,  # handled in layout path
}

LAYOUTS = {"split_2_vertical", "split_2_horizontal", "split_3_manga", "pip_corner"}


def _rotation_filter(rot: int) -> str:
    r = rot % 360
    if r == 90:
        return "transpose=1,"
    if r == 180:
        return "transpose=1,transpose=1,"
    if r == 270:
        return "transpose=2,"
    return ""


def _build_timeline(beats: dict, target_dur: float, min_cut: float = 0.25, max_cut: float = 1.2) -> list[dict]:
    cuts = [float(t) for t in beats.get("recommended_cut_s", []) if t < target_dur - 0.1]
    if not cuts or cuts[0] > 0.05:
        cuts = [0.0] + cuts
    cuts = sorted(set(round(c, 3) for c in cuts))
    # enforce min/max cut
    merged = [cuts[0]]
    for t in cuts[1:]:
        if t - merged[-1] < min_cut:
            continue
        merged.append(t)
    # split long gaps
    final = []
    for i, t in enumerate(merged):
        end = merged[i + 1] if i + 1 < len(merged) else target_dur
        final.append(t)
        cur = t + max_cut
        while cur < end - min_cut:
            final.append(round(cur, 3))
            cur += max_cut
    final = sorted(set(final))
    segments = []
    for i, t in enumerate(final):
        end = final[i + 1] if i + 1 < len(final) else target_dur
        dur = round(end - t, 3)
        if dur < 0.15:
            continue
        segments.append({"t": round(t, 3), "dur": dur})
    if not segments:
        segments = [{"t": 0.0, "dur": target_dur}]
    return segments


def _energy_at(beats: dict, t: float) -> float:
    env = beats.get("energy", {}).get("kick_env", [])
    fps = float(beats.get("energy", {}).get("fps", 100))
    if not env:
        return 0.0
    i = int(round(t * fps))
    i = max(0, min(len(env) - 1, i))
    # local max around t
    lo = max(0, i - 3)
    hi = min(len(env), i + 4)
    return float(max(env[lo:hi]))


def _escape_expr(s: str) -> str:
    # ffmpeg filter_complex expression escaping for commas/colons/backslashes
    return s.replace("\\", "\\\\").replace(":", "\\:").replace(",", "\\,")


def render_edit(
    clips: list[Path],
    audio: Path,
    out: Path,
    workdir: Path,
    aspect: str = "9:16",
    fit: str = "crop",
    fps: int = 30,
    preset: str = "phonk",
    stabilize: str = "none",
    max_duration: float | None = None,
    min_cut: float = 0.25,
    max_cut: float = 1.2,
    seed: int = 7,
    color_preset: str = "neutral",
    lut: str | None = None,
    subtitles: str | None = None,
    overlay: str | None = None,
    plan_path: str | None = None,
    auto_sfx: bool = False,
    vfx: str | None = None,
    transition: str | None = None,
    layout: str | None = None,
) -> dict:
    if aspect not in ASPECTS:
        raise SystemExit(f"unsupported aspect {aspect}. choose from {list(ASPECTS)}")
    if preset not in PRESETS:
        raise SystemExit(f"unsupported preset {preset}. choose from {list(PRESETS)}")
    if stabilize not in {"none", "deshake", "vidstab"}:
        raise SystemExit("stabilize must be one of: none, deshake, vidstab")

    W, H = ASPECTS[aspect]
    P = PRESETS[preset]
    ensure_dir(workdir)
    ensure_dir(out.parent)

    plan = load_json(Path(plan_path)) if plan_path else None
    if plan and plan.get("render"):
        r = plan["render"]
        aspect = aspect or r.get("aspect", aspect)
        fit = r.get("fit", fit)
        color_preset = color_preset if color_preset != "neutral" else r.get("color_preset", color_preset)

    # strict validation (no silent ignore)
    if transition and transition not in TRANSITION_ENTRY:
        raise ValueError(f"unknown transition: {transition}")
    if layout and layout not in LAYOUTS:
        raise ValueError(f"unknown layout: {layout}")
    if vfx and (vfx not in SIMPLE_VFX and vfx != "halation_glow" and vfx not in FILTERS):
        raise ValueError(f"unknown vfx: {vfx}")

    # analyze + curate
    beats = analyze_beats(audio, workdir / "beats")
    dump_json(workdir / "beats.json", beats)
    curation = curate(clips, target_count=max(24, len(clips)))
    dump_json(workdir / "curation.json", curation)
    selected = curation["selected"] or curation["rejected"]
    if not selected:
        raise SystemExit("no usable clips found")

    target_dur = float(beats["duration_s"])
    if max_duration:
        target_dur = min(target_dur, float(max_duration))

    # Director's Cut timeline override
    plan_segments = None
    sfx_cues = []
    if plan and isinstance(plan.get("timeline"), list) and plan["timeline"]:
        plan_segments = []
        for row in plan["timeline"]:
            dur = float(row.get("dur", 0))
            t = float(row.get("t", 0))
            if dur < 0.15 or t >= target_dur:
                continue
            plan_segments.append({"t": t, "dur": min(dur, target_dur - t), "clip_path": row.get("clip_path"), "speed_ramp": row.get("speed_ramp", "normal"), "act": row.get("act")})
            if row.get("sfx_cue"):
                sfx_cues.append({"type": row["sfx_cue"], "t": t, "volume": 0.75 if row.get("act") == "climax_drop" else 0.55})
        plan_segments = [s for s in plan_segments if s["dur"] >= 0.15]
    segments = plan_segments or _build_timeline(beats, target_dur, min_cut=min_cut, max_cut=max_cut)

    # assign clips (Director's Cut path wins if provided)
    pool = sorted(selected[:], key=lambda c: -c["score"])
    by_path = {c["path"]: c for c in selected}
    assignments = []
    last = None
    for i, seg in enumerate(segments):
        pick = by_path.get(seg.get("clip_path")) if seg.get("clip_path") else None
        if pick is None:
            pick = pool[i % len(pool)]
            if last is not None and pick["path"] == last and len(pool) > 1:
                pick = pool[(i + 1) % len(pool)]
        assignments.append({**seg, "clip": pick})
        last = pick["path"]

    # optional stabilization prepass (vidstab) - produce stabilized temp clips
    stab_dir = workdir / "stab"
    src_map: dict[str, str] = {}
    if stabilize == "vidstab":
        ensure_dir(stab_dir)
        for idx, c in enumerate(pool):
            src = Path(c["path"])
            trf = stab_dir / f"{idx}.trf"
            stab = stab_dir / f"{idx}.mp4"
            # pass 1
            vf1 = f"vidstabdetect=shakiness=5:accuracy=15:result='{trf.as_posix()}'"
            run([ffmpeg(), "-y", "-v", "error", "-i", str(src), "-vf", vf1, "-f", "null", "-"], check=False)
            # pass 2
            vf2 = f"vidstabtransform=input='{trf.as_posix()}':smoothing=20:crop=keep:zoom=0,optzoom=1,unsharp=5:5:0.4:5:5:0.0"
            r = run([ffmpeg(), "-y", "-v", "error", "-i", str(src), "-vf", vf2, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(stab)], check=False)
            src_map[str(src)] = str(stab if r.returncode == 0 and stab.exists() else src)
    elif stabilize == "deshake":
        # applied per-segment in filter graph
        pass

    # build filter_complex
    inputs: list[str] = []
    filter_parts: list[str] = []
    vlabels: list[str] = []

    for i, seg in enumerate(assignments):
        clip = seg["clip"]
        src = src_map.get(clip["path"], clip["path"])
        info = probe(Path(src))
        vs = video_stream(info)
        rot = rotation_deg(vs)
        src_dur = duration_s(info, vs)
        seg_dur = float(seg["dur"])

        # source in-point: centered with small deterministic drift
        max_start = max(0.0, src_dur - seg_dur - 0.05)
        src_in = min(max_start, max(0.0, (src_dur - seg_dur) / 2 + (i % 5) * 0.12))

        inputs += ["-ss", f"{src_in:.3f}", "-t", f"{seg_dur:.3f}", "-i", src]

        rot_f = _rotation_filter(rot)
        if fit == "pad":
            scale = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
        else:
            scale = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"

        e = _energy_at(beats, float(seg["t"]))
        strength = min(1.0, e)
        zoom_amt = P["zoom"] * (0.6 + 0.8 * strength)
        shake = P["shake"] * (0.4 + 0.8 * strength) if P["shake"] > 0 else 0
        flash = P["flash"] * strength if P["flash"] > 0 else 0
        do_flash = flash > 0.08 and (i % 2 == 0)

        chain = f"[{i}:v]setpts=PTS-STARTPTS,"
        if rot_f:
            chain += rot_f
        if stabilize == "deshake":
            chain += "deshake=x=-1:y=-1:w=-1:h=-1:rx=16:ry=16,"
        chain += f"fps={fps},{scale},setsar=1,format=yuv420p"

        # Beat-synced zoom pulse + optional shake (keeps frame inside bounds).
        frames = max(1, int(round(seg_dur * fps)))
        zexpr = f"if(lte(on,{frames//3}),1+{zoom_amt:.4f}*on/{max(1,frames//3)},1+{zoom_amt:.4f}*(1-(on-{frames//3})/{max(1,frames-frames//3)}))"
        xexpr = "iw/2-(iw/zoom/2)"
        yexpr = "ih/2-(ih/zoom/2)"
        if shake > 0:
            sx = int(shake)
            xexpr = f"iw/2-(iw/zoom/2)+{sx}*sin(on/2)"
            yexpr = f"ih/2-(ih/zoom/2)+{sx}*cos(on/3)"
        chain += f",zoompan=z='{_escape_expr(zexpr)}':x='{_escape_expr(xexpr)}':y='{_escape_expr(yexpr)}':d=1:s={W}x{H}:fps={fps}"

        # transition (per-cut plan > global > beat flash)
        tr = seg.get("transition_in") or transition
        if tr in TRANSITION_ENTRY:
            chain += "," + TRANSITION_ENTRY[tr]()
        elif do_flash:
            alpha = min(0.45, flash)
            chain += f",drawbox=x=0:y=0:w=iw:h=ih:color=white@{alpha:.2f}:t=fill:enable='lt(n,2)'"

        # per-cut VFX stack (simple filters)
        for fx in (seg.get("vfx_stack") or []):
            if fx in TRANSITION_ENTRY and fx != tr:
                chain += "," + TRANSITION_ENTRY[fx]()
            elif fx in SIMPLE_VFX and SIMPLE_VFX[fx]:
                chain += "," + SIMPLE_VFX[fx]

        # speed ramp (simple, deterministic)
        sramp = seg.get("speed_ramp", "normal")
        if sramp in ("slow_mo", "slow_mo_smooth"):
            chain += ",setpts=1.35*PTS"
        elif sramp in ("ramp_in", "speed_ramp_drop"):
            chain += ",setpts='if(lt(N,10),1.30*PTS,0.80*PTS)'"
        elif sramp == "ramp_out":
            chain += ",setpts='if(lt(N,10),0.85*PTS,1.15*PTS)'"
        elif sramp in ("ken_burns", "ken_burns_in", "ken_burns_out"):
            pass  # zoompan already gives Ken Burns feel

        chain += f",trim=duration={seg_dur:.3f},setpts=PTS-STARTPTS[v{i}]"
        filter_parts.append(chain)
        vlabels.append(f"[v{i}]")

    filter_parts.append("".join(vlabels) + f"concat=n={len(vlabels)}:v=1:a=0[vcat]")
    post = "[vcat]"
    # color grade / LUT
    try:
        cg = grade_filter(color_preset, lut)
    except SystemExit:
        cg = "null"
    filter_parts.append(f"{post}{cg}[vgrade]")
    post = "[vgrade]"
    # optional named VFX filter
    if vfx:
        vf = SIMPLE_VFX.get(vfx)
        if vfx == "halation_glow":
            filter_parts.append(f"{post}split=2[ha][hb];[hb]gblur=sigma=14,eq=brightness=0.05[hb2];[ha][hb2]blend=all_mode=screen:all_opacity=0.30[vvfx]")
            post = "[vvfx]"
        elif vf:
            filter_parts.append(f"{post}{vf}[vvfx]")
            post = "[vvfx]"
        elif vfx == "radial_focus_blur":
            filter_parts.append(f"{post}gblur=sigma=2[vvfx]")
            post = "[vvfx]"
    # optional subtitles burn-in (ASS)
    if subtitles:
        ass = Path(subtitles).as_posix().replace("\\", "/").replace(":", "\\:")
        filter_parts.append(f"{post}ass='{ass}'[vsub]")
        post = "[vsub]"
    # libass-free caption fallback + hook title
    caption_png = None
    hook_title_path = None
    if subtitles and not _has_subtitles_filter():
        try:
            txt = Path(subtitles).read_text(encoding='utf-8', errors='ignore')
            import re as _re
            lines = _re.findall(r'Dialogue:[^,]*,[^,]*,[^,]*,[^,]*,[^,]*,[^,]*,[^,]*,[^,]*,(.*)', txt)
            cap_text = ' '.join([l.strip() for l in lines[:10]]) if lines else txt[:200]
            cap_text = _re.sub(r'\{[^}]+\}', '', cap_text).strip() or ''
            if cap_text:
                caption_png = Path(workdir) / 'caption_overlay.png'
                render_caption_png(cap_text[:260], caption_png, width=W, height=H, style='hormozi')
        except Exception:
            caption_png = None
    if aspect == '9:16':
        try:
            hook_title_path = Path(workdir) / 'hook_title.png'
            _make_hook_title('RAW GYM WORKOUT', hook_title_path, W, H)
        except Exception:
            hook_title_path = None

    # optional overlay PNG
    if overlay:
        ov = Path(overlay).as_posix().replace("\\", "/").replace(":", "\\:")
        filter_parts.append(f"movie='{ov}'[ovr];{post}[ovr]overlay=0:0[vov1]")
        post = "[vov1]"
    if caption_png and caption_png.exists():
        ov = caption_png.as_posix().replace("\\", "/").replace(":", "\\:")
        filter_parts.append(f"movie='{ov}'[cap];{post}[cap]overlay=0:0[vcap]")
        post = "[vcap]"
    if hook_title_path and hook_title_path.exists():
        ov = hook_title_path.as_posix().replace("\\", "/").replace(":", "\\:")
        filter_parts.append(f"movie='{ov}'[ht];{post}[ht]overlay=0:0:enable='between(t,0,2.5)'[vht]")
        post = "[vht]" 
        post = "[vout]"
    if post != "[vout]":
        filter_parts.append(f"{post}null[vout]")

    filter_complex = ";".join(filter_parts)

    # optional auto SFX mix
    audio_input = str(audio)
    if auto_sfx and not sfx_cues:
        # fallback: place SFX on strong beat-aligned cut points
        for i, seg in enumerate(assignments):
            if i == 0:
                sfx_cues.append({"type": "sub_drop", "t": float(seg["t"]), "volume": 0.7})
            elif i % 5 == 0:
                sfx_cues.append({"type": "whoosh", "t": float(seg["t"]), "volume": 0.45})
            elif i % 9 == 0:
                sfx_cues.append({"type": "glitch_zap", "t": float(seg["t"]), "volume": 0.35})
    if auto_sfx and sfx_cues:
        sfx_wav = workdir / "sfx_mix.wav"
        sfx_audio = build_sfx_timeline(sfx_cues, total_dur=target_dur, sr=44100)
        _write_wav(sfx_wav, sfx_audio, sr=44100)
        mixed = workdir / "audio_mix.m4a"
        mix_cmd = [ffmpeg(), "-y", "-i", str(audio), "-i", str(sfx_wav),
                   "-filter_complex", "[0:a]volume=1.0[a0];[1:a]volume=0.85[a1];[a0][a1]amix=inputs=2:duration=first:dropout_transition=2[a]",
                   "-map", "[a]", "-c:a", "aac", "-b:a", "192k", str(mixed)]
        mr = subprocess.run(mix_cmd, capture_output=True, text=True)
        if mr.returncode == 0 and mixed.exists():
            audio_input = str(mixed)
            (workdir / "sfx_cues.json").write_text(__import__("json").dumps(sfx_cues, indent=2), encoding="utf-8")

    cmd = [ffmpeg(), "-y"]
    it = iter(inputs)
    for flag in it:
        cmd += [flag, next(it)]
    # audio input last
    cmd += ["-ss", "0", "-t", f"{target_dur:.3f}", "-i", audio_input]
    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", f"{len(assignments)}:a:0?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k",
        "-af", "afade=t=in:st=0:d=0.15,afade=t=out:st={:.3f}:d=0.25".format(max(0, target_dur - 0.25)),
        "-movflags", "+faststart",
        "-shortest", str(out),
    ]

    # write command for debugging
    (workdir / "render_cmd.txt").write_text(" ".join(cmd), encoding="utf-8")
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        (workdir / "render_stderr.txt").write_text(p.stderr or "", encoding="utf-8")
        raise SystemExit(f"ffmpeg render failed. See {workdir / 'render_stderr.txt'}\n{(p.stderr or '')[-1200:]}")

    # optional layout post-pass
    if layout in LAYOUTS and len(clips) >= 2:
        tmp = out.with_suffix(".layout.mp4")
        out.rename(tmp)
        second = str(clips[1] if len(clips) > 1 else clips[0])
        if layout == "pip_corner":
            fc = f"[1:v]scale=iw*0.28:-1[pip];[0:v][pip]overlay=W-w-40:H-h-40[v]"
        elif layout == "split_2_vertical":
            fc = f"[0:v]scale={W//2}:{H},crop={W//2}:{H}[l];[1:v]scale={W//2}:{H},crop={W//2}:{H}[r];[l][r]hstack[v]"
        elif layout == "split_2_horizontal":
            fc = f"[0:v]scale={W}:{H//2},crop={W}:{H//2}[t];[1:v]scale={W}:{H//2},crop={W}:{H//2}[b];[t][b]vstack[v]"
        elif layout == "split_3_manga":
            fc = (f"[0:v]scale={W//2}:{H},crop={W//2}:{H}[a];"
                  f"[1:v]scale={W//2}:{H//2},crop={W//2}:{H//2}[b];"
                  f"[2:v]scale={W//2}:{H//2},crop={W//2}:{H//2}[c];"
                  f"[b][c]vstack[r];[a][r]hstack[v]") if len(clips) >= 3 else f"[0:v]scale={W//2}:{H}[l];[1:v]scale={W//2}:{H}[r];[l][r]hstack[v]"
        else:
            fc = "[0:v]null[v]"
        layout_inputs = [ffmpeg(), "-y", "-i", str(tmp), "-stream_loop", "-1", "-i", second]
        if layout == "split_3_manga" and len(clips) >= 3:
            layout_inputs += ["-stream_loop", "-1", "-i", str(clips[2])]
        layout_cmd = layout_inputs + ["-filter_complex", fc, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(out)]
        lr = subprocess.run(layout_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if lr.returncode != 0:
            # fallback: keep original render
            if tmp.exists():
                tmp.replace(out)
        else:
            try: tmp.unlink()
            except Exception: pass

    report = {
        "out": str(out),
        "aspect": aspect,
        "size": [W, H],
        "fps": fps,
        "preset": preset,
        "stabilize": stabilize,
        "color_preset": color_preset,
        "lut": lut,
        "subtitles": subtitles,
        "overlay": overlay,
        "plan": plan_path,
        "auto_sfx": auto_sfx,
        "sfx_cues": len(sfx_cues),
        "vfx": vfx,
        "transition": transition,
        "layout": layout,
        "duration_s": target_dur,
        "segments": len(assignments),
        "clips_used": len({a['clip']['path'] for a in assignments}),
        "audio": str(audio),
    }
    dump_json(workdir / "render_report.json", report)
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Render a beat-synced edit from clips + audio (canonical FFmpeg engine).")
    ap.add_argument("--clips", type=Path, required=True, help="folder/file of video clips")
    ap.add_argument("--audio", type=Path, required=True, help="audio track")
    ap.add_argument("--out", type=Path, required=True, help="output mp4")
    ap.add_argument("--workdir", type=Path, default=None, help="working directory (default: <out>.work)")
    ap.add_argument("--aspect", default="9:16", choices=list(ASPECTS.keys()))
    ap.add_argument("--fit", default="crop", choices=["crop", "pad"])
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--preset", default="phonk", choices=list(PRESETS.keys()))
    ap.add_argument("--stabilize", default="none", choices=["none", "deshake", "vidstab"])
    ap.add_argument("--max-duration", type=float, default=None)
    ap.add_argument("--min-cut", type=float, default=0.25)
    ap.add_argument("--max-cut", type=float, default=1.2)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--color-preset", "--color", dest="color_preset", default="neutral", help="phonk_dark|anime_vivid|saas_crisp|cinema_moody|neutral")
    ap.add_argument("--lut", default=None, help="optional .cube LUT path")
    ap.add_argument("--subtitles", default=None, help="optional .ass subtitles to burn in")
    ap.add_argument("--overlay", default=None, help="optional PNG overlay")
    ap.add_argument("--plan", default=None, help="Director's Cut plan JSON (timeline/cues override)")
    ap.add_argument("--auto-sfx", action="store_true", help="auto-generate and mix procedural SFX cues")
    ap.add_argument("--vfx", default=None, help="named VFX filter (e.g. halation_glow, vignette_heavy)")
    ap.add_argument("--transition", default=None, help="global transition (e.g. whip_left, flash_white, dissolve)")
    ap.add_argument("--layout", default=None, help="layout mode (split_2_vertical, split_2_horizontal, split_3_manga, pip_corner)")
    args = ap.parse_args()

    workdir = args.workdir or args.out.with_suffix(".work")
    clips = list_media(args.clips)
    report = render_edit(
        clips=clips, audio=args.audio, out=args.out, workdir=workdir,
        aspect=args.aspect, fit=args.fit, fps=args.fps, preset=args.preset,
        stabilize=args.stabilize, max_duration=args.max_duration,
        min_cut=args.min_cut, max_cut=args.max_cut, seed=args.seed,
        color_preset=args.color_preset, lut=args.lut,
        subtitles=args.subtitles, overlay=args.overlay,
        plan_path=args.plan, auto_sfx=args.auto_sfx, vfx=args.vfx,
        transition=args.transition, layout=args.layout,
    )
    print(f"rendered {report['segments']} cuts / {report['clips_used']} clips -> {report['out']}")


if __name__ == "__main__":
    main()




