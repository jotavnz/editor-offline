"""Sound effects by style rules (ADR-012). Nothing is placed unless the style asks for it
(`sfx_rules[format]`); Gabriel A/E = none.

Rule forms in style.json `sfx_rules[format]`:
  "none"
  {"first": 1.4, "every": 1.3, "sound": "click-soft", "gain_db": -6}            legacy periodic ticks
  [ {"on": "hook"|"cut"|"keyword"|"number"|"periodic", "sound": "<pack file or library id>" | "category": "<cat>",
     "gain_db": -10, "max": 8, "offset": 0.0, "max_len": 1.2, "first": 1.4, "every": 1.3} ... ]

Every placement carries its reason (decisions in project.json). The mix ducks the effects under the voice
(sidechaincompress, see render.py). Files come from the pack's sfx/ folder or from the shared library (hash
checked, licence status `verified`/`declared` only: P6)."""
from __future__ import annotations

import math
from pathlib import Path

from . import library
from .paths import PathError, safe_join

MAX_SFX = 24
GLOBAL_MIN_GAP = 0.5
AUDIO_EXT = (".mp3", ".wav", ".ogg", ".flac", ".m4a")
CATEGORY_DEFAULT = {"hook": "pop", "cut": "whoosh", "keyword": "ding", "number": "ding", "periodic": "click"}
DEFAULT_GAIN = {"hook": -12.0, "cut": -14.0, "keyword": -14.0, "number": -14.0, "periodic": -10.0}


def normalize_rules(raw) -> list:
    if raw is None or raw == "none":
        return []
    if isinstance(raw, dict):  # legacy periodic form
        return [{"on": "periodic", "sound": raw.get("sound"), "first": raw.get("first", 0), "every": raw.get("every", 2.0),
                 "gain_db": raw.get("gain_db", DEFAULT_GAIN["periodic"])}]
    return [dict(r) for r in raw]


def _pack_file(pack_dir, name):
    if not name:
        return None
    for ext in AUDIO_EXT:
        try:
            p = safe_join(Path(pack_dir), f"sfx/{name}{ext}")
        except PathError:
            continue
        if p.is_file():
            return p
    return None


def resolve_sound(rule, pack_dir, style_id, idx, cat: library.Catalog):
    """-> (path, label, source) or None. Pack file by name first, then library id, then library category."""
    name = rule.get("sound")
    p = _pack_file(pack_dir, name)
    if p:
        return p, name, f"pack:{style_id}"
    if name and cat.get(name):
        item = cat.get(name)
        f = cat.file_for(item)
        if f:
            return f, item["id"], item.get("source", "library")
    category = rule.get("category") or CATEGORY_DEFAULT.get(rule["on"])
    cands = [(i, cat.file_for(i)) for i in cat.by_category(category)]
    cands = [(i, f) for i, f in cands if f]
    if cands:
        item, f = library.pick(cands, f"{style_id}:{idx}:{category}")
        return f, item["id"], item.get("source", "library")
    return None


def plan_sfx(rules_raw, *, pack_dir, style_id, keep, out_dur, hook_visible: bool, highlights, catalog=None) -> dict:
    """Returns {"placements": [...], "skipped": [...], "rules": n}. Times are output-timeline seconds."""
    rules = normalize_rules(rules_raw)
    if not rules:
        return {"placements": [], "skipped": [], "rules": 0}
    cat = catalog or library.sounds()
    placements, skipped = [], []
    joints, acc = [], 0.0
    for i, (s, e) in enumerate(keep):
        if i > 0:
            joints.append(acc)
        acc += e - s
    for idx, r in enumerate(rules):
        on = r.get("on")
        sound = resolve_sound(r, pack_dir, style_id, idx, cat)
        if not sound:
            skipped.append({"rule": on, "why": "no hay un sonido utilizable (archivo ausente, hash distinto o licencia no verificada)"})
            continue
        path, label, source = sound
        times = []
        if on == "hook" and hook_visible:
            times = [(0.1, "aparece el texto de gancho")]
        elif on == "cut":
            times = [(t, "corte en este punto") for t in joints]
        elif on in ("keyword", "number"):
            times = [(h["start"], f"{'numero' if h['kind'] == 'number' else 'palabra clave'}: {h['word']}")
                     for h in highlights if (on == "number") == (h["kind"] == "number")]
        elif on == "periodic":
            first, every = float(r.get("first", 0)), float(r.get("every", 2.0))
            t = first
            while t < out_dur - 0.2:
                times.append((t, "tic periodico del formato"))
                t += every
        gain = float(r.get("gain_db", DEFAULT_GAIN.get(on, -12.0)))
        for t, why in times[:int(r.get("max", MAX_SFX))]:
            t = max(0.0, t + float(r.get("offset", 0.0)))
            if t >= out_dur - 0.05:
                continue
            placements.append({"t": round(t, 3), "file": str(path), "sound": label, "source": source, "gain_db": gain,
                               "max_len": float(r.get("max_len", 1.2)), "on": on,
                               "reason": f"{why} (regla {idx + 1}: {on})"})
    placements.sort(key=lambda p: p["t"])
    kept, last = [], -9.0
    cap = max(1, min(MAX_SFX, int(math.ceil(out_dur / 1.0))))
    for p in placements:
        if p["t"] - last < GLOBAL_MIN_GAP:
            skipped.append({"rule": p["on"], "t": p["t"], "why": "demasiado cerca de otro sonido"})
            continue
        if len(kept) >= cap:
            skipped.append({"rule": p["on"], "t": p["t"], "why": "tope de densidad de sonidos"})
            continue
        kept.append(p)
        last = p["t"]
    return {"placements": kept, "skipped": skipped, "rules": len(rules)}
