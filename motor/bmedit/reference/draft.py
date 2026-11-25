"""Map a reference analysis to a bmedit.style/1 DRAFT with a confidence and the evidence for every value.

Rules (ADR-011): a value we could not measure is marked "NO DISPONIBLE" and never invented; the schema's required
fields that we cannot measure (fonts, silence...) keep the generic base-barketing default and are listed as
`default`. The draft is never used by the engine until a person reviews and saves it (REQ-093). We copy editing
grammar only: no words from the reference's text, no sounds, no music enter the draft.
"""
from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

from .. import schema
from ..paths import sanitize_filename
from ..styles import APP_STYLES
from . import grade as grade_mod

NA = "NO DISPONIBLE"
ASS_LINE_FACTOR = 1.2      # libass FontSize is the line height (ascent+descent), ~1.2 x the em size we estimate
FORMAT_KEY = "referencia"


def label(score: float) -> str:
    return "high" if score >= 0.75 else "medium" if score >= 0.5 else "low"


class Fields:
    """Ordered registry of style fields: value + confidence + evidence, or NO DISPONIBLE + reason."""

    def __init__(self):
        self.items: dict = {}

    def measured(self, path: str, value, score: float, evidence: str):
        self.items[path] = {"value": value, "confidence": label(score), "score": round(score, 2), "evidence": evidence}

    def na(self, path: str, reason: str):
        self.items[path] = {"value": None, "confidence": NA, "score": 0.0, "evidence": reason}

    def default(self, path: str, value, reason: str):
        self.items[path] = {"value": value, "confidence": "none", "score": 0.0, "evidence": "valor por defecto (no medido): " + reason}


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def map_fields(a: dict) -> Fields:
    F = Fields()
    m, sh, au, tx, gr = a["media"], a["shots"], a.get("audio", {}), a.get("text", {}), a.get("grade", {})

    # ---- canvas
    F.measured("canvas.w", int(m["w"]), 0.95, f"ffprobe: {m['w']}x{m['h']} ({m['aspect']})")
    F.measured("canvas.h", int(m["h"]), 0.95, "ffprobe")
    fps = int(round(m.get("fps") or 30))
    F.measured("canvas.fps", _clamp(fps, 12, 60), 0.95, f"ffprobe: {m.get('fps')} fps")

    # ---- cut rhythm
    n = sh.get("n_cuts", 0)
    if n >= 3:
        hard = sh.get("hard_cut_ratio") or 0.0
        fast = sh["cuts_per_min"] > 150
        score = 0.85 if (n >= 8 and hard >= 0.8 and not fast) else 0.65 if n >= 4 else 0.4
        if fast:
            score = min(score, 0.6)
        ev = (f"PySceneDetect ContentDetector: {n} cortes en {sh['duration']} s, planos de {sh['min_shot_s']} a {sh['max_shot_s']} s, "
              f"{int(round(hard * 100))}% cortes secos" + ("; ritmo muy rapido: planos con mucho movimiento pueden confundirse" if fast else ""))
        F.measured("rules.avg_shot_s", sh["mean_shot_s"], score, ev)
        F.measured("rules.median_shot_s", sh["median_shot_s"], score, ev)
        F.measured("rules.cuts_per_min", sh["cuts_per_min"], score, ev)
        F.measured("rules.hard_cut_ratio", hard, score - 0.1, "perfil de la puntuacion de escena: pico en un cuadro = corte seco; rampa = transicion")
        F.measured("rules.no_transitions", bool(hard >= 0.85), score - 0.1, "todos o casi todos los cortes son secos" if hard >= 0.85 else "hay transiciones graduales")
        curve = sh.get("pacing_cuts_per_s_thirds")
        if curve:
            F.measured("rules.pacing_cuts_per_s_start_mid_end", ",".join(str(x) for x in curve), score - 0.1, "cortes por segundo en cada tercio del video")
    else:
        F.na("rules.avg_shot_s", f"solo {n} cortes detectados: no hay ritmo que medir (plano largo o video sin cortes)")

    # ---- hook (text on screen in the first seconds)
    hk = tx.get("hook")
    if hk:
        scan = tx.get("scan", {})
        res = 1.0 / max(scan.get("fps", 6.0), 1.0)
        base = 0.6 if scan.get("fps", 6.0) >= 3 else 0.45
        ev = f"OCR (RapidOCR) cada {res:.2f} s: texto principal visible de {hk['t0']} s a {round(hk['t0'] + hk['duration'], 2)} s"
        F.measured("hook.on_screen_s", _clamp(round(hk["duration"], 1), 0.5, 10.0), base, ev + f"; precision +-{res:.2f} s")
        F.measured("formats.referencia.hook_text.duration", _clamp(round(hk["duration"], 1), 0.5, 30.0), base, ev)
        F.measured("hook_text.y", _clamp(round(hk["yc"], 2), 0.05, 0.95), base + 0.05, f"centro vertical de la caja OCR: {hk['yc']:.3f} de la altura")
        F.measured("formats.referencia.hook_text.y", _clamp(round(hk["yc"], 2), 0.05, 0.95), base + 0.05, "igual que hook_text.y")
        F.measured("hook_text.size_pct_w", _clamp(round(hk["size_pct_w"] * ASS_LINE_FACTOR, 1), 1, 15), 0.45,
                   f"alto de la caja OCR calibrado (texto {hk['case']}): em ~{hk['size_pct_w']}% del ancho, x{ASS_LINE_FACTOR} para el tamano ASS (altura de linea)")
        if hk["case"] in ("upper", "lower", "mixed"):
            F.measured("formats.referencia.hook_text.upper", hk["case"] == "upper", 0.65, f"texto del gancho en {hk['case']} segun el OCR")
        if hk.get("color"):
            F.measured("analysis.hook_text.color", hk["color"], 0.5, "k-means de los pixeles dentro de la caja (el estilo aun no guarda color de gancho)")
    else:
        F.na("hook.on_screen_s", "no se detecto un texto de gancho en los primeros 3 s (el gancho puede ser hablado o visual)")
    fc = a["hook_facts"]["first_cut_s"]
    if fc is not None:
        F.measured("analysis.hook.first_cut_s", fc, 0.8 if sh.get("hard_cut_ratio", 0) >= 0.8 else 0.6, "primer corte detectado")

    # ---- captions
    cp = tx.get("captions")
    busy = tx.get("color_bg_std", 0) > 45
    busy_note = f"; fondo muy cargado (desviacion {tx.get('color_bg_std')}): lectura poco fiable" if busy else ""
    if cp:
        n_c = cp["n"]
        pos = 0.7 if n_c >= 4 else 0.45
        F.measured("subtitles.y", _clamp(round(cp["yc"], 2), 0.05, 0.95), pos, f"mediana de {n_c} tarjetas OCR en la misma banda: centro en {cp['yc']:.3f}")
        F.measured("formats.referencia.subtitle_y", _clamp(round(cp["yc"], 2), 0.05, 0.95), pos, "igual que subtitles.y")
        F.measured("subtitles.size_pct_w", _clamp(round(cp["size_pct_w"] * ASS_LINE_FACTOR, 1), 1, 15), 0.5 if n_c >= 4 else 0.35,
                   f"mediana del alto de caja OCR calibrado: em ~{cp['size_pct_w']}% del ancho, x{ASS_LINE_FACTOR} para el tamano ASS; la tipografia real puede variar +-20%")
        if cp["case"] in ("upper", "lower", "mixed"):
            F.measured("subtitles.lower", cp["case"] == "lower", 0.6 if n_c >= 3 else 0.4, f"mayusculas/minusculas del texto leido por el OCR: {cp['case']}")
        F.measured("subtitles.max_words", int(_clamp(round(cp["words_per_card_median"]), 1, 4)), 0.4,
                   "mediana de palabras por tarjeta; el OCR a veces junta o pierde espacios")
        F.measured("analysis.captions.card_duration_median_s", cp["card_duration_median"], 0.5, "mediana de la duracion de cada tarjeta de subtitulo")
        F.measured("formats.referencia.subtitles", True, 0.7, f"{n_c} tarjetas de texto en la banda inferior")
        col = tx.get("text_color")
        if col:
            F.measured("analysis.captions.text_color", col["hex"], 0.35 if busy else 0.55, f"color de relleno dominante: {col['n']} de {col['of']} tarjetas{busy_note}")
    else:
        F.na("subtitles.y", "no se detectaron subtitulos quemados en la referencia")
        F.measured("formats.referencia.subtitles", False, 0.5, "sin tarjetas de texto repetidas detectadas")
    hl = tx.get("highlight_color")
    if hl:
        hs = 0.35 if busy else (0.55 if hl["n"] >= 2 else 0.4)
        F.measured("highlights.color", hl["hex"], hs, f"color saturado distinto del texto base en {hl['n']} de {hl['of']} tarjetas{busy_note}")
        F.measured("highlights.enabled", True, hs, "hay palabras o tarjetas resaltadas con otro color")
    elif cp:
        F.measured("highlights.enabled", False, 0.4, "todas las tarjetas usan el mismo color")

    # ---- audio
    if au.get("lufs") is not None:
        s = 0.8 if au.get("active_ratio", 0) >= 0.5 else 0.5
        lv = _clamp(round(au["lufs"], 1), -30, -8)
        F.measured("audio.lufs", lv, s if lv == round(au["lufs"], 1) else s - 0.25,
                   f"ffmpeg ebur128: {au['lufs']} LUFS integrado, rango {au.get('lra')} LU" + ("" if lv == round(au["lufs"], 1) else f"; recortado al rango del esquema (-30 a -8) -> {lv}"))
    else:
        F.na("audio.lufs", "la referencia no tiene audio medible")
    if au.get("true_peak") is not None:
        tp = _clamp(round(au["true_peak"], 1), -6, 0)
        F.measured("audio.true_peak", tp, 0.8 if tp == round(au["true_peak"], 1) else 0.5,
                   f"ffmpeg ebur128: pico real {au['true_peak']} dBFS" + ("" if tp == round(au["true_peak"], 1) else f"; recortado al rango del esquema (-6 a 0) -> {tp}"))
    music = bool(au.get("music_present"))
    ms = 0.55 if au.get("music_confidence") == "medium" else 0.35
    if au.get("silent") or not m.get("has_audio"):
        F.na("formats.referencia.music", "sin audio en la referencia")
    else:
        F.measured("formats.referencia.music", "optional" if music else "none", ms,
                   (f"energia sostenida: nivel minimo {au.get('rms_db_p10')} dBFS, {int(au.get('active_ratio', 0) * 100)}% del tiempo con sonido" if music
                    else f"hay silencio entre golpes y voz (nivel minimo {au.get('rms_db_p10')} dBFS): no se detecta cama musical"))
    if music:
        F.measured("analysis.music.bed_level_db", au.get("bed_level_db"), ms, "percentil 10 del nivel RMS (la cama nunca baja de ahi)")
        if au.get("tempo_bpm"):
            F.measured("analysis.music.tempo_bpm", au["tempo_bpm"], 0.3, "autocorrelacion de inicios (librosa); orientativo")

    # ---- SFX / hits relative to the cuts
    on_cut = au.get("onsets_on_cut_ratio")
    covered = au.get("cuts_with_hit_ratio")
    n_ons = au.get("n_onsets", 0)
    rules = []
    if n_ons >= 3 and sh.get("n_cuts", 0) >= 3 and on_cut is not None:
        s = 0.3 if music else 0.6
        cave = "; con musica de fondo los golpes se confunden con el ritmo musical" if music else ""
        if on_cut >= 0.5 and (covered or 0) >= 0.3:
            r = {"on": "cut", "max": int(_clamp(round(covered * sh["n_cuts"]), 1, 24))}
            off = au.get("median_offset_to_cut_s")
            if off is not None:
                r["offset"] = float(_clamp(round(off, 2), -1, 1))
            rules.append(r)
            F.measured("analysis.sfx.cuts_with_hit_ratio", covered, s, f"{int(covered * 100)}% de los cortes tienen un golpe a +-{audio_window()} s{cave}")
            F.measured("analysis.sfx.median_offset_s", off, s - 0.1, "inicio del golpe menos el corte (mediana); tambien afecta el retraso del detector")
        if a["hook_facts"].get("hit_on_first_text"):
            rules.append({"on": "hook"})
            F.measured("analysis.sfx.hit_on_hook", True, s - 0.05, "hay un golpe al aparecer el primer texto")
        if hasattr(au, "get") and au.get("hit_centroid_hz_median"):
            F.measured("analysis.sfx.descriptor", f"centroide {au['hit_centroid_hz_median']} Hz, duracion {au.get('hit_length_s_median')} s", 0.3,
                       "descriptor orientativo para elegir la categoria a mano; no identifica el sonido")
        if rules:
            F.measured(f"sfx_rules.{FORMAT_KEY}", rules, s - 0.05, f"{n_ons} golpes detectados por inicios de energia (librosa){cave}")
    if not rules:
        F.na(f"sfx_rules.{FORMAT_KEY}", "no se detectaron golpes de sonido ligados a los cortes (o hay demasiado ruido/musica para separarlos)")

    # ---- safe zone / margins
    ext = tx.get("extent")
    if ext and m["aspect"] == "9:16":
        F.measured("safe_zone.top", _clamp(round(min(ext["top"], 0.14), 2), 0, 0.5), 0.3, f"el texto mas alto de la referencia empieza en {ext['top']:.3f}; se limita al margen estandar 9:16 de 0.14")
        F.measured("safe_zone.bottom", _clamp(round(min(1 - ext["bottom"], 0.35), 2), 0, 0.5), 0.3, f"el texto mas bajo llega a {ext['bottom']:.3f}; margen estandar 0.35")
        F.measured("safe_zone.sides", _clamp(round(min(ext["left"], ext["right"], 0.06), 2), 0, 0.3), 0.3, "margen lateral minimo observado, limitado al estandar 0.06")
    else:
        F.na("safe_zone.top", "sin texto medido o formato que no es 9:16: no hay zona segura que inferir")

    # ---- colour grade
    if gr:
        F.measured("analysis.grade.cast", gr["cast"], 0.6, f"balance medio R-B {gr['warmth']:+.3f}")
        F.measured("analysis.grade.saturation", gr["saturation"], 0.6, f"saturacion media {gr['saturation']} ({gr['saturation_label']})")
        F.measured("analysis.grade.contrast", gr["contrast"], 0.55, f"percentil 95 - percentil 5 de la luma: {gr['contrast']} ({gr['contrast_label']})")
        F.measured("analysis.grade.palette", [p["hex"] for p in gr["palette"]], 0.6, "k-means (5 colores) sobre cuadros muestreados; texto y fondos cuentan")
    lut = a.get("lut", {})
    if lut.get("id"):
        F.measured("quality.lut", lut["file"], 0.3, f"sugerencia: LUT mas cercano de la biblioteca (distancia {lut['distance']}); depende de una linea base neutra supuesta")
    else:
        F.na("quality.lut", lut.get("reason", "sin sugerencia"))

    # ---- not measurable (ADR-011)
    F.na("subtitles.font", "la tipografia exacta no se puede medir; se elige la mas parecida a mano")
    F.na("hook_text.font", "la tipografia exacta no se puede medir; se elige la mas parecida a mano")
    F.na(f"formats.{FORMAT_KEY}.zoom_pattern", "el zoom digital no se separa del movimiento real de camara (limite documentado en ADR-011)")
    F.na("subtitles.shadow", "contorno y sombra no se miden de forma fiable")
    F.na("highlights.keywords", "las palabras de la referencia no se copian: la lista la escribe una persona")
    F.na("analysis.sounds_and_music", "los sonidos y la musica originales no se miden ni se copian")
    F.na("analysis.intent", "la intencion o el chiste no se miden: se escribe aparte (teardown)")
    return F


def audio_window() -> float:
    from .audio import HIT_WINDOW_S
    return HIT_WINDOW_S


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:40] or "referencia"


def _set(d: dict, path: str, value):
    cur = d
    keys = path.split(".")
    for k in keys[:-1]:
        cur = cur.setdefault(k, {})
    cur[keys[-1]] = value


def build_style_draft(analysis: dict, *, base_style: dict | None = None, scope: str = "generic") -> tuple[dict, Fields]:
    """-> (style dict valid against bmedit.style/1, field registry). Raises SchemaError if the draft is invalid."""
    F = map_fields(analysis)
    if base_style is None:
        base_style = json.loads((APP_STYLES / "base-barketing" / "style.json").read_text(encoding="utf-8"))
    st = copy.deepcopy(base_style)
    sha8 = analysis["source"]["sha256"][:8]
    st.update(id=f"ref-{_slug(Path(analysis['source']['name']).stem)}-{sha8}", name=("Borrador desde referencia " + _slug(Path(analysis['source']['name']).stem))[:80],
              version="0.0.1", scope=scope)
    for drop in ("fillers", "keep_case", "assets", "sfx_rules", "formats", "rules", "hook", "highlights", "provenance"):
        st.pop(drop, None)
    defaults = []
    for req in ("silence", "subtitles", "hook_text"):
        defaults.append(req)
    st["formats"] = {FORMAT_KEY: {"label": "Estilo de la referencia (borrador)", "cuts": True, "subtitles": False, "hook_text": False,
                                  "music": "none", "auto": False}}
    st["rules"] = {}
    st["highlights"] = {"enabled": False, "keywords": [], "numbers": False, "brands": False, "max_per_sentence": 1}
    st["safe_zone"] = copy.deepcopy(st.get("safe_zone", {}))
    st.setdefault("quality", {})["lut"] = None
    st["lang"] = base_style.get("lang", "es")

    for path, f in F.items.items():
        if f["value"] is None or path.startswith("analysis."):
            continue
        if path.startswith("formats.referencia."):
            sub = path.split(".", 2)[2]
            fm = st["formats"][FORMAT_KEY]
            if sub.startswith("hook_text."):
                if not isinstance(fm.get("hook_text"), dict):
                    fm["hook_text"] = {}
                fm["hook_text"][sub.split(".", 1)[1]] = f["value"]
            else:
                fm[sub] = f["value"]
        elif path.startswith("sfx_rules."):
            st["sfx_rules"] = {FORMAT_KEY: f["value"]}
        elif path.startswith("rules."):
            st["rules"][path.split(".", 1)[1]] = f["value"]
        else:
            _set(st, path, f["value"])
    fm = st["formats"][FORMAT_KEY]
    if isinstance(fm.get("hook_text"), dict):
        fm["hook_text"].setdefault("upper", False)
    if not st["rules"]:
        st.pop("rules")
    # provenance: one short line per field (schema: strings up to 300 chars)
    prov = {"source": "borrador automatico desde un video de referencia (ADR-011); no se usa hasta que una persona lo revise y lo guarde",
            "reference_sha256": analysis["source"]["sha256"][:16]}
    for path, f in F.items.items():
        tag = f["confidence"] if f["confidence"] in (NA, "none") else f"{f['confidence']} ({f['score']})"
        prov[path] = (f"{tag}: {f['evidence']}")[:300]
    for req in ("silence", "subtitles.font", "subtitles.shadow", "subtitles.short_len", "hook_text.font"):
        prov.setdefault(req, "default base-barketing: no medido")
    st["provenance"] = prov
    schema.validate(st, "style")
    return st, F


# ------------------------------------------------------------------ output files
def _fmt(v):
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, list):
        return ", ".join(str(x) if not isinstance(x, dict) else json.dumps(x, ensure_ascii=False) for x in v)
    return str(v)


def render_markdown(analysis: dict, F: Fields) -> str:
    m, sh, au, tx = analysis["media"], analysis["shots"], analysis.get("audio", {}), analysis.get("text", {})
    L = ["# Analisis de referencia (borrador automatico)", "",
         f"Archivo: `{analysis['source']['name']}` · SHA-256 `{analysis['source']['sha256'][:16]}...` · {m['w']}x{m['h']} ({m['aspect']}), {m['fps']} fps, {m['duration']} s",
         "", "> Borrador medido por el programa, sin internet. No se usa hasta que una persona lo revise y lo guarde. "
         "Se copia la gramatica de edicion, nunca el guion, el material, la musica ni los sonidos de la referencia.", ""]
    for w in analysis.get("warnings", []):
        L.append(f"- Aviso: {w}")
    L += ["", "## Resumen", "",
          f"- Ritmo: {sh['n_cuts']} cortes, plano medio {sh.get('mean_shot_s')} s (mediana {sh.get('median_shot_s')} s), {sh.get('cuts_per_min')} cortes por minuto.",
          f"- Gancho: primer corte a {analysis['hook_facts']['first_cut_s']} s; primer texto a {analysis['hook_facts']['first_text_s']} s."]
    if tx.get("hook"):
        h = tx["hook"]
        L.append(f"- Texto de gancho: {h['t0']}-{round(h['t0'] + h['duration'], 2)} s, altura {h['yc']}, {h['case']}.")
    if tx.get("captions"):
        c = tx["captions"]
        L.append(f"- Subtitulos: {c['n']} tarjetas, altura {c['yc']}, {c['case']}, ~{c['words_per_card_median']} palabras por tarjeta.")
    L.append(f"- Audio: {au.get('lufs')} LUFS, pico real {au.get('true_peak')} dBFS; musica de fondo: {'si' if au.get('music_present') else 'no'}; golpes de sonido: {au.get('n_onsets', 0)}.")
    if analysis.get("grade"):
        g = analysis["grade"]
        L.append(f"- Color: {g['cast']}, saturacion {g['saturation_label']}, contraste {g['contrast_label']}; paleta {', '.join(p['hex'] for p in g['palette'][:4])}.")
    L += ["", "## Valores y confianza", "", "| Campo | Valor | Confianza | Evidencia |", "|---|---|---|---|"]
    for path, f in F.items.items():
        v = "NO DISPONIBLE" if f["value"] is None else _fmt(f["value"])
        conf = f["confidence"] if f["confidence"] in (NA, "none") else f"{f['confidence']} ({f['score']})"
        L.append(f"| `{path}` | {v} | {conf} | {f['evidence'].replace('|', '/')} |")
    L += ["", "## Como leerlo", "",
          "- `high` (0.75 o mas): medida directa con herramienta (duracion, cortes secos, loudness). `medium`: medida indirecta (OCR, color). `low`: orientativa. `none`: valor por defecto, no medido.",
          "- `NO DISPONIBLE`: no se puede medir sin ayuda de una persona (tipografia exacta, zoom, intencion). Queda vacio o con el valor por defecto de `base-barketing`.",
          "- Los campos `analysis.*` no entran en `style.json` (el esquema no los tiene): sirven para decidir a mano.", ""]
    return "\n".join(L)


def write_outputs(analysis: dict, style: dict, F: Fields, out_dir) -> dict:
    """Write style.json, analysis.json and 01-analisis-referencia.md into `out_dir` (absolute). Fixed names only."""
    out = Path(out_dir)
    if not out.is_absolute():
        raise ValueError("out_dir debe ser una ruta absoluta")
    out.mkdir(parents=True, exist_ok=True)
    (out / "style.json").write_text(json.dumps(style, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    full = dict(analysis)
    full["fields"] = F.items
    (out / "analysis.json").write_text(json.dumps(full, indent=1, ensure_ascii=False, default=float) + "\n", encoding="utf-8")
    (out / "01-analisis-referencia.md").write_text(render_markdown(analysis, F), encoding="utf-8")
    src = APP_STYLES / "base-barketing" / "fonts"
    font = src / "Inter-Medium.ttf"
    if font.is_file():
        (out / "fonts").mkdir(exist_ok=True)
        shutil.copy2(font, out / "fonts" / "Inter-Medium.ttf")
        lic = src / "LICENSE-Inter-OFL.txt"
        if lic.is_file():
            shutil.copy2(lic, out / "fonts" / lic.name)
    return {"style": str(out / "style.json"), "analysis": str(out / "analysis.json"), "report": str(out / "01-analisis-referencia.md")}


def style_from_reference(video, drafts_dir, *, progress=None, **kw) -> dict:
    """One call for the CLI / IPC: analyse, map, validate, write to `drafts_dir/<style id>/` (a pack folder must be
    named after its id). Returns {"paths", "style_id", "fields", "warnings", "elapsed_s"}."""
    from .analyzer import analyze_reference
    a = analyze_reference(video, **({"progress": progress} if progress else {}), **kw)
    style, F = build_style_draft(a)
    paths = write_outputs(a, style, F, Path(drafts_dir) / style["id"])
    return {"paths": paths, "style_id": style["id"], "fields": F.items, "warnings": a.get("warnings", []), "elapsed_s": a.get("elapsed_s")}
