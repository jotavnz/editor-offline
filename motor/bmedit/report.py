"""HTML review report (REQ-082 to 085): one self-contained file, no network resources, no scripts.

Contents: rules traffic light (icon + text, never colour alone), contact sheet every 3 s of the draft, before/after
frames for the image corrections, the list of decisions (cuts applied/proposed, hook candidates, highlights, SFX,
corrections with measurements), routing, timings and warnings. Every piece of text from the transcript, the style or
the project goes through html.escape. Images are embedded as data: URIs; the draft video is linked by relative path.
Visual language of the mockup: dark, accent turquoise (agency) or amber (office)."""
from __future__ import annotations

import base64
import html
import math
import re
from pathlib import Path

from . import proc, quality, perf

CSP = ("default-src 'none'; img-src data:; style-src 'unsafe-inline'; media-src 'self' file:; "
       "base-uri 'none'; form-action 'none'")
CONTACT_EVERY_S = 3.0
MAX_CONTACT = 60

CSS = """
:root{--bg:#0f1114;--panel:#16191e;--panel2:#1c2027;--line:#2a2f38;--ink:#eceff3;--ink2:#a9b0bb;--ink3:#8a929f;
--acc:#3fc1b0;--acc-ink:#04201c;--acc-soft:#16342f;--ok:#4cc38a;--ok-bg:#10241b;--warn:#f0b64a;--warn-bg:#2b2210;
--bad:#ef6b6b;--bad-bg:#2d1717;--hook:#ffd84a;--r:10px;--font:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;
--mono:ui-monospace,"Cascadia Mono",Consolas,monospace;color-scheme:dark}
body[data-ws="fcb"]{--acc:#e3a948;--acc-ink:#2a1b02;--acc-soft:#3a2c12}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 var(--font)}
main{max-width:1080px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:22px;margin:0 0 4px;line-height:1.25} h2{font-size:16px;margin:0 0 12px} h3{font-size:14px;margin:0 0 6px}
section{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);padding:16px;margin:16px 0}
.top{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.mark{width:32px;height:32px;border-radius:8px;background:var(--acc);color:var(--acc-ink);display:grid;place-items:center;font-weight:800}
.chip{display:inline-flex;gap:6px;align-items:center;padding:2px 10px;border:1px solid var(--line);border-radius:999px;background:var(--panel2);font-size:12px;color:var(--ink2)}
.chip.acc{border-color:var(--acc);color:var(--ink);background:var(--acc-soft)}
.muted{color:var(--ink2)} .faint{color:var(--ink3)} .mono{font-family:var(--mono);font-variant-numeric:tabular-nums}
.summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px}
.stat{background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.stat b{display:block;font-size:18px} .stat span{font-size:12px;color:var(--ink2)}
.lights{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.light{display:grid;grid-template-columns:auto 130px 1fr;gap:10px;align-items:center;padding:8px 12px;border-radius:8px;border:1px solid var(--line);background:var(--panel2)}
.light svg{width:22px;height:22px;flex:none}
.light .st{font-weight:600}
.light.ok{border-color:#245c42;background:var(--ok-bg)} .light.ok .st{color:var(--ok)}
.light.warn{border-color:#6b5420;background:var(--warn-bg)} .light.warn .st{color:var(--warn)}
.light.fail{border-color:#7a3030;background:var(--bad-bg)} .light.fail .st{color:var(--bad)}
.sheet{display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:8px}
.sheet figure{margin:0;background:var(--panel2);border:1px solid var(--line);border-radius:8px;overflow:hidden}
.sheet img{display:block;width:100%;height:auto} .sheet figcaption{padding:3px 8px;font-size:12px;color:var(--ink2)}
table{width:100%;border-collapse:collapse;font-size:13px} th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--ink2);font-weight:600}
.table{overflow-x:auto}
.tag{display:inline-block;padding:1px 8px;border-radius:6px;font-size:12px;border:1px solid var(--line);background:var(--panel2)}
.tag.applied{border-color:var(--acc);background:var(--acc-soft)} .tag.proposed{border-color:var(--warn);color:var(--warn)}
.tag.off{color:var(--ink3)}
.fix{border:1px solid var(--line);border-radius:8px;padding:12px;margin:10px 0;background:var(--panel2)}
.ba{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}
.ba figure{margin:0} .ba img{width:100%;height:auto;border-radius:6px;border:1px solid var(--line);display:block}
.ba figcaption{font-size:12px;color:var(--ink2);margin-top:4px}
.hook{border-left:3px solid var(--hook);padding:4px 12px;margin:6px 0;background:var(--panel2);border-radius:0 8px 8px 0}
video{width:100%;max-width:340px;border-radius:8px;border:1px solid var(--line);background:#000}
ul.plain{margin:6px 0 0 18px;padding:0}
@media (max-width:640px){.light{grid-template-columns:auto 1fr}.light .detail{grid-column:1/-1}.ba{grid-template-columns:1fr}}
"""

ICON = {
    "ok": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/><path d="M7 12.5l3.2 3.2L17 9" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "warn": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l10 18H2z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M12 10v5M12 18v.5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
    "fail": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8 8l8 8M16 8l-8 8" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
}
STATUS_TEXT = {"ok": "Correcto", "warn": "Revisar", "fail": "No cumple"}
CHECK_LABELS = {"loudness": "Volumen", "true_peak": "Pico de audio", "silences": "Silencios", "duration": "Duracion",
                "safe_zone": "Zona segura", "corrections": "Correcciones", "sfx": "Sonidos"}


def e(x) -> str:
    return html.escape(str(x), quote=True)


def fnum(x, nd=1, unit="") -> str:
    if x is None:
        return "n/d"
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return "n/d"
    return f"{x:.{nd}f}{unit}"


def clock(t) -> str:
    t = float(t)
    return f"{int(t // 60)}:{t % 60:04.1f}"


def _jpg_b64(path: Path) -> str | None:
    try:
        return base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None


def contact_step(dur: float) -> float:
    """Seconds between contact-sheet frames (3 s; longer only when the video would give more than MAX_CONTACT frames)."""
    return max(CONTACT_EVERY_S, math.ceil(float(dur or 0) / MAX_CONTACT))


def contact_sheet(draft: Path, outdir: Path, dur: float) -> list:
    """[(time_s, b64jpg)] every 3 s (longer step only when the video would give more than MAX_CONTACT frames)."""
    step = contact_step(dur)
    outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob("cs_*.jpg"):
        old.unlink()
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [draft],
                        ["-an", "-vf", f"fps=1/{step:g},scale=220:-2", "-q:v", "6", str(outdir / "cs_%03d.jpg")])
    if r.returncode != 0:
        return []
    out = []
    for i, f in enumerate(sorted(outdir.glob("cs_*.jpg"))):
        b = _jpg_b64(f)
        if b:
            out.append((i * step, b))
    return out


def poster_frame(draft: Path, outdir: Path, dur: float):
    """base64 JPEG of one frame of the draft for the <video poster>: without it a browser that has not decoded a frame
    yet (preload=metadata, headless captures) paints the player black. ~1 s in, so it is past a fade or a black start."""
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / "poster.jpg"
    t = min(1.0, max(0.0, dur / 2))
    r = proc.run_ffmpeg(["-y", "-loglevel", "error", "-ss", f"{t:.2f}"], [draft],
                        ["-an", "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "5", str(out)])
    return _jpg_b64(out) if r.returncode == 0 else None


def before_after_frames(src: Path, outdir: Path, dur: float, chain: str) -> list:
    """[(time_s, before_b64, after_b64)] at 25/50/75 % of the source, the second one through the correction chain."""
    outdir.mkdir(parents=True, exist_ok=True)
    res = []
    for k, frac in enumerate((0.25, 0.5, 0.75)):
        t = round(dur * frac, 2)
        pair = []
        for tag, vf in (("b", "scale=360:-2"), ("a", chain + ",scale=360:-2")):
            f = outdir / f"ba_{k}{tag}.jpg"
            r = proc.run_ffmpeg(["-y", "-loglevel", "error", "-ss", f"{t:.2f}"], [src],
                                ["-an", "-vf", vf, "-frames:v", "1", "-q:v", "3", str(f)], cwd=str(outdir.parent))
            pair.append(_jpg_b64(f) if r.returncode == 0 else None)
        if all(pair):
            res.append((t, pair[0], pair[1]))
    return res


def _img(b64, alt) -> str:
    return f'<img alt="{e(alt)}" src="data:image/jpeg;base64,{b64}">'


def _values(d) -> str:
    if not d:
        return "n/d"
    parts = []
    for k, v in d.items():
        parts.append(f"{e(k)} {e(fnum(v, 2) if isinstance(v, float) else v)}")
    return ", ".join(parts)


def _lights(checks) -> str:
    rows = []
    for c in checks:
        st = c["status"] if c["status"] in ICON else "warn"
        rows.append(f'<li class="light {st}">{ICON[st]}'
                    f'<span class="st">{e(STATUS_TEXT[st])} <span class="faint" style="font-weight:400">- {e(CHECK_LABELS.get(c["check"], c["check"]))}</span></span>'
                    f'<span class="detail">{e(c["detail"])}</span></li>')
    return '<ul class="lights">' + "".join(rows) + "</ul>"


def _cuts_table(decisions) -> str:
    rows = [d for d in decisions if d.get("stage") == "cuts"]
    if not rows:
        return '<p class="muted">No se corto nada: no hubo silencios, muletillas ni tomas repetidas que cumplieran las reglas.</p>'
    body = "".join(f'<tr><td class="mono">{e(fnum(d["start"], 2))}-{e(fnum(d["end"], 2))} s</td><td>{e(d["kind"])}</td>'
                   f'<td>{e(d["reason"])}</td><td class="mono">{e(fnum(d.get("confidence"), 2))}</td>'
                   f'<td><span class="tag {e(d["status"])}">{"Aplicado" if d["status"] == "applied" else "Propuesto (no aplicado)"}</span></td></tr>'
                   for d in rows)
    return ('<div class="table"><table><thead><tr><th>Tiempo en el original</th><th>Tipo</th><th>Motivo</th><th>Confianza</th>'
            f'<th>Estado</th></tr></thead><tbody>{body}</tbody></table></div>')


def _hook_block(hook) -> str:
    if not hook:
        return ""
    out = []
    if hook.get("text"):
        origin = "escrito por la persona" if hook.get("source") == "manual" else "elegido automaticamente"
        out.append(f'<div class="hook"><b>{e(hook["text"])}</b> <span class="faint">({origin})</span></div>')
    else:
        out.append('<p class="muted">Este formato no lleva texto de gancho en pantalla o no hubo un candidato bueno.</p>')
    cands = hook.get("candidates") or []
    if cands:
        out.append('<h3>Candidatos de gancho (del habla real)</h3><ol class="plain">')
        for c in cands:
            out.append(f'<li>{e(c["text"])} <span class="mono faint">- puntaje {e(fnum(c["score"], 0))}/100, '
                       f'{e(fnum(c["start"], 1))} s</span><div class="faint">{e(c["reason"])}</div></li>')
        out.append("</ol>")
    return "".join(out)


def _fix_card(it, ba_html="") -> str:
    if it["applied"]:
        tag = '<span class="tag applied">Aplicada</span>'
    elif not it["enabled"]:
        tag = '<span class="tag off">Apagada (estilo o clip)</span>'
    else:
        tag = '<span class="tag">No hacia falta</span>'
    ba = ""
    if it["applied"]:
        ba = (f'<div class="faint">Antes: {_values(it["before"])}</div><div>Despues: {_values(it["after"])}</div>'
              f'<div class="faint">Ajuste: {_values(it["params"])}</div>')
    else:
        ba = f'<div class="faint">Medido: {_values(it["before"])}</div>'
    return f'<div class="fix"><h3>{e(it["label"])} {tag}</h3><div class="muted">{e(it["reason"])}</div>{ba}{ba_html}</div>'


def build_report(proj, style, ws) -> Path:
    d = proj.data
    work = proj.work
    draft = work / "draft.mp4"
    rep = work / "report"
    src = d["sources"][0]
    src_path = proj.path(src["path"])
    dur_in = float(src["duration"])
    meas = d.get("review", {}).get("measured", {})
    dur_out = float(meas.get("duration") or dur_in)
    corr = (d.get("corrections") or {}).get(src["id"], {})
    t = d.get("timings", {})
    routing = d.get("routing", {})
    n_cuts = sum(1 for x in d.get("decisions", []) if x.get("stage") == "cuts" and x["status"] == "applied")
    n_prop = len(d.get("proposals", []))
    items_v, items_a = corr.get("video", []), corr.get("audio", [])
    n_fix = sum(1 for i in items_v + items_a if i["applied"])
    sfx_n = len((d.get("sfx") or {}).get("placements", []))
    accent = "fcb" if ws.kind == "office" else "agency"
    worst = "ok"
    for c in d.get("review", {}).get("checks", []):
        if c["status"] == "fail":
            worst = "fail"
        elif c["status"] == "warn" and worst != "fail":
            worst = "warn"

    sheet = contact_sheet(draft, rep, dur_out) if draft.is_file() else []
    poster = poster_frame(draft, rep, dur_out) if draft.is_file() else None
    chain = quality.vf_chain({"video_pre": ",".join(i["filter"] for i in items_v if i["applied"] and i["filter"]
                                                    and not i["id"] == "stabilize" and not i["id"] == "sharpen" and not i["id"] == "lut"),
                              "video_post": next((i["filter"] for i in items_v if i["id"] == "sharpen" and i["applied"]), None)})
    ba = before_after_frames(src_path, rep, dur_in, chain) if chain else []

    p = []
    p.append(f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<meta http-equiv="Content-Security-Policy" content="{CSP}"><title>Informe: {e(d["slug"])}</title><style>{CSS}</style></head>'
             f'<body data-ws="{accent}"><main>')
    p.append(f'<div class="top"><div class="mark">B</div><div><h1>Informe de revision: {e(d["slug"])}</h1>'
             f'<div class="muted">{e(d["owner"]["slug"])} &middot; estilo {e(d["style"]["pack"])} v{e(d["style"]["version"])} &middot; '
             f'formato {e(d["format"])} &middot; {e(d["created"])}</div></div>'
             f'<span class="chip acc">{"Oficina (ambar)" if accent == "fcb" else "Agencia (turquesa)"}</span>'
             f'<span class="chip">Borrador: no esta en final/ hasta que lo apruebe</span></div>')
    p.append('<section aria-label="Resumen"><h2>Resumen</h2>')
    status_word = {"ok": "Listo para revisar", "warn": "Revisar puntos marcados", "fail": "Hay reglas que no cumple"}[worst]
    p.append(f'<div class="light {worst}" style="grid-template-columns:auto 1fr">{ICON[worst]}<span class="st">{e(status_word)}</span></div>')
    p.append('<div class="summary">'
             f'<div class="stat"><b class="mono">{e(fnum(dur_in, 1))} s &rarr; {e(fnum(dur_out, 1))} s</b><span>duracion original y del borrador</span></div>'
             f'<div class="stat"><b>{n_cuts}</b><span>cortes aplicados ({n_prop} propuestos para aprobar)</span></div>'
             f'<div class="stat"><b>{n_fix}</b><span>correcciones aplicadas por problema medido</span></div>'
             f'<div class="stat"><b>{sfx_n}</b><span>sonidos segun las reglas del estilo</span></div>'
             f'<div class="stat"><b class="mono">{e(fnum(meas.get("lufs"), 1))} LUFS</b><span>volumen (objetivo {e(style.data["audio"]["lufs"])})</span></div>'
             f'<div class="stat"><b class="mono">{e(fnum(t.get("total_s"), 0))} s</b><span>tiempo total del proceso</span></div></div>')
    if draft.is_file():
        poster_attr = f' poster="data:image/jpeg;base64,{poster}"' if poster else ""
        p.append(f'<div style="margin-top:12px"><video controls preload="metadata" playsinline{poster_attr} src="work/draft.mp4" aria-label="Borrador"></video></div>')
    p.append("</section>")

    p.append(f'<section aria-label="Semaforo de reglas"><h2>Reglas del estilo (semaforo)</h2>{_lights(d.get("review", {}).get("checks", []))}</section>')

    p.append('<section aria-label="Hoja de contactos"><h2>Hoja de contactos (un cuadro cada 3 s del borrador)</h2><div class="sheet">')
    for tt, b in sheet:
        p.append(f'<figure>{_img(b, f"cuadro en {tt:g} segundos")}<figcaption class="mono">{e(clock(tt))}</figcaption></figure>')
    if not sheet:
        p.append('<p class="muted">No se pudo generar la hoja de contactos.</p>')
    p.append("</div></section>")

    p.append('<section aria-label="Decisiones"><h2>Decisiones</h2><h3>Cortes</h3>' + _cuts_table(d.get("decisions", [])))
    p.append(_hook_block(d.get("hook")))
    hls = d.get("highlights") or []
    p.append('<h3 style="margin-top:14px">Resaltados</h3>')
    p.append('<ul class="plain">' + "".join(f'<li>{e(h["word"])} <span class="faint">({e(h["kind"])}, {e(fnum(h["start"], 1))} s)</span></li>' for h in hls) + "</ul>"
             if hls else '<p class="muted">Sin resaltados (el estilo los apaga o no hubo numeros, marcas ni palabras clave).</p>')
    sf = d.get("sfx") or {}
    p.append('<h3 style="margin-top:14px">Sonidos</h3>')
    if sf.get("placements"):
        p.append('<div class="table"><table><thead><tr><th>En el borrador</th><th>Sonido</th><th>Volumen</th><th>Motivo</th></tr></thead><tbody>' +
                 "".join(f'<tr><td class="mono">{e(fnum(x["t"], 2))} s</td><td>{e(x["sound"])} <span class="faint">({e(x["source"])})</span></td>'
                         f'<td class="mono">{e(fnum(x["gain_db"], 0))} dB</td><td>{e(x["reason"])}</td></tr>' for x in sf["placements"]) +
                 '</tbody></table></div><p class="faint">Se mezclan bajo la voz (la voz baja el sonido cuando habla).</p>')
    elif sf.get("rules"):
        p.append('<p class="muted">El estilo pide sonidos pero ninguna regla encontro donde ponerlos.</p>')
    else:
        p.append('<p class="muted">Este estilo no usa sonidos en este formato (ninguno colocado).</p>')
    for s_ in sf.get("skipped", []):
        p.append(f'<div class="faint">No colocado: {e(s_.get("rule"))} {e(fnum(s_["t"], 2) + " s") if "t" in s_ else ""} - {e(s_["why"])}</div>')
    p.append("</section>")

    p.append('<section aria-label="Correcciones"><h2>Correcciones (solo si se midio un problema)</h2>')
    ba_html = ""
    if ba:
        ba_html = "".join(f'<div class="ba"><figure>{_img(b, f"antes, {tt:g} s")}<figcaption>Antes ({e(clock(tt))})</figcaption></figure>'
                          f'<figure>{_img(a, f"despues, {tt:g} s")}<figcaption>Despues ({e(clock(tt))}, sin subtitulos)</figcaption></figure></div>'
                          for tt, b, a in ba)
    first_img = True
    p.append("<h3>Imagen</h3>")
    for it in items_v:
        show = ba_html if (it["applied"] and first_img and ba_html) else ""
        if show:
            first_img = False
        p.append(_fix_card(it, show))
    p.append('<h3 style="margin-top:14px">Voz</h3>')
    for it in items_a:
        p.append(_fix_card(it))
    if not items_v and not items_a:
        p.append('<p class="muted">No hubo datos para medir.</p>')
    if corr.get("deepfilter_used"):
        p.append('<p class="faint">Limpieza de voz con DeepFilterNet (local, sin internet).</p>')
    p.append('<p class="faint">Cada correccion se puede apagar por clip y el proceso se repite. Valores medidos sobre cuadros y audio muestreados, no cuadro por cuadro.</p></section>')

    p.append('<section aria-label="Rendimiento"><h2>Rendimiento</h2>')
    p.append(f'<p>Modo: <b>{e(routing.get("label", "n/d"))}</b>. Equipo: {e(routing.get("hardware", {}).get("cpu", {}).get("name", "n/d"))}, '
             f'{e(routing.get("hardware", {}).get("ram_gb", "n/d"))} GB de RAM, GPU: {e(", ".join(routing.get("hardware", {}).get("gpus", [])) or "ninguna")}.</p>')
    rows = []
    for task, r in (routing.get("tasks") or {}).items():
        rows.append(f'<tr><td>{e(perf.TASK_LABELS.get(task, task))}</td><td>{e(r["device"].upper())}'
                    f'{" (" + e(r["backend"]) + ")" if r.get("backend") and r["backend"] != "cpu" else ""}</td><td class="faint">{e(r.get("note", ""))}</td></tr>')
    p.append('<div class="table"><table><thead><tr><th>Tarea</th><th>Dispositivo usado</th><th>Nota</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")
    names = {"transcribe_s": "Transcripcion", "cuts_s": "Silencios y cortes", "quality_analysis_s": "Medicion y plan de correcciones",
             "render_s": "Render del borrador", "quality_after_s": "Medicion despues", "report_s": "Informe", "total_s": "Total"}
    p.append('<h3 style="margin-top:12px">Tiempos medidos en esta corrida</h3><div class="table"><table><tbody>' +
             "".join(f'<tr><td>{e(n)}</td><td class="mono">{e(fnum(t[k], 2))} s</td></tr>' for k, n in names.items() if k in t) + "</tbody></table></div></section>")

    ws_ = [w for w in d.get("warnings", []) if w]
    if ws_:
        p.append('<section aria-label="Avisos"><h2>Avisos</h2><ul class="plain">' + "".join(f"<li>{e(w)}</li>" for w in ws_) + "</ul></section>")
    flags = (d.get("transcript") or {}).get("brand_flags") or []
    if flags:
        p.append('<section aria-label="Marcas"><h2>Marcas por confirmar</h2><ul class="plain">' +
                 "".join(f'<li>&laquo;{e(f["word"])}&raquo; en {e(fnum(f["start"], 1))} s: &iquest;es {e(f["suggest"])}?</li>' for f in flags) + "</ul></section>")
    p.append("</main></body></html>")
    out = proj.dir / "informe.html"
    out.write_text("".join(p), encoding="utf-8")
    return out
