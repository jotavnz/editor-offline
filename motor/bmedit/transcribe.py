"""Local transcription with word timestamps (REQ-020 to REQ-023).

faster-whisper runs on CPU (int8) from a LOCAL model folder with local_files_only=True (never by name, so no
download is possible). `backend` can be injected (tests). The brands of the style go into `initial_prompt`
(REQ-021). Words that look like a brand but do not match are flagged for correction (REQ-022); flagging never
changes a word's timing (REQ-023)."""
from __future__ import annotations

import difflib
import os
import re
import threading
import unicodedata
from pathlib import Path

_MODEL = {"key": None, "obj": None}
_LOCK = threading.Lock()


class ModelNotFound(FileNotFoundError):
    pass


def find_local_model(name: str = "medium", explicit=None) -> Path:
    """A local faster-whisper model folder: an explicit path, BMEDIT_FASTER_WHISPER_DIR, or the Hugging Face cache snapshot."""
    if explicit:
        p = Path(explicit)
        if (p / "model.bin").is_file():
            return p
        raise ModelNotFound(f"No hay model.bin en {p}")
    # Installed build (ADR-017): <data>\modelsaster-whisper-<name>, read-only, set by the app.
    env_dir = os.environ.get("BMEDIT_FASTER_WHISPER_DIR")
    if env_dir and Path(env_dir).is_absolute():
        cand = Path(env_dir) / f"faster-whisper-{name}"
        if (cand / "model.bin").is_file() and (cand / "config.json").is_file():
            return cand
    home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
    snaps = Path(home) / "hub" / f"models--Systran--faster-whisper-{name}" / "snapshots"
    if snaps.is_dir():
        for snap in sorted(snaps.iterdir()):
            if (snap / "model.bin").is_file() and (snap / "config.json").is_file():
                return snap
    raise ModelNotFound(f"No se encontro el modelo local faster-whisper-{name}. No se descarga nada: copie la carpeta del modelo.")


def initial_prompt(brands) -> str | None:
    brands = [b for b in brands if b]
    if not brands:
        return None
    return "Marcas y nombres propios: " + ", ".join(brands[:40]) + "."


def _load_model(model_dir: Path, cpu_threads: int = 0):
    key = (str(model_dir), cpu_threads)
    with _LOCK:
        if _MODEL["key"] != key:
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            from faster_whisper import WhisperModel  # imported late: heavy
            _MODEL["obj"] = WhisperModel(str(model_dir), device="cpu", compute_type="int8",
                                         cpu_threads=cpu_threads, local_files_only=True)
            _MODEL["key"] = key
        return _MODEL["obj"]


def _faster_whisper_backend(wav, lang, prompt, model_dir, cpu_threads=0):
    model = _load_model(model_dir, cpu_threads)
    segs, info = model.transcribe(str(wav), language=lang, word_timestamps=True, vad_filter=False,
                                  initial_prompt=prompt, condition_on_previous_text=False)
    segments, words = [], []
    for s in segs:
        sw = []
        for w in (s.words or []):
            t = w.word.strip()
            if t:
                sw.append({"word": t, "start": float(w.start), "end": float(w.end)})
        segments.append({"start": float(s.start), "end": float(s.end), "text": s.text.strip()})
        words += sw
    return {"segments": segments, "words": words, "duration": float(info.duration)}


def clean_words(words) -> list:
    """start <= end, monotonic, non-empty text."""
    out, last = [], 0.0
    for w in words:
        t = str(w["word"]).strip()
        if not t:
            continue
        s = max(float(w["start"]), last)
        e = max(float(w["end"]), s)
        out.append({"word": t, "start": round(s, 3), "end": round(e, 3)})
        last = s
    return out


def transcribe(wav, *, lang="es", brands=(), model_name="medium", model_path=None, backend=None, cpu_threads=0, label=None) -> dict:
    prompt = initial_prompt(brands)
    if backend is None:
        model_dir = find_local_model(model_name, model_path)
        res = _faster_whisper_backend(wav, lang, prompt, model_dir, cpu_threads)
        model_label = f"faster-whisper-{model_name}"
    else:
        res = backend(wav, lang, prompt)
        model_label = label or "injected"
    words = clean_words(res["words"])
    return {"model": model_label, "lang": lang, "duration": res.get("duration"),
            "segments": res.get("segments", []), "words": words,
            "brand_flags": flag_brand_lookalikes(words, brands)}


def _norm(w: str) -> str:
    w = unicodedata.normalize("NFD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in w if unicodedata.category(c) != "Mn"))


def flag_brand_lookalikes(words, brands, cutoff: float = 0.78) -> list:
    """Words close to a brand name but not equal to it (e.g. 'Marketing' for 'Barketing')."""
    bn = {_norm(b): b for b in brands if _norm(b)}
    flags = []
    for i, w in enumerate(words):
        n = _norm(w["word"])
        if len(n) < 4 or n in bn:
            continue
        for k, b in bn.items():
            if len(k) >= 4 and difflib.SequenceMatcher(None, n, k).ratio() >= cutoff:
                flags.append({"i": i, "word": w["word"], "suggest": b, "start": w["start"]})
                break
    return flags
