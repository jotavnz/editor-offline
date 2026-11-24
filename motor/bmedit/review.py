"""Minimal automatic review of the rendered draft (REQ-082 subset): loudness, true peak, duration, silences
longer than 0.25 s, caption safe zone. The full HTML report (contact sheet, before/after) is a later step."""
from __future__ import annotations

import re

from . import proc


def measure_output(path, silence_db: float = -32.0, silence_min: float = 0.25) -> dict:
    r = proc.run_ffmpeg(["-loglevel", "info"], [path],
                        ["-vn", "-af", f"silencedetect=noise={float(silence_db):.1f}dB:d={float(silence_min):.2f},ebur128=peak=true",
                         "-f", "null", "-"])
    err = r.stderr
    tail = err[err.rfind("Summary:"):] if "Summary:" in err else ""

    def num(rx):
        m = re.search(rx, tail)
        if not m:
            return None
        v = m.group(1)
        return None if v.endswith("inf") else float(v)

    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", err)]
    ends = re.findall(r"silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)", err)
    sil = [{"start": s, "duration": float(d)} for s, (_, d) in zip(starts, ends)]
    dur = proc.probe_media(path)["format"].get("duration")
    return {"duration": round(float(dur), 3),
            "lufs": num(r"Integrated loudness:\s+I:\s+(-?[0-9.]+|-?inf)\s+LUFS"),
            "true_peak": num(r"True peak:\s+Peak:\s+(-?[0-9.]+|-?inf)\s+dBFS"),
            "silences": sil}


def semaphore(m: dict, style: dict, fmt_cfg: dict, total_expected: float | None = None) -> list:
    """Traffic-light checks. status: ok | warn | fail."""
    checks = []
    target, tp = style["audio"]["lufs"], style["audio"]["true_peak"]
    lufs = m.get("lufs")
    if lufs is None:
        checks.append({"check": "loudness", "status": "warn", "detail": "sin audio medible"})
    else:
        ok = abs(lufs - target) <= 0.5
        checks.append({"check": "loudness", "status": "ok" if ok else "fail", "detail": f"{lufs:.1f} LUFS (objetivo {target} +-0.5)"})
    peak = m.get("true_peak")
    if peak is not None:
        checks.append({"check": "true_peak", "status": "ok" if peak <= tp + 0.05 else "fail", "detail": f"{peak:.1f} dBTP (tope {tp})"})
    limit = style.get("rules", {}).get("max_silence_spoken", 0.25)
    nsil = len(m.get("silences", []))
    checks.append({"check": "silences", "status": "ok" if nsil == 0 else "warn",
                   "detail": f"{nsil} silencio(s) de mas de {limit} s"})
    if total_expected is not None:
        diff = abs(m["duration"] - total_expected)
        checks.append({"check": "duration", "status": "ok" if diff <= 0.1 else "warn",
                       "detail": f"{m['duration']:.2f} s (esperado {total_expected:.2f} s)"})
    if fmt_cfg.get("subtitles", True):
        sz = style.get("safe_zone", {})
        y = fmt_cfg.get("subtitle_y", style["subtitles"]["y"])
        if sz and sz.get("enforce", "warn") == "warn" and y > 1 - sz.get("bottom", 0):
            checks.append({"check": "safe_zone", "status": "warn",
                           "detail": f"subtitulos a {y:.0%} de la altura, dentro de la zona inferior reservada ({1 - sz['bottom']:.0%}+); el estilo decide"})
        else:
            checks.append({"check": "safe_zone", "status": "ok", "detail": f"subtitulos a {y:.0%} de la altura"})
    return checks
