"""Frame and audio decoding for the reference analyzer. Everything goes through bmedit.proc (S-01): the
reference is an untrusted input, ffmpeg opens it by whitelisted absolute path and never as a URL."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from .. import media, proc

MAX_ANALYZED_SECONDS = 180.0     # a reel/short is far below this; longer files are analysed on their first 3 minutes
MAX_FILE_BYTES = 4 * 1024 ** 3


class ReferenceError(ValueError):
    """The reference file cannot be analysed (not a video, no video stream, too big...)."""


def probe(path) -> dict:
    """Validated probe: container whitelist + display size (rotation applied) + stream facts."""
    p = Path(path)
    if not p.is_file():
        raise ReferenceError("La referencia no existe o no es un archivo.")
    if p.stat().st_size > MAX_FILE_BYTES:
        raise ReferenceError("La referencia es demasiado grande para analizarla (maximo 4 GB).")
    summ = media.probe_summary(p)
    if not summ.get("has_video"):
        raise ReferenceError("La referencia no tiene video.")
    info = proc.probe_media(p)
    v = next(s for s in info["streams"] if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic", 0) != 1)
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(round(float(sd["rotation"]))) % 360
    if not rot and (v.get("tags") or {}).get("rotate"):
        try:
            rot = int(v["tags"]["rotate"]) % 360
        except ValueError:
            rot = 0
    w, h = summ["w"], summ["h"]
    if rot in (90, 270):
        w, h = h, w
    summ.update(w=w, h=h, rotation=rot, codec=v.get("codec_name"), analyzed_duration=min(summ["duration"], MAX_ANALYZED_SECONDS))
    return summ


def _even(n: float) -> int:
    return max(2, int(round(n / 2.0)) * 2)


def frame_size(info: dict, width: int) -> tuple[int, int]:
    return _even(width), _even(width * info["h"] / info["w"])


def iter_frames(path, info: dict, *, fps: float, width: int, start: float = 0.0, end: float | None = None, chunk_s: float = 6.0):
    """Yield (time_s, BGR uint8 array) at `fps`, scaled to `width`. Decoded in chunks so memory stays small."""
    w, h = frame_size(info, width)
    end = min(end if end is not None else info["analyzed_duration"], info["analyzed_duration"])
    size = w * h * 3
    t0 = start
    while t0 < end - 1e-6:
        dur = min(chunk_s, end - t0)
        r = proc.run_ffmpeg(["-loglevel", "error", "-ss", f"{t0:.4f}", "-t", f"{dur:.4f}"], [path],
                            ["-an", "-vf", f"fps={fps:.6f},scale={w}:{h}:flags=area", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"],
                            binary_stdout=True)
        if r.returncode != 0:
            raise ReferenceError("ffmpeg no pudo decodificar la referencia: " + (r.stderr or b"")[-300:].decode("utf-8", "replace"))
        buf = r.stdout
        n = len(buf) // size
        for i in range(n):
            yield t0 + i / fps, np.frombuffer(buf, dtype=np.uint8, count=size, offset=i * size).reshape(h, w, 3)
        t0 += dur


def extract_audio(path, dst, info: dict, sr: int = 22050) -> bool:
    """Mono PCM WAV of the analysed span. False when the file has no audio."""
    if not info.get("has_audio"):
        return False
    r = proc.run_ffmpeg(["-y", "-loglevel", "error", "-t", f"{info['analyzed_duration']:.3f}"], [path],
                        ["-vn", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", os.fspath(dst)])
    if r.returncode != 0:
        raise ReferenceError("No se pudo extraer el audio de la referencia: " + r.stderr[-300:])
    return True
