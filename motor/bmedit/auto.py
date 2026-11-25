"""`bmedit auto`: the automatic pass without screens (Phase 1).

probe -> copy to raw/ -> WAV 16 kHz -> transcription (word times) -> cuts (silence, fillers, repeated takes)
-> hook (3 candidates) -> highlights -> level-1 correction measured on the clip (image and voice) -> SFX by style
rules -> captions + hook text (ASS) -> single-filtergraph render with two-pass loudnorm -> measurement of the draft
-> HTML review report.

Cut decisions carry a reason and a confidence: those at or above 0.75 are applied, lower ones are stored as
proposals (d["proposals"]) for the person to accept. Corrections are applied only when the problem is measured, can
be switched off per clip (`off`), and are recorded with the measurement before and after (d["corrections"]).
Each task asks the performance router (perf.py) for its device; every run writes measured speeds to the local log."""
from __future__ import annotations

import copy
import datetime
import json
import os
import time
import tempfile
from pathlib import Path

from . import (proc, ass, cuts, highlights as hl, hooks, jobqueue, media, perf, project, quality, render, review, sfx,
               timeline, transcribe, voice, whispercpp)
from .paths import is_reparse, redact
from .styles import Style, Workspace, resolve_pack

def _enhance_draft(proj, mode, settings, source, warnings, decisions, out_duration):
    from . import enhance_ai
    upscale = settings["upscale"] and min(source["w"], source["h"]) < 1080
    interpolate = settings["interpolate"]
    if not upscale and not interpolate:
        return
    if mode == "cpu_only":
        warnings.append("Calidad maxima requiere Vulkan y esta desactivada en Solo CPU.")
        return
    draft = proj.path("work/draft.mp4")
    with tempfile.TemporaryDirectory(prefix=".quality-", dir=proj.work) as tmp:
        enhanced = Path(tmp) / "enhanced.mp4"
        result = enhance_ai.enhance(draft, enhanced, upscale=upscale, interpolate=interpolate, work_dir=tmp)
        if result.skipped:
            warnings.append(redact(result.notice or "No se pudo aplicar Calidad maxima."))
            return
        os.replace(enhanced, draft)
    perf.log_speed("max_quality", "gpu", result.seconds, out_duration, backend="Vulkan")
    decisions.append({"stage": "quality", "kind": "max_quality", "reason": ", ".join(result.steps),
                      "status": "applied"})



MAX_WORDS_JSON = 20_000_000


def _exact_dir(proj):
    """F3-04: the exact view writes into work/exact/; a link or junction there would divert the files out of the project."""
    ex = proj.work / "exact"
    if os.path.lexists(ex) and is_reparse(ex):
        raise ValueError("la carpeta work/exact es un enlace o union: no se usa")
    ex.mkdir(exist_ok=True)
    return ex


def _load_cached_words(path) -> dict:
    """P-9 (1): the transcript a re-render reuses is a local file; cap its size and check its shape before using it."""
    if path.stat().st_size > MAX_WORDS_JSON:
        raise ValueError("La transcripcion guardada es demasiado grande para reutilizarla.")
    cd = json.loads(path.read_text(encoding="utf-8"))
    ok = (isinstance(cd, dict) and isinstance(cd.get("words"), list) and isinstance(cd.get("segments"), list)
          and all(isinstance(w, dict) and isinstance(w.get("word"), str) and isinstance(w.get("start"), (int, float))
                  and isinstance(w.get("end"), (int, float)) for w in cd["words"]))
    if not ok:
        raise ValueError("La transcripcion guardada no tiene el formato esperado.")
    return cd


def _log(cb, msg):
    if cb:
        cb(msg)


# Stage checkpoints for `progress(step, pct, device)`: the percentage is where the stage STARTS (honest: a stage has no
# inner percentage). The callback may raise proc.Cancelled to stop the run between stages.
STEPS = (("import", 2), ("transcribe", 8), ("cuts", 45), ("quality", 52), ("render", 60), ("review", 90), ("report", 96))
STEP_PCT = dict(STEPS)


def _prog(cb, step, device=None):
    proc.check_cancel()
    if cb:
        cb(step, STEP_PCT[step], device)


def run_auto(clip, ws: Workspace, owner_slug: str, slug: str, fmt: str, style_id: str, *, hook_text: str | None = None,
             gpu: bool = False, mode: str | None = None, off=(), today: datetime.date | None = None, backend=None,
             model_path=None, gpu_backend=None, log=None, style: Style | None = None, limits: jobqueue.ResourceLimits | None = None,
             report: bool = True, progress=None, reuse: project.Project | None = None, hook_source: str | None = None,
             exact=None, assist: bool = False) -> dict:
    t_all = time.perf_counter()
    timings = {}
    limits = limits or jobqueue.ResourceLimits()
    off = frozenset(off or ())
    if reuse is not None and isinstance(reuse.data.get("edits"), dict):   # Phase 3 (3.3): fixes the person turned off for this clip
        from . import edit as edit_mod
        off = off | frozenset(edit_mod.quality_off(reuse))
    style = style or resolve_pack(style_id, ws, owner_slug)
    if (style.data.get("provenance") or {}).get("review") == "sin revisar":
        raise ValueError("Este estilo todavia esta sin revisar.")
    fcfg = style.format(fmt)
    hw = perf.detect()
    settings = perf.load_settings()
    mode = mode or os.environ.get("BMEDIT_MODE") or ("gpu_first" if gpu else settings["performance_mode"])
    routes = perf.routes(mode, hw)
    # `reuse`: re-assemble an existing project (the person accepted or rejected proposals): same clip in raw/, the transcript
    # of work/words.json (no second transcription), accepted proposals applied as cuts, rejected ones kept as rejected.
    if exact is not None and reuse is None:
        raise ValueError("la vista exacta necesita un proyecto con borrador")
    prev_status = reuse.data["status"] if reuse is not None else None
    proj = reuse if reuse is not None else project.create_project(ws, owner_slug, slug, fmt, style.id, style.version,
                                                                   mode="assisted" if assist else "auto", today=today)
    assisted = assist or proj.data.get("mode") == "assisted"
    d = proj.data
    previous = copy.deepcopy(d) if reuse is not None else None
    prior_proposals = list(d.get("proposals", [])) if reuse is not None else []
    if exact is None:   # the exact view never changes the project on disk
        d["status"] = "processing"
    d["routing"] = {"mode": mode, "label": perf.MODE_LABELS[mode], "tasks": routes,
                    "hardware": {"cpu": hw["cpu"], "ram_gb": hw["ram_gb"], "gpus": hw["gpus"], "encoders": hw["encoders"]}}
    if exact is None:
        project.save(proj)
    try:
        _prog(progress, "import")
        t = time.perf_counter()
        if reuse is not None:
            src = d["sources"][0]
        else:
            src = project.import_clip(proj, clip)
        timings["import_probe_s"] = round(time.perf_counter() - t, 2)
        src_path = proj.path(src["path"])
        dur, has_audio = src["duration"], src.get("has_audio", False)
        w, h = src.get("w"), src.get("h")
        if not w:
            raise ValueError("El archivo no tiene video: el editor necesita imagen.")
        _log(log, f"Clip importado: {dur:.1f} s, {w}x{h} (modo {perf.MODE_LABELS[mode]})")
        warnings = []
        decisions = []

        # ---- transcription
        words, cues, brand_flags, model_label = [], [], [], None
        need_text = bool(fcfg.get("subtitles", True) or fcfg.get("cuts", True))
        cached = proj.work / "words.json"
        if reuse is not None and need_text and has_audio and cached.is_file() and not is_reparse(cached):
            _prog(progress, "transcribe", "cpu")
            cd = _load_cached_words(cached)
            words, cues, model_label = cd["words"], cd["segments"], cd.get("model")
            if reuse is not None:   # Phase 3: the person's corrected words (times unchanged) feed subtitles and hooks
                from . import edit as edit_mod
                fixes = edit_mod.render_inputs(proj)
                if fixes["has_edits"] and len(fixes["words"]) == len(words):
                    words = [dict(w, word=f["word"]) for w, f in zip(words, fixes["words"])]
            brand_flags = (d.get("transcript") or {}).get("brand_flags", [])
            timings["transcribe_s"] = 0.0
            timings["transcribe_reused"] = True
        elif need_text and has_audio:
            _prog(progress, "transcribe", routes["transcribe"]["device"])
            t = time.perf_counter()
            wav = proj.work / "audio.wav"
            media.extract_wav(src_path, wav)
            timings["wav_s"] = round(time.perf_counter() - t, 2)
            t = time.perf_counter()
            rt_t = routes["transcribe"]
            lang_t, brands_t = style.data["lang"], style.data.get("keep_case", [])

            def cpu_fn():
                return transcribe.transcribe(wav, lang=lang_t, brands=brands_t, model_path=model_path, backend=backend)
            gpu_fn = None
            if rt_t["device"] == "gpu":
                # an injected CPU backend (tests) disables the real GPU one; gpu_backend injects a fake GPU path
                gb = gpu_backend or (whispercpp.make_backend() if backend is None else None)
                if gb is not None:
                    def gpu_fn():
                        return transcribe.transcribe(wav, lang=lang_t, brands=brands_t, backend=gb, label="whisper.cpp-medium-vulkan")
            with limits.slot("transcribe"):
                tr, dev_t, note_t = perf.execute("transcribe", rt_t, gpu_fn, cpu_fn, lambda m: _log(log, m))
            timings["transcribe_s"] = round(time.perf_counter() - t, 2)
            timings["transcribe_device"] = dev_t
            be_t = "whisper-cpp-vulkan" if dev_t == "gpu" else "faster-whisper-cpu"
            perf.log_speed("transcribe", dev_t, timings["transcribe_s"], dur, backend=be_t, note=note_t or rt_t["note"])
            if note_t or (dev_t == "cpu" and rt_t["device"] != "cpu"):
                routes["transcribe"] = dict(rt_t, device="cpu", backend="faster-whisper-cpu", note=note_t or rt_t["note"])
                d["routing"]["tasks"] = routes
                if note_t:
                    warnings.append(note_t)
            words, cues, brand_flags, model_label = tr["words"], tr["segments"], tr["brand_flags"], tr["model"]
            (proj.work / "words.json").write_text(json.dumps({"model": model_label, "lang": tr["lang"], "segments": cues,
                                                              "words": words}, ensure_ascii=False), encoding="utf-8")
            timings["transcribe_rtf"] = round(timings["transcribe_s"] / dur, 3) if dur else None
            _log(log, f"Transcripcion lista: {len(words)} palabras en {timings['transcribe_s']} s")
        d["transcript"] = {"source": src["id"], "model": model_label, "lang": style.data["lang"],
                           "words_path": "work/words.json" if words else None, "brand_flags": brand_flags}

        # ---- cuts
        _prog(progress, "cuts")
        t = time.perf_counter()
        silences = []
        pol = cuts.silence_policy(style.data)
        if not pol["consistent"]:
            warnings.append(f"El estilo es incoherente: dejar {pol['residual']:g} s de relleno en cada corte no cabe en el limite de pausa de {pol['limit']:g} s.")
        if fcfg.get("cuts", True) and has_audio:
            silences = cuts.detect_silences(src_path, pol["noise_db"], pol["detect_min"], dur)
        try:
            accepted = [{"start": x["start"], "end": x["end"], "why": f"{x.get('kind') or 'propuesta'}: aceptada por la persona ({x['reason'][:80]})",
                         "confidence": 1.0, "kind": x.get("kind") or "propuesta"}
                        for x in prior_proposals if x.get("status") == "accepted"]
            manual, protect = [], []
            if reuse is not None and isinstance(d.get("edits"), dict):
                from . import edit as edit_mod
                ri = edit_mod.render_inputs(proj)
                manual, protect = ri["removals"], ri["protect"]
            plan_args = (dur, silences, words, cues, style.data["silence"], style.data.get("fillers", []))
            plan_kw = {"enable": bool(fcfg.get("cuts", True) and has_audio), "fps": src.get("fps"), "assist": assisted}
            plan = cuts.plan_cuts(*plan_args, **plan_kw, extra_removals=accepted + manual, protect=protect)
            # the plan WITHOUT the person's cuts and restores: the editor recomposes the keep from it at every edit
            base_plan = cuts.plan_cuts(*plan_args, **plan_kw, extra_removals=accepted) if (manual or protect) else plan
        except cuts.NoSpeech as e:
            warnings.append(f"{e} Se conserva el clip completo.")
            plan = {"keep": [(0.0, float(dur))], "cuts": []}
            base_plan = plan
        timings["cuts_s"] = round(time.perf_counter() - t, 2)
        perf.log_speed("silences", "cpu", timings["cuts_s"], dur)
        keep = plan["keep"]
        out_dur = timeline.output_duration(keep)
        zp = fcfg.get("zoom_pattern") or [1.0]
        d["keep"] = [{"start": s, "end": e, "zoom": zp[i % len(zp)]} for i, (s, e) in enumerate(keep)]
        d["cuts"] = [{"id": f"c{i + 1}", "source": src["id"], "start": c["start"], "end": c["end"], "reason": c["reason"],
                      "confidence": c.get("confidence", 1.0), "status": "accepted"} for i, c in enumerate(plan["cuts"])]
        if reuse is not None:
            d["proposals"] = prior_proposals        # the person's decisions are kept as they are (ids stay stable)
        else:
            d["proposals"] = [{"id": f"p{i + 1}", "source": src["id"], "kind": p["kind"], "start": p["start"], "end": p["end"],
                               "reason": p["reason"], "confidence": p["confidence"], "status": "proposed"}
                              for i, p in enumerate(plan.get("proposals", []))]
        decisions += [{"stage": "cuts", "kind": c.get("kind") or c["reason"].split(":")[0].split(" ")[0], "start": c["start"],
                       "end": c["end"], "reason": c["reason"], "confidence": c.get("confidence", 1.0), "status": "applied"}
                      for c in plan["cuts"]]
        if reuse is not None:
            decisions += [{"stage": "cuts", "kind": p["kind"], "start": p["start"], "end": p["end"], "reason": p["reason"],
                           "confidence": p["confidence"], "status": {"accepted": "applied", "rejected": "rejected"}.get(p["status"], "proposed")}
                          for p in d["proposals"] if p["status"] != "accepted"]
        else:
            decisions += [{"stage": "cuts", "kind": p["kind"], "start": p["start"], "end": p["end"], "reason": p["reason"],
                           "confidence": p["confidence"], "status": "proposed"} for p in plan.get("proposals", [])]
        _log(log, f"Cortes: {len(plan['cuts'])} (propuestas: {len(d['proposals'])}); {dur:.1f} s -> {out_dur:.1f} s")
        pending = [x for x in d["proposals"] if x["status"] == "proposed"]
        if pending:
            warnings.append(f"{len(pending)} corte(s) dudoso(s) no se aplicaron: quedan como propuestas para aprobar.")

        # ---- hook and highlights
        owords = timeline.remap_words(words, keep)
        hook_lines = hook_text.split("\n") if hook_text else None
        hcfg = style.data.get("hook", {})
        cands = hooks.hook_candidates(words, n=int(hcfg.get("candidates", 3)), exclude=plan["cuts"]) if words else []
        d["hook"] = {"source": (hook_source or "manual") if hook_text else None, "text": hook_text, "candidates": cands}
        if hook_lines and hook_source == "chosen":
            d["hook"]["lines"] = hook_lines
        if fcfg.get("hook_text") and not hook_lines:
            top = hooks.choose_hook(cands)
            if top:
                hook_lines = top["lines"]
                d["hook"].update(source="auto", text=top["text"])
                _log(log, f"Gancho automatico ({top['score']:.0f}/100): {top['text']}")
            else:
                warnings.append("Este formato lleva texto de gancho y ninguna frase del habla es un buen gancho: escriba uno (--hook-text).")
        hook_dur = fcfg["hook_text"].get("duration") if isinstance(fcfg.get("hook_text"), dict) else None
        use_subs = bool(fcfg.get("subtitles", True) and owords)
        if fcfg.get("subtitles", True) and not owords:
            warnings.append("No hay palabras para subtitular.")
        hls = hl.find_highlights(owords, style.data.get("highlights", {}), style.data.get("keep_case", [])) if use_subs else []
        d["highlights"] = hls
        decisions += [{"stage": "highlights", "kind": x["kind"], "start": x["start"], "end": x["end"],
                       "reason": f"resaltado: {x['word']} ({x['kind']})", "status": "applied"} for x in hls]

        # ---- level-1 correction (measured; nothing is touched when the clip is fine)
        _prog(progress, "quality")
        t = time.perf_counter()
        qcfg = style.data.get("quality", {})
        fx = {}
        with limits.slot("cpu_light"):
            qv = quality.analyze_and_plan(src_path, proj.work, src, qcfg, off)
            fx.update(qv["fx"])
            items_v = qv["items"]
            items_a, m_audio_before = [], {}
            if has_audio:
                wav48 = proj.work / "voice48.wav"
                voice.extract_48k(src_path, wav48)
                xs, _sr = voice.load_wav(wav48)
                m_audio_before = voice.analyze_audio(xs)
                takes = voice.take_levels(xs, keep) if len(keep) > 1 else None
                pa = voice.plan_audio(m_audio_before, qcfg.get("audio", {}), off, keep=keep, takes=takes,
                                      deepfilter_ok=perf.detect()["backends"]["deepfilternet"])
                items_a = pa["items"]
                if pa["use_deepfilter"]:
                    cleaned = voice.deepfilter_clean(wav48, proj.work)
                    if cleaned:
                        fx["voice_file"] = cleaned
                    else:  # DeepFilterNet failed: fall back to afftdn and say so
                        nf = max(-80.0, min(-20.0, m_audio_before["noise_floor_db"]))
                        pa["audio_pre"] = ",".join(x for x in (pa["audio_pre"], f"afftdn=nr=12:nf={render.fnum(nf)}:tn=1") if x)
                        items_a[0]["params"]["method"] = "afftdn (respaldo: DeepFilterNet fallo)"
                        warnings.append("DeepFilterNet fallo; se uso afftdn como respaldo.")
                if pa["audio_pre"]:
                    fx["audio_pre"] = pa["audio_pre"]
                if pa["seg_gain_db"]:
                    fx["seg_gain_db"] = pa["seg_gain_db"]
        timings["quality_analysis_s"] = round(time.perf_counter() - t, 2)
        applied = [i["label"] for i in items_v + items_a if i["applied"]]
        decisions += [{"stage": "quality", "kind": i["id"], "reason": i["reason"],
                       "status": "applied" if i["applied"] else ("off" if not i["enabled"] else "not needed"),
                       "before": i["before"], "params": i["params"]} for i in items_v + items_a]
        _log(log, "Correcciones: " + (", ".join(applied) if applied else "ninguna (el clip esta bien)"))

        # ---- SFX by style rules
        sfx_plan = sfx.plan_sfx(style.data.get("sfx_rules", {}).get(fmt), pack_dir=style.dir, style_id=style.id, keep=keep,
                                out_dur=out_dur, hook_visible=bool(hook_lines and fcfg.get("hook_text")), highlights=hls)
        placed = sfx_plan["placements"]
        if reuse is not None and isinstance(d.get("edits"), dict):   # Phase 3 (3.3): sounds the person removed or moved
            from . import edit as edit_mod                            # (project.json keeps what the rules placed, so it can be undone)
            placed = edit_mod.apply_sfx_edits(placed, d["edits"])
        if placed:
            fx["sfx"] = placed
        d["sfx"] = {"rules": sfx_plan["rules"],
                    "placements": [{k: v for k, v in p.items() if k != "file"} for p in sfx_plan["placements"]],
                    "skipped": sfx_plan["skipped"]}
        decisions += [{"stage": "sfx", "kind": p["on"], "start": p["t"],
                       "reason": p["reason"] + f" - {p['sound']} ({p['gain_db']:g} dB)", "status": "applied"}
                      for p in placed]
        if sfx_plan["skipped"]:
            warnings.append(f"{len(sfx_plan['skipped'])} sonido(s) no se colocaron (ver decisiones).")

        # ---- captions / hook text
        ass_text, fonts = None, []
        if use_subs or hook_lines:
            ass_text = ass.build_ass(w, h, owords if use_subs else [], style.data,
                                     {**fcfg, "subtitles": use_subs}, keep_case=style.data.get("keep_case", []),
                                     hook_lines=hook_lines, hook_duration=hook_dur, total_duration=out_dur,
                                     highlights=[x["start"] for x in hls])
            fonts = [style.font_path("subtitles")]
            if hook_lines and style.data.get("hook_text"):
                hp = style.font_path("hook_text")
                if hp not in fonts:
                    fonts.append(hp)

        # ---- render (export route)
        rt = routes["export"]
        _prog(progress, "render", rt["device"])
        t = time.perf_counter()
        gpu_on = rt["device"] in ("gpu", "cpu+gpu")
        prev_draft = proj.work / "draft.prev.mp4"
        if exact is not None:
            t0 = max(0.0, min(float(exact[0]), max(0.0, out_dur - 0.2)))
            span = max(0.2, min(float(exact[1]), 5.0, out_dur - t0))
            ex_dir = _exact_dir(proj)
            with limits.slot("export"):
                xinfo = render.render_draft(src_path, ex_dir, keep, zp, w, h, style.data["canvas"]["fps"], has_audio,
                                            style.data["audio"]["lufs"], style.data["audio"]["true_peak"], ass_text, fonts,
                                            gpu=gpu_on, fx=fx, out_name="exact.mp4", out_range=(t0, span))
            d.clear()
            d.update(previous)
            return {"exact": str(ex_dir / "exact.mp4"), "start": round(t0, 3), "duration": round(span, 3),
                    "encoder": xinfo["encoder"], "seconds": round(time.perf_counter() - t, 2)}
        if reuse is not None and (proj.work / "draft.mp4").is_file():
            os.replace(proj.work / "draft.mp4", prev_draft)
        with limits.slot("export"):
            rinfo = render.render_draft(src_path, proj.work, keep, zp, w, h, style.data["canvas"]["fps"], has_audio,
                                        style.data["audio"]["lufs"], style.data["audio"]["true_peak"], ass_text, fonts,
                                        gpu=gpu_on, fx=fx)
            _enhance_draft(proj, mode, settings, src, warnings, decisions, out_dur)
        timings["render_s"] = round(time.perf_counter() - t, 2)
        used = "cpu" if rinfo["encoder"] == "libx264" else rt["device"]
        perf.log_speed("export", used, timings["render_s"], out_dur, backend=rinfo["encoder"], note=rinfo.get("encoder_fallback", ""))
        if rinfo.get("encoder_fallback"):
            warnings.append(rinfo["encoder_fallback"])
            routes["export"] = dict(rt, device="cpu", backend="libx264", note=rinfo["encoder_fallback"])
            d["routing"]["tasks"] = routes
        _log(log, f"Borrador listo en {timings['render_s']} s (codificador {rinfo['encoder']})")

        # ---- measure the draft and the corrections after
        _prog(progress, "review")
        t = time.perf_counter()
        draft = proj.work / "draft.mp4"
        ln = (rinfo.get("loudnorm_measured") or {}).get("input_i")
        gain = (style.data["audio"]["lufs"] - float(ln)) if ln is not None else 0.0
        m = review.measure_output(draft, pol["noise_db"], pol["limit"], gain_db=gain)
        after_v, after_a = {}, {}
        with limits.slot("cpu_light"):
            if any(i["applied"] for i in items_v):
                after_v = quality.measure_after(src_path, src, proj.work, fx)
                quality.attach_after(items_v, qv["measured"], after_v)
            if has_audio and any(i["applied"] for i in items_a):
                wav_after = proj.work / "voice48_after.wav"
                voice.extract_48k(draft, wav_after)
                xa, _ = voice.load_wav(wav_after)
                after_a = voice.analyze_audio(xa)
                voice.attach_after(items_a, after_a)
        timings["quality_after_s"] = round(time.perf_counter() - t, 2)
        perf.log_speed("quality", "cpu", timings["quality_analysis_s"] + timings["quality_after_s"], dur)
        d["corrections"] = {src["id"]: {"off": sorted(off), "video": items_v, "audio": items_a,
                                        "measured_before": {"video": qv["measured"], "audio": m_audio_before},
                                        "measured_after": {"video": after_v, "audio": after_a},
                                        "deepfilter_used": bool(fx.get("voice_file"))}}
        checks = review.semaphore(m, style.data, fcfg, out_dur)
        n_fix = sum(1 for i in items_v + items_a if i["applied"])
        checks.append({"check": "corrections", "status": "ok",
                       "detail": f"{n_fix} correccion(es) aplicada(s) por problema medido" if n_fix
                       else "ninguna correccion: el clip esta bien"})
        if sfx_plan["rules"]:
            checks.append({"check": "sfx", "status": "ok" if sfx_plan["placements"] else "warn",
                           "detail": f"{len(sfx_plan['placements'])} sonido(s) segun las reglas del estilo"})
        timings["review_s"] = round(time.perf_counter() - t, 2)
        d["review"] = {"measured": m, "checks": checks, "render": dict(rinfo)}
        d["decisions"] = decisions
        d["warnings"] = warnings
        d["timings"] = timings
        d["status"] = "draft"
        if isinstance(d.get("edits"), dict):   # the draft now reflects the person's edits
            from . import edit as edit_mod
            edit_mod.mark_rendered(proj, [{"start": s, "end": e, "zoom": zp[i % len(zp)]} for i, (s, e) in enumerate(base_plan["keep"])])
        project.save(proj)
        project.write_thumbnail(proj, out_dur)

        timings["total_s"] = round(time.perf_counter() - t_all, 2)
        report_path = None
        if report:
            _prog(progress, "report")
            t = time.perf_counter()
            try:
                from . import report as report_mod
                report_path = str(report_mod.build_report(proj, style, ws))
            except Exception as e:  # noqa: BLE001 - the draft is valid even if the report fails
                warnings.append(f"No se pudo generar el informe: {type(e).__name__}: {redact(e)[:200]}")
            timings["report_s"] = round(time.perf_counter() - t, 2)
        timings["total_s"] = round(time.perf_counter() - t_all, 2)
        d["timings"], d["warnings"] = timings, warnings
        project.save(proj)
        if prev_draft.exists():
            prev_draft.unlink()
        return {"project_dir": str(proj.dir), "draft": str(draft), "report": report_path, "checks": checks,
                "timings": timings, "warnings": warnings, "keep": keep, "duration_in": dur, "duration_out": out_dur,
                "mode": mode, "corrections_applied": applied, "sfx": len(sfx_plan["placements"])}
    except BaseException as e:
        if exact is not None:          # nothing was written to the project: put the in-memory copy back and stop
            d.clear()
            d.update(previous)
            raise
        if previous is not None:
            d.clear()
            d.update(previous)
        d["status"] = prev_status if reuse is not None else "new"
        prev_d = proj.work / "draft.prev.mp4"
        if reuse is not None and prev_d.exists():       # the render did not finish: the previous draft is still the draft
            try:
                os.replace(prev_d, proj.work / "draft.mp4")
            except OSError:
                pass
        d["warnings"] = list(d.get("warnings", [])) + [
            "Cancelado por la persona." if isinstance(e, proc.Cancelled) else f"Error: {type(e).__name__}: {redact(e)[:300]}"]
        try:
            project.save(proj)
        finally:
            raise
