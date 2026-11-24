"""`bmedit auto`: the automatic pass without screens (first milestone of Phase 1).

probe -> copy to raw/ -> WAV 16 kHz -> transcription (word times) -> cuts (silence, fillers, repeated takes)
-> captions + hook text (ASS) -> single-filtergraph render with two-pass loudnorm -> minimal review -> draft.

Not in this milestone (documented in project warnings): automatic hook proposals, keyword highlights, SFX,
level-1 image/audio correction, performance router, HTML report."""
from __future__ import annotations

import datetime
import json
import time
from pathlib import Path

from . import ass, cuts, media, project, render, review, timeline, transcribe
from .styles import Style, Workspace, resolve_pack

PENDING = ("Pendiente (fuera de este hito): propuesta automatica de ganchos, resaltados, sonidos, correccion de imagen y audio "
           "Nivel 1, enrutamiento CPU/GPU, informe HTML.")


def _log(cb, msg):
    if cb:
        cb(msg)


def run_auto(clip, ws: Workspace, owner_slug: str, slug: str, fmt: str, style_id: str, *, hook_text: str | None = None,
             gpu: bool = False, today: datetime.date | None = None, backend=None, model_path=None, log=None,
             style: Style | None = None) -> dict:
    t_all = time.perf_counter()
    timings = {}
    style = style or resolve_pack(style_id, ws, owner_slug)
    fcfg = style.format(fmt)
    proj = project.create_project(ws, owner_slug, slug, fmt, style.id, style.version, today=today)
    d = proj.data
    d["status"] = "processing"
    project.save(proj)
    try:
        t = time.perf_counter()
        src = project.import_clip(proj, clip)
        timings["import_probe_s"] = round(time.perf_counter() - t, 2)
        src_path = proj.path(src["path"])
        dur, has_audio = src["duration"], src.get("has_audio", False)
        w, h = src.get("w"), src.get("h")
        if not w:
            raise ValueError("El archivo no tiene video: el editor necesita imagen.")
        _log(log, f"Clip importado: {dur:.1f} s, {w}x{h}")

        words, cues, brand_flags, model_label = [], [], [], None
        need_text = bool(fcfg.get("subtitles", True) or fcfg.get("cuts", True))
        if need_text and has_audio:
            t = time.perf_counter()
            wav = proj.work / "audio.wav"
            media.extract_wav(src_path, wav)
            timings["wav_s"] = round(time.perf_counter() - t, 2)
            t = time.perf_counter()
            tr = transcribe.transcribe(wav, lang=style.data["lang"], brands=style.data.get("keep_case", []),
                                       model_path=model_path, backend=backend)
            timings["transcribe_s"] = round(time.perf_counter() - t, 2)
            words, cues, brand_flags, model_label = tr["words"], tr["segments"], tr["brand_flags"], tr["model"]
            (proj.work / "words.json").write_text(json.dumps({"model": model_label, "lang": tr["lang"], "segments": cues,
                                                              "words": words}, ensure_ascii=False), encoding="utf-8")
            timings["transcribe_rtf"] = round(timings["transcribe_s"] / dur, 3) if dur else None
            _log(log, f"Transcripcion lista: {len(words)} palabras en {timings['transcribe_s']} s")
        d["transcript"] = {"source": src["id"], "model": model_label, "lang": style.data["lang"],
                           "words_path": "work/words.json" if words else None, "brand_flags": brand_flags}

        t = time.perf_counter()
        silences = []
        if fcfg.get("cuts", True) and has_audio:
            sc = style.data["silence"]
            silences = cuts.detect_silences(src_path, sc["noise_db"], sc["min_silence"], dur)
        warnings = [PENDING]
        try:
            plan = cuts.plan_cuts(dur, silences, words, cues, style.data["silence"], style.data.get("fillers", []),
                                  enable=bool(fcfg.get("cuts", True) and has_audio))
        except cuts.NoSpeech as e:
            warnings.append(f"{e} Se conserva el clip completo.")
            plan = {"keep": [(0.0, float(dur))], "cuts": []}
        timings["cuts_s"] = round(time.perf_counter() - t, 2)
        keep = plan["keep"]
        out_dur = timeline.output_duration(keep)
        d["keep"] = [{"start": s, "end": e, "zoom": (fcfg.get("zoom_pattern") or [1.0])[i % len(fcfg.get("zoom_pattern") or [1.0])]}
                     for i, (s, e) in enumerate(keep)]
        d["cuts"] = [{"id": f"c{i + 1}", "source": src["id"], "start": c["start"], "end": c["end"], "reason": c["reason"],
                      "status": "accepted"} for i, c in enumerate(plan["cuts"])]
        d["decisions"] = [{"stage": "cuts", "kind": c["reason"].split(" ")[0], "start": c["start"], "end": c["end"], "reason": c["reason"]}
                          for c in plan["cuts"]]
        _log(log, f"Cortes: {len(plan['cuts'])}; {dur:.1f} s -> {out_dur:.1f} s")

        owords = timeline.remap_words(words, keep)
        hook_lines = hook_text.split("\n") if hook_text else None
        if fcfg.get("hook_text") and not hook_lines:
            warnings.append("Este formato lleva texto de gancho y no se dio uno (use --hook-text). "
                            "La propuesta automatica de ganchos no esta en este hito.")
        hook_dur = None
        if isinstance(fcfg.get("hook_text"), dict):
            hook_dur = fcfg["hook_text"].get("duration")
        use_subs = bool(fcfg.get("subtitles", True) and owords)
        if fcfg.get("subtitles", True) and not owords:
            warnings.append("No hay palabras para subtitular.")
        ass_text, fonts = None, []
        if use_subs or hook_lines:
            ass_text = ass.build_ass(w, h, owords if use_subs else [], style.data,
                                     {**fcfg, "subtitles": use_subs}, keep_case=style.data.get("keep_case", []),
                                     hook_lines=hook_lines, hook_duration=hook_dur, total_duration=out_dur)
            fonts = [style.font_path("subtitles")]
            if hook_lines and style.data.get("hook_text"):
                hp = style.font_path("hook_text")
                if hp not in fonts:
                    fonts.append(hp)

        t = time.perf_counter()
        zooms = fcfg.get("zoom_pattern") or [1.0]
        rinfo = render.render_draft(src_path, proj.work, keep, zooms, w, h, style.data["canvas"]["fps"], has_audio,
                                    style.data["audio"]["lufs"], style.data["audio"]["true_peak"], ass_text, fonts, gpu=gpu)
        timings["render_s"] = round(time.perf_counter() - t, 2)
        if rinfo.get("encoder_fallback"):
            warnings.append(rinfo["encoder_fallback"])
        _log(log, f"Borrador listo en {timings['render_s']} s (codificador {rinfo['encoder']})")

        t = time.perf_counter()
        draft = proj.work / "draft.mp4"
        m = review.measure_output(draft, style.data["silence"]["noise_db"])
        checks = review.semaphore(m, style.data, fcfg, out_dur)
        timings["review_s"] = round(time.perf_counter() - t, 2)
        d["review"] = {"measured": m, "checks": checks, "render": rinfo}
        d["warnings"] = warnings
        timings["total_s"] = round(time.perf_counter() - t_all, 2)
        d["timings"] = timings
        d["status"] = "draft"
        project.save(proj)
        return {"project_dir": str(proj.dir), "draft": str(draft), "checks": checks, "timings": timings,
                "warnings": warnings, "keep": keep, "duration_in": dur, "duration_out": out_dur}
    except BaseException as e:
        d["status"] = "new"
        d["warnings"] = list(d.get("warnings", [])) + [f"Error: {type(e).__name__}: {str(e)[:300]}"]
        try:
            project.save(proj)
        finally:
            raise
