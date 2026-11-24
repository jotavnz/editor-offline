"""ASS subtitles and on-screen hook text.

Ported from subtitulos_ass.py (word-by-word captions) and texto_gancho.py (fixed text). Security review S-02:
every piece of text that reaches the .ass (transcript words, hook text) goes through ass_escape(); font names
are validated by the style schema; numbers are formatted from float()/int()."""
from __future__ import annotations

import re
import unicodedata

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

_FAMILY_RE = re.compile(r"^[A-Za-z0-9 ]{1,40}$")


def ass_escape(text: str, max_len: int = 200) -> str:
    """Neutralise override tags, braces, backslashes, CR/LF and control characters."""
    t = re.sub("[\x00-\x1f\x7f\x85\u2028\u2029]", " ", str(text))
    t = t.replace("\\", "/").replace("{", "(").replace("}", ")")
    return t[:max_len]


def ts(t: float) -> str:
    cs = max(0, int(round(float(t) * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def norm(w: str) -> str:
    """Word without punctuation, accents and case, to compare with the brand list."""
    t = unicodedata.normalize("NFD", w.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return "".join(c for c in t if c.isalpha())


def style_text(text: str, keep: dict, lower: bool) -> str:
    if not lower:
        return text
    out = []
    for tok in text.split():
        core = "".join(c for c in tok if c.isalpha())
        if core and norm(tok) in keep:
            tok = tok.replace(core, keep[norm(tok)])
        else:
            tok = tok.lower()
        out.append(tok)
    return " ".join(out)


def group_words(words, short: int, keep: dict, lower: bool, max_words: int = 2):
    """Group very short words with the next one (subtitulos_ass.py: 2 words max)."""
    words = [w for w in words if w["word"].strip()]
    groups, i = [], 0
    while i < len(words):
        w = words[i]
        text = w["word"].strip()
        start, end = w["start"], w["end"]
        core = "".join(c for c in text if c.isalpha())
        if (short and max_words >= 2 and len(core) <= short and i + 1 < len(words)
                and not text.endswith((".", ",", "?", "!", ":", ";"))):
            nxt = words[i + 1]
            text = text + " " + nxt["word"].strip()
            end = nxt["end"]
            i += 1
        groups.append((style_text(text, keep, lower), start, end))
        i += 1
    return groups


def hl_color(hex_rgb: str) -> str:
    """#RRGGBB -> ASS &HBBGGRR& (the style schema validates it; checked again here)."""
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", hex_rgb):
        hex_rgb = "#FFE600"
    return ("&H" + hex_rgb[5:7] + hex_rgb[3:5] + hex_rgb[1:3] + "&").upper()


def _style_line(name, family, size, shadow, back):
    if not _FAMILY_RE.match(family):
        raise ValueError("nombre de fuente invalido")
    return (f"Style: {name},{family},{float(size):g},&H00FFFFFF,&H00FFFFFF,&H00000000,{back},0,0,0,0,100,100,0,0,1,0,"
            f"{float(shadow):g},5,40,40,0,1")


def build_ass(width: int, height: int, words, style: dict, fmt_cfg: dict, *, keep_case=(), hook_lines=None,
              hook_duration=None, total_duration=None, highlights=()) -> str:
    """`words` are on the OUTPUT timeline. Returns the .ass text with the caption and hook styles."""
    width, height = int(width), int(height)
    sub, hook = style["subtitles"], style.get("hook_text")
    styles = []
    events = []
    if fmt_cfg.get("subtitles", True):
        size = round(width * float(sub["size_pct_w"]) / 100)
        styles.append(_style_line("Sub", sub["font_family"], size, sub["shadow"], "&H80000000"))
        keep = {norm(k): k for k in keep_case}
        groups = group_words(words, int(sub["short_len"]), keep, bool(sub["lower"]), int(sub["max_words"]))
        x, y = width // 2, int(height * float(fmt_cfg.get("subtitle_y", sub["y"])))
        max_gap = float(sub.get("max_gap", 0.6))
        hl_times = [float(h) for h in highlights]
        hl_tag = "{\\c" + hl_color(style.get("highlights", {}).get("color", "#FFE600")) + "}"
        for idx, (text, s, e) in enumerate(groups):
            s0, e0 = s, e
            if idx + 1 < len(groups):
                nxt = groups[idx + 1][1]
                e = nxt if nxt - e <= max_gap else e
            hl = any(s0 - 0.001 <= h <= e0 + 0.001 for h in hl_times)
            tag = hl_tag if hl else ""
            events.append(f"Dialogue: 0,{ts(s)},{ts(e)},Sub,,0,0,0,,{{\\pos({x},{y})}}{tag}{ass_escape(text)}")
    if hook_lines and hook and fmt_cfg.get("hook_text"):
        hcfg = fmt_cfg["hook_text"]
        size = round(width * float(hook["size_pct_w"]) / 100)
        styles.append(_style_line("Hook", hook["font_family"], size, hook["shadow"], "&H60000000"))
        lines = [ass_escape(l) for l in hook_lines if l.strip()]
        if hcfg.get("upper"):
            lines = [l.upper() for l in lines]
        end = hook_duration if hook_duration is not None else total_duration
        if end is None:
            end = 3600.0
        if total_duration is not None:
            end = min(end, total_duration)
        y = int(height * float(hcfg.get("y", 0.24)))
        events.append(f"Dialogue: 0,{ts(0)},{ts(end)},Hook,,0,0,0,,{{\\pos({width // 2},{y})\\blur1.2}}" + "\\N".join(lines))
    return HEADER.format(w=width, h=height, styles="\n".join(styles)) + "\n".join(events) + "\n"
