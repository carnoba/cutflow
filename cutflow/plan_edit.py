from __future__ import annotations

import argparse
from pathlib import Path

from cutflow.utils import dump_json, load_json

MODES = {"beat_sync", "voice_explainer", "hybrid"}
ASPECTS = {"9:16", "16:9", "1:1"}
SPEEDS = {"normal", "slow_mo", "ramp_in", "ramp_out", "ken_burns"}


def _act_for_progress(p: float) -> str:
    if p < 0.08:
        return "hook"
    if p < 0.35:
        return "build"
    if p < 0.45:
        return "pre_drop_breath"
    if p < 0.85:
        return "climax_drop"
    return "outro"


def _shot_role(act: str, i: int) -> str:
    if act == "hook":
        return "hero_closeup"
    if act == "pre_drop_breath":
        return "hold_or_slowmo"
    if act == "outro":
        return "resolve"
    return ["wide_establish", "closeup_action", "detail_cut", "motion_match"][i % 4]


def _speed_for(act: str) -> str:
    if act == "hook":
        return "ramp_out"
    if act == "pre_drop_breath":
        return "slow_mo"
    if act == "climax_drop":
        return "ramp_in"
    if act == "outro":
        return "ken_burns"
    return "normal"


def _vfx_for(act: str, energy: str) -> list[str]:
    v = []
    if act == "hook":
        v = ["flash_white", "zoom_crash_in"]
    elif act == "build":
        v = ["whip_left"] if energy != "calm" else ["dissolve"]
    elif act == "pre_drop_breath":
        v = ["radial_focus_blur"]
    elif act == "climax_drop":
        v = ["rgb_glitch", "flash_white"] if energy == "high_action" else ["whip_right"]
    elif act == "outro":
        v = ["dissolve"]
    return v


def _sfx_for(act: str, i: int) -> str | None:
    if act == "hook":
        return "sub_drop"
    if act == "pre_drop_breath":
        return "riser"
    if act == "climax_drop":
        return "whoosh" if i % 2 == 0 else "sub_drop"
    if act == "build" and i % 3 == 0:
        return "whoosh"
    return None


def create_edit_plan(
    mode: str,
    aspect: str,
    audio: str | None = None,
    clips: str | None = None,
    script_text: str | None = None,
    voice: str | None = None,
    duration_s: float | None = None,
    preset: str = "phonk",
    language: str = "en",
    beats_json: str | None = None,
    curation_json: str | None = None,
) -> dict:
    if mode not in MODES:
        raise SystemExit(f"mode must be one of {sorted(MODES)}")
    if aspect not in ASPECTS:
        raise SystemExit(f"aspect must be one of {sorted(ASPECTS)}")

    cut_points = [0.0]
    if beats_json and Path(beats_json).exists():
        b = load_json(Path(beats_json))
        cut_points = [float(x) for x in b.get("recommended_cut_s", [0.0])][:80]
        if not duration_s:
            duration_s = float(b.get("duration_s", 20.0))
    if not duration_s:
        duration_s = 20.0
    cut_points = [t for t in cut_points if t < duration_s - 0.2]
    if not cut_points:
        cut_points = [0.0]
    if cut_points[0] > 0.05:
        cut_points = [0.0] + cut_points

    clips_meta = []
    if curation_json and Path(curation_json).exists():
        c = load_json(Path(curation_json))
        clips_meta = c.get("selected", [])

    timeline = []
    for i, t in enumerate(cut_points):
        end = cut_points[i + 1] if i + 1 < len(cut_points) else duration_s
        dur = round(end - t, 3)
        if dur < 0.15:
            continue
        p = t / max(duration_s, 0.1)
        act = _act_for_progress(p)
        clip = clips_meta[i % len(clips_meta)] if clips_meta else {}
        energy = clip.get("energy", "medium")
        timeline.append({
            "index": len(timeline),
            "t": round(t, 3),
            "dur": dur,
            "act": act,
            "shot_role": _shot_role(act, i),
            "clip_path": clip.get("path"),
            "energy": energy,
            "speed_ramp": _speed_for(act),
            "transition_in": "flash_white" if act == "hook" else ("whip_left" if i % 2 == 0 else "whip_right"),
            "vfx_stack": _vfx_for(act, energy),
            "sfx_cue": _sfx_for(act, i),
        })

    plan = {
        "version": 2,
        "mode": mode,
        "aspect": aspect,
        "preset": preset,
        "language": language,
        "target_duration_s": duration_s,
        "inputs": {"clips": clips, "audio": audio, "script_text": script_text, "voice": voice},
        "pacing_curve": ["hook", "build", "pre_drop_breath", "climax_drop", "outro"],
        "timeline": timeline,
        "render": {
            "aspect": aspect,
            "fit": "crop" if mode == "beat_sync" else "pad",
            "fps": 30,
            "stabilize": "none" if mode == "beat_sync" else "deshake",
            "color_preset": "phonk_dark" if preset == "phonk" else "saas_crisp",
            "subtitle_style": "hormozi" if aspect == "9:16" else "clean",
            "auto_sfx": mode in {"beat_sync", "hybrid"},
        },
    }
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Create a rich per-cut edit plan (Director's Cut JSON).")
    ap.add_argument("--mode", required=True, choices=sorted(MODES))
    ap.add_argument("--aspect", default="9:16", choices=sorted(ASPECTS))
    ap.add_argument("--audio", default=None)
    ap.add_argument("--clips", default=None)
    ap.add_argument("--script-text", default=None)
    ap.add_argument("--voice", default=None)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--preset", default="phonk")
    ap.add_argument("--language", default="en")
    ap.add_argument("--beats-json", default=None)
    ap.add_argument("--curation-json", default=None)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    plan = create_edit_plan(args.mode, args.aspect, args.audio, args.clips, args.script_text, args.voice, args.duration, args.preset, args.language, args.beats_json, args.curation_json)
    dump_json(args.out, plan)
    print(f"plan={plan['mode']} cuts={len(plan['timeline'])} aspect={plan['aspect']} -> {args.out}")


if __name__ == "__main__":
    main()




def parse_brief(brief: str) -> dict:
    b = (brief or "").lower()
    import re as _re
    out = {"target_seconds": None, "preserve_voice": True, "dedupe_retakes": True,
           "transition_style": "clean_cuts", "subtitles": False, "intro": False, "outro": False,
           "blur_regions": [], "color_preset": "neutral"}
    m = _re.search(r"(\d+)\s*(?:s|sec|secs|seconds)\b", b)
    if m: out["target_seconds"] = int(m.group(1))
    m = _re.search(r"(?:down to|to|into)\s+(\d+)\s*(?:m|min|mins|minutes)\b", b)
    if m:
        out["target_seconds"] = int(m.group(1)) * 60
    else:
        mins = _re.findall(r"(\d+)\s*(?:m|min|mins|minutes)\b", b)
        if mins:
            out["target_seconds"] = int(min(mins, key=lambda x:int(x))) * 60
    if any(x in b for x in ["9:16","vertical","reel","shorts","tiktok"]): out["aspect"] = "9:16"
    if any(x in b for x in ["16:9","horizontal","youtube","landscape"]): out.setdefault("aspect","16:9")
    if "smooth" in b or "dissolve" in b: out["transition_style"] = "dissolve"
    if "whip" in b: out["transition_style"] = "whip"
    if "hard cut" in b or "clean cut" in b: out["transition_style"] = "clean_cuts"
    if "caption" in b or "subtitle" in b: out["subtitles"] = True
    if "intro" in b: out["intro"] = True
    if "outro" in b or "end screen" in b: out["outro"] = True
    if "warm" in b: out["color_preset"] = "warm"
    if "moody" in b or "cinema" in b: out["color_preset"] = "cinema_moody"
    for bm in _re.finditer(r"blur\s+(?:card|screen|phone|face|region)\s+at\s+(\d+):(\d+)(?:\s*-\s*(\d+):(\d+))?", b):
        st = int(bm.group(1))*60 + int(bm.group(2))
        en = (int(bm.group(3))*60 + int(bm.group(4))) if bm.group(3) else st + 6
        out["blur_regions"].append({"start": st, "end": en, "x":0.35, "y":0.45, "w":0.3, "h":0.2, "style":"pixelate"})
    return out
