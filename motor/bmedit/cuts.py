"""Cut planning. Logic copied and refactored from the agency scripts (see motor/ORIGEN.md):

- silence detection and speech segments: `jumpcut.py` (speech_segments, max-hold splitting);
- fillers and repeated takes: `deadair.py` (FILLER_ONLY / REPEAT), applied to the transcript segments,
  with a Spanish filler list that comes from the style pack.

Additions required by the requirements: no cut splits a word (REQ-033) and every decision carries its reason
(REQ-014). Times are seconds of the source clip."""
from __future__ import annotations

import re
import unicodedata

from . import fillers as fl
from . import proc


class NoSpeech(ValueError):
    pass


def _fmt(x: float) -> str:
    return f"{float(x):.3f}"


def detect_silences(src, noise_db: float, min_silence: float, duration: float) -> list:
    """ffmpeg silencedetect over the source audio (same call as jumpcut.speech_segments)."""
    r = proc.run_ffmpeg(["-loglevel", "info"], [src],
                        ["-vn", "-af", f"silencedetect=noise={float(noise_db):.1f}dB:d={_fmt(min_silence)}", "-f", "null", "-"])
    err = r.stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", err)]
    out = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else duration
        out.append((max(0.0, s), min(duration, e)))
    return out


def silence_policy(style_data: dict) -> dict:
    """Single source of truth for pauses (REQ-032/082), read by BOTH the cut pass and the review.
    `rules.max_silence_spoken` is the longest pause allowed in spoken output; silences at or above it are detected and cut
    (`detect_min` = the smaller of the style's `silence.min_silence` and that limit, so nothing between the two is left
    behind). A cut leaves `pad` on each side, so the pause left at a join is `residual` = 2 x pad; a style whose residual
    reaches the limit contradicts itself (`consistent` False) and the engine says so."""
    sc = style_data["silence"]
    limit = float(style_data.get("rules", {}).get("max_silence_spoken", sc["min_silence"]))
    return {"noise_db": float(sc["noise_db"]), "limit": limit, "detect_min": min(float(sc["min_silence"]), limit),
            "residual": 2 * float(sc["pad"]), "consistent": 2 * float(sc["pad"]) < limit}


def quantize_keep(segs, fps, duration: float) -> list:
    """Snap kept spans outward to the frame grid (never inside a word's audio, <= 1 frame each side) and merge spans that
    touch. With every span a whole number of frames the video length equals the audio length (no per-cut rounding)."""
    if not fps or fps <= 0:
        return list(segs)
    import math
    out = []
    for s, e in segs:
        a = max(0.0, math.floor(s * fps + 1e-6) / fps)
        b = min(round(duration * fps) / fps if duration * fps > 1 else duration, math.ceil(e * fps - 1e-6) / fps)
        if b > a:
            if out and a - out[-1][1] < 0.5 / fps:
                out[-1] = (out[-1][0], max(out[-1][1], b))
            else:
                out.append((a, b))
    return out


def speech_segments(silences, duration: float, pad: float, min_seg: float) -> list:
    """Pure function: complement of the silences, padded and merged (jumpcut.speech_segments)."""
    segs, cur = [], 0.0
    for s, e in silences:
        if s - cur > 0:
            segs.append((cur, s))
        cur = e
    if duration - cur > 0:
        segs.append((cur, duration))
    out = []
    for s, e in segs:
        s2, e2 = max(0.0, s - pad), min(duration, e + pad)
        if e2 - s2 >= min_seg:
            out.append((s2, e2))
    merged = []
    for s, e in out:
        if merged and s - merged[-1][1] < 0.02:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


def _plain(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _words_of(text: str) -> list:
    return re.sub(r"[^a-z0-9 ]", "", _plain(text)).split()


def filler_regex(fillers) -> re.Pattern | None:
    alts = [r"\s+".join(re.escape(p) for p in _plain(f).split()) for f in fillers if f.strip()]
    if not alts:
        return None
    return re.compile(r"^[\s,.\-¿?¡!]*((" + "|".join(alts) + r")[\s,.\-¿?¡!]*)+$")


def removal_candidates(cues, fillers) -> list:
    """deadair.py logic over transcript segments: FILLER (a cue made only of fillers) and REPEAT
    (a restarted sentence: the earlier take is removed, the last complete take is kept)."""
    rx = filler_regex(fillers)
    out = []
    plain = [(_plain(c["text"]).strip()) for c in cues]
    is_filler = [bool(rx and t and rx.match(t)) for t in plain]
    for i, c in enumerate(cues):
        if is_filler[i]:
            out.append({"kind": "filler", "start": c["start"], "end": c["end"], "why": f'filler "{c["text"].strip()[:40]}"'})
            continue
        if not plain[i]:
            continue
        j = i - 1
        while j >= 0 and (is_filler[j] or not plain[j]):
            j -= 1
        if j >= 0:
            a, b = _words_of(cues[j]["text"]), _words_of(c["text"])
            n = min(5, len(a), len(b))
            if n >= 3 and a[:n] == b[:n]:
                out.append({"kind": "retake", "start": cues[j]["start"], "end": cues[j]["end"],
                            "why": f'retake of "{" ".join(a[:n])}"'})
    return out


def subtract(segs, removals) -> list:
    out = list(segs)
    for r in removals:
        rs, re_ = r["start"], r["end"]
        nxt = []
        for s, e in out:
            if re_ <= s or rs >= e:
                nxt.append((s, e))
                continue
            if rs > s:
                nxt.append((s, rs))
            if re_ < e:
                nxt.append((re_, e))
        out = nxt
    return out


def snap_to_word_gaps(segs, words, removals, silences=()) -> list:
    """REQ-033: a cut boundary never falls inside a word. A boundary inside a kept word moves outward to
    keep the whole word; inside a removed word it moves to the word's edge on the removed side. A boundary that the
    audio proves to be silent (inside a detected silence) stays: transcribers stretch a word's end into the pause and
    snapping to that estimate would put the pause back."""
    def removed(w):
        mid = (w["start"] + w["end"]) / 2
        return any(r["start"] <= mid <= r["end"] for r in removals)

    eps = 0.005

    def silent(t):
        return any(a - eps <= t <= b + eps for a, b in silences)
    out = []
    for s, e in segs:
        for w in words:
            if w["start"] + eps < s < w["end"] - eps and not silent(s):
                s = w["end"] if removed(w) else w["start"]
                break
        for w in words:
            if w["start"] + eps < e < w["end"] - eps and not silent(e):
                e = w["start"] if removed(w) else w["end"]
                break
        if e > s:
            out.append((s, e))
    merged = []
    for s, e in sorted(out):
        if merged and s - merged[-1][1] < 0.02:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def split_long(segs, words, max_hold: float) -> list:
    """jumpcut: segments longer than 1.6 x max_hold are split to force a change of shot. Splits fall in a gap
    between words (REQ-033), never inside one."""
    out = []
    for s, e in segs:
        while e - s > max_hold * 1.6:
            target = s + max_hold
            gaps = [(words[k]["end"] + words[k + 1]["start"]) / 2 for k in range(len(words) - 1)
                    if s + max_hold * 0.5 < (words[k]["end"] + words[k + 1]["start"]) / 2 < e - max_hold * 0.3]
            cut = min(gaps, key=lambda g: abs(g - target)) if gaps else target
            out.append((s, cut))
            s = cut
        out.append((s, e))
    return out


def plan_cuts(duration: float, silences, words, cues, silence_cfg: dict, fillers, enable: bool = True, fps=None,
              extra_removals=(), protect=(), assist: bool = False) -> dict:
    """Returns {"keep": [(s, e)...], "cuts": [{"start","end","reason","confidence"}...], "proposals": [...]}.
    Cuts are the removed spans. With word times, fillers and repeated takes come from `fillers.analyze`
    (context rules, reason and confidence per decision): only those at or above APPLY_THRESHOLD are applied;
    the rest are returned as `proposals` for the person to accept. Without words, the cue-level rules apply."""
    if not enable or duration <= 0:
        return {"keep": [(0.0, float(duration))], "cuts": [], "proposals": []}
    segs = speech_segments(silences, duration, silence_cfg["pad"], silence_cfg["min_seg"])
    if not segs:
        raise NoSpeech("No se encontraron tramos de habla.")
    proposals = []
    if words:
        decisions = fl.analyze(words, fillers)
        removals, prop = fl.split_actions(decisions)
        if assist:   # Phase 3 (3.6) Assisted mode: fillers and retakes are only proposed; the person decides each one
            prop, removals = list(removals) + list(prop), []
        proposals = [{"kind": d["kind"], "start": round(d["start"], 3), "end": round(d["end"], 3), "reason": d["why"],
                      "confidence": d["confidence"]} for d in prop
                     if not any(d["start"] >= r["start"] and d["end"] <= r["end"] for r in removals)]
    else:
        removals = removal_candidates(cues, fillers) if cues else []
        for r in removals:
            r.setdefault("confidence", 0.8)
    removals = list(removals) + [dict(x) for x in extra_removals]       # spans the person accepted (proposals)
    segs = [(s, e) for s, e in subtract(segs, removals) if e - s > 0]
    segs = snap_to_word_gaps(segs, words, removals, silences)
    segs = [(s, e) for s, e in segs if e - s >= silence_cfg["min_seg"]]
    if not segs:
        raise NoSpeech("Despues de quitar muletillas y repeticiones no queda habla.")
    segs = split_long(segs, words, silence_cfg["max_hold"])
    segs = quantize_keep(segs, fps, duration)
    if protect:   # Phase 3: spans the person restored in the editor are kept whatever the rules said
        merged = []
        for a, b in sorted([(float(x), float(y)) for x, y in segs] + [(max(0.0, float(a)), min(float(duration), float(b)))
                                                                    for a, b in protect if b > a]):
            if merged and a <= merged[-1][1] + 1e-6:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        segs = merged
    cuts = []
    pos = 0.0
    bounds = segs + [(duration, duration)]
    for s, e in bounds:
        if s - pos > 0.02:
            hit = [r for r in removals if r["start"] < s and r["end"] > pos]
            reasons = [r["why"] for r in hit] or [f"silence {s - pos:.2f}s"]
            conf = min([r.get("confidence", 0.8) for r in hit]) if hit else 1.0
            cuts.append({"start": round(pos, 3), "end": round(s, 3), "reason": "; ".join(dict.fromkeys(reasons))[:190],
                         "confidence": conf, "kind": hit[0].get("kind", "removal") if hit else "silence"})
        pos = max(pos, e)
    return {"keep": [(round(s, 6), round(e, 6)) for s, e in segs], "cuts": cuts, "proposals": proposals}


def total(keep) -> float:
    return sum(e - s for s, e in keep)
