"""Filler words, stutters and repeated takes over word timestamps (Spanish, Venezuela / LatAm).

Origin of the idea and of the take-level rules (see motor/ORIGEN.md):
- ai-video-editor (timkulbaev, MIT) `src/steps/edit_decisions.py`: restart trigger phrases ("cut cut"), repeated
  sentence starts (same first words -> the earlier take goes), filler removal by word time ranges.
- `deadair.py` of the agency (FILLER / REPEAT), already ported in `cuts.removal_candidates`.

What is new here, and what ai-video-editor does not do:
- the lexicon is Spanish and CONTEXT-AWARE: "este" is only a filler when the speaker hesitates ("este... eh"),
  never in "este producto"; "bueno" is not a filler in "es muy bueno"; "tipo" is not one in "un tipo de";
- every decision carries a reason and a confidence in [0, 1]. At or above APPLY_THRESHOLD it is applied;
  between PROPOSE_THRESHOLD and APPLY_THRESHOLD it is only a proposal for the person to accept (REQ-014);
  below that it is dropped;
- repeated takes compare the take-initial words with fuzzy equality and keep the LAST complete take;
- pure functions, no network, no LLM, no file access. The transcript is untrusted input (S-10): text is only
  compared, never executed, and reasons quote at most 40 characters of it.

Times are seconds of the source clip. Words are dicts {"word", "start", "end"}."""
from __future__ import annotations

import difflib
import re
import unicodedata

APPLY_THRESHOLD = 0.75
PROPOSE_THRESHOLD = 0.5
MAX_FILLER_SPAN = 1.5      # a "filler" longer than this is a timestamp error, never cut it
TAKE_GAP = 0.30            # pause that separates two takes
FAR_TAKES = 3.0            # repeated phrase farther apart than this is probably intentional
MAX_WORDS = 60000          # S-10: bound the work on hostile or huge input

# Hesitation sounds: always a filler.
_HESITATION = re.compile(r"^(?:e+h+|e+m+|h?m{2,}|hm+|u+[hm]+|a+h+m+)$")
# Not repeated on purpose when said twice in a row.
_INTENTIONAL_REPEAT = {"muy", "no", "si", "ja", "jaja", "jajaja", "ya", "bien", "tan", "mas", "poco", "mucho", "bla",
                       "nunca", "siempre", "tic", "tac", "uno", "dos", "tres", "ay", "oh", "wow", "aqui", "ahi",
                       "rapido", "casi", "ta", "pa", "ha", "he", "hey", "yo", "tu"}
# Words that, right before "bueno"/"tipo"/"este", show a normal (non filler) use.
_BEFORE_ADJECTIVE = {"es", "muy", "esta", "estan", "son", "que", "lo", "mas", "tan", "un", "una", "el", "la", "buen",
                     "estaba", "era", "fue", "seria", "resulta", "parece", "sabe", "huele", "esta", "esto", "ese",
                     "algo", "nada", "todo", "tambien", "pero", "y", "sea", "esta", "salio", "queda", "quedo"}
_BEFORE_NOUN = {"un", "el", "de", "otro", "este", "ese", "que", "mismo", "cada", "tal", "ningun", "algun", "mi", "tu",
                "su", "del", "buen", "mal", "esa", "estos", "esos", "los", "las", "qué", "ese", "otra", "cualquier",
                "ningun", "ningún", "algún"}
_TAG_WORDS = {"no": 0.65, "verdad": 0.62, "cierto": 0.6, "sabes": 0.6, "ves": 0.58, "vale": 0.55, "entiendes": 0.55}
# Words the context lexicon handles itself: a style list never overrides their rules.
_CONTEXTUAL = {"este", "bueno", "pues", "tipo", "digamos", "aja", "o sea", "bueno pues", "no", "verdad"}
_TRIGGERS = [("corte", "corte"), ("cut", "cut"), ("toma", "dos"), ("otra", "toma"), ("vuelvo", "a", "empezar"),
             ("empiezo", "de", "nuevo"), ("perdon", "perdon")]


def _plain(text: str) -> str:
    t = unicodedata.normalize("NFD", str(text).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9ñ]", "", _plain(word))


def _clip(text: str, n: int = 40) -> str:
    t = re.sub(r"[\x00-\x1f\\{}]", " ", str(text)).strip()
    return t[:n]


class _W:
    """A word with the context facts the rules need."""
    __slots__ = ("i", "raw", "n", "start", "end", "gap_before", "gap_after", "comma_before", "comma_after",
                 "sent_start", "sent_end")


def _prepare(words) -> list:
    ws = []
    for i, w in enumerate(words[:MAX_WORDS]):
        x = _W()
        x.i, x.raw, x.n = i, str(w["word"]), norm(w["word"])
        x.start, x.end = float(w["start"]), float(w["end"])
        ws.append(x)
    for k, x in enumerate(ws):
        prev, nxt = (ws[k - 1] if k else None), (ws[k + 1] if k + 1 < len(ws) else None)
        x.gap_before = x.start - prev.end if prev else 9.0
        x.gap_after = nxt.start - x.end if nxt else 9.0
        x.comma_before = bool(prev and re.search(r"[,;:…]$|\.\.\.$", prev.raw.strip()))
        x.comma_after = bool(re.search(r"[,;:…]$|\.\.\.$", x.raw.strip()))
        x.sent_end = bool(re.search(r"[.!?]$", x.raw.strip())) or x.gap_after >= 0.7
        x.sent_start = prev is None or bool(re.search(r"[.!?]$", prev.raw.strip())) or x.gap_before >= 0.5 \
            or x.raw.strip().startswith(("¿", "¡"))
    return ws


def _decision(kind, ws, a, b, conf, why):
    conf = max(0.0, min(1.0, conf))
    return {"kind": kind, "start": ws[a].start, "end": ws[b].end, "i0": a, "i1": b, "confidence": round(conf, 2),
            "action": "cut" if conf >= APPLY_THRESHOLD else ("propose" if conf >= PROPOSE_THRESHOLD else "drop"),
            "why": f"{kind}: {why} (conf {conf:.2f})"[:190]}


# ---------------------------------------------------------------- fillers

def _single_filler(ws, k):
    """(confidence, label) of the word at k as a one-word filler, or None. Context rules live here."""
    x = ws[k]
    n = x.n
    if not n:
        return None
    nxt = ws[k + 1] if k + 1 < len(ws) else None
    prev = ws[k - 1] if k else None
    pause_after = x.gap_after >= 0.25
    pause_before = x.gap_before >= 0.25
    if _HESITATION.match(n):
        return 0.95, "muletilla"
    if n == "este":
        next_is_filler = bool(nxt and (nxt.n == "este" or _HESITATION.match(nxt.n)
                                       or (nxt.n == "o" and k + 2 < len(ws) and ws[k + 2].n == "sea")))
        if next_is_filler and x.gap_after < 0.6:
            return 0.82, "muletilla (este seguido de otra)"
        if pause_after:
            return 0.85, "muletilla (titubeo con pausa)"
        if x.comma_after:
            return 0.7, "posible muletilla (este con coma)"
        return None   # "este producto": a determiner, never cut
    if n == "bueno":
        if prev and prev.n in _BEFORE_ADJECTIVE and not x.sent_start:
            return None
        starts = x.sent_start or pause_before or x.comma_before
        if starts and (x.comma_after or pause_after):
            return 0.8, "muletilla (bueno al inicio)"
        if starts and nxt is not None:
            return 0.45, "bueno sin pausa"
        return None
    if n == "pues":
        starts = x.sent_start or x.comma_before or pause_before
        if starts and (x.comma_after or pause_after):
            return 0.7, "posible muletilla (pues)"
        if x.sent_end and k > 0 and not x.sent_start:
            return 0.62, "posible muletilla (pues al final)"
        return None
    if n == "aja":
        if x.comma_after or pause_after or x.sent_end:
            return 0.7, "posible muletilla (aja)"
        return None
    if n == "tipo":
        if prev and prev.n in _BEFORE_NOUN:
            return None
        if x.comma_after or pause_after:
            return 0.65, "posible muletilla (tipo)"
        return None
    if n == "digamos":
        if x.comma_before or x.comma_after or pause_before or pause_after:
            return 0.7, "posible muletilla (digamos)"
        return None
    if n in _TAG_WORDS and x.raw.strip().endswith("?") and not x.raw.strip().startswith("¿"):
        # tag question ("... ¿no?"): needs a real clause before it
        clause = 0
        j = k - 1
        while j >= 0 and not ws[j].sent_end and clause < 4:
            clause += 1
            j -= 1
        if clause >= 3:
            return _TAG_WORDS[n], f"muletilla de cierre (¿{n}?)"
    return None


def _o_sea(ws, k):
    if k + 1 < len(ws) and ws[k].n == "o" and ws[k + 1].n == "sea":
        a, b = ws[k], ws[k + 1]
        conf = 0.45
        if b.comma_after or b.gap_after >= 0.2:
            conf += 0.25
        if a.sent_start or a.comma_before or a.gap_before >= 0.2:
            conf += 0.2
        if k + 2 < len(ws) and ws[k + 2].n == "que" and not b.comma_after:
            conf -= 0.1
        return min(conf, 0.9)
    return None


def detect_fillers(ws, extra=()) -> list:
    out = []
    used = set()
    extra_seqs = []
    for e in extra:
        toks = tuple(t for t in (norm(p) for p in str(e).split()) if t)
        if toks and " ".join(toks) not in _CONTEXTUAL and not (len(toks) == 1 and _HESITATION.match(toks[0])):
            extra_seqs.append(toks)
    for k in range(len(ws)):
        if k in used:
            continue
        conf = _o_sea(ws, k)
        if conf is not None:
            out.append(_decision("filler", ws, k, k + 1, conf, f'muletilla "{_clip(ws[k].raw + " " + ws[k + 1].raw)}"'))
            used.update((k, k + 1))
            continue
        if ws[k].n == "bueno" and k + 1 < len(ws) and ws[k + 1].n == "pues":
            starts = ws[k].sent_start or ws[k].gap_before >= 0.25 or ws[k].comma_before
            if starts and (ws[k + 1].comma_after or ws[k + 1].gap_after >= 0.2):
                out.append(_decision("filler", ws, k, k + 1, 0.85, 'muletilla "bueno pues"'))
                used.update((k, k + 1))
                continue
        matched = False
        for toks in extra_seqs:
            n = len(toks)
            if k + n <= len(ws) and tuple(ws[k + j].n for j in range(n)) == toks:
                out.append(_decision("filler", ws, k, k + n - 1, 0.8,
                                     f'muletilla del estilo "{_clip(" ".join(w.raw for w in ws[k:k + n]))}"'))
                used.update(range(k, k + n))
                matched = True
                break
        if matched:
            continue
        r = _single_filler(ws, k)
        if r:
            out.append(_decision("filler", ws, k, k, r[0], f'{r[1]} "{_clip(ws[k].raw)}"'))
            used.add(k)
    out = [d for d in out if d["end"] - d["start"] <= MAX_FILLER_SPAN and d["end"] > d["start"]]
    return _merge_adjacent(out)


def _merge_adjacent(decisions) -> list:
    """Fillers that touch ("eh, este") become one span; the weakest confidence rules."""
    out = []
    for d in sorted(decisions, key=lambda x: x["start"]):
        if out and out[-1]["kind"] == d["kind"] == "filler" and d["start"] - out[-1]["end"] < 0.15 and d["i0"] <= out[-1]["i1"] + 1:
            p = out[-1]
            conf = min(p["confidence"], d["confidence"])
            p.update(end=max(p["end"], d["end"]), i1=max(p["i1"], d["i1"]), confidence=conf,
                     action="cut" if conf >= APPLY_THRESHOLD else ("propose" if conf >= PROPOSE_THRESHOLD else "drop"),
                     why=(p["why"].split(" (conf")[0] + " + " + d["why"].split(" (conf")[0].split(": ", 1)[-1])[:170] + f" (conf {conf:.2f})")
        else:
            out.append(dict(d))
    return out


# ---------------------------------------------------------------- stutters and takes

def detect_stutters(ws, skip=()) -> list:
    out = []
    for k in range(len(ws) - 1):
        a, b = ws[k], ws[k + 1]
        if k in skip or not a.n or a.n != b.n or len(a.n) < 2 or a.n in _INTENTIONAL_REPEAT:
            continue
        if b.start - a.end < TAKE_GAP and not a.comma_after:
            out.append(_decision("stutter", ws, k, k, 0.8, f'palabra repetida "{_clip(a.raw)}"'))
    return out


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    return len(a) >= 5 and len(b) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def _takes(ws, dropped: set) -> list:
    """Groups of word indices: a new take starts at a pause, a sentence end or where a filler was dropped."""
    takes, cur, last = [], [], None
    for k, x in enumerate(ws):
        if k in dropped:
            if cur:
                takes.append(cur)
                cur = []
            last = None
            continue
        if cur and (x.start - ws[last].end >= TAKE_GAP or ws[last].sent_end):
            takes.append(cur)
            cur = []
        cur.append(k)
        last = k
    if cur:
        takes.append(cur)
    return takes


def detect_retakes(ws, dropped=()) -> list:
    """A phrase restarted after a pause: the earlier take goes, the last complete one stays."""
    out = []
    takes = _takes(ws, set(dropped))
    for t in range(len(takes) - 1):
        a, b = takes[t], takes[t + 1]
        wa, wb = [ws[k].n for k in a], [ws[k].n for k in b]
        n = 0
        while n < min(len(wa), len(wb)) and _same(wa[n], wb[n]):
            n += 1
        if n < 2 or (n < len(wa) and n < 3):
            continue
        gap = ws[b[0]].start - ws[a[-1]].end
        if n == len(wa):                      # the earlier take is a (possibly aborted) prefix of the next
            conf = 0.92 if len(wa) >= 4 else (0.88 if len(wa) == 3 else 0.6)
            if len(wb) == len(wa):
                conf = max(conf, 0.9)         # same phrase said twice
        elif n >= 3:                          # same start, different ending: reformulated
            conf = min(0.92, 0.75 + 0.05 * (n - 3) + (0.05 if n >= 5 else 0))
            if re.search(r"[.!?]$", ws[a[-1]].raw.strip()) and len(wa) - n >= 2:
                conf -= 0.15                  # the first take ended like a finished sentence: maybe on purpose
        else:
            continue
        if gap > FAR_TAKES:
            conf -= 0.2
        phrase = " ".join(ws[k].raw for k in a[:n])
        out.append(_decision("retake", ws, a[0], a[-1], conf,
                             f'toma repetida "{_clip(phrase)}": se quita la anterior, queda la ultima completa'))
    return out


def detect_triggers(ws) -> list:
    """Spoken restart markers ("corte corte"). The take that holds the marker, up to it, goes."""
    out = []
    norms = [x.n for x in ws]
    for trig in _TRIGGERS:
        n = len(trig)
        for k in range(len(ws) - n + 1):
            if tuple(norms[k:k + n]) != trig:
                continue
            j = k
            while j > 0 and ws[j].start - ws[j - 1].end < TAKE_GAP and not ws[j - 1].sent_end:
                j -= 1
            out.append(_decision("trigger", ws, j, k + n - 1, 0.85, f'marcador de repeticion "{_clip(" ".join(trig))}"'))
            if j > 0:
                e = j - 1
                s = e
                while s > 0 and ws[s].start - ws[s - 1].end < TAKE_GAP and not ws[s - 1].sent_end:
                    s -= 1
                out.append(_decision("retake", ws, s, e, 0.55, "toma anterior a un marcador de repeticion (revisar)"))
    return out


# ---------------------------------------------------------------- entry point

def analyze(words, extra_fillers=()) -> list:
    """All decisions over the transcript words, sorted by time, overlaps resolved.
    Each: {kind, start, end, confidence, action: cut|propose, why}. `drop` decisions are not returned."""
    if not words:
        return []
    ws = _prepare(words)
    fill = detect_fillers(ws, extra_fillers)
    dropped = {k for d in fill if d["action"] == "cut" for k in range(d["i0"], d["i1"] + 1)}
    retakes = detect_retakes(ws, dropped)
    trig = detect_triggers(ws)
    covered = {k for d in retakes + trig if d["action"] == "cut" for k in range(d["i0"], d["i1"] + 1)}
    stut = detect_stutters(ws, skip=covered | dropped)
    allv = [d for d in fill + retakes + trig + stut if d["action"] != "drop"]
    return _resolve(allv)


def _resolve(decisions) -> list:
    """Overlapping decisions: a cut wins over a proposal; between equals the higher confidence wins."""
    ordered = sorted(decisions, key=lambda d: (d["action"] != "cut", -d["confidence"], d["start"]))
    kept = []
    for d in ordered:
        if any(d["start"] < k["end"] and k["start"] < d["end"] for k in kept):
            continue
        kept.append(d)
    return sorted(({k: v for k, v in d.items() if k not in ("i0", "i1")} for d in kept), key=lambda d: d["start"])


def split_actions(decisions):
    return ([d for d in decisions if d["action"] == "cut"], [d for d in decisions if d["action"] == "propose"])
