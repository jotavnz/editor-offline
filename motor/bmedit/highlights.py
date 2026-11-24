"""Keyword / number / brand highlights on the OUTPUT timeline. Used for colour in the captions and as triggers
for SFX. Spanish number words are recognised; at most `max_per_sentence` per sentence, numbers first."""
from __future__ import annotations

import re
import unicodedata

NUM_WORDS = {"cero", "uno", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
             "trece", "catorce", "quince", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta",
             "noventa", "cien", "ciento", "doscientos", "trescientos", "quinientos", "mil", "millon", "millones", "primero",
             "segundo", "tercero", "one", "two", "three", "four", "five", "ten", "hundred", "thousand", "million"}
PRIORITY = {"number": 0, "brand": 1, "keyword": 2}
_END_RE = re.compile(r"[.?!]$")


def _norm(w: str) -> str:
    t = unicodedata.normalize("NFD", w.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn" and c.isalnum())


def _sentences(words):
    out, cur, last_end = [], [], None
    for w in words:
        if last_end is not None and w["start"] - last_end > 0.8 and cur:
            out.append(cur)
            cur = []
        cur.append(w)
        last_end = w["end"]
        if _END_RE.search(w["word"].strip()):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def find_highlights(words, cfg: dict, keep_case=()) -> list:
    """words: [{"word","start","end"}] on the output timeline. Returns [{"start","end","word","kind"}]."""
    if not cfg or not cfg.get("enabled") or not words:
        return []
    kw = {_norm(k) for k in cfg.get("keywords", [])}
    brands = {_norm(k) for k in keep_case} if cfg.get("brands") else set()
    cap = int(cfg.get("max_per_sentence", 1))
    out = []
    for sent in _sentences(words):
        found = []
        for w in sent:
            n = _norm(w["word"])
            if not n:
                continue
            kind = None
            if cfg.get("numbers") and (re.search(r"\d", w["word"]) or n in NUM_WORDS):
                kind = "number"
            elif n in brands:
                kind = "brand"
            elif n in kw:
                kind = "keyword"
            if kind:
                found.append({"start": w["start"], "end": w["end"], "word": w["word"].strip(), "kind": kind})
        found.sort(key=lambda h: (PRIORITY[h["kind"]], h["start"]))
        out += found[:cap] if cap else []
    return sorted(out, key=lambda h: h["start"])
