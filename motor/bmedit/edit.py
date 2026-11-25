"""Edit model of the corrector editor (Phase 3, task 3.1; REQ-034, REQ-081).

The engine stays the owner of the state. The person's edits live in project.json under `edits`:
  rev          integer, +1 on every change (the app sends `base_rev`; a stale one is a conflict)
  cut_words    runs [i, j] of word indices the person deleted (each run becomes a cut "manual")
  restore_words runs [i, j] of words the engine had cut and the person brought back (protected spans)
  word_text    {"<i>": "text"} corrected words; times never change (corregir "rasasi" no mueve nada)
  base_keep    the keep of the last automatic plan WITHOUT the person's cuts and restores
  dirty        true until the draft is rebuilt with these edits
`keep` is recomputed from base_keep at once (the preview follows every edit); the draft is rebuilt on request. Undo/redo keep
MAX_UNDO snapshots of `edits` in work/edits-history.json (atomic writes, like project.json)."""
from __future__ import annotations

import copy
import json
import os
import tempfile
import unicodedata

from . import project
from .paths import is_reparse, safe_join

MAX_UNDO = 50
MAX_OPS = 200
MAX_WORD = 60
EDITABLE = ("draft", "reviewed", "exported")
HISTORY = "edits-history.json"
MIN_GAP = 0.02
SFX_MATCH = 0.25          # a placed sound is "the same" when its rule matches and its time is this close (seconds)
MAX_SFX_EDITS = 200
QUALITY_IDS = ("exposure", "white_balance", "denoise", "sharpen", "stabilize", "lut",
               "voice_denoise", "highpass", "dehum", "deesser", "level_match")
SFX_ON = ("hook", "cut", "keyword", "number", "periodic")
MANUAL_REASON = "corte manual de la persona"
MAX_RUNS = 5000            # F3-01: caps on what project.json / the history may carry (they can be edited or copied by hand)
MAX_SPANS = 500
MAX_WORD_FIXES = 200_000
MAX_KEEP = 5000
MAX_INDEX = 200_000


class EditError(ValueError):
    """The edit is not possible; the message is for the person."""


class Conflict(EditError):
    """`base_rev` is not the current revision (another window or an older state)."""


# ------------------------------------------------------------------ words
def _raw_words(proj) -> list:
    t = proj.data.get("transcript") or {}
    rel = t.get("words_path")
    if not rel:
        return []
    p = safe_join(proj.dir, rel)
    if not p.is_file() or is_reparse(p) or p.stat().st_size > 50_000_000:
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for w in data.get("words", []) if isinstance(data, dict) else []:
        try:
            out.append({"word": str(w["word"]), "start": float(w["start"]), "end": float(w["end"])})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _int(x, lo=0, hi=MAX_INDEX):
    return x if isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi else None


def _runs(raw, n=None) -> list:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if len(out) >= MAX_RUNS:
            break
        if not (isinstance(r, (list, tuple)) and len(r) == 2):
            continue
        a = _int(r[0])
        b = min(r[1], MAX_INDEX) if isinstance(r[1], int) and not isinstance(r[1], bool) and r[1] >= 0 else None
        if a is None or b is None or a > b:
            continue
        if n is not None:
            if a >= n:
                continue
            b = min(b, n - 1)
        out.append([a, b])
    return out


def _clean(e, n=None) -> dict:
    """F3-01: only the known keys, with their types, ranges and caps; anything else is dropped (never trusted from disk)."""
    e = e if isinstance(e, dict) else {}
    fixes = {}
    for k, v in (e.get("word_text") or {}).items() if isinstance(e.get("word_text"), dict) else []:
        if len(fixes) >= MAX_WORD_FIXES:
            break
        if isinstance(k, str) and k.isdigit() and int(k) < (n if n is not None else MAX_INDEX):
            try:
                fixes[k] = _check_text(v)
            except EditError:
                continue
    spans = []
    for x in e.get("restore_spans") or [] if isinstance(e.get("restore_spans"), list) else []:
        if len(spans) >= MAX_SPANS:
            break
        if isinstance(x, (list, tuple)) and len(x) == 2:
            a, b = _num(x[0]), _num(x[1])
            if a is not None and b is not None and 0 <= a < b:
                spans.append([a, b])
    sfx = []
    for x in e.get("sfx") or [] if isinstance(e.get("sfx"), list) else []:
        if len(sfx) >= MAX_SFX_EDITS or not isinstance(x, dict):
            continue
        on, t, act = x.get("on"), _num(x.get("t")), x.get("action")
        if on not in SFX_ON or t is None or act not in ("remove", "move"):
            continue
        item = {"on": on, "t": t, "action": act}
        if act == "move":
            to = _num(x.get("to"))
            if to is None or to < 0:
                continue
            item["to"] = to
        sfx.append(item)
    base = None
    bk = e.get("base_keep")
    if isinstance(bk, list) and len(bk) <= MAX_KEEP:
        base = []
        for k in bk:
            s0 = _num(k.get("start")) if isinstance(k, dict) else None
            e0 = _num(k.get("end")) if isinstance(k, dict) else None
            if s0 is None or e0 is None or e0 < s0:
                base = None
                break
            z = _num(k.get("zoom", 1.0))
            base.append({"start": s0, "end": e0, "zoom": z if z is not None else 1.0})
    rev = _int(e.get("rev", 0), 0, 10 ** 9)
    return {"rev": rev or 0, "cut_words": _runs(e.get("cut_words"), n), "restore_words": _runs(e.get("restore_words"), n),
            "word_text": fixes, "restore_spans": spans, "sfx": sfx,
            "quality_off": sorted({q for q in (e.get("quality_off") or []) if isinstance(q, str) and q in QUALITY_IDS})
            if isinstance(e.get("quality_off"), list) else [],
            "base_keep": base, "dirty": e.get("dirty") is True}


def _edits(d, n=None) -> dict:
    return _clean(d.get("edits"), n)


def corrected_words(proj) -> list:
    """The transcription with the person's corrections (text only; times untouched). What the subtitles use."""
    words = _raw_words(proj)
    fixes = _edits(proj.data)["word_text"]
    return [dict(w, word=fixes.get(str(i), w["word"])) for i, w in enumerate(words)]


# ------------------------------------------------------------------ runs and spans
def _to_set(runs, n=MAX_INDEX + 1) -> set:
    out = set()
    for a, b in runs:
        out.update(range(max(0, int(a)), min(int(b), n - 1) + 1))
    return out


def _to_runs(idx: set) -> list:
    runs = []
    for i in sorted(idx):
        if runs and runs[-1][1] == i - 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return runs


def _spans(runs, words) -> list:
    return [(round(words[a]["start"], 3), round(words[b]["end"], 3)) for a, b in runs if 0 <= a <= b < len(words)]


def _inside(t, keep) -> bool:
    return any(s <= t <= e for s, e in keep)


def _mid(w) -> float:
    return (w["start"] + w["end"]) / 2


def _keep_pairs(keep) -> list:
    return [(float(k["start"]), float(k["end"])) for k in keep or []]


def compose_keep(base_keep, cut_spans, restore_spans, duration=None) -> list:
    """base_keep minus the person's cuts plus the restored spans; merged, sorted, zoom carried from the base piece."""
    pieces = []
    for k in base_keep:
        segs = [(float(k["start"]), float(k["end"]))]
        for a, b in cut_spans:
            nxt = []
            for s, e in segs:
                if b <= s or a >= e:
                    nxt.append((s, e))
                    continue
                if a > s:
                    nxt.append((s, a))
                if b < e:
                    nxt.append((b, e))
            segs = nxt
        pieces += [{"start": round(s, 3), "end": round(e, 3), "zoom": k.get("zoom", 1.0)} for s, e in segs if e - s > MIN_GAP]
    for a, b in restore_spans:
        if duration is not None:
            a, b = max(0.0, a), min(float(duration), b)
        if b - a > MIN_GAP:
            pieces.append({"start": round(a, 3), "end": round(b, 3), "zoom": 1.0})
    pieces.sort(key=lambda p: p["start"])
    out = []
    for p in pieces:
        if out and p["start"] <= out[-1]["end"] + MIN_GAP:
            out[-1]["end"] = max(out[-1]["end"], p["end"])
        else:
            out.append(dict(p))
    return out


# ------------------------------------------------------------------ view
def _states(d, words, e) -> list:
    base = _keep_pairs(e["base_keep"] if e["base_keep"] is not None else d.get("keep"))
    cut, restored = _to_set(e["cut_words"]), _to_set(e["restore_words"])
    proposed = [(p["start"], p["end"]) for p in d.get("proposals", []) if p.get("status") == "proposed"]
    out = []
    for i, w in enumerate(words):
        m = _mid(w)
        if i in cut:
            out.append("cut_manual")
        elif i in restored:
            out.append("restored")
        elif not _inside(m, base):
            out.append("cut")
        elif any(a <= m <= b for a, b in proposed):
            out.append("proposed")
        else:
            out.append("kept")
    return out


def _history_path(proj):
    return proj.work / HISTORY


def _load_history(proj) -> dict:
    p = _history_path(proj)
    try:
        if p.is_file() and not is_reparse(p) and p.stat().st_size < 20_000_000:
            h = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(h, dict) and isinstance(h.get("undo"), list) and isinstance(h.get("redo"), list):
                return {k: [_snap(_clean(x)) for x in h[k][-MAX_UNDO:] if isinstance(x, dict)] for k in ("undo", "redo")}
    except (OSError, ValueError):
        pass
    return {"undo": [], "redo": []}


def _save_history(proj, h) -> None:
    p = _history_path(proj)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".edits-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(h, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _duration(d):
    return float((d.get("sources") or [{}])[0].get("duration") or 0.0)


def _sfx_match(p, x) -> bool:
    return p.get("on") == x.get("on") and abs(float(p.get("t", -99)) - float(x.get("t", 99))) <= SFX_MATCH


def apply_sfx_edits(placements, edits) -> list:
    """The person's sound edits applied to what the style rules placed (remove, or move to another output time)."""
    out = []
    for p in placements:
        hit = next((x for x in (edits or {}).get("sfx", []) if _sfx_match(p, x)), None)
        if hit and hit.get("action") == "remove":
            continue
        if hit and hit.get("action") == "move":
            p = dict(p, t=round(float(hit["to"]), 3), reason=(str(p.get("reason", "")) + " (movido por la persona)")[:200])
        out.append(p)
    return sorted(out, key=lambda x: x["t"])


def quality_off(proj) -> list:
    return list(_edits(proj.data)["quality_off"])


def _panels(d, e) -> dict:
    rs = [(float(a), float(b)) for a, b in e["restore_spans"]]
    cuts = []
    for c in d.get("cuts", []):
        a, b = float(c["start"]), float(c["end"])
        manual = MANUAL_REASON in str(c.get("reason", ""))
        cuts.append({"kind": "manual" if manual else "auto", "id": c.get("id"), "start": round(a, 3), "end": round(b, 3),
                     "reason": str(c.get("reason", ""))[:200], "restored": any(x <= a + 1e-3 and y >= b - 1e-3 for x, y in rs)})
    for x in d.get("proposals", []):
        cuts.append({"kind": "proposal", "id": x.get("id"), "start": round(float(x["start"]), 3), "end": round(float(x["end"]), 3),
                     "reason": str(x.get("reason", ""))[:200], "restored": False, "status": x.get("status")})
    cuts.sort(key=lambda c: c["start"])
    sfx = []
    for pl in (d.get("sfx") or {}).get("placements", []):
        hit = next((x for x in e["sfx"] if _sfx_match(pl, x)), None)
        state = {"remove": "removed", "move": "moved"}.get((hit or {}).get("action"), "on")
        sfx.append({"on": pl.get("on"), "t": round(float(pl.get("t", 0)), 3), "sound": str(pl.get("sound", ""))[:80],
                    "source": str(pl.get("source", ""))[:120], "gain_db": pl.get("gain_db"), "reason": str(pl.get("reason", ""))[:200],
                    "state": state, "to": hit["to"] if state == "moved" else None})
    quality = []
    for src in (d.get("corrections") or {}).values():
        for it in list(src.get("video", [])) + list(src.get("audio", [])):
            quality.append({"id": it.get("id"), "label": str(it.get("label", ""))[:80], "applied": bool(it.get("applied")),
                            "reason": str(it.get("reason", ""))[:200], "off": it.get("id") in e["quality_off"]})
        break   # one source per project today
    return {"cuts": cuts, "sfx": sfx, "quality": quality}


def view(proj) -> dict:
    d = proj.data
    words = _raw_words(proj)
    e = _edits(d, len(words))
    st = _states(d, words, e)
    h = _load_history(proj)
    return {"rev": e["rev"], "dirty": e["dirty"], "can_undo": bool(h["undo"]), "can_redo": bool(h["redo"]),
            "words": [{"i": i, "text": e["word_text"].get(str(i), w["word"]), "start": round(w["start"], 3), "end": round(w["end"], 3),
                       "state": st[i], "edited": str(i) in e["word_text"]} for i, w in enumerate(words)],
            "panels": _panels(d, e)}


# ------------------------------------------------------------------ changes
def _check_text(text) -> str:
    if not isinstance(text, str):
        raise EditError("la palabra debe ser texto")
    s = unicodedata.normalize("NFC", text).strip()
    if not s or len(s) > MAX_WORD:
        raise EditError(f"la palabra debe tener entre 1 y {MAX_WORD} caracteres")
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") for c in s):
        raise EditError("la palabra tiene caracteres no permitidos")
    return s


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) < 1e7 else None


def _apply_ops(d, words, e, ops) -> None:
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS:
        raise EditError(f"se esperaban entre 1 y {MAX_OPS} cambios")
    base = _keep_pairs(e["base_keep"])
    cut, restored = _to_set(e["cut_words"]), _to_set(e["restore_words"])
    n = len(words)
    for op in ops:
        kind = op.get("op") if isinstance(op, dict) else None
        if kind in ("words.cut", "words.restore"):
            a, b = op.get("from"), op.get("to")
            if not (isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) and 0 <= a <= b < n):
                raise EditError("rango de palabras fuera de la transcripcion")
            for i in range(a, b + 1):
                auto_cut = not _inside(_mid(words[i]), base)
                if kind == "words.cut":
                    restored.discard(i)
                    if not auto_cut:
                        cut.add(i)
                else:
                    cut.discard(i)
                    if auto_cut:
                        restored.add(i)
        elif kind == "word.text":
            i = op.get("i")
            if not (isinstance(i, int) and not isinstance(i, bool) and 0 <= i < n):
                raise EditError("palabra fuera de la transcripcion")
            text = _check_text(op.get("text"))
            if text == words[i]["word"]:
                e["word_text"].pop(str(i), None)
            else:
                e["word_text"][str(i)] = text
        elif kind in ("span.restore", "span.cut"):
            a, b = _num(op.get("start")), _num(op.get("end"))
            dur = _duration(d)
            if a is None or b is None or not 0 <= a < b <= dur + 1e-6:
                raise EditError("tramo fuera del video")
            a, b = round(a, 3), round(b, 3)
            spans = [x for x in e["restore_spans"] if not (x[0] < b and x[1] > a)]
            if kind == "span.restore":
                if len(spans) >= MAX_SPANS:
                    raise EditError("demasiados tramos recuperados: rearme el borrador o deshaga alguno")
                spans.append([a, b])
            e["restore_spans"] = sorted(spans)
        elif kind in ("sfx.remove", "sfx.restore", "sfx.move"):
            on, t = op.get("on"), _num(op.get("t"))
            placed = (d.get("sfx") or {}).get("placements", [])
            if on not in SFX_ON or t is None or not any(_sfx_match(pl, {"on": on, "t": t}) for pl in placed):
                raise EditError("no hay un sonido de esa regla en ese momento")
            rest = [x for x in e["sfx"] if not _sfx_match(x, {"on": on, "t": t})]
            if kind == "sfx.remove":
                rest.append({"on": on, "t": round(t, 3), "action": "remove"})
            elif kind == "sfx.move":
                to = _num(op.get("to"))
                out_dur = sum(float(k["end"]) - float(k["start"]) for k in d.get("keep", []))
                if to is None or not 0 <= to <= max(0.0, out_dur - 0.05):
                    raise EditError("el sonido debe quedar dentro del video")
                rest.append({"on": on, "t": round(t, 3), "action": "move", "to": round(to, 3)})
            if len(rest) > MAX_SFX_EDITS:
                raise EditError("demasiados cambios de sonido")
            e["sfx"] = rest
        elif kind == "quality.set":
            qid, on = op.get("id"), op.get("on")
            if qid not in QUALITY_IDS or not isinstance(on, bool):
                raise EditError("arreglo desconocido")
            off = set(e["quality_off"])
            if on:
                off.discard(qid)
            else:
                off.add(qid)
            e["quality_off"] = sorted(off)
        else:
            raise EditError("cambio desconocido")
    e["cut_words"], e["restore_words"] = _to_runs(cut), _to_runs(restored)
    states = _states(d, words, e)
    if words and all(s in ("cut", "cut_manual") for s in states):
        raise EditError("con ese corte no queda nada dicho en el video: deje al menos una frase")


def _commit(proj, e, h) -> dict:
    d = proj.data
    words = _raw_words(proj)
    dur = (d.get("sources") or [{}])[0].get("duration")
    restore = _spans(e["restore_words"], words) + [(float(a), float(b)) for a, b in e["restore_spans"]]
    if e["base_keep"] is None:   # a history entry without its automatic plan: start from what the project keeps now
        e["base_keep"] = copy.deepcopy(d.get("keep") or [])
    d["keep"] = compose_keep(e["base_keep"], _spans(e["cut_words"], words), restore, dur)
    d["edits"] = e
    _save_history(proj, h)
    project.save(proj)       # atomic (temp + os.replace), validated against the schema
    return view(proj)


def _editable(proj, words, ops=()):
    d = proj.data
    if d.get("status") not in EDITABLE:
        raise EditError(f"el video esta en estado '{d.get('status')}': espere a que termine para editarlo")
    if not words and any(isinstance(o, dict) and str(o.get("op", "")).startswith("word") for o in ops):
        raise EditError("este video no tiene transcripcion para editar")


def apply(proj, base_rev: int, ops) -> dict:
    d = proj.data
    words = _raw_words(proj)
    _editable(proj, words, ops if isinstance(ops, list) else [])
    e = _edits(d, len(words))
    if base_rev != e["rev"]:
        raise Conflict("el proyecto cambio mientras tanto: se recargo la ultima version")
    before = copy.deepcopy(e)
    if e["base_keep"] is None:
        e["base_keep"] = copy.deepcopy(d.get("keep") or [])
        before["base_keep"] = e["base_keep"]
    _apply_ops(d, words, e, ops)
    e["rev"] += 1
    e["dirty"] = True
    h = _load_history(proj)
    h["undo"] = (h["undo"] + [_snap(before)])[-MAX_UNDO:]
    h["redo"] = []
    return _commit(proj, e, h)


def _snap(e) -> dict:
    return {k: copy.deepcopy(e[k]) for k in ("cut_words", "restore_words", "word_text", "base_keep", "restore_spans", "sfx", "quality_off")}


def _step(proj, src: str, dst: str) -> dict:
    words = _raw_words(proj)
    _editable(proj, words)
    e = _edits(proj.data, len(words))
    h = _load_history(proj)
    if not h[src]:
        raise EditError("no hay nada que deshacer" if src == "undo" else "no hay nada que rehacer")
    target = h[src].pop()
    h[dst] = (h[dst] + [_snap(e)])[-MAX_UNDO:]
    e.update(_snap(_clean(target, len(words))))
    e["rev"] += 1
    e["dirty"] = True
    return _commit(proj, e, h)


def undo(proj) -> dict:
    return _step(proj, "undo", "redo")


def redo(proj) -> dict:
    return _step(proj, "redo", "undo")


# ------------------------------------------------------------------ the draft rebuild
def render_inputs(proj) -> dict:
    """What the automatic pass needs to rebuild the draft with the person's edits."""
    e = _edits(proj.data)
    words = _raw_words(proj)
    removals = [{"start": a, "end": b, "why": MANUAL_REASON, "confidence": 1.0, "kind": "manual"}
                for a, b in _spans(e["cut_words"], words)]
    protect = _spans(e["restore_words"], words) + [(float(a), float(b)) for a, b in e["restore_spans"]]
    return {"removals": removals, "protect": protect, "words": corrected_words(proj), "sfx": e["sfx"], "quality_off": e["quality_off"],
            "has_edits": bool(e["cut_words"] or e["restore_words"] or e["word_text"])}


def mark_rendered(proj, base_keep=None) -> None:
    """Called after a successful rebuild: the draft reflects the edits; base_keep is the new automatic plan."""
    d = proj.data
    if not isinstance(d.get("edits"), dict):
        return
    e = _edits(d)
    e["dirty"] = False
    if base_keep is not None:
        e["base_keep"] = base_keep
    d["edits"] = e
