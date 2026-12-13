"""ASS captions with libass: eight styles, safe margins, word-level effects.

The default is `clean_outline`: BorderStyle=1, crisp white text with a thin
dark stroke and a soft shadow. There is **no black box** behind the words.
BorderStyle 3/4 (solid/translucent boxes) exist only as explicit styles.

No colorkey and no PNG fallback. If libass is missing the render fails loudly
(probe checks for `ass`), instead of silently drawing a black box.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cutflow.core.timeline import Timeline

FONT = "Montserrat"


@dataclass(frozen=True)
class CaptionStyle:
    """One libass style. `effect` selects the event layout."""
    name: str
    font: str
    bold: bool
    border: int          # 1 = outline+shadow, 3 = opaque box, 4 = box+outline
    outline: float
    shadow: float
    primary: str
    secondary: str
    outline_color: str
    back_color: str
    spacing: float
    effect: str          # line | word_pop | karaoke
    scale: float = 1.0
    active: str = ""     # active-word colour for word_pop
    uppercase: bool = False
    words_v: int = 4
    words_h: int = 8


def _c(rgb: str, alpha: int = 0x00) -> str:
    """#RRGGBB + ASS alpha (00 opaque, FF transparent) -> &HAABBGGRR."""
    rgb = rgb.lstrip("#")
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


STYLES: dict[str, CaptionStyle] = {
    "clean_outline": CaptionStyle(
        name="Clean", font=FONT, bold=True, border=1, outline=2.2, shadow=1.5,
        primary=_c("FFFFFF"), secondary=_c("FFFFFF"), outline_color=_c("0C0C0C"),
        back_color=_c("000000", 0x70), spacing=0.0, effect="line"),
    "minimal_shadow": CaptionStyle(
        name="Minimal", font=FONT, bold=False, border=1, outline=0, shadow=2.6,
        primary=_c("F2F2F0"), secondary=_c("F2F2F0"), outline_color=_c("000000"),
        back_color=_c("000000", 0x50), spacing=0.5, effect="line"),
    "tiktok_pop": CaptionStyle(
        name="TikTok", font=FONT, bold=True, border=1, outline=2.4, shadow=1.2,
        primary=_c("FFFFFF"), secondary=_c("FFFFFF"), outline_color=_c("0C0C0C"),
        back_color=_c("000000", 0x70), spacing=0.0, effect="word_pop",
        active=_c("FFC83C"), words_v=4, words_h=6),
    "hormozi_bold": CaptionStyle(
        name="Hormozi", font=FONT, bold=True, border=1, outline=2.8, shadow=1.4,
        primary=_c("FFFFFF"), secondary=_c("FFFFFF"), outline_color=_c("0C0C0C"),
        back_color=_c("000000", 0x70), spacing=0.0, effect="word_pop",
        active=_c("B6FF3B"), uppercase=True, scale=1.06, words_v=3, words_h=5),
    "karaoke_glow": CaptionStyle(
        name="Karaoke", font=FONT, bold=True, border=1, outline=2.0, shadow=1.8,
        primary=_c("FFC83C"), secondary=_c("FFFFFF", 0x50),
        outline_color=_c("0C0C0C"), back_color=_c("FFB43C", 0x30),
        spacing=0.0, effect="karaoke", words_v=4, words_h=8),
    "cinematic_serif": CaptionStyle(
        name="Serif", font="Georgia", bold=False, border=1, outline=0, shadow=2.0,
        primary=_c("F4F1EA"), secondary=_c("F4F1EA"), outline_color=_c("000000"),
        back_color=_c("000000", 0x58), spacing=1.6, effect="line", scale=0.92),
    "soft_pill": CaptionStyle(
        name="Pill", font=FONT, bold=True, border=4, outline=12, shadow=0,
        primary=_c("FFFFFF"), secondary=_c("FFFFFF"), outline_color=_c("000000"),
        back_color=_c("000000", 0x66), spacing=0.0, effect="line"),
    "boxed_classic": CaptionStyle(
        name="Boxed", font=FONT, bold=True, border=3, outline=12, shadow=0,
        primary=_c("FFFFFF"), secondary=_c("FFFFFF"), outline_color=_c("000000"),
        back_color=_c("000000", 0x00), spacing=0.0, effect="line"),
    "active_pill": CaptionStyle(
        name="ActivePill", font=FONT, bold=True, border=4, outline=10, shadow=0,
        primary=_c("1A1A1A"), secondary=_c("1A1A1A"), outline_color=_c("FFFFFF"),
        back_color=_c("FFFFFF", 0x00), spacing=0.0, effect="word_pop",
        active=_c("2A7FFF"), words_v=3, words_h=5),
}

STYLE_NAMES: tuple[str, ...] = tuple(STYLES)
ALIASES = {"pop": "tiktok_pop", "clean": "clean_outline",
           "hormozi": "hormozi_bold", "karaoke": "karaoke_glow",
           "default": "clean_outline"}
DEFAULT_STYLE = "clean_outline"


def resolve_style(name: str | None) -> CaptionStyle:
    key = str(name or DEFAULT_STYLE).strip().lower()
    key = ALIASES.get(key, key)
    if key not in STYLES:
        raise ValueError(f"unknown caption style '{name}'. choose from {list(STYLES)}")
    return STYLES[key]


def _fmt(seconds: float) -> str:
    s = max(0.0, float(seconds))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    return f"{h}:{m:02d}:{s % 60:05.2f}"


def _safe(text: str) -> str:
    return str(text).replace("{", "(").replace("}", ")").replace("\r", " ").replace("\n", " ").strip()


def _geometry(width: int, height: int, style: CaptionStyle) -> tuple[int, int, int, int]:
    """font size, left/right margin, vertical margin, max characters."""
    vertical = height > width
    font = int(round((84 if vertical else 54) * style.scale))
    margin_lr = int(width * 0.08)
    margin_v = int(height * 0.11) if vertical else int(height * 0.07)
    max_chars = 18 if vertical else 44
    return font, margin_lr, margin_v, max_chars


def _header(width: int, height: int, style: CaptionStyle) -> str:
    font, margin_lr, margin_v, _ = _geometry(width, height, style)
    bold = -1 if style.bold else 0
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: {style.name},{style.font},{font},{style.primary},{style.secondary},{style.outline_color},{style.back_color},{bold},0,0,0,100,100,{style.spacing},0,{style.border},{style.outline},{style.shadow},2,{margin_lr},{margin_lr},{margin_v},1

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


def _plain_events(name: str, page: list[dict], seg: dict, max_chars: int,
                  start: float, end: float) -> list[str]:
    p_start = max(start, float(page[0].get("start", start)))
    p_end = min(end + 0.02, float(page[-1].get("end", end)))
    if p_end - p_start < 0.08:
        p_end = p_start + 0.08
    text = _wrap([_safe(w["word"]) for w in page], max_chars)
    return [f"Dialogue: 0,{_fmt(p_start)},{_fmt(p_end)},{name},,0,0,0,,{text}"]


def _pop_events(name: str, page: list[dict], style: CaptionStyle, max_chars: int,
                start: float, end: float) -> list[str]:
    tokens = [_safe(w["word"]) for w in page]
    if style.uppercase:
        tokens = [t.upper() for t in tokens]
    out = []
    for k, word in enumerate(page):
        w_start = max(start, float(word.get("start", start)))
        nxt = page[k + 1] if k + 1 < len(page) else None
        w_end = float(word.get("end", w_start + 0.2))
        if nxt is not None:
            w_end = min(w_end, float(nxt.get("start", w_end)))
        w_end = max(w_start + 0.08, w_end)
        active = (r"{\c" + style.active + r"&\fscx124\fscy124"
                  r"\t(0,90,\fscx106\fscy106)}" + tokens[k] + r"{\r}")
        marked = [t if j != k else active for j, t in enumerate(tokens)]
        out.append(f"Dialogue: 0,{_fmt(w_start)},{_fmt(w_end)},{name},,0,0,0,,"
                   f"{_wrap(marked, max_chars)}")
    return out


def _karaoke_event(name: str, page: list[dict], max_chars: int,
                   start: float, end: float) -> str:
    k_start = max(start, float(page[0].get("start", start)))
    k_end = min(end + 0.02, float(page[-1].get("end", end)))
    parts, prev = [], k_start
    for k, word in enumerate(page):
        w_start = float(word.get("start", prev))
        nxt = (float(page[k + 1].get("start", k_end)) if k + 1 < len(page) else k_end)
        cs = max(8, int(round((max(w_start, prev) - prev + (nxt - max(w_start, prev))) * 100)))
        parts.append(r"{\kf" + str(cs) + r"}" + _safe(word["word"]))
        prev = nxt
    return f"Dialogue: 0,{_fmt(k_start)},{_fmt(k_end)},{name},,0,0,0,,{_wrap(parts, max_chars)}"


def _parse_ass_time(ts: str) -> float:
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def normalize_ass_overlaps(ass_text: str, gap: float = 0.02, min_dur: float = 0.08) -> str:
    """Enforce monotonic non-overlapping Dialogue timestamps."""
    lines = ass_text.splitlines()
    out = []
    prev_end = -1.0
    for line in lines:
        if not line.startswith("Dialogue:"):
            out.append(line)
            continue
        parts = line.split(",", 9)
        if len(parts) < 10:
            out.append(line)
            continue
        start = _parse_ass_time(parts[1].strip())
        end = _parse_ass_time(parts[2].strip())
        if start < prev_end:
            start = prev_end
        end = max(start + min_dur, end)
        if end <= start:
            end = start + min_dur
        # clamp to next? handled by next iteration via prev_end; but also ensure this doesn't
        # go backwards. We'll do a two-pass by collecting first.
        out.append((start, end, parts))
        prev_end = end
    # two-pass clamp end against next start
    items = [x for x in out if isinstance(x, tuple)]
    for i in range(len(items) - 1):
        s, e, p = items[i]
        ns, ne, _ = items[i + 1]
        if e > ns - gap:
            e = max(s + min_dur, ns - gap)
        if e <= s:
            e = s + min_dur
        items[i] = (s, e, p)
    it = iter(items)
    final = []
    for line in out:
        if isinstance(line, tuple):
            s, e, p = next(it)
            p[1] = _fmt(s)
            p[2] = _fmt(e)
            final.append(",".join(p))
        else:
            final.append(line)
    return "\n".join(final) + ("\n" if ass_text.endswith("\n") else "")


def segments_to_ass(segments: list[dict], width: int = 1080, height: int = 1920,
                    style: str = DEFAULT_STYLE) -> str:
    st = resolve_style(style)
    _, _, _, max_chars = _geometry(width, height, st)
    max_words = st.words_v if height > width else st.words_h
    out = [_header(width, height, st)]
    for seg in sorted(segments, key=lambda s: float(s.get("start", 0))):
        words = [w for w in (seg.get("words") or []) if _safe(w.get("word", ""))]
        start = float(seg.get("start", 0))
        end = max(start + 0.08, float(seg.get("end", start + 0.5)))
        if not words:
            text = _safe(seg.get("text") or "")
            if text:
                out.append(f"Dialogue: 0,{_fmt(start)},{_fmt(end)},{st.name},,0,0,0,,"
                           f"{_wrap(text.split(), max_chars)}")
            continue
        for page_start in range(0, len(words), max_words):
            page = words[page_start:page_start + max_words]
            if st.effect == "karaoke":
                out.append(_karaoke_event(st.name, page, max_chars, start, end))
            elif st.effect == "word_pop":
                out.extend(_pop_events(st.name, page, st, max_chars, start, end))
            else:
                out.extend(_plain_events(st.name, page, seg, max_chars, start, end))
    return normalize_ass_overlaps("\n".join(out) + "\n")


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


def write_ass(segments: list[dict], out: Path, width: int, height: int,
              style: str = DEFAULT_STYLE) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(segments_to_ass(segments, width, height, style), encoding="utf-8")
    return out


def fonts_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "assets" / "fonts"
