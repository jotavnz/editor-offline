"""Minimal automatic review of the rendered draft (REQ-082 subset): loudness, true peak, duration, silences
longer than 0.25 s, caption safe zone. The full HTML report (contact sheet, before/after) is a later step."""
from __future__ import annotations

import re

from . import proc


# Rendered length vs the sum of the kept spans. Every span is a whole number of frames (cuts.quantize_keep), so the
# video stream and the DECODED audio equal the plan to the millisecond (measured: 62.0333 s planned, 62.0333 s of
# frames, 62.0341 s of decoded audio: tests/test_cut_review.py). The MP4 container duration is longer by the AAC encoder's priming (1024 samples) and
# frame padding, 0.07-0.10 s in our runs, which no player plays; so the check uses the exact lengths and the container
# value is only reported. 0.05 s = 1.5 frames at 30 fps covers one frame of float rounding.
DURATION_TOLERANCE_S = 0.05


def measure_output(path, silence_db: float = -32.0, silence_min: float = 0.25, gain_db: float = 0.0) -> dict:
    """Loudness, true peak, duration and the pauses of the RENDERED draft. The pause rule is the style's (the same
    `silence_policy` the cut pass used): the draft is louder or quieter than the source by the loudness gain, so the
    silence threshold moves by that gain; otherwise the same pause would be measured differently in source and draft."""
    thr = max(-80.0, min(-5.0, float(silence_db) + float(gain_db)))
    r = proc.run_ffmpeg(["-loglevel", "info"], [path],
                        ["-vn", "-af", f"silencedetect=noise={thr:.1f}dB:d={float(silence_min):.3f},ebur128=peak=true",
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
    info = proc.probe_media(path)
    container = float(info["format"].get("duration") or 0)
    v = next((x for x in info.get("streams", []) if x.get("codec_type") == "video"), None)
    vdur = float(v["duration"]) if v and v.get("duration") not in (None, "N/A") else 0.0
    dur = vdur or container          # the video stream is frame-exact; the container adds the AAC delay
    return {"duration": round(float(dur), 3), "container_duration": round(container, 3), "video_duration": round(vdur, 3), "silence_rule": {"min": float(silence_min), "noise_db": round(thr, 1)},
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
    from . import cuts
    limit = cuts.silence_policy(style)["limit"]
    nsil = len([x for x in m.get("silences", []) if x["duration"] >= limit - 1e-6])
    checks.append({"check": "silences", "status": "ok" if nsil == 0 else "warn",
                   "detail": f"{nsil} silencio(s) de {limit:g} s o mas" if nsil else f"ningun silencio de {limit:g} s o mas"})
    if total_expected is not None:
        diff = abs(m["duration"] - total_expected)
        checks.append({"check": "duration", "status": "ok" if diff <= DURATION_TOLERANCE_S else "warn",
                       "detail": f"{m['duration']:.2f} s (esperado {total_expected:.2f} s, tolerancia {DURATION_TOLERANCE_S} s)"})
    if fmt_cfg.get("subtitles", True):
        sz = style.get("safe_zone", {})
        y = fmt_cfg.get("subtitle_y", style["subtitles"]["y"])
        if sz and sz.get("enforce", "warn") == "warn" and y > 1 - sz.get("bottom", 0):
            checks.append({"check": "safe_zone", "status": "warn",
                           "detail": f"subtitulos a {y:.0%} de la altura, dentro de la zona inferior reservada ({1 - sz['bottom']:.0%}+); el estilo decide"})
        else:
            checks.append({"check": "safe_zone", "status": "ok", "detail": f"subtitulos a {y:.0%} de la altura"})
    return checks
