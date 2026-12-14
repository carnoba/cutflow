"""Viral-mode presets for the explainer reel (wired into ``cutflow explainer --viral-mode``).

Dark-dev comedy tuning: full-frame terminal, 1.6s dopamine resets, word-pop captions,
blink easter eggs, seamless-loop guard and fast clean narration.
"""
from __future__ import annotations

import json
import re

VIRAL_EASTER_EGGS = [
    "WARN: sanity=NULL",
    "coffee_level=0%  // refill required",
    'git commit -m "fixed 1 bug, created 4 worse ones"',
    "rm -rf /social_life --no-preserve-root",
    "TODO: blame the intern (there is no intern)",
    "WARN: prod is not a test environment (it is now)",
]

SIGN_OFF = re.compile(r"\b(follow|subscribe|like and subscribe|comment below|see you next|outro)\b",
                      re.I)


def _has_signoff(lines) -> bool:
    flat = lines if isinstance(lines, str) else json.dumps(lines)
    return bool(SIGN_OFF.search(flat.lower()))


def enforce_loop(cfg: dict) -> dict:
    """Seamless loop: drop sign-off captions / outro beats and trim the tail silence."""
    if not cfg.get("loop"):
        return cfg
    scenes = cfg.get("scenes", [])
    for sc in scenes:
        if sc.get("caption") and _has_signoff(sc["caption"]):
            sc.pop("caption", None)
        if sc.get("captions"):
            sc["captions"] = [c for c in sc["captions"] if not _has_signoff(c.get("lines"))]
    while scenes and scenes[-1].get("tts_text") and _has_signoff(scenes[-1]["tts_text"]):
        scenes.pop()
    v = cfg.setdefault("voice", {})
    v["tail"] = 0.0  # no tail silence: the last sample butts against 00:00
    return cfg


def inject_easter_eggs(cfg: dict) -> dict:
    """Add one blink-and-you-miss-it terminal line per scene that has none."""
    n = 0
    for sc in cfg.get("scenes", []):
        events = sc.setdefault("events", [])
        if any(e.get("kind") == "flash" for e in events):
            continue
        events.append({"t": 1.6, "kind": "flash", "dur": 0.9,
                       "text": VIRAL_EASTER_EGGS[n % len(VIRAL_EASTER_EGGS)],
                       "color": "amber"})
        n += 1
    return cfg


def apply_viral_mode(cfg: dict) -> dict:
    """Tune any reel config for viral comedy retention (idempotent, returns a copy)."""
    cfg = json.loads(json.dumps(cfg))
    cfg["viral"] = True
    cfg["dopamine"] = True
    cfg["kinetic_captions"] = True
    cfg["mask_profanity"] = bool(cfg.get("mask_profanity", True))
    cfg["censor_bleeps"] = bool(cfg.get("censor_bleeps", True))
    cfg["keyboard"] = bool(cfg.get("keyboard", False))
    cfg["terminal_font_size"] = int(cfg.get("terminal_font_size", 34))
    cfg["loop"] = bool(cfg.get("loop", True))
    cfg["theme"] = cfg.get("theme") or "viral_comedy"
    cfg["mascot_style"] = cfg.get("mascot_style") or "pixel_fox"
    cfg["camera_max_zoom"] = max(float(cfg.get("camera_max_zoom", 1.0)), 1.15)
    cfg["camera_push_secs"] = float(cfg.get("camera_push_secs", 2.0))
    v = cfg.setdefault("voice", {})
    v["tts_provider"] = v.get("tts_provider", "auto")
    v["tts_voice"] = v.get("tts_voice", "en-US-GuyNeural")
    v["tts_fallback_voices"] = v.get("tts_fallback_voices", ["en-US-DavisNeural"])
    v["tts_rate"] = "+5%"
    v["tts_pitch"] = "+10Hz"
    v.setdefault("tts_instructions",
                 "Speak like an angry, sarcastic stand-up comedian developer roasting bad code - "
                 "lively emotion, sharp comedic pauses, natural pacing.")
    v["max_gap"] = float(v.get("max_gap", 0.14))
    v["keep"] = float(v.get("keep", 0.06))
    v["gap"] = float(v.get("gap", 0.10))
    v["pad"] = float(v.get("pad", 0.0))
    v["lead"] = float(v.get("lead", 0.0))
    v["tail"] = 0.0 if cfg["loop"] else float(v.get("tail", 0.25))
    v["bed_gain"] = float(v.get("bed_gain", 0.32))
    v["duck_db"] = float(v.get("duck_db", -8.0))
    cfg.setdefault("mascot_x", 890)
    cfg.setdefault("mascot_feet", 1400)
    cfg.setdefault("mascot_scale", 0.95)
    cfg.setdefault("caption_y", 1475)
    inject_easter_eggs(cfg)
    return enforce_loop(cfg)


def viral_demo_config() -> dict:
    """Built-in 20s @carnoba_dev dark-humor loop used by `explainer --viral-mode` (no config)."""
    return {
        "width": 1080, "height": 1920, "fps": 60,
        "theme": "viral_comedy",
        "loop": True,
        "keyboard": False,
        "terminal_font_size": 34,
        "camera_max_zoom": 1.15, "camera_push_secs": 2.0,
        "mascot_style": "pixel_fox",
        "mascot_x": 890, "mascot_feet": 1400, "mascot_scale": 0.95, "blink_period": 2.6,
        "caption_y": 1475,
        "voice": {
            "tts": True, "tts_provider": "auto",
            "tts_voice": "en-US-GuyNeural", "tts_fallback_voices": ["en-US-DavisNeural"],
            "tts_rate": "+5%", "tts_pitch": "+10Hz",
            "max_gap": 0.14, "keep": 0.06, "gap": 0.10, "pad": 0.0, "lead": 0.0, "tail": 0.0,
            "bed_gain": 0.32, "duck_db": -8.0,
        },
        "scenes": [
            {   # loop seam: continues the previous iteration's Friday line
                "tts_text": "Unless you enjoy watching the whole fucking database burn while your manager blows up your Slack!",
                "caption": [[["Unless you", "white"]], [["enjoy chaos", "pink"]]],
                "mascot": [{"t": 0, "state": "neutral"}, {"t": 0.8, "state": "smug"}],
                "events": [
                    {"t": 0.2, "kind": "cmd", "text": "kubectl get pods", "cps": 18},
                    {"t": 1.4, "kind": "out", "rate": 3, "lines": [
                        ["database-0   CrashLoopBackOff", "red"],
                        ["api-7         OOMKilled", "red"]]},
                    {"t": 2.4, "kind": "flash", "dur": 0.9, "text": "WARN: sanity=NULL", "color": "amber"},
                ]},
            {   # the setup
                "tts_text": "It's Friday at 4:59 PM, and your dumbass just force-pushed one tiny hotfix straight to prod... because what the hell could possibly go wrong?",
                "caption": [[["Friday, 4:59", "white"]], [["straight to PROD", "pink"]]],
                "mascot": [{"t": 0, "state": "neutral"}, {"t": 1.2, "state": "panic"}],
                "events": [
                    {"t": 0.05, "kind": "clear"},
                    {"t": 0.15, "kind": "cmd", "text": "git push origin main --force", "cps": 26},
                    {"t": 1.5, "kind": "out", "rate": 3, "lines": [
                        ["Enumerating objects: 3, done.", "dim"],
                        ["+ 1 hotfix   - 47 tests", "amber"]]},
                    {"t": 2.6, "kind": "flash", "dur": 1.0,
                     "text": 'git commit -m "fixed 1 bug, created 4 worse ones"', "color": "amber"},
                ]},
            {   # comedic setup + dramatic pause
                "tts_text": "No code review, zero tests - because pure blind confidence is a strategy, right? Right? [pause: 0.65s] ...DEAD WRONG!",
                "caption": [[["No review", "white"]], [["no tests", "pink"]]],
                "mascot": [{"t": 0, "state": "neutral"}, {"t": 0.4, "state": "smug"},
                           {"t": 3.2, "state": "panic"}, {"t": 5.0, "state": "hype"}],
                "events": [
                    {"t": 0.05, "kind": "clear"},
                    {"t": 0.10, "kind": "cmd", "text": "npm test", "cps": 14},
                    {"t": 0.8, "kind": "out", "rate": 3, "lines": [
                        ["0 tests found. 0 failures.", "green"],
                        ["Ship it.", "amber"]]},
                    {"t": 2.0, "kind": "flash", "dur": 0.9,
                     "text": "coffee_level=0%  // refill required", "color": "amber"},
                ]},
            {   # everything on fire
                "tts_text": "Now prod is on fire, PagerDuty is screaming, and you're googling how to fake your own death!",
                "caption": [[["Database on fire", "white"]], [["manager calling", "pink"]]],
                "mascot": [{"t": 0, "state": "panic"}, {"t": 1.5, "state": "skull"}],
                "events": [
                    {"t": 0.05, "kind": "clear"},
                    {"t": 0.10, "kind": "cmd", "text": "kubectl logs database-0 --tail=3", "cps": 30},
                    {"t": 1.3, "kind": "out", "rate": 3, "lines": [
                        ["FATAL: disk full", "red"],
                        ["FATAL: backup is a myth", "red"],
                        ["slack: @manager is calling", "amber"]]},
                    {"t": 2.2, "kind": "flash", "dur": 1.0,
                     "text": "rm -rf /social_life --no-preserve-root", "color": "amber"},
                ]},
            {   # the Friday rule -> flows into beat 1 of the next loop
                "tts_text": "And that, my friend, is why you never push shit to prod on a Friday",
                "caption": [[["Never push", "white"]], [["on a Friday", "pink"]]],
                "mascot": [{"t": 0, "state": "neutral"}, {"t": 1.0, "state": "hype"}],
                "events": [
                    {"t": 0.05, "kind": "clear"},
                    {"t": 0.10, "kind": "cmd", "text": "git log --oneline -1", "cps": 20},
                    {"t": 0.9, "kind": "out", "rate": 3, "lines": [
                        ["f4a2b1c hotfix (do not revert)", "amber"],
                        ["pushed 2 minutes ago", "dim"]]},
                    {"t": 1.8, "kind": "flash", "dur": 0.9,
                     "text": "TODO: blame the intern (there is no intern)", "color": "amber"},
                ]},
        ],
    }
