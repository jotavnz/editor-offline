"""Reference analyzer orchestrator (ADR-011 / ADR-015 #12): measures a reference video and returns an `analysis`
dict. It does not write anything; draft.py maps the analysis to a bmedit.style/1 draft and writes the files.

Every measurement runs on files WE decode with the pinned ffmpeg (bmedit.proc), offline. The only network guard
lives in the entry points (guard.install()); nothing here needs the network.
"""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from .. import media, proc
from . import audio, frames, grade, shots, texts

ANALYSIS_SCHEMA = "bmedit.reference-analysis/1"


def _noop(stage: str, frac: float) -> None:
    pass


def analyze_reference(video, *, progress=_noop, ocr: bool = True, suggest_lut: bool = True, work_root=None) -> dict:
    """Measure `video`. Stages: probe, shots, audio, text (OCR), grade. Returns the raw analysis dict."""
    t_start = time.monotonic()
    video = Path(video)
    info = frames.probe(video)
    progress("probe", 0.02)
    analysis: dict = {"schema": ANALYSIS_SCHEMA, "source": {"name": video.name[:120], "sha256": media.sha256_file(video),
                                                          "size_bytes": video.stat().st_size},
                      "media": {k: info[k] for k in ("duration", "analyzed_duration", "w", "h", "fps", "has_audio", "codec", "rotation") if k in info},
                      "warnings": []}
    analysis["media"]["aspect"] = grade.aspect_label(info["w"], info["h"])
    if info["duration"] > info["analyzed_duration"]:
        analysis["warnings"].append(f"Se analizaron solo los primeros {int(info['analyzed_duration'])} s de {info['duration']:.0f} s.")

    proc.check_cancel()
    analysis["shots"] = shots.analyze_shots(video, info)
    progress("shots", 0.25)
    cuts = analysis["shots"]["cuts"]

    proc.check_cancel()
    tmp = Path(tempfile.mkdtemp(prefix="bmedit-ref-", dir=work_root)) if work_root else Path(tempfile.mkdtemp(prefix="bmedit-ref-"))
    try:
        wav = tmp / "ref.wav"
        if frames.extract_audio(video, wav, info):
            a = audio.analyze_audio(wav, cuts)
            a.update(audio.loudness(video, info))
            analysis["audio"] = a
        else:
            analysis["audio"] = {"silent": True, "music_present": False, "onsets": []}
            analysis["warnings"].append("La referencia no tiene audio: no se midieron golpes de sonido ni musica.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    progress("audio", 0.45)

    proc.check_cancel()
    if ocr:
        try:
            analysis["text"] = texts.analyze_text(video, info)
        except texts.OcrUnavailable as e:
            analysis["text"] = {}
            analysis["warnings"].append(str(e))
    else:
        analysis["text"] = {}
    progress("text", 0.85)

    proc.check_cancel()
    analysis["grade"] = grade.analyze_grade(video, info)
    analysis["lut"] = grade.suggest_lut(analysis["grade"]) if suggest_lut else {"id": None, "reason": "no solicitado"}
    progress("grade", 1.0)

    txt = analysis["text"]
    first_text = txt.get("first_text_t")
    hit = None
    onsets = analysis["audio"].get("onsets", [])
    if first_text is not None and onsets:
        d = min(abs(o - first_text) for o in onsets)
        hit = d <= 0.2
    analysis["hook_facts"] = {"first_cut_s": analysis["shots"].get("first_cut_s"), "first_text_s": first_text, "hit_on_first_text": hit}
    analysis["elapsed_s"] = round(time.monotonic() - t_start, 1)
    return analysis
