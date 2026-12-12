"""ASS captions with libass: boxed text, safe margins, word pop.

No colorkey and no PNG fallback. If libass is missing the render fails loudly
(probe checks for `ass`), instead of silently drawing a black box.
"""
from __future__ import annotations

from pathlib import Path

from cutflow.core.timeline import Timeline

FONT = "Montserrat"


def _fmt(seconds: float) -> str:
    s = max(0.0, float(seconds))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    return f"{h}:{m:02d}:{s % 60:05.2f}"


def _safe(text: str) -> str:
    return str(text).replace("{", "(").replace("}", ")").replace("\r", " ").replace("\n", " ").strip()


def _style(width: int, height: int, kind: str) -> tuple[str, int, int, int, int, int]:
    vertical = height > width
    font = 84 if vertical else 54
    margin_lr = int(width * 0.08)
    margin_v = int(height * 0.11) if vertical else int(height * 0.07)
    box = 14 if vertical else 10
    max_chars = 18 if vertical else 44
    return ("Pop" if kind == "pop" else "Clean"), font, margin_lr, margin_v, box, max_chars


def _header(width: int, height: int, kind: str) -> str:
    name, font, margin_lr, margin_v, box, _ = _style(width, height, kind)
    # BorderStyle 4 draws a uniform translucent box instead of a hard outline.
    # That is the halo fix: no glyph-shaped dark ring over a mid-gray frame.
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: {name},{FONT},{font},&H00FFFFFF,&H000000FF,&H66000000,&H00000000,-1,0,0,0,100,100,0,0,4,{box},0,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def _wrap(words: list[str], max_chars: int) -> str:
    lines, cur = [], ""
    for word in words:
        candidate = f"{cur} {word}".strip()
        if cur and len(candidate) > max_chars:
            lines.append(cur)
            cur = word
        else:
            cur = candidate
    if cur:
        lines.append(cur)
    return r"\N".join(lines[:2])


def segments_to_ass(segments: list[dict], width: int = 1080, height: int = 1920,
                    style: str = "pop") -> str:
    name, _, _, _, _, max_chars = _style(width, height, style)
    max_words = 4 if height > width else 8
    out = [_header(width, height, style)]
    for seg in sorted(segments, key=lambda s: float(s.get("start", 0))):
        words = [w for w in (seg.get("words") or []) if _safe(w.get("word", ""))]
        start = float(seg.get("start", 0))
        end = max(start + 0.08, float(seg.get("end", start + 0.5)))
        if not words:
            text = _safe(seg.get("text") or "")
            if text:
                out.append(f"Dialogue: 0,{_fmt(start)},{_fmt(end)},{name},,0,0,0,,{_wrap(text.split(), max_chars)}")
            continue
        for page_start in range(0, len(words), max_words):
            page = words[page_start:page_start + max_words]
            tokens = [_safe(w["word"]) for w in page]
            text = _wrap(tokens, max_chars)
            if style != "pop":
                p_start = max(start, float(page[0].get("start", start)))
                p_end = min(end + 0.02, float(page[-1].get("end", end)))
                if p_end - p_start < 0.08:
                    p_end = p_start + 0.08
                out.append(f"Dialogue: 0,{_fmt(p_start)},{_fmt(p_end)},{name},,0,0,0,,{text}")
                continue
            for k, word in enumerate(page):
                w_start = max(start, float(word.get("start", start)))
                nxt = page[k + 1] if k + 1 < len(page) else None
                w_end = float(word.get("end", w_start + 0.2))
                if nxt is not None:
                    w_end = min(w_end, float(nxt.get("start", w_end)))
                w_end = max(w_start + 0.08, w_end)
                marked = [t if j != k else r"{\c&H00D7FF&\fscx108\fscy108}" + t + r"{\r}"
                          for j, t in enumerate(tokens)]
                out.append(f"Dialogue: 0,{_fmt(w_start)},{_fmt(w_end)},{name},,0,0,0,,"
                           f"{_wrap(marked, max_chars)}")
    return "\n".join(out) + "\n"


def remap_source_events(tl: Timeline, events: list[dict]) -> list[dict]:
    """Shift transcript events (source time) onto the edited timeline.

    Each segment contributes the words that fall inside its source window,
    shifted so `seg.start` maps to `seg.src_in`. This is what makes captions
    match a jump-cut or reordered edit instead of the raw file's clock.
    """
    out: list[dict] = []
    for seg in tl.segments:
        seg_end = seg.src_in + seg.dur
        for ev in events:
            if ev.get("src") and Path(str(ev["src"])).resolve() != seg.src:
                continue
            ev_start = float(ev.get("start", 0))
            ev_end = float(ev.get("end", ev_start))
            if ev_end <= seg.src_in or ev_start >= seg_end:
                continue
            shift = seg.start - seg.src_in
            words = []
            for w in ev.get("words") or []:
                ws, we = float(w.get("start", 0)), float(w.get("end", 0))
                if we <= seg.src_in or ws >= seg_end:
                    continue
                words.append({
                    "word": w.get("word", ""),
                    "start": max(seg.src_in, ws) + shift,
                    "end": min(seg_end, we) + shift,
                })
            text = " ".join(w["word"] for w in words) or str(ev.get("text") or "")
            if not text.strip():
                continue
            out.append({
                "start": max(seg.src_in, ev_start) + shift,
                "end": min(seg_end, ev_end) + shift,
                "text": text, "words": words,
            })
    out.sort(key=lambda e: e["start"])
    # A word cannot be spoken twice at the same output time.
    dedup, seen = [], set()
    for ev in out:
        key = (round(ev["start"], 2), ev["text"])
        if key not in seen:
            seen.add(key)
            dedup.append(ev)
    return dedup


def write_ass(segments: list[dict], out: Path, width: int, height: int, style: str = "pop") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(segments_to_ass(segments, width, height, style), encoding="utf-8")
    return out


def fonts_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "assets" / "fonts"
