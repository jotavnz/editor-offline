"""Preview proxy for the review player (ADR-005 option A): the SOURCE clip at 540 on its short side, H.264 with a short GOP
(a key frame every GOP frames) so the player's jumps over cuts land fast, AAC audio, faststart. The player in the app plays it
over bmedit-media:// and skips the cut ranges itself (virtual timeline); the draft stays the real render.

Cached next to the draft (work/proxy.mp4): rebuilt only when the source is newer. Written to a temporary name and moved into
place, so a cancelled or failed build never leaves a half file that looks valid."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from . import media, proc

SHORT_SIDE = 540
GOP = 15
CRF = 28


def _size(w: int, h: int) -> tuple:
    """Scale so the short side is at most SHORT_SIDE (never upscale); even dimensions."""
    short = min(w, h)
    if short <= SHORT_SIDE:
        return w - w % 2, h - h % 2
    k = SHORT_SIDE / short
    return int(round(w * k / 2)) * 2, int(round(h * k / 2)) * 2


def ensure_proxy(src, out, fps: float | None = None, timeout: int = 1800) -> dict:
    """Build (or reuse) the proxy of `src` at `out`. Returns {w, h, duration, fps, reused, elapsed_s}."""
    import time
    src, out = Path(src), Path(out)
    if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime and out.stat().st_size > 0:
        info = media.probe_summary(out)
        return {"w": info.get("w"), "h": info.get("h"), "duration": info["duration"], "fps": info.get("fps"), "reused": True, "elapsed_s": 0.0}
    s = media.probe_summary(src)
    if not s.get("has_video"):
        raise proc.MediaRejected("El clip no tiene video: no hay vista previa.")
    w, h = _size(int(s["w"]), int(s["h"]))
    rate = fps or s.get("fps") or 30
    fd, name = tempfile.mkstemp(prefix=".proxy-", suffix=".mp4", dir=out.parent)
    os.close(fd)
    tmp = Path(name)
    t0 = time.monotonic()
    post = ["-map", "0:v:0", "-map", "0:a:0?", "-vf", f"scale={w}:{h}:flags=bilinear,format=yuv420p", "-r", f"{float(rate):g}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(CRF), "-g", str(GOP), "-keyint_min", str(GOP), "-sc_threshold", "0",
            "-bf", "0", "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-movflags", "+faststart", os.fspath(tmp)]
    try:
        r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [src], post, timeout=timeout)
        if r.returncode != 0 or not tmp.is_file():
            raise proc.ToolError("No se pudo preparar la vista previa del clip.")
        os.replace(tmp, out)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"w": w, "h": h, "duration": s["duration"], "fps": float(rate), "reused": False, "elapsed_s": round(time.monotonic() - t0, 2)}
