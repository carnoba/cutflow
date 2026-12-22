"""Word-by-word spring-pop kinetic captions (boxless 2-3 word bursts).

Wired into ``cutflow.explainer.reel.draw_captions`` (PIL path) and
``cutflow.captions_cli`` via the ``kinetic_pop`` preset (ASS path).
"""
from __future__ import annotations

import math
import re

from PIL import Image, ImageDraw

# neon highlights
POWER_RED = {"CRASH", "DELETE", "DELETED", "BROKE", "HACK", "NULL", "FIRE", "PSYCHOPATH", "FIRED"}
POWER_YELLOW = {"PROD", "PRODUCTION", "FREE", "ZERO", "FRIDAY", "INTERN"}
CODE_TOKENS = {"git", "rm", "sudo", "docker", "deploy", "--force", "npm", "kubectl", "pip",
               "brew", "winget", "win-get"}
COL_BASE = (248, 250, 252)
COL_POWER_RED = (255, 59, 59)
COL_POWER_YELLOW = (255, 230, 0)
COL_CODE = (0, 245, 212)

BOUNCE = 0.24       # 1.0 -> 1.24 -> 1.0
BOUNCE_SECS = 0.06   # ~3 frames @ 60 fps

# platform-safe caption masking (styling/highlights are preserved)
PROFANITY_MASK = {
    "fucking": "f*cking", "fuck": "f*ck", "fucked": "f*cked", "fucker": "f*cker",
    "fucks": "f*cks", "motherfucker": "m*therf*cker", "shit": "sh*t", "shitty": "sh*tty",
    "dumbass": "d*mbass", "bitch": "b*tch", "asshole": "a**hole", "ass": "a**",
}
# spoken spellings that should read cleanly on screen
DISPLAY_FIXES = {"win-get": "winget"}


def mask_word(word: str, mask: bool = True) -> str:
    """Display text for one caption word: profanity masked, spoken spellings cleaned."""
    m = re.match(r"^([^A-Za-z0-9]*)([A-Za-z0-9'\-]+)([^A-Za-z0-9]*)$", word)
    if not m:
        return word
    pre, core, post = m.groups()
    fixed = DISPLAY_FIXES.get(core.lower(), core)
    if not mask:
        return pre + fixed + post
    low = fixed.lower()
    if low in PROFANITY_MASK:
        masked = PROFANITY_MASK[low]
        if fixed.isupper():
            masked = masked.upper()
        elif fixed[:1].isupper():
            masked = masked[:1].upper() + masked[1:]
        return pre + masked + post
    return pre + fixed + post


def word_color(word: str) -> tuple[int, int, int]:
    key = word.strip(".,!?:;\"'()[]").upper()
    if key in POWER_RED:
        return COL_POWER_RED
    if key in POWER_YELLOW:
        return COL_POWER_YELLOW
    if key.lower() in CODE_TOKENS:
        return COL_CODE
    return COL_BASE


def spring_scale(age: float, amount: float = BOUNCE) -> float:
    """3-frame spring bounce: 1.0 -> 1+amount -> 1.0 over BOUNCE_SECS."""
    if age < 0 or age >= BOUNCE_SECS:
        return 1.0
    return 1.0 + amount * math.sin(math.pi * age / BOUNCE_SECS)


def merge_tokens(words: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Join version/decimal tokens so ``GPT-6.3`` never renders as ``GPT-6 . 3``."""
    out: list[tuple[str, float]] = []
    for text, start in words:
        if out:
            prev, pstart = out[-1]
            join = (
                (prev.endswith(("-", ".")) and text[:1].isdigit())
                or (prev[-1:].isdigit() and re.fullmatch(r"[.\-]\d+.*", text) is not None)
                or (text == "." and prev[-1:].isalnum())
            )
            if join:
                out[-1] = (prev + text, pstart)
                continue
        out.append((text, start))
    return out


def punctuate(words: list[tuple[str, float]], text: str) -> list[tuple[str, float]]:
    """Re-attach sentence punctuation from the script to bare TTS word tokens.

    Edge TTS reports words without punctuation (``BOM``), which makes bursts read
    flat. Walk the script tokens in order and copy each token's trailing
    punctuation (``.?!,;:``) onto the matching spoken word. Spelled-out acronyms
    (``E O L``) match as a short run and keep the last token's punctuation.
    Words without a confident match are untouched.
    """
    src = [tok for tok in re.sub(r"\[pause:[^\]]*\]", " ", text).split() if tok]
    out: list[tuple[str, float]] = []
    si = 0
    for word, start in words:
        key = re.sub(r"[^a-z0-9]", "", word.lower())
        punct = ""
        if key:
            for j in range(si, min(len(src), si + 12)):
                acc = ""
                for k in range(j, min(len(src), j + 4)):
                    acc += re.sub(r"[^a-z0-9]", "", src[k].lower())
                    if acc == key:
                        m = re.search(r"([.?!,;:]+)$", src[k])
                        punct = m.group(1) if m else ""
                        if k > j:  # initialism run (R. M. S. E.): dots are not sentence ends
                            punct = re.sub(r"^\.+", "", punct)
                        si = k + 1
                        break
                    if not key.startswith(acc):
                        break
                if si > j:
                    break
        if punct and not re.search(r"[.?!,;:]$", word):
            word += punct
        out.append((word, start))
    return out


def draw_karaoke_pill(frame: Image.Image, f: dict, words: list[tuple[str, float]], t: float,
                      y: int, colors: dict | None = None, max_words: int = 4) -> bool:
    """Bottom dark pill with the live 3-5 word chunk and a mint highlight on the spoken word."""
    toks = merge_tokens(words)
    if not toks:
        return False
    chunks: list[list[tuple[str, float]]] = []
    cur: list[tuple[str, float]] = []
    for word, start in toks:
        if cur and (len(cur) >= max_words or start - cur[-1][1] > 0.9):
            chunks.append(cur)
            cur = []
        cur.append((word, start))
    if cur:
        chunks.append(cur)
    active = chunks[0]
    for ch in chunks:
        if t >= ch[0][1] - 1e-6:
            active = ch
    p = min(1.0, max(0.0, (t - active[0][1]) / 0.10))
    if p <= 0.01:
        return True
    th = colors or {}
    ink = th.get("ink", (17, 24, 39))
    mint = th.get("mint", (45, 212, 191))
    w = frame.size[0]
    probe = ImageDraw.Draw(frame)
    font = f["mono_s"]
    space = probe.textlength(" ", font=font)
    widths = [probe.textlength(wd, font=font) for wd, _ in active]
    total = sum(widths) + space * (len(active) - 1)
    ph = 64
    pw = total + 56
    px, py = (w - pw) / 2, float(y)
    tile = Image.new("RGBA", (int(pw) + 12, ph + 14), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([6, 12, pw + 6, ph + 8], radius=ph / 2, fill=(15, 23, 42, 40))
    td.rounded_rectangle([6, 6, pw + 6, ph + 2], radius=ph / 2, fill=ink + (242,))
    ci = 0
    for k, (_wd, st) in enumerate(active):
        if t >= st - 1e-6:
            ci = k
    xx = 6 + 28
    for k, ((wd, _st), wd_w) in enumerate(zip(active, widths)):
        td.text((xx, 6 + (ph - (font.size + 4)) / 2), wd, font=font,
                fill=(mint if k == ci else (255, 255, 255)) + (255,))
        xx += wd_w + space
    frame.paste(tile, (int(px) - 6, int(py) - 6), tile)
    return True


def draw_headline(frame: Image.Image, f: dict, segments, t: float, y: int,
                  colors: dict | None = None, since: float = 0.0) -> bool:
    """Short editorial hook built from styled segments (plain / accent / rust)."""
    if not segments:
        return False
    th = colors or {}
    ink = th.get("ink", (17, 24, 39))
    hi = th.get("caption_hi", (13, 148, 136))
    rust = th.get("accent2", (234, 88, 12))
    base_font = f.get("headline") or f["caption"]
    acc_font = f.get("headline_i") or base_font
    tokens = []
    for seg in segments:
        text, style = (seg + ["plain"])[:2] if isinstance(seg, list) else (seg, "plain")
        for word in str(text).split():
            if style == "accent":
                tokens.append((word, acc_font, hi))
            elif style == "rust":
                tokens.append((word, acc_font, rust))
            else:
                tokens.append((word, base_font, ink))
    w = frame.size[0]
    max_w = w - 136
    probe = ImageDraw.Draw(frame)
    space = probe.textlength(" ", font=base_font)
    lines, line, line_w = [], [], 0.0
    for word, font, col in tokens:
        wd = probe.textlength(word, font=font)
        if line and line_w + space + wd > max_w:
            lines.append(line)
            line, line_w = [], 0.0
        if line:
            line_w += space
        line.append((word, font, col, wd))
        line_w += wd
    if line:
        lines.append(line)
    lines = lines[:2]
    p = 1 - (1 - min(1.0, max(0.0, (t - since) / 0.20))) ** 3
    if p <= 0.01:
        return True
    line_h = int(getattr(base_font, "size", 64) * 1.16)
    tile = Image.new("RGBA", (w, 30 + line_h * len(lines)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    yy = int((1 - p) * 12)
    for ln in lines:
        total = sum(x[3] for x in ln) + space * (len(ln) - 1)
        xx = (w - total) / 2
        for word, font, col, wd in ln:
            td.text((xx, yy), word, font=font, fill=col + (int(255 * p),))
            xx += wd + space
        yy += line_h
    frame.paste(tile, (0, int(y)), tile)
    return True


def draw_editorial(frame: Image.Image, f: dict, words: list[tuple[str, float]], t: float,
                   y: int, accents=(), colors: dict | None = None,
                   upper: bool = False, rust=()) -> bool:
    """Top headline block as the *only* caption layer (no bottom subtitle).

    One phrase is live at a time and is cleared before the next enters, so
    simultaneous sentences can never overlap. Accent words are set in italic
    serif with the theme highlight colour. Returns False when nothing is due.
    """
    toks = merge_tokens(words)
    if not toks:
        return False
    phrases: list[list[tuple[str, float]]] = []
    cur: list[tuple[str, float]] = []
    for word, start in toks:
        cur.append((word, start))
        if (word[-1:] in ".?!" and len(cur) >= 2) or len(cur) >= 12:
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)
    active = phrases[0]
    for i, ph in enumerate(phrases):
        # a very short phrase (e.g. "And it's free.") still gets a readable beat
        hold = max(0.0, 0.45 - (ph[0][1] - phrases[i - 1][0][1])) if i > 0 else 0.0
        if t >= ph[0][1] + hold - 1e-6:
            active = ph
    x = min(1.0, max(0.0, (t - active[0][1]) / 0.12))
    p = 1 - (1 - x) ** 3
    if p <= 0.01:
        return True
    th = colors or {}
    ink = th.get("ink", (17, 24, 39))
    hi = th.get("caption_hi", (29, 116, 216))
    w = frame.size[0]
    margin = 72
    max_w = w - 2 * margin
    base_font = f.get("headline") or f["caption"]
    acc_font = f.get("headline_i") or base_font
    acc_keys = [re.sub(r"[^a-z0-9]", "", str(a).lower()) for a in accents]
    rust_keys = [re.sub(r"[^a-z0-9]", "", str(a).lower()) for a in rust]
    probe = ImageDraw.Draw(frame)
    space = probe.textlength(" ", font=base_font)

    def style(word: str):
        key = re.sub(r"[^a-z0-9]", "", word.lower())
        for a in rust_keys:
            if a and (key == a or key.startswith(a) or a.startswith(key)):
                return acc_font, th.get("accent2", hi), True
        for a in acc_keys:
            if a and (key == a or key.startswith(a) or a.startswith(key)):
                return acc_font, hi, True
        return base_font, ink, False

    lines: list[list[tuple[str, object, tuple, float]]] = []
    line: list[tuple[str, object, tuple, float]] = []
    line_w = 0.0
    for word, _st in active:
        font, col, accented = style(word)
        disp = word.upper() if (upper and not accented) else word
        wd = probe.textlength(disp, font=font)
        if line and line_w + space + wd > max_w:
            lines.append(line)
            line, line_w = [], 0.0
        if line:
            line_w += space
        line.append((disp, font, col, wd))
        line_w += wd
    if line:
        lines.append(line)
    lines = lines[:3]
    line_h = int(getattr(base_font, "size", 64) * 1.16)
    tile = Image.new("RGBA", (w, 40 + line_h * len(lines)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    yy = 12 + int((1 - p) * 16)
    for ln in lines:
        total = sum(x[3] for x in ln) + space * (len(ln) - 1)
        xx = (w - total) / 2
        for disp, font, col, wd in ln:
            td.text((xx, yy), disp, font=font, fill=col + (int(255 * p),))
            xx += wd + space
        yy += line_h
    frame.paste(tile, (0, int(y) - 12), tile)
    return True


def bursts(words: list[tuple[str, float]], max_words: int = 3,
           max_span: float = 1.7,
           pauses: list[tuple[float, float]] | None = None) -> list[dict]:
    """Group (word, start) into 2-3 word bursts with start/end times.

    A burst never spans a protected pause: words before ``[pause: Xs]`` and
    words after it are separate bursts.
    """
    words = merge_tokens(words)
    out: list[dict] = []
    cur: list[tuple[str, float]] = []
    for i, (text, start) in enumerate(words):
        crosses = bool(cur and pauses) and any(cur[-1][1] < p0 < start for p0, _ in pauses or [])
        if cur and (crosses or len(cur) >= max_words or start - cur[0][1] > max_span):
            out.append(cur)
            cur = []
        cur.append((text, start))
    if cur:
        out.append(cur)
    res = []
    for i, group in enumerate(out):
        nxt = out[i + 1][0][1] if i + 1 < len(out) else group[-1][1] + 0.6
        res.append({"words": group, "start": group[0][1], "end": nxt})
    return res


_FONT_CACHE: dict[tuple[int, int], object] = {}


def _scaled_font(font, px: int):
    key = (id(font), int(px))
    if key not in _FONT_CACHE:
        try:
            _FONT_CACHE[key] = font.font_variant(size=int(px))
        except Exception:
            _FONT_CACHE[key] = font
    return _FONT_CACHE[key]


def layout_slots(widths: list[float], space_w: int = 28) -> tuple[list[tuple[float, float]], float]:
    """Fixed centre slots sized for the peak spring scale, so pops never collide.

    Each word gets a slot of ``width * (1 + BOUNCE)`` and slots are separated by
    ``space_w``; a word at any scale up to the peak stays inside its slot.
    Returns [(slot_x, slot_w)], total_width.
    """
    gap = max(int(space_w), 34)
    slots = [(wd * (1.0 + BOUNCE), gap) for wd in widths]
    total = sum(s for s, _ in slots) + gap * max(0, len(slots) - 1)
    out, x = [], 0.0
    for sw, _ in slots:
        out.append((x, sw))
        x += sw + gap
    return out, total


def draw(frame: Image.Image, f: dict, words: list[tuple[str, float]], t: float,
         y: int, max_words: int = 3, pauses: list[tuple[float, float]] | None = None,
         mask: bool = False) -> bool:
    """Draw the active word burst centred at ``y``. Returns False when idle."""
    if not words:
        return False
    groups = bursts(words, max_words=max_words, pauses=pauses)
    active = None
    for g in groups:
        if g["start"] - 1e-6 <= t < g["end"]:
            active = g
            break
    if active is None:
        return False
    orig = f["caption"]
    base_size = int(getattr(orig, "size", 86) or 86)
    d = ImageDraw.Draw(frame)
    widths = [d.textlength(w, font=orig) for w, _ in active["words"]]
    space_w = max(28, int(round(orig.getlength(" "))))
    slots, total = layout_slots(widths, space_w)
    fit = min(1.0, int(frame.size[0] * 0.80) / max(1.0, total))
    fit_size = max(24, int(base_size * fit))
    line_w = total * fit
    x0 = frame.size[0] / 2 - line_w / 2
    for (word, start), wd, (sx, sw) in zip(active["words"], widths, slots):
        sc = spring_scale(t - start)
        font = _scaled_font(orig, round(fit_size * sc))
        col = word_color(word)
        shown = mask_word(word, mask)
        drawn_w = wd * fit * sc
        x = x0 + (sx + sw / 2) * fit - drawn_w / 2
        yy = y - (font.size - base_size) * 0.6
        if sc > 1.02:  # soft glow while popping
            glow = Image.new("RGBA", frame.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).text((x, yy), shown, font=font,
                                     fill=col + (int(90 * (sc - 1.0) / BOUNCE),))
            frame.paste(glow, (0, 0), glow)
        d.text((x, yy), shown, font=font, fill=col)
    return True


# ---------------------------------------------------------------- ASS (captions_cli)
def _ass_color(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    return f"&H{b:02X}{g:02X}{r:02X}&"


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: KineticPop,Montserrat,86,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,-1,0,0,0,100,100,0,0,1,3,2,2,80,80,{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _ass_ts(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def to_ass(words: list[tuple[str, float]], width: int = 1080, height: int = 1920,
           max_words: int = 3, margin_v: int | None = None,
           pauses: list[tuple[float, float]] | None = None, mask: bool = True) -> str:
    mv = margin_v if margin_v is not None else int(height * 0.14)
    out = [ASS_HEADER.format(w=width, h=height, mv=mv)]
    for g in bursts(words, max_words=max_words, pauses=pauses):
        parts = []
        for j, (word, start) in enumerate(g["words"]):
            col = _ass_color(word_color(word))
            delay = int(max(0.0, start - g["start"]) * 1000)
            tag = (f"{{\\c{col}\\fscx80\\fscy80"
                   f"\\t({delay},{delay + 40},\\fscx124\\fscy124)"
                   f"\\t({delay + 40},{delay + 80},\\fscx100\\fscy100)}}")
            parts.append(tag + mask_word(word, mask).replace("{", "(").replace("}", ")"))
        out.append(f"Dialogue: 0,{_ass_ts(g['start'])},{_ass_ts(g['end'])},KineticPop,,0,0,0,,{' '.join(parts)}")
    return "\n".join(out) + "\n"
