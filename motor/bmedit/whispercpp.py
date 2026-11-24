"""GPU transcription backend: whisper.cpp built with Vulkan (spike M8, ~8x faster than faster-whisper on CPU).

Same rules as ffmpeg (security review S-01, S-11, S-12):
- `whisper-cli.exe` and its DLLs are used by absolute path from `<home>/bin/whisper-vulkan/` (or BMEDIT_WHISPER_CPP);
  every file's SHA-256 must match the pin in tools.json, never PATH, never the current directory;
- the ggml model lives in `<home>/models/` and its SHA-256 is pinned too (hashed once, then a size+mtime stamp);
- the command is an argument list (shell=False), the child gets the whitelisted environment of `proc.child_env()`
  (no tokens, no proxies) and runs with cwd = a work folder; no network is needed or used (firewall rule applied by Job);
- the brands of the style go in `--prompt` (REQ-021).

The output has the SAME structure as the faster-whisper backend: {"segments", "words", "duration"}. Words come from
merging whisper.cpp's token timestamps (`-ojf`): a token that starts with a space opens a new word, the others
continue it; punctuation stays attached to the word (as faster-whisper does) and never moves its timing.
Any failure raises WhisperCppError so the router (perf.execute) repeats the task on CPU."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import wave
from pathlib import Path

from . import home, proc

LEAD_PUNCT = set("¿¡([{«“‘")
QUOTES = set("\"'")
MIN_WORD = 0.02      # shorter spans are treated as "no duration reported"
MAX_FILL = 0.2       # an empty span is stretched up to the next word, never more than this


class WhisperCppError(RuntimeError):
    pass


# ---------------------------------------------------------------- location and pins
def _pins() -> dict:
    return proc._load_pins().get("whisper_cpp", {})


def _candidates(kind: str, name: str):
    env = {"dir": "BMEDIT_WHISPER_CPP", "model": "BMEDIT_WHISPER_MODEL"}[kind]
    out = []
    if os.environ.get(env):
        out.append(Path(os.environ[env]))
    try:
        base = home.home_dir()
        out.append(base / ("bin" if kind == "dir" else "models") / name)
    except ValueError:
        pass
    if os.environ.get("LOCALAPPDATA"):
        out.append(Path(os.environ["LOCALAPPDATA"]) / "bmedit" / ("bin" if kind == "dir" else "models") / name)
    return [c for c in out if c.is_absolute() and not str(c).startswith("\\\\")]


def _verify_files(folder: Path, files: dict) -> None:
    for name, want in files.items():
        p = folder / name
        if not p.is_file():
            raise WhisperCppError(f"falta {name} en {folder}")
        if proc._sha256(str(p)).lower() != str(want).lower():
            raise WhisperCppError(f"{name} no coincide con el SHA-256 fijado en tools.json; no se ejecuta")


def _verify_model(path: Path, want: str) -> None:
    """Hash once (1.5 GB, a few seconds), then trust a size+mtime stamp next to the model."""
    st = path.stat()
    stamp = path.with_name(path.name + ".verified")
    try:
        s = json.loads(stamp.read_text(encoding="utf-8"))
        if s.get("sha256", "").lower() == want.lower() and s.get("size") == st.st_size and s.get("mtime_ns") == st.st_mtime_ns:
            return
    except (OSError, ValueError):
        pass
    if proc._sha256(str(path)).lower() != want.lower():
        raise WhisperCppError(f"{path.name} no coincide con el SHA-256 fijado en tools.json; no se usa")
    try:
        stamp.write_text(json.dumps({"sha256": want.lower(), "size": st.st_size, "mtime_ns": st.st_mtime_ns}), encoding="utf-8")
    except OSError:
        pass


_OK: dict = {}


def locate(pins: dict | None = None) -> dict:
    """-> {"exe": str, "dir": str, "model": str}, every file checked against the pins. Raises WhisperCppError."""
    pins = pins if pins is not None else _pins()
    if not pins or not pins.get("files") or not pins.get("model"):
        raise WhisperCppError("tools.json no fija whisper.cpp")
    exe_name, folder_name = pins.get("exe", "whisper-cli.exe"), pins.get("dir", "whisper-vulkan")
    mfile, msha = pins["model"]["file"], pins["model"]["sha256"]
    folder = next((c for c in _candidates("dir", folder_name) if (c / exe_name).is_file()), None)
    if folder is None:
        raise WhisperCppError("whisper.cpp (Vulkan) no esta instalado")
    model = next((c for c in _candidates("model", mfile) if c.is_file()), None)
    if model is None:
        raise WhisperCppError(f"falta el modelo {mfile}")
    key = (str(folder), str(model), model.stat().st_mtime_ns, json.dumps(pins, sort_keys=True))
    if key in _OK:
        return _OK[key]
    _verify_files(folder, pins["files"])
    _verify_model(model, msha)
    _OK.clear()
    _OK[key] = {"exe": str(folder / exe_name), "dir": str(folder), "model": str(model)}
    return _OK[key]


def available() -> bool:
    try:
        locate()
        return True
    except (WhisperCppError, OSError):
        return False


# ---------------------------------------------------------------- command and parsing
def build_command(exe: str, model: str, wav: str, out_base: str, lang: str, prompt: str | None, threads: int = 0) -> list:
    if not re.fullmatch(r"[a-z]{2,3}", str(lang)):
        raise WhisperCppError(f"idioma invalido: {lang!r}")
    cmd = [exe, "-m", model, "-f", wav, "-l", lang, "-ojf", "-of", out_base, "-np"]
    if threads and int(threads) > 0:
        cmd += ["-t", str(int(threads))]
    if prompt:
        cmd += ["--prompt", prompt]
    return cmd


def _is_special(t: str) -> bool:
    return t.startswith("[_") or t.startswith("<|")


def _has_alnum(s: str) -> bool:
    return any(c.isalnum() for c in s)


def tokens_to_words(entries) -> tuple:
    """whisper.cpp `transcription` list (-ojf) -> (segments, words) in seconds, same shape as faster-whisper's."""
    segments, words = [], []
    cur, lead = None, ""

    def flush():
        nonlocal cur
        if cur is not None:
            words.append(cur)
            cur = None

    for seg in entries:
        so = seg.get("offsets", {})
        segments.append({"start": so.get("from", 0) / 1000.0, "end": so.get("to", 0) / 1000.0, "text": str(seg.get("text", "")).strip()})
        for tok in seg.get("tokens", []):
            t = str(tok.get("text", ""))
            if _is_special(t):
                continue
            body = t.strip()
            if not body:
                continue
            o = tok.get("offsets", {})
            s = float(o.get("from", 0)) / 1000.0
            e = max(float(o.get("to", 0)) / 1000.0, s)
            spaced = t[:1].isspace()
            if not _has_alnum(body):
                if all(c in LEAD_PUNCT or (c in QUOTES and spaced) for c in body):
                    lead += body
                elif cur is not None:
                    cur["word"] += body          # trailing punctuation: text only, the timing does not move (REQ-023)
                continue
            if spaced or cur is None or lead:
                flush()
                cur = {"word": lead + body, "start": s, "end": e}
                lead = ""
            else:
                cur["word"] += body
                cur["end"] = max(cur["end"], e)
    flush()
    # whisper.cpp gives some one-token words an empty span (t0 == t1): stretch them to the next word, at most MAX_FILL
    for i, w in enumerate(words):
        if w["end"] - w["start"] < MIN_WORD:
            nxt = words[i + 1]["start"] if i + 1 < len(words) else w["start"] + MAX_FILL
            w["end"] = round(max(w["end"], min(nxt, w["start"] + MAX_FILL)), 3)
    return segments, words


def _wav_seconds(wav) -> float:
    try:
        with wave.open(os.fspath(wav), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, OSError):
        return 0.0


def transcribe_wav(wav, lang: str, prompt: str | None, *, threads: int = 0, pins: dict | None = None) -> dict:
    """Run whisper-cli on a 16 kHz mono WAV. -> {"segments", "words", "duration"}. Raises WhisperCppError."""
    loc = locate(pins)
    wav = os.path.abspath(os.fspath(wav))
    dur = _wav_seconds(wav)
    work = tempfile.mkdtemp(prefix="bmw-")
    try:
        out_base = os.path.join(work, "out")
        cmd = build_command(loc["exe"], loc["model"], wav, out_base, lang, prompt, threads)
        try:
            r = proc.run(cmd, timeout=int(180 + 3 * dur), cwd=work)
        except Exception as e:  # noqa: BLE001 - timeout, missing exe...
            raise WhisperCppError(f"whisper-cli no se pudo ejecutar: {type(e).__name__}") from e
        if r.returncode != 0:
            raise WhisperCppError(f"whisper-cli termino con codigo {r.returncode}: {(r.stderr or '')[-300:]}")
        try:
            data = json.loads(Path(out_base + ".json").read_text(encoding="utf-8"))
            segments, words = tokens_to_words(data["transcription"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise WhisperCppError(f"salida de whisper-cli ilegible: {type(e).__name__}") from e
        return {"segments": segments, "words": words, "duration": dur}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def make_backend(threads: int = 0, pins: dict | None = None):
    """Backend callable with the signature transcribe.transcribe expects: (wav, lang, prompt) -> result."""
    def backend(wav, lang, prompt):
        return transcribe_wav(wav, lang, prompt, threads=threads, pins=pins)
    return backend
