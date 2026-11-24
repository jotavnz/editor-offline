"""Spanish hook scorer and hook candidates picked from the transcript.

Adapted from `hookscore.py` of the agency (skill ig-reel, our own code, English version): the same five checks
(length, specificity, stakes, front-loading, address) and the same way of combining them (mean x 0.6 + weakest x
0.4, minus 15 per dealbreaker), with a Spanish lexicon (Venezuela / LatAm) and the patterns of short-form Spanish
hooks: question, number, contrast, "POV", direct address, curiosity gap.

It is a local heuristic over text, not a view predictor: it catches greetings, preambles and lines with nothing
concrete in them, and ranks decent lines against each other. Trust the retention graph over this score.

Only words that were SPOKEN are used (style: hook.only_spoken_words). The transcript is untrusted input (S-10):
candidate text is stripped of backslashes, braces and control characters, bounded, and still goes through
`ass.ass_escape` when drawn."""
from __future__ import annotations

import re
import statistics
import textwrap
import unicodedata

MIN_HOOK_SCORE = 40.0
MAX_WORDS = 12
MAX_CHARS = 80
MAX_INPUT_WORDS = 60000

_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9$%'’-]+")
_DIGIT_RE = re.compile(r"\$\s?\d[\d.,]*|\b\d[\d.,]*\s?(?:%|k\b|x\b|dolares|dólares|bs|mil|horas?|minutos?|dias|días|semanas|meses|años)?",
                       re.IGNORECASE)
_PROPER_RE = re.compile(r"(?<!^)\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}\b")
_HASHTAG_RE = re.compile(r"(?:^|\s)#\w+")
_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")

_SPOKEN_NUMBERS = {"cero", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
                   "quince", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa",
                   "cien", "ciento", "mil", "millon", "millones", "docena", "doble", "triple", "mitad"}
_MONEY = {"dolares", "dolar", "bolivares", "bolivar", "pesos", "usd", "gratis", "precio", "cuesta", "cuestan", "costo",
          "caro", "barato", "ganar", "ganas", "gano", "ahorrar", "ahorras", "plata", "billete", "descuento", "oferta"}
_STAKES = {"nunca", "jamas", "error", "errores", "mentira", "mentiras", "secreto", "nadie", "peor", "no", "ni", "sin",
           "perder", "perdi", "pierdes", "perdiste", "estafa", "cuidado", "ojo", "peligro", "problema", "riesgo",
           "falso", "verdad", "realmente", "pero", "aunque", "contra", "versus", "vs", "antes", "deja", "dejar",
           "evita", "olvida", "basta", "ya", "todavia", "solo", "unico", "prohibido", "ilegal", "culpa", "arruina",
           "arruinar", "dañar", "danar", "miedo", "falla", "fallo", "odio", "odias", "regalo", "regalan"}
_CONTRAST = re.compile(r"\bpero\b|\bsin embargo\b|\ben vez de\b|\ben lugar de\b|\bno es\b.{1,40}\bsino\b|\bno es\b.{1,40}\bes\b|"
                       r"\bmientras\b|\bvs\.?\b|\bversus\b|\baunque\b|\bno\b.{1,30}\bsino\b|\ben realidad\b|\bpero\b",
                       re.IGNORECASE)
_CURIOSITY = re.compile(r"lo que nadie|nadie te (?:dice|cuenta|explica)|el secreto|no vas a creer|no te vas a creer|"
                        r"lo que (?:pasa|pasó|paso) (?:cuando|si)|esto es lo que|por qu[eé]\b|lo que (?:no )?sab[ií]as|"
                        r"la raz[oó]n|el truco|esto (?:cambia|pasa|pas[oó])|mira lo que|hasta que|nunca (?:te|lo)|"
                        r"la verdad (?:sobre|de)|lo que (?:realmente|en realidad)|c[oó]mo (?:logr|consegu|hice|hacer)|"
                        r"qu[eé] pasa|lo que esconde|lo que no te|no sab[ií]as", re.IGNORECASE)
_ADDRESS = re.compile(r"\b(?:tu|tú|tus|te|ti|contigo|usted|ustedes|vos|sab[ií]as|sabes|tienes|tienen|quieres|quieren|"
                      r"eres|puedes|puede|vas|ves|has|haces|haz)\b", re.IGNORECASE)
_IMPERATIVES = {"deja", "mira", "no", "para", "evita", "nunca", "prueba", "usa", "guarda", "escucha", "imagina",
                "olvida", "detente", "cuidado", "ojo", "espera", "fijate", "ve", "dime", "cuenta", "haz", "pon",
                "compra", "no"}
_WEAK_OPENERS = ["hola", "buenas", "buenos", "bienvenidos", "bienvenido", "que tal", "bueno", "pues", "o sea",
                 "entonces", "eh", "mm", "este", "hoy", "ok", "okay", "listo", "vamos", "como", "en este", "en el video",
                 "mi nombre", "soy"]
_DEALBREAKERS = [
    (re.compile(r"(?i)^\s*[¿¡]?(?:hola|buenas(?: tardes| noches| dias| días)?|buenos d[ií]as|qu[eé] tal|bienvenid[oa]s?|hey)\b"),
     "Saludo: nadie llego al feed a ser saludado."),
    (re.compile(r"(?i)\b(?:en (?:este|el|mi) (?:video|reel|corto|canal)|hoy (?:te|les|vamos|voy)|te voy a (?:mostrar|ense[nñ]ar|contar|explicar|decir)|"
                r"les voy a|voy a (?:mostrar|hablar|contar|ense[nñ]ar)|vamos a ver)\b"),
     "Preambulo de video: abra con lo que gana quien mira."),
    (re.compile(r"(?i)\b(?:suscr[ií]be|sigueme|s[ií]gueme|dale (?:like|me gusta|follow)|no te pierdas|qu[eé]date hasta el final)\b"),
     "Llamado a la accion, no gancho."),
    (_HASHTAG_RE, "Hashtag dentro del gancho."),
    (_EMOJI_RE, "Emoji dentro del gancho: el texto grande no tiene espacio para ambos."),
]
_FILLER_TOKENS = re.compile(r"^(?:e+h+|e+m+|h?m{2,}|hm+|u+[hm]+)$", re.IGNORECASE)
_GREETING_HEAD = re.compile(r"(?i)^(?:hola|buenas|buenos d[ií]as|buenas tardes|buenas noches|qu[eé] tal|bienvenid[oa]s?|hey)\b[^,.!?]{0,30}[,.!]\s*")


def _plain(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _clamp(n: float) -> float:
    return max(0.0, min(100.0, n))


def _words(text: str) -> list:
    return _WORD_RE.findall(re.sub(r"(?<=\d)[.,](?=\d)", "", text))


def clean_text(text: str) -> str:
    """Untrusted transcript text -> safe on-screen text (no ASS controls, bounded)."""
    t = re.sub(r"[\x00-\x1f\x7f\\{}]", " ", str(text))
    t = re.sub(r"\s+", " ", t).strip(" ,;:-")
    t = re.sub(r"[.]+$", "", t)
    if t.endswith("?") and "¿" not in t:
        t = "¿" + t[:1].lower() + t[1:] if t[:1].isupper() and len(t) > 1 and t[1:2].islower() else "¿" + t
    if t.startswith("¿") and not t.endswith("?"):
        t = t + "?"
    if len(t) > MAX_CHARS:
        t = t[:MAX_CHARS].rsplit(" ", 1)[0]
    return t[:1].upper() + t[1:] if t else t


# ---------------------------------------------------------------- the five checks

def _kinds(text: str) -> list:
    """Why a line is a hook, as short labels."""
    low = _plain(text)
    kinds = []
    if "?" in text or text.strip().startswith("¿"):
        kinds.append("pregunta")
    if re.match(r"^\s*pov\b", low):
        kinds.append("POV")
    if _DIGIT_RE.search(text) and re.search(r"\d", text):
        kinds.append("numero")
    elif any(w in _SPOKEN_NUMBERS for w in low.split()):
        kinds.append("numero")
    if _CONTRAST.search(low) or re.search(r"\bno\b.{0,30}\bsino\b", low):
        kinds.append("contraste")
    if _ADDRESS.search(low) or low.split()[:1] and low.split()[0] in _IMPERATIVES:
        kinds.append("habla al espectador")
    if _CURIOSITY.search(low):
        kinds.append("curiosidad")
    return kinds


def check_length(text):
    n = len(_words(text))
    if 4 <= n <= MAX_WORDS:
        score = 100.0
    elif n < 4:
        score = _clamp(100 - (4 - n) * 25)
    else:
        score = _clamp(100 - (n - MAX_WORDS) * 10)
    if len(text.strip()) > 70:
        score -= 12
    return _clamp(score), f"{n} palabras (ideal 4-{MAX_WORDS})"


def check_specificity(text):
    low = [_plain(w).strip("'’") for w in _words(text)]
    nums = [n.strip() for n in _DIGIT_RE.findall(text) if re.search(r"\d", n)]
    spoken = [w for w in low if w in _SPOKEN_NUMBERS or w in _MONEY]
    propers = set(_PROPER_RE.findall(text))
    hits = len(nums) + len(spoken) + len(propers)
    if re.match(r"^\s*pov\b", _plain(text)):
        hits += 1
    score = 15.0 if hits == 0 else _clamp(45 + hits * 30)
    return score, (f"{hits} dato(s) concreto(s)" if hits else "sin numero, nombre ni dato comprobable")


def check_stakes(text):
    low = _plain(text)
    w = [x.strip("'’") for x in _words(low)]
    markers = {x for x in w if x in _STAKES}
    n = len(markers)
    if _CONTRAST.search(low):
        n += 1
    if _CURIOSITY.search(low):
        n += 1
    if "?" in text:
        n += 1
    score = {0: 20.0, 1: 70.0}.get(n, 100.0)
    return score, (f"{n} marcador(es) de tension o curiosidad" if n else "no hay nada en juego en esta linea")


def check_frontload(text):
    w = _words(text)
    if not w:
        return 0.0, "vacio"
    low = [_plain(x).strip("'’") for x in w]
    opener2 = " ".join(low[:2])
    penalty, weak = 0, None
    for o in _WEAK_OPENERS:
        if opener2.startswith(o) or low[0] == o:
            penalty, weak = 30, o
            break
    payload = None
    for i, t in enumerate(low):
        if (t in _STAKES and t not in ("no", "ya", "sin")) or t in _SPOKEN_NUMBERS or t in _MONEY or re.search(r"\d", t) \
                or (i and _PROPER_RE.match(w[i])) or t in ("pov", "por", "como") and i == 0 \
                or t in ("nunca", "nadie", "secreto", "mentira", "error"):
            payload = i
            break
    if payload is None:
        base, where = 30.0, "sin palabra clave en la linea"
    elif payload <= 3:
        base, where = 100.0, f"lo importante esta en la palabra {payload + 1}"
    elif payload <= 6:
        base, where = 70.0, f"lo importante esta en la palabra {payload + 1}: se puede adelantar"
    else:
        base, where = 40.0, f"lo importante llega tarde (palabra {payload + 1})"
    if "?" in text and base < 70:
        base = 70.0
    return _clamp(base - penalty), where + (f"; apertura debil \"{weak}\"" if weak else "")


def check_address(text):
    low = _plain(text)
    w = low.split()
    if re.match(r"^\s*pov\b", low):
        return 95.0, "POV: pone al espectador en la escena"
    if _ADDRESS.search(low):
        return 100.0, "habla al espectador"
    if w and w[0].strip("¿¡") in _IMPERATIVES:
        return 90.0, f"abre con una orden (\"{w[0]}\")"
    if "?" in text:
        return 80.0, "pregunta directa"
    if re.search(r"\b(?:yo|mi|mis|me|nos|nuestro|nuestra)\b", low):
        return 70.0, "primera persona, sin nombrar al espectador"
    return 35.0, "tercera persona, nadie en la sala"


CHECKS = ("LARGO", "ESPECIFICO", "TENSION", "FRENTE", "DIRIGIDO")


def score_hook(text: str) -> dict:
    """Score one hook line: {score 0-100, parts, flags, kinds, reason}."""
    parts = {"LARGO": check_length(text), "ESPECIFICO": check_specificity(text), "TENSION": check_stakes(text),
             "FRENTE": check_frontload(text), "DIRIGIDO": check_address(text)}
    flags = [msg for pat, msg in _DEALBREAKERS if pat.search(text)]
    vals = [parts[c][0] for c in CHECKS]
    overall = _clamp(statistics.mean(vals) * 0.6 + min(vals) * 0.4 - 15 * len(flags))
    kinds = _kinds(text)
    best = [f"{c.lower()} {parts[c][0]:.0f}" for c in sorted(CHECKS, key=lambda c: -parts[c][0])[:2]]
    weakest = min(CHECKS, key=lambda c: parts[c][0])
    reason = (", ".join(kinds) if kinds else "sin patron de gancho") + f"; fuerte en {best[0]} y {best[1]}; " \
        f"punto flojo: {weakest.lower()} ({parts[weakest][1]})"
    if flags:
        reason += "; " + " ".join(flags)
    return {"score": round(overall, 1), "parts": {c: [round(parts[c][0], 1), parts[c][1]] for c in CHECKS},
            "flags": flags, "kinds": kinds, "reason": reason[:300]}


# ---------------------------------------------------------------- candidates from the transcript

def _units(words) -> list:
    """Sentences as lists of word dicts: split at sentence punctuation or a pause of 0.7 s."""
    units, cur = [], []
    for k, w in enumerate(words[:MAX_INPUT_WORDS]):
        cur.append(w)
        raw = str(w["word"]).strip()
        nxt = words[k + 1] if k + 1 < len(words) else None
        if re.search(r"[.!?…]$", raw) or nxt is None or float(nxt["start"]) - float(w["end"]) >= 0.7:
            units.append(cur)
            cur = []
    return units


def _variants(unit) -> list:
    """The line itself, or its first clause / first MAX_WORDS words when it is long. Greeting heads are dropped."""
    toks = [w for w in unit if not _FILLER_TOKENS.match(str(w["word"]).strip().strip(",.¿?¡!"))]
    text = " ".join(str(w["word"]).strip() for w in toks)
    head = _GREETING_HEAD.match(text)
    if head and len(toks) > 4:
        cut = len(head.group(0).split())
        toks = toks[cut:]
    out = []
    if 2 <= len(toks) <= 14:
        out.append(toks)
    else:
        for k, w in enumerate(toks[:MAX_WORDS + 3]):
            if 4 <= k + 1 <= MAX_WORDS and re.search(r"[,;:]$", str(w["word"]).strip()):
                out.append(toks[:k + 1])
                break
        if toks[:MAX_WORDS] and (not out or len(toks) > 14):
            out.append(toks[:MAX_WORDS])
    return [t for t in out if len(t) >= 2]


def wrap_lines(text: str, width: int = 26, max_lines: int = 3) -> list:
    lines = textwrap.wrap(text, width=width, break_long_words=True)[:max_lines]
    return lines or [text]


def hook_candidates(words, n: int = 3, exclude=(), min_score: float = 0.0) -> list:
    """Top `n` hook candidates (distinct, non overlapping in time), best first.
    Each: {text, lines, score, confidence, reason, kinds, flags, start, end}.
    `exclude`: spans (dicts with start/end) removed by the cuts; a candidate mostly inside them is skipped."""
    if not words:
        return []
    ex = [(float(e["start"]), float(e["end"])) for e in exclude]
    cands, seen = [], set()
    for unit in _units(words):
        for toks in _variants(unit):
            inside = sum(1 for w in toks if any(s <= (float(w["start"]) + float(w["end"])) / 2 <= e for s, e in ex))
            if inside / len(toks) >= 0.5:
                continue
            text = clean_text(" ".join(str(w["word"]).strip() for w in toks))
            key = _plain(re.sub(r"[^\w ]", "", text))
            if len(_words(text)) < 2 or key in seen:
                continue
            seen.add(key)
            r = score_hook(text)
            if r["score"] < min_score:
                continue
            cands.append({"text": text, "lines": wrap_lines(text), "score": r["score"], "confidence": round(r["score"] / 100, 2),
                          "reason": r["reason"], "kinds": r["kinds"], "flags": r["flags"],
                          "start": round(float(toks[0]["start"]), 3), "end": round(float(toks[-1]["end"]), 3)})
    cands.sort(key=lambda c: (-c["score"], c["start"]))
    picked = []
    for c in cands:
        if any(c["start"] < p["end"] and p["start"] < c["end"] for p in picked):
            continue
        picked.append(c)
        if len(picked) >= n:
            break
    return picked


def choose_hook(candidates, min_score: float = MIN_HOOK_SCORE):
    """The top candidate if it is good enough and has no dealbreaker, else None (the person writes one)."""
    for c in candidates:
        if c["score"] >= min_score and not c["flags"]:
            return c
    return None
