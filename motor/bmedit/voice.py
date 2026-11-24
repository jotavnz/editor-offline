"""Level-1 audio correction, only when measured (ADR-014): voice cleanup (DeepFilterNet by default, afftdn as
fallback), mains hum, rumble, level matching between takes, de-esser. Same record format as quality.py.

Measurements (numpy on a 48 kHz mono WAV): noise floor (median level of the pauses), voice level, SNR, hum peak
at 50/60 Hz over the median of the quiet frames, energy below 80 Hz, sibilance ratio (5-9 kHz).
Nothing here puts text from files into the graph: only numbers (S-02)."""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

from . import proc
from .render import fnum

SR = 48000
A = {
    "noise_floor_db": -50.0,    # pauses louder than this -> voice cleanup (R2 proposal)
    "hum_ratio_db": 15.0,       # hum peak over the median spectrum of the quiet frames
    "hum_min_db": -75.0,        # and loud enough to matter (dBFS, sine amplitude)
    "rumble_db": -10.0,         # energy 20-80 Hz relative to 80-1000 Hz
    "sibilance": 0.35,          # share of 100-9000 Hz energy that sits in 5-9 kHz
    "level_spread_db": 3.0,     # spread of the per-take voice level that triggers matching
    "level_cap_db": 6.0,
}


def load_wav(path):
    import wave
    import numpy as np
    with wave.open(str(path), "rb") as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw != 2:
        raise ValueError("se esperaba WAV de 16 bits")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def extract_48k(src, dst) -> None:
    import os
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [src],
                        ["-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", os.path.abspath(os.fspath(dst))])
    if r.returncode != 0:
        raise RuntimeError("No se pudo extraer el audio a 48 kHz: " + r.stderr[-300:])


def frame_db(x, sr=SR, ms=20):
    import numpy as np
    n = sr * ms // 1000
    k = len(x) // n
    if k == 0:
        return np.full(1, -120.0)
    f = x[:k * n].reshape(k, n)
    rms = np.sqrt((f ** 2).mean(axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-6))


def _band(freqs, P, lo, hi):
    m = (freqs >= lo) & (freqs < hi)
    return float(P[m].sum())


def _spectrum(x, sr=SR):
    import numpy as np
    n = len(x)
    w = np.hanning(n).astype(np.float32)
    X = np.fft.rfft(x * w)
    P = (np.abs(X) ** 2) / (w.sum() ** 2 / 4.0)       # sine of amplitude A -> power A^2 at its bin
    return np.fft.rfftfreq(n, 1.0 / sr), P


def analyze_audio(x, sr=SR) -> dict:
    """Measurements of the voice track. All dB values are relative to digital full scale."""
    import numpy as np
    if len(x) < sr // 2:
        return {}
    db = frame_db(x, sr)
    voice = float(np.percentile(db, 90))
    pauses = db[db < voice - 25]
    noise = float(np.median(pauses)) if len(pauses) >= 5 else float(np.percentile(db, 5))
    m = {"voice_db": round(voice, 1), "noise_floor_db": round(noise, 1), "snr_db": round(voice - noise, 1)}
    # hum: spectrum of the quietest 30 % of 100 ms frames (an exact number of cycles of 50 and 60 Hz, so the
    # concatenated frames stay phase-coherent and the mains line does not smear)
    n = sr // 10
    db100 = frame_db(x, sr, 100)
    k = len(db100)
    frames = x[:k * n].reshape(k, n)
    quiet = frames[db100 <= np.percentile(db100, 30)].reshape(-1)[:sr * 8]
    hum = {"hz": None, "ratio_db": None, "level_db": None}
    if len(quiet) >= sr:
        f, P = _spectrum(quiet, sr)
        base_band = (f >= 20) & (f <= 400)
        best = None
        for f0 in (50.0, 60.0):
            pk = _band(f, P, f0 - 1.0, f0 + 1.0)
            mask = base_band & (np.abs(f - f0) > 3) & (np.abs(f - 2 * f0) > 3)
            med = float(np.median(P[mask])) + 1e-18
            ratio = 10 * math.log10(max(pk, 1e-18) / med)
            level = 10 * math.log10(max(pk, 1e-18))
            if best is None or level > best[2]:     # the mains frequency is the one with the stronger line
                best = (f0, ratio, level)
        hum = {"hz": best[0], "ratio_db": round(best[1], 1), "level_db": round(best[2], 1)}
    m["hum"] = hum
    # rumble and sibilance on the whole signal (up to 30 s)
    seg = x[:sr * 30]
    f, P = _spectrum(seg, sr)
    hz = hum["hz"] or 60.0
    notch = (np.abs(f - hz) < 3) | (np.abs(f - 2 * hz) < 3)
    low = float(P[(f >= 20) & (f < 80) & ~notch].sum()) + 1e-18
    mid = float(P[(f >= 80) & (f < 1000)].sum()) + 1e-18
    m["rumble_db"] = round(10 * math.log10(low / mid), 1)
    sib = float(P[(f >= 5000) & (f < 9000)].sum())
    allv = float(P[(f >= 100) & (f < 9000)].sum()) + 1e-18
    m["sibilance"] = round(sib / allv, 3)
    return m


def take_levels(x, keep, sr=SR) -> list:
    """Voiced level (dB RMS of the frames above voice-25 dB) of each kept span; None where there is no voice."""
    import numpy as np
    db_all = frame_db(x, sr)
    voice = float(np.percentile(db_all, 90))
    out = []
    n = sr * 20 // 1000
    for s, e in keep:
        seg = x[int(s * sr):int(e * sr)]
        k = len(seg) // n
        if k < 3:
            out.append(None)
            continue
        f = seg[:k * n].reshape(k, n)
        d = 20 * np.log10(np.maximum(np.sqrt((f ** 2).mean(axis=1)), 1e-6))
        v = d[d > voice - 25]
        out.append(round(10 * math.log10(float((10 ** (v / 10)).mean())), 1) if len(v) else None)
    return out


def level_gains(levels, cap=A["level_cap_db"], spread=A["level_spread_db"]):
    """Per-take gain (dB) towards the median level; all zeros if the spread is small. Returns (gains, spread_db)."""
    vals = [l for l in levels if l is not None]
    if len(vals) < 2:
        return [0.0] * len(levels), 0.0
    sp = max(vals) - min(vals)
    if sp <= spread:
        return [0.0] * len(levels), round(sp, 1)
    med = sorted(vals)[len(vals) // 2]
    return [round(max(-cap, min(cap, med - l)), 1) if l is not None else 0.0 for l in levels], round(sp, 1)


def _item(cid, label, enabled, applied, reason, before, params=None, filt=None):
    return {"id": cid, "label": label, "enabled": enabled, "applied": bool(applied and enabled), "reason": reason,
            "before": before, "params": params or {}, "filter": filt if (applied and enabled) else None, "after": None}


def plan_audio(m: dict, acfg: dict, off=frozenset(), *, keep=None, takes=None, deepfilter_ok=False) -> dict:
    """Decisions from the measurements. Returns {"items": [...], "audio_pre": str|None, "seg_gain_db": [...]|None,
    "use_deepfilter": bool}."""
    if not m:
        return {"items": [], "audio_pre": None, "seg_gain_db": None, "use_deepfilter": False}
    items, pre = [], []

    def on(cid, key=None):
        return bool(acfg.get(key or cid, True)) and cid not in off

    noisy = m["noise_floor_db"] > A["noise_floor_db"]
    en = on("voice_denoise", "denoise")
    use_dfn = noisy and en and deepfilter_ok
    method = "DeepFilterNet" if deepfilter_ok else "afftdn"
    afftdn = None
    if noisy and en and not deepfilter_ok:
        nf = max(-80.0, min(-20.0, m["noise_floor_db"]))
        afftdn = f"afftdn=nr=12:nf={fnum(nf)}:tn=1"
    items.append(_item("voice_denoise", f"Limpieza de voz ({method})", en, noisy,
                       f"ruido de fondo {m['noise_floor_db']:.0f} dBFS en las pausas (umbral {A['noise_floor_db']:.0f})" if noisy
                       else "pausas limpias", {"noise_floor_db": m["noise_floor_db"], "snr_db": m["snr_db"]},
                       {"method": method}, afftdn or "deepfilter"))
    # rumble / high-pass
    rb = m["rumble_db"] > A["rumble_db"]
    hp = float(acfg.get("highpass_hz", 80))
    en = on("highpass", "highpass_hz") and hp > 0
    items.append(_item("highpass", "Quitar graves (golpes, aire acondicionado)", en, rb,
                       f"energia grave {m['rumble_db']:.0f} dB frente a la voz" if rb else "sin ruido grave",
                       {"rumble_db": m["rumble_db"]}, {"hz": hp}, f"highpass=f={fnum(hp)}"))
    # hum
    hum = m["hum"]
    has = hum["ratio_db"] is not None and hum["ratio_db"] >= A["hum_ratio_db"] and hum["level_db"] is not None and hum["level_db"] > A["hum_min_db"]
    f0 = float(hum["hz"] or acfg.get("dehum_hz", 60))
    en = on("dehum", "dehum_hz") and bool(acfg.get("dehum_hz", 60))
    notch = ",".join(f"bandreject=f={fnum(f0 * k)}:width_type=h:w=3" for k in (1, 2, 3))
    items.append(_item("dehum", "Quitar zumbido electrico", en, has,
                       f"zumbido de {f0:.0f} Hz: {hum['ratio_db']:.0f} dB sobre el resto" if has else "sin zumbido",
                       {"hz": hum["hz"], "ratio_db": hum["ratio_db"], "level_db": hum["level_db"]}, {"hz": f0}, notch))
    # de-esser
    sb = m["sibilance"] > A["sibilance"]
    en = on("deesser")
    items.append(_item("deesser", "De-esser (eses fuertes)", en, sb,
                       f"sibilancia {m['sibilance']:.0%} de la energia (umbral {A['sibilance']:.0%})" if sb else "sibilancia normal",
                       {"sibilance": m["sibilance"]}, {"i": 0.3}, "deesser=i=0.3"))
    # level matching between takes
    gains, spread = (None, 0.0)
    if takes is not None and keep:
        gains, spread = level_gains(takes)
    mt = gains is not None and any(abs(g) > 0.05 for g in gains)
    en = on("level_match", "match_takes")
    items.append(_item("level_match", "Igualar volumen entre tomas", en, mt,
                       f"las tomas varian {spread:.1f} dB (umbral {A['level_spread_db']})" if mt else "volumen parejo entre tomas",
                       {"spread_db": spread, "takes_db": takes}, {"gains_db": gains}, None))
    order = ("highpass", "dehum", "voice_denoise", "deesser")
    for cid in order:
        it = next(i for i in items if i["id"] == cid)
        if it["applied"] and it["filter"] and it["filter"] != "deepfilter":
            pre.append(it["filter"])
    seg = gains if (mt and en) else None
    return {"items": items, "audio_pre": ",".join(pre) or None, "seg_gain_db": seg,
            "use_deepfilter": bool(use_dfn and items[0]["applied"])}


def deepfilter_clean(wav_in, work) -> Path | None:
    """Run DeepFilterNet on a 48 kHz mono WAV. Returns the cleaned WAV path or None (unavailable / failed)."""
    out = Path(work) / "voice_dfn"
    out.mkdir(exist_ok=True)
    t = time.perf_counter()
    r = proc.run_deepfilter(wav_in, out)
    if r is None or r.returncode != 0:
        return None
    f = out / Path(wav_in).name
    if not f.is_file():
        cands = sorted(out.glob("*.wav"))
        f = cands[0] if cands else None
    return f


def attach_after(items, after: dict) -> None:
    keys = {"voice_denoise": ("noise_floor_db", "snr_db"), "highpass": ("rumble_db",), "dehum": ("hum",),
            "deesser": ("sibilance",)}
    for it in items:
        ks = keys.get(it["id"])
        if it["applied"] and ks and after:
            it["after"] = {k: after.get(k) for k in ks}
            if it["id"] == "dehum" and after.get("hum"):
                it["after"] = {"hz": after["hum"]["hz"], "ratio_db": after["hum"]["ratio_db"], "level_db": after["hum"]["level_db"]}
