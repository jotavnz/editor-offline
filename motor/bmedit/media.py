"""Probe, hash and audio extraction (all ffmpeg access goes through proc)."""
from __future__ import annotations

import hashlib
import os
from fractions import Fraction

from . import proc


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_summary(path) -> dict:
    """Validated probe (container whitelist) reduced to what the engine needs."""
    info = proc.probe_media(path)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic", 0) != 1), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if v is None and a is None:
        raise proc.MediaRejected("El archivo no tiene video ni audio.")
    dur = float(info["format"].get("duration") or (v or a).get("duration") or 0)
    out = {"duration": round(dur, 3), "has_audio": a is not None, "has_video": v is not None}
    if v:
        try:
            fps = float(Fraction(v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1"))
        except (ZeroDivisionError, ValueError):
            fps = 0.0
        out.update(w=int(v["width"]), h=int(v["height"]), fps=round(fps, 3))
    if a:
        out["sample_rate"] = int(a.get("sample_rate") or 0)
    return out


def extract_wav(src, dst, sr: int = 16000) -> None:
    """Mono 16 kHz PCM WAV (REQ-020): faster-whisper never opens the video directly."""
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [src],
                        ["-vn", "-ac", "1", "-ar", str(int(sr)), "-c:a", "pcm_s16le", os.path.abspath(os.fspath(dst))])
    if r.returncode != 0:
        raise RuntimeError("No se pudo extraer el audio: " + r.stderr[-400:])
