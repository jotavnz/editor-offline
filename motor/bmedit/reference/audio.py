"""Audio facts of the reference: loudness (ffmpeg ebur128), hit/SFX timing (librosa onsets), music-bed presence,
tempo. The reference audio is analysed as a mono 22.05 kHz WAV that WE extract; librosa never opens the original
file and never touches the network (pooch is never called)."""
from __future__ import annotations

import re

import numpy as np

from .. import proc

SR = 22050
HOP = 128
HIT_WINDOW_S = 0.08          # an onset within this distance of a cut counts as "on the cut"


def loudness(path, info: dict) -> dict:
    """Integrated LUFS, loudness range and true peak of the analysed span (EBU R128, ffmpeg ebur128)."""
    if not info.get("has_audio"):
        return {}
    r = proc.run_ffmpeg(["-nostats", "-loglevel", "info", "-t", f"{info['analyzed_duration']:.3f}"], [path],
                        ["-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else ""
    out = {}
    for key, pat in (("lufs", r"I:\s+(-?[\d.]+|-inf)\s+LUFS"), ("lra", r"LRA:\s+(-?[\d.]+)\s+LU"), ("true_peak", r"Peak:\s+(-?[\d.]+|-inf)\s+dBFS")):
        m = re.search(pat, tail)
        if m and m.group(1) != "-inf":
            out[key] = float(m.group(1))
    return out


def _rms_db(y, frame=2048, hop=512):
    import librosa
    rms = librosa.feature.rms(y=y, frame_length=frame, hop_length=hop, center=True)[0]
    return 20 * np.log10(np.maximum(rms, 1e-7))


def analyze_audio(wav_path, cuts: list[float]) -> dict:
    import librosa
    import soundfile as sf
    y, sr = sf.read(str(wav_path), dtype="float32", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        sr = SR
    dur = len(y) / sr
    out = {"duration": round(dur, 3)}
    if dur < 0.5 or float(np.max(np.abs(y))) < 1e-4:
        out.update(silent=True, onsets=[], music_present=False)
        return out
    db = _rms_db(y)
    p10, p50, p95 = (float(np.percentile(db, q)) for q in (10, 50, 95))
    active = float((db > -50.0).mean())
    out.update(rms_db_p10=round(p10, 1), rms_db_p50=round(p50, 1), rms_db_p95=round(p95, 1), active_ratio=round(active, 3))

    # --- hits (onsets)
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, n_fft=1024, aggregate=np.median)
    top = float(np.percentile(env, 99.5)) or 1.0
    envn = env / top
    frames_ = librosa.onset.onset_detect(onset_envelope=envn, sr=sr, hop_length=HOP, units="frames", backtrack=False,
                                         delta=0.12, wait=int(0.07 * sr / HOP), pre_max=3, post_max=3, pre_avg=40, post_avg=40)
    frames_bt = frames_   # no backtrack: it moved clean attacks ~20 ms early
    times = [round(float(t), 3) for t in librosa.frames_to_time(frames_bt, sr=sr, hop_length=HOP)]
    strengths = [round(float(envn[f]), 2) for f in frames_]
    out["onsets"] = times
    out["onset_strengths"] = strengths
    out["n_onsets"] = len(times)

    pairs = []
    for t in times:
        if cuts:
            d = min(cuts, key=lambda c: abs(c - t))
            pairs.append((t, d, t - d))
    near = [(t, c, off) for t, c, off in pairs if abs(off) <= HIT_WINDOW_S]
    out["onsets_on_cut_ratio"] = round(len(near) / len(times), 3) if times else None
    covered = {c for _, c, _ in near}
    out["cuts_with_hit_ratio"] = round(len(covered) / len(cuts), 3) if cuts else None
    out["median_offset_to_cut_s"] = round(float(np.median([off for _, _, off in near])), 3) if near else None
    out["hits_per_min"] = round(len(times) * 60.0 / dur, 1)
    # crude sound descriptors of the hits (centroid / length) to suggest a category; never claims a specific sound
    if times:
        cents, lens = [], []
        for t in times[:40]:
            seg = y[int(t * sr): int((t + 0.4) * sr)]
            if len(seg) < 512:
                continue
            cents.append(float(librosa.feature.spectral_centroid(y=seg, sr=sr).mean()))
            e = np.abs(seg)
            thr = e.max() * 0.1
            idx = np.nonzero(e > thr)[0]
            lens.append(float(idx[-1]) / sr if len(idx) else 0.0)
        if cents:
            out["hit_centroid_hz_median"] = round(float(np.median(cents)))
            out["hit_length_s_median"] = round(float(np.median(lens)), 3)

    # --- music bed: sustained energy that never drops to room tone between hits / speech
    out["music_present"] = bool(active >= 0.95 and p10 > -38.0)
    out["music_confidence"] = "medium" if (active >= 0.98 and p10 > -30.0) else ("low" if out["music_present"] else "low")
    out["bed_level_db"] = round(p10, 1) if out["music_present"] else None
    if out["music_present"]:
        tempo = librosa.feature.tempo(onset_envelope=envn, sr=sr, hop_length=HOP, start_bpm=110, max_tempo=200)
        out["tempo_bpm"] = round(float(np.atleast_1d(tempo)[0]), 1)
    return out
