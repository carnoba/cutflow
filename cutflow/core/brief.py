"""Deterministic plain-language edit brief -> studio settings.

No LLM. Keyword/number matching only, so the same brief always yields the same
settings. Handles common English and Urdu/Hindi cues.
"""
from __future__ import annotations

import re
from typing import Any

from cutflow.core.captions import DEFAULT_STYLE, STYLE_NAMES

# Real color presets from cutflow.color_grade (kept as strings, validated there).
COLOR_ALIASES = {
    "natural": "neutral", "natural clean": "neutral", "clean": "saas_crisp",
    "saas": "saas_crisp", "crisp": "saas_crisp",
    "warm": "kodak_warm", "warm cinematic": "kodak_warm", "cinematic": "kodak_warm",
    "golden": "golden_hour", "golden hour": "golden_hour",
    "teal": "teal_orange", "teal and orange": "teal_orange", "teal & orange": "teal_orange",
    "moody": "moody_forest", "dark moody": "moody_forest", "dark": "moody_forest",
    "noir": "noir_contrast", "black and white": "noir_contrast", "bw": "noir_contrast",
    "anime": "anime_vivid", "vivid": "anime_vivid",
    "phonk": "phonk_dark", "neon": "cyberpunk_neon", "cyberpunk": "cyberpunk_neon",
    "bleach": "bleach_bypass",
    # Urdu/Hindi hints
    "garam": "kodak_warm", "thanda": "teal_orange", "safed siyah": "noir_contrast",
}

CAPTION_ALIASES = {
    "active pill": "active_pill", "active_pill": "active_pill",
    "clean text": "clean_outline", "no box": "clean_outline", "without black box": "clean_outline",
    "boxless": "clean_outline", "clean": "clean_outline", "outline": "clean_outline",
    "minimal": "minimal_shadow", "shadow only": "minimal_shadow",
    "tiktok": "tiktok_pop", "pop": "tiktok_pop", "reel": "tiktok_pop",
    "hormozi": "hormozi_bold", "bold": "hormozi_bold", "viral": "hormozi_bold",
    "karaoke": "karaoke_glow", "glow": "karaoke_glow",
    "cinematic text": "cinematic_serif", "serif": "cinematic_serif", "documentary": "cinematic_serif",
    "pill": "soft_pill", "badge": "soft_pill",
    "boxed": "boxed_classic", "black box": "boxed_classic", "classic box": "boxed_classic",
    # Urdu/Hindi
    "saaf": "clean_outline", "bina box": "clean_outline", "bina dabba": "clean_outline",
}

TRANSITION_ALIASES = {
    "hard cut": "cut", "hard cuts": "cut", "clean cut": "cut", "clean cuts": "cut",
    "cut": "cut", "no transition": "cut",
    "dissolve": "dissolve", "smooth": "fade", "fade": "fade",
    "whip": "slideleft", "slide": "slideleft", "wipe": "wipeleft",
}

MENU = [
    ("Caption style", [
        "1. clean_outline (default) — clean text, no black box",
        "2. minimal_shadow — editorial thin shadow",
        "3. tiktok_pop — bold word pop + warm highlight",
        "4. hormozi_bold — punchy uppercase keywords",
        "5. karaoke_glow — word-by-word color sweep",
        "6. cinematic_serif — documentary lower caption",
        "7. soft_pill — translucent badge for noisy backgrounds",
        "8. boxed_classic — solid box (only when asked)",
        "9. none — no subtitles",
    ]),
    ("Intro / outro", [
        "a. kinetic intro (title + subtitle)", "b. cold open (no intro)",
        "c. animated outro", "d. no intro/outro",
    ]),
    ("Pacing / transitions", [
        "tight (fast cuts, punch-ins)", "medium (balanced)",
        "calm (longer shots, smooth fades)", "hard cuts only",
    ]),
    ("Color grade", [
        "natural clean", "warm cinematic", "teal & orange", "dark moody",
        "anime vivid", "phonk dark", "noir B/W",
    ]),
    ("Audio / music", [
        "keep voice untouched", "add low chill bed", "duck music under speech",
        "strip/remove copyrighted music section",
    ]),
    ("Privacy / blur", [
        "blur screen/phone at mm:ss", "pixelate card/face at mm:ss-mm:ss",
        "none",
    ]),
]


def menu_text() -> str:
    lines = ["cutflow studio options (reply with numbers/letters or plain language):"]
    for title, opts in MENU:
        lines.append(f"\n{title}:")
        lines.extend(f"  - {o}" for o in opts)
    lines.append("\nExample: 'clean text without black box, warm cinematic, tight cuts, keep voice untouched'")
    lines.append("Urdu example: 'saaf captions bina box, garam rang, tez cuts, awaaz jaisi hai waise rakho'")
    return "\n".join(lines)


def _has(b: str, *phrases: str) -> bool:
    return any(p in b for p in phrases)


def _find_caption_style(b: str) -> str | None:
    if _has(b, "no subtitle", "no captions", "without subtitle", "caption off", "subtitles off", "no subs"):
        return "none"
    # longest aliases first to avoid "clean" beating "clean text"
    for alias in sorted(CAPTION_ALIASES, key=len, reverse=True):
        if alias in b:
            return CAPTION_ALIASES[alias]
    for name in STYLE_NAMES:
        if name in b:
            return name
    return None


def _find_color(b: str) -> str | None:
    for alias in sorted(COLOR_ALIASES, key=len, reverse=True):
        if alias in b:
            return COLOR_ALIASES[alias]
    return None


def _find_transition(b: str) -> str | None:
    for alias in sorted(TRANSITION_ALIASES, key=len, reverse=True):
        if alias in b:
            return TRANSITION_ALIASES[alias]
    return None


def _parse_seconds(text: str) -> float | None:
    m = re.search(r"(\d+):(\d{2})(?::(\d{2}))?", text)
    if m:
        if m.group(3):
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        return int(m.group(1)) * 60 + int(m.group(2))
    return None


def _parse_blur_regions(b: str) -> list[dict[str, Any]]:
    regions: list[dict[str, Any]] = []
    # "blur phone screen at 01:20" / "pixelate bank card 1:20-1:26"
    for m in re.finditer(
        r"(blur|pixelate)\s+(?:the\s+)?(?P<target>bank card|phone screen|screen|phone|card|face|address|id|region)?"
        r"[\s\w-]*?(?:at\s*)?(?P<start>\d+:\d{2}(?::\d{2})?)"
        r"(?:\s*[-to]+\s*(?P<end>\d+:\d{2}(?::\d{2})?))?",
        b,
    ):
        target = (m.group("target") or "region").strip()
        style = "pixelate" if m.group(1) == "pixelate" or target in {"card", "bank card"} else "gaussian"
        start = _parse_seconds(m.group("start")) or 0.0
        end = _parse_seconds(m.group("end")) if m.group("end") else start + 6.0
        # safe defaults; user can refine coordinates later
        box = {"screen": (0.2, 0.15, 0.6, 0.55), "phone screen": (0.2, 0.15, 0.6, 0.55),
               "phone": (0.25, 0.2, 0.5, 0.55),
               "card": (0.3, 0.4, 0.4, 0.25), "bank card": (0.3, 0.4, 0.4, 0.25),
               "face": (0.3, 0.1, 0.4, 0.4), "address": (0.15, 0.3, 0.7, 0.3),
               "id": (0.2, 0.25, 0.6, 0.45)}.get(target, (0.35, 0.45, 0.3, 0.2))
        regions.append({"start": start, "end": end, "x": box[0], "y": box[1], "w": box[2], "h": box[3],
                        "style": style, "label": target})
    return regions


def parse_user_brief(text: str) -> dict[str, Any]:
    """Parse a plain-language edit request into concrete cutflow settings."""
    raw = str(text or "").strip()
    b = raw.lower()
    out: dict[str, Any] = {
        "brief": raw,
        "caption_style": DEFAULT_STYLE,
        "captions_enabled": True,
        "intro": {"enabled": False},
        "outro": {"enabled": False},
        "transition": "cut",
        "pacing": "medium",
        "color_preset": "neutral",
        "music": {"mode": "keep", "gain_db": -18.0, "duck_db": -12.0},
        "voice": {"keep_untouched": True},
        "blur_regions": [],
        "aspect": None,
        "target_seconds": None,
        "layout": "fullscreen",
        "cards": [],
        "ui_sfx": False,
        "notes": [],
    }

    cap = _find_caption_style(b)
    if cap == "none":
        out["captions_enabled"] = False
        out["caption_style"] = "none"
    elif cap:
        out["caption_style"] = cap

    color = _find_color(b)
    if color:
        out["color_preset"] = color

    tr = _find_transition(b)
    if tr:
        out["transition"] = tr

    # pacing
    if _has(b, "tight", "fast", "punchy", "tez", "jald", "snappy"):
        out["pacing"] = "tight"
    elif _has(b, "calm", "slow", "relaxed", "dheere", "smooth pacing"):
        out["pacing"] = "calm"
    if _has(b, "punch-in", "punch in", "punchin", "zoom punch"):
        out["punch_ins"] = True

    # intro/outro
    if _has(b, "cold open", "no intro"):
        out["intro"] = {"enabled": False, "style": "cold_open"}
    elif _has(b, "kinetic intro", "intro"):
        out["intro"] = {"enabled": True, "style": "kinetic"}
        m = re.search(r'(?:intro|title)\s+(?:with\s+title\s+|titled\s+|title\s+)?["\']([^"\']+)["\']', raw, re.I)
        if m:
            out["intro"]["title"] = m.group(1).strip()
    if _has(b, "no outro"):
        out["outro"] = {"enabled": False}
    elif _has(b, "outro", "end screen", "animated outro"):
        out["outro"] = {"enabled": True, "style": "animated" if "animated" in b else "clean"}

    # aspect / duration
    if _has(b, "9:16", "vertical", "reel", "shorts", "tiktok"):
        out["aspect"] = "9:16"
    elif _has(b, "16:9", "horizontal", "youtube", "landscape"):
        out["aspect"] = "16:9"
    m = re.search(r"(\d+)\s*(?:s|sec|secs|seconds)\b", b)
    if m:
        out["target_seconds"] = int(m.group(1))
    m = re.search(r"(\d+)\s*(?:m|min|mins|minutes)\b", b)
    if m and out["target_seconds"] is None:
        out["target_seconds"] = int(m.group(1)) * 60

    # audio / music
    if _has(b, "keep voice", "voice untouched", "voice 100%", "awaaz jaisi", "keep talking"):
        out["voice"]["keep_untouched"] = True
    if _has(b, "no music", "remove music", "without music"):
        out["music"]["mode"] = "none"
    elif _has(b, "strip copyrighted", "remove copyrighted", "copyrighted music"):
        out["music"]["mode"] = "strip"
        t = _parse_seconds(b)
        if t is not None:
            out["music"]["strip_from"] = t
    elif _has(b, "add music", "background beat", "bgm", "chill beat", "low beat"):
        out["music"]["mode"] = "add_bed"
        if _has(b, "chill", "low"):
            out["music"]["gain_db"] = -20.0
    if _has(b, "duck", "ducking"):
        out["music"]["duck_db"] = -12.0

    out["blur_regions"] = _parse_blur_regions(b)
    if _has(b, "blur") and not out["blur_regions"]:
        out["notes"].append("blur requested but no timestamp found; add e.g. 'blur screen at 01:20'")

    # layouts / motion cards / UI SFX
    if _has(b, "split screen top card", "split-screen top card", "split top card", "top card layout"):
        out["layout"] = "split_top_card"
    elif _has(b, "pip", "picture in picture", "picture-in-picture", "corner mode", "pip bottom left"):
        out["layout"] = "pip_bottom_left"
    if _has(b, "checklist", "sweeping checklist"):
        out["cards"].append({"kind": "checklist_card"})
    if _has(b, "progress bar"):
        out["cards"].append({"kind": "progress_bar"})
    if _has(b, "counter pop", "counter"):
        out["cards"].append({"kind": "counter_pop"})
    if _has(b, "floating pill", "callout pill"):
        out["cards"].append({"kind": "floating_pill"})
    if _has(b, "cta overlay", "end card", "comment keyword"):
        out["cards"].append({"kind": "cta_overlay"})
    if _has(b, "ui pop sound", "ui sfx", "micro-sfx", "micro sfx", "sound effect", "pop sound", "click sound"):
        out["ui_sfx"] = True

    # numbered menu shortcuts when the user replies with choices like "1,3,a"
    tokens = set(re.findall(r"\b([1-9]|[a-d])\b", b))
    menu_reply = bool(tokens) and len(raw) <= 40
    if menu_reply:
        picks = {
            "1": "clean_outline", "2": "minimal_shadow", "3": "tiktok_pop", "4": "hormozi_bold",
            "5": "karaoke_glow", "6": "cinematic_serif", "7": "soft_pill", "8": "boxed_classic",
            "9": "none",
        }
        for t, name in picks.items():
            if t in tokens:
                out["caption_style"] = name
                out["captions_enabled"] = name != "none"
        if "a" in tokens:
            out["intro"] = {"enabled": True, "style": "kinetic"}
        if "b" in tokens:
            out["intro"] = {"enabled": False, "style": "cold_open"}
        if "c" in tokens:
            out["outro"] = {"enabled": True, "style": "animated"}
        if "d" in tokens:
            out["intro"] = {"enabled": False}
            out["outro"] = {"enabled": False}
    return out
