from __future__ import annotations

import json
import re
from pathlib import Path

PROFANITY = {"fuck","shit","bitch","asshole","dick","pussy","cunt","nigger","faggot"}
DANGEROUS = {"kill","suicide","bomb","gun","knife","attack","nazi","terror","self-harm","overdose"}
POLICY_WORDS = PROFANITY | DANGEROUS


def scan_transcript_policy(transcript_segments: list[dict]) -> list[dict]:
    flags = []
    for seg in transcript_segments or []:
        text = str(seg.get("text", ""))
        low = text.lower()
        hits = [w for w in POLICY_WORDS if re.search(rf"\b{re.escape(w)}\b", low)]
        if hits:
            sev = "high" if any(w in DANGEROUS for w in hits) else "medium"
            flags.append({
                "type": "policy_risk",
                "start": round(float(seg.get("start", 0.0)), 3),
                "end": round(float(seg.get("end", 0.0)), 3),
                "severity": sev,
                "reason": f"transcript contains flagged terms: {', '.join(sorted(set(hits)))}",
                "text_preview": text[:140],
                "suggested_action": "review_trim_or_mute",
            })
    return flags


def scan_music_likelihood(dom: dict) -> list[dict]:
    """Heuristic: long non-speech segments with steady mid/high audio energy likely contain music."""
    flags = []
    nodes = dom.get("nodes", [])
    for n in nodes:
        if n.get("node_type") == "dead_air":
            continue
        transcript = (n.get("transcript") or "").strip()
        dur = float(n.get("duration", 0.0))
        ae = float(n.get("audio_energy_db", -99.0))
        ms = float(n.get("motion_score", 0.0))
        # music-like: no/low speech, sustained energy, not silent
        if dur >= 6.0 and len(transcript) < 8 and ae > -28.0:
            flags.append({
                "type": "copyright_music_candidate",
                "start": round(float(n.get("start", 0.0)), 3),
                "end": round(float(n.get("end", 0.0)), 3),
                "reason": "sustained non-speech audio energy (possible background music/song)",
                "audio_energy_db": round(ae, 2),
                "suggested_action": "trim_or_demucs_keep_voice_strip_music",
            })
    # merge adjacent
    merged = []
    for f in flags:
        if merged and f["start"] <= merged[-1]["end"] + 2.0:
            merged[-1]["end"] = max(merged[-1]["end"], f["end"])
        else:
            merged.append(f)
    return merged


def scan_policy_and_copyright(dom: dict, transcript_segments: list[dict] | None = None) -> dict:
    transcript = transcript_segments or []
    # also pull transcript from dom nodes
    if not transcript:
        for n in dom.get("nodes", []):
            t = (n.get("transcript") or "").strip()
            if t:
                transcript.append({"start": n.get("start", 0.0), "end": n.get("end", 0.0), "text": t})
    policy_flags = scan_transcript_policy(transcript)
    music_flags = scan_music_likelihood(dom)
    return {"copyright_music_flags": music_flags, "platform_policy_flags": policy_flags}
