"""Level-1 correction, only when a problem is MEASURED (ADR-014).

Video: signalstats (luma/chroma statistics on sampled frames), a noise estimate (Immerkaer, native-resolution centre
crop), a softness estimate and a camera-shake estimate (phase correlation between consecutive frames). Each
correction has a threshold; below it nothing is done (P7: a clean clip gets no corrections). Corrections are
constant per clip (no per-frame flicker), gentle (caps from the style), and each one can be switched off per clip
(`off` = set of ids) and is recorded with its measurement before and after.

Audio lives in voice.py (same record format). Everything here becomes numbers in the filtergraph (S-02): no text
from files or JSON reaches ffmpeg; the LUT is copied to work/look.cube."""
from __future__ import annotations

import math
import re
from pathlib import Path

from . import library, proc
from .render import fnum

VIDEO_IDS = ("exposure", "white_balance", "denoise", "sharpen", "stabilize", "lut")

# thresholds (8-bit units unless noted). Overridable under style quality.<id>.* where the schema allows it.
T = {
    "dark_y": 90.0, "bright_y": 165.0, "target_y": 118.0, "low_contrast_range": 45.0,
    "cast": 7.0,                 # distance of mean (U,V) from neutral 128
    "noise_sigma": 2.5,          # Immerkaer sigma on a native-resolution crop
    "soft": 6.0,                 # p95 of the gradient (levels/px at 360 px width) below this: no real edges = soft
    "jitter_pct": 0.5,           # RMS camera shake as % of frame width
}
SAMPLE_FRAMES = 12


# ---------------------------------------------------------------- measurement
def _signalstats(src, dur, vf_pre="", cwd=None) -> dict:
    n = SAMPLE_FRAMES
    rate = max(0.05, n / max(dur, 0.5))
    vf = (vf_pre + "," if vf_pre else "") + f"fps={rate:.4f},scale=320:-2,signalstats,metadata=mode=print:file=-"
    r = proc.run_ffmpeg(["-loglevel", "error"], [src], ["-an", "-vf", vf, "-frames:v", str(n), "-f", "null", "-"], cwd=cwd)
    vals = {}
    for k, v in re.findall(r"lavfi\.signalstats\.(YLOW|YAVG|YHIGH|UAVG|VAVG|YMIN|YMAX)=([0-9.eE+-]+)", r.stdout):
        vals.setdefault(k, []).append(float(v))
    if not vals.get("YAVG"):
        return {}
    med = lambda xs: sorted(xs)[len(xs) // 2]
    return {k.lower(): round(med(v), 2) for k, v in vals.items()}


def _gray_frames(src, w, h, vf, n, dur, cwd=None, consecutive=False, start=0.0):
    import numpy as np
    if consecutive:
        sel = f"trim=start={fnum(start)}:duration={fnum(n / 30.0)},setpts=PTS-STARTPTS"
        chain = vf + "," + sel  # corrections first (the stabiliser reads absolute frame numbers), then the window
        post = ["-an", "-vf", chain + ",format=gray", "-frames:v", str(n), "-f", "rawvideo", "-"]
    else:
        rate = max(0.05, n / max(dur, 0.5))
        post = ["-an", "-vf", f"{vf},fps={rate:.4f},format=gray", "-frames:v", str(n), "-f", "rawvideo", "-"]
    r = proc.run_ffmpeg(["-loglevel", "error"], [src], post, cwd=cwd, binary_stdout=True)
    a = np.frombuffer(r.stdout, dtype=np.uint8)
    k = a.size // (w * h)
    return a[:k * w * h].reshape(k, h, w).astype(np.float32) if k else np.zeros((0, h, w), np.float32)


def noise_sigma(g) -> float:
    """Immerkaer fast noise estimate on a 2-D gray array (flat zones dominate the estimate)."""
    import numpy as np
    k = ((1, -2, 1), (-2, 4, -2), (1, -2, 1))
    H, W = g.shape
    if H < 8 or W < 8:
        return 0.0
    c = sum(k[i][j] * g[i:H - 2 + i, j:W - 2 + j] for i in range(3) for j in range(3))
    return float(math.sqrt(math.pi / 2) / 6 * np.abs(c).mean())


def sharpness(g) -> float:
    """95th percentile of the gradient magnitude: how strong the real edges are (a mean of the Laplacian only
    measures the 8-bit/codec noise floor on smooth footage)."""
    import numpy as np
    dx = (g[1:-1, 2:] - g[1:-1, :-2]) / 2.0
    dy = (g[2:, 1:-1] - g[:-2, 1:-1]) / 2.0
    return float(np.percentile(np.hypot(dx, dy), 95))


def _shift(a, b):
    """Sub-pixel translation between two gray frames by phase correlation (numpy only)."""
    import numpy as np
    H, W = a.shape
    win = np.outer(np.hanning(H), np.hanning(W)).astype(np.float32)
    A, B = np.fft.rfft2((a - a.mean()) * win), np.fft.rfft2((b - b.mean()) * win)
    R = A * np.conj(B)
    R /= np.abs(R) + 1e-6
    fy = np.fft.fftfreq(H)[:, None]
    fx = np.fft.rfftfreq(W)[None, :]
    R *= np.exp(-(fx ** 2 + fy ** 2) / (2 * 0.08 ** 2))  # low-pass: sensor noise lives in the high frequencies
    r = np.fft.irfft2(R, s=(H, W))
    iy, ix = np.unravel_index(int(np.argmax(r)), r.shape)

    def refine(m, i, n):
        l, c, rr = m[(i - 1) % n], m[i], m[(i + 1) % n]
        den = l - 2 * c + rr
        return (0.5 * (l - rr) / den) if abs(den) > 1e-9 else 0.0
    dx = ix + refine(r[iy, :], ix, W)
    dy = iy + refine(r[:, ix], iy, H)
    if dx > W / 2:
        dx -= W
    if dy > H / 2:
        dy -= H
    return float(dx), float(dy)


def jitter_pct(frames) -> float:
    """RMS of the high-frequency part of the camera trajectory as a percentage of the frame width."""
    import numpy as np
    if len(frames) < 12:
        return 0.0
    xs = [0.0]
    ys = [0.0]
    for i in range(1, len(frames)):
        dx, dy = _shift(frames[i], frames[i - 1])
        xs.append(xs[-1] + dx)
        ys.append(ys[-1] + dy)

    def hp(v):
        v = np.asarray(v)
        k = 9
        ma = np.convolve(np.pad(v, (k // 2, k // 2), mode="edge"), np.ones(k) / k, mode="valid")
        return v - ma
    W = frames.shape[2]
    return float(math.sqrt(np.mean(hp(xs) ** 2 + hp(ys) ** 2)) / W * 100)


def measure_video(src, info, vf_pre="", cwd=None, with_jitter=True) -> dict:
    """Stats of the clip as seen through `vf_pre` (empty = the original). Returns {} when there is no video."""
    if not info.get("w"):
        return {}
    dur, w, h = float(info["duration"]), int(info["w"]), int(info["h"])
    pre = vf_pre
    m = _signalstats(src, dur, pre, cwd)
    if not m:
        return {}
    cw, ch = min(w, 480), min(h, 480)
    crop = f"crop={cw}:{ch}"
    g = _gray_frames(src, cw, ch, (pre + "," if pre else "") + crop, 8, dur, cwd)
    m["noise_sigma"] = round(sum(noise_sigma(x) for x in g) / len(g), 2) if len(g) else 0.0
    sw = 360
    sh = int(round(h * sw / w / 2)) * 2
    g2 = _gray_frames(src, sw, sh, (pre + "," if pre else "") + f"scale={sw}:{sh}", 4, dur, cwd)
    m["sharpness"] = round(sum(sharpness(x) for x in g2) / len(g2), 2) if len(g2) else None
    if with_jitter and dur >= 1.0 and m["noise_sigma"] <= 3 * T["noise_sigma"]:  # very noisy frames: the shake estimate is unreliable
        jw = 180
        jh = int(round(h * jw / w / 2)) * 2
        start = max(0.0, min(dur - 3.0, dur / 2 - 1.5))
        fr = _gray_frames(src, jw, jh, (pre + "," if pre else "") + f"scale={jw}:{jh},gblur=sigma=1.2", 90, dur, cwd, consecutive=True, start=start)
        m["jitter_pct"] = round(jitter_pct(fr), 3)
    return m


# ---------------------------------------------------------------- decisions
def _rgb_means(y, u, v):
    """Mean RGB (full range, BT.601) from mean limited-range Y, U, V."""
    yy = 1.164 * (y - 16.0)
    uu, vv = u - 128.0, v - 128.0
    return yy + 1.596 * vv, yy - 0.392 * uu - 0.813 * vv, yy + 2.017 * uu


def _item(cid, label, enabled, applied, reason, before, params=None, filt=None):
    return {"id": cid, "label": label, "enabled": enabled, "applied": bool(applied and enabled), "reason": reason,
            "before": before, "params": params or {}, "filter": filt if (applied and enabled) else None, "after": None}


def plan_video(m: dict, qcfg: dict, off=frozenset(), *, lut_file=None, stab_available=True) -> list:
    """Corrections for a clip from its measurements. Never raises on missing data: no data = no correction."""
    items = []
    if not m:
        return items
    exp = qcfg.get("exposure", {})
    wb = qcfg.get("white_balance", {})
    dn = qcfg.get("denoise", {})
    sh = qcfg.get("sharpen", {})
    st = qcfg.get("stabilize", {})

    def on(cfg, cid):
        return bool(cfg.get("enabled", False)) and cid not in off

    # exposure / contrast (eq: gamma + contrast, constant per clip)
    y = m.get("yavg")
    rng = (m.get("yhigh", 0) - m.get("ylow", 0)) if m.get("yhigh") is not None else None
    en = on(exp, "exposure")
    gamma, contrast, reasons = 1.0, 1.0, []
    if y is not None:
        cap = 2 ** float(exp.get("max_ev", 0.5))
        if y < T["dark_y"] or y > T["bright_y"]:
            n = max(0.02, min(0.98, (y - 16) / 219))
            tn = (T["target_y"] - 16) / 219
            gamma = max(1 / cap, min(cap, math.log(n) / math.log(tn)))
            reasons.append(f"{'subexpuesto' if y < T['dark_y'] else 'sobreexpuesto'}: luma media {y:.0f} (normal {T['dark_y']:.0f}-{T['bright_y']:.0f})")
        if rng is not None and rng < T["low_contrast_range"]:
            contrast = 1.0 + min(0.25, (T["low_contrast_range"] - rng) / 100)
            reasons.append(f"poco contraste: rango {rng:.0f}")
    trig = bool(reasons)
    why = "; ".join(reasons) or "exposicion y contraste dentro de lo normal"
    params = {"gamma": round(gamma, 3), "contrast": round(contrast, 3)}
    items.append(_item("exposure", "Exposicion y contraste", en, trig, why, {"yavg": y, "range": rng}, params,
                       f"eq=gamma={fnum(gamma)}:contrast={fnum(contrast)}" if trig else None))

    # white balance (gray-world gains from the mean U/V, limited by max_strength)
    u, v = m.get("uavg"), m.get("vavg")
    en = on(wb, "white_balance")
    cast = math.hypot(u - 128, v - 128) if u is not None else 0.0
    trig = cast > T["cast"]
    params, filt = {}, None
    if trig:
        r, g, b = _rgb_means(y, u, v)
        gray = (r + g + b) / 3.0
        strength = max(0.0, min(1.0, float(wb.get("max_strength", 0.5))))
        gains = [max(0.75, min(1.33, (gray / max(c, 1.0)) ** strength)) for c in (r, g, b)]
        params = {"gain_r": round(gains[0], 3), "gain_g": round(gains[1], 3), "gain_b": round(gains[2], 3), "strength": strength}
        filt = f"colorchannelmixer=rr={fnum(gains[0])}:gg={fnum(gains[1])}:bb={fnum(gains[2])}"
    items.append(_item("white_balance", "Balance de blancos", en, trig,
                       f"dominante de color: distancia {cast:.1f} del neutro (umbral {T['cast']})" if trig else "sin dominante de color",
                       {"u": u, "v": v, "cast": round(cast, 2)}, params, filt))

    # denoise (hqdn3d, strength from the measured sigma, capped)
    sg = m.get("noise_sigma")
    en = on(dn, "denoise")
    thr = dn.get("threshold", "measured")
    limit = T["noise_sigma"] if thr == "measured" else float(thr)
    trig = sg is not None and sg > limit
    params, filt = {}, None
    if trig:
        ls = max(2.0, min(6.0, 0.9 * sg))
        params = {"luma_spatial": round(ls, 2), "chroma_spatial": round(0.75 * ls, 2), "luma_temporal": round(1.5 * ls, 2)}
        filt = f"hqdn3d={fnum(ls)}:{fnum(0.75 * ls)}:{fnum(1.5 * ls)}:{fnum(1.1 * ls)}"
    items.append(_item("denoise", "Reduccion de ruido de imagen", en, trig,
                       f"ruido medido {sg:.1f} (umbral {limit})" if trig else "imagen limpia", {"noise_sigma": sg}, params, filt))

    # sharpen: only if measurably soft AND not noisy (sharpening noise makes it worse)
    sp = m.get("sharpness")
    en = on(sh, "sharpen")
    trig = sp is not None and sp < T["soft"] and not (sg is not None and sg > T["noise_sigma"])
    strength = min(float(sh.get("max", 0.3)), 0.3)
    items.append(_item("sharpen", "Nitidez suave", en, trig,
                       f"imagen blanda: bordes de {sp:.1f} niveles/px (umbral {T['soft']})" if trig else "nitidez suficiente",
                       {"sharpness": sp}, {"strength": strength}, f"cas=strength={fnum(strength)}" if trig else None))

    # stabiliser (two passes; off by default in styles that keep hand movement)
    jp = m.get("jitter_pct")
    en = on(st, "stabilize") and stab_available
    trig = jp is not None and jp > T["jitter_pct"]
    items.append(_item("stabilize", "Estabilizacion", en, trig,
                       f"temblor de camara {jp:.2f}% del ancho (umbral {T['jitter_pct']}%)" if trig else "camara estable",
                       {"jitter_pct": jp}, {"smoothing": 12},
                       "vidstabtransform=input=transforms.trf:smoothing=12" if trig else None))

    # style LUT (look of the brand): applied when the style names one
    items.append(_item("lut", "Look de marca (LUT)", lut_file is not None and "lut" not in off, lut_file is not None,
                       "el estilo pide un LUT" if lut_file else "el estilo no usa LUT", {}, {},
                       "lut3d=file=look.cube:interp=tetrahedral" if lut_file else None))
    return items


def assemble_video_fx(items) -> dict:
    """Filter strings in a fixed, safe order: stabiliser, denoise, exposure, colour, LUT (pre), sharpen (post)."""
    by = {i["id"]: i for i in items if i["applied"]}
    order = ("stabilize", "denoise", "exposure", "white_balance", "lut")
    pre = ",".join(by[k]["filter"] for k in order if k in by)
    return {"video_pre": pre or None, "video_post": by["sharpen"]["filter"] if "sharpen" in by else None}


def resolve_lut(style_lut):
    """-> (Path to the .cube inside the library storage, catalog item) or (None, None). Hash-checked."""
    if not style_lut:
        return None, None
    cat = library.luts()
    key = re.sub(r"\.cube$", "", style_lut)
    item = cat.get(key)
    if not item:
        return None, None
    f = cat.file_for(item)
    if not f or f.stat().st_size > 40_000_000:
        return None, None
    return f, item


def vf_chain(fx: dict) -> str:
    return ",".join(x for x in (fx.get("video_pre"), fx.get("video_post")) if x)


def stab_available() -> bool:
    r = proc.run_ffmpeg(["-hide_banner"], [], ["-filters"])
    return "vidstabtransform" in r.stdout and "vidstabdetect" in r.stdout


def detect_stabilizer(src, work) -> bool:
    """First pass of the stabiliser: writes work/transforms.trf (binary, read only by ffmpeg)."""
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [src],
                        ["-an", "-vf", "vidstabdetect=shakiness=5:accuracy=9:result=transforms.trf", "-f", "null", "-"],
                        cwd=str(work))
    return r.returncode == 0 and (Path(work) / "transforms.trf").is_file()


def analyze_and_plan(src, work, info, qcfg, off=frozenset()) -> dict:
    """Measure the clip and decide. Runs the stabiliser's first pass only when it will be applied."""
    m = measure_video(src, info)
    lut_file, lut_item = resolve_lut(qcfg.get("lut"))
    sa = bool(qcfg.get("stabilize", {}).get("enabled")) and stab_available()
    items = plan_video(m, qcfg, off, lut_file=lut_file, stab_available=sa)
    stage = {}
    for it in items:
        if it["id"] == "stabilize" and it["applied"]:
            if not detect_stabilizer(src, work):
                it["applied"], it["filter"], it["reason"] = False, None, "no se pudo analizar el movimiento; se omite"
        if it["id"] == "lut" and it["applied"]:
            stage["look.cube"] = str(lut_file)
            it["params"] = {"lut": lut_item["id"], "license": lut_item.get("license")}
    fx = assemble_video_fx(items)
    if stage:
        fx["stage"] = stage
    return {"measured": m, "items": items, "fx": fx}


def measure_after(src, info, work, fx) -> dict:
    """The same measurements through the correction chain (no cuts, no captions)."""
    chain = vf_chain(fx)
    if not chain:
        return {}
    return measure_video(src, info, vf_pre=chain, cwd=str(work))


def attach_after(items, before: dict, after: dict) -> None:
    keys = {"exposure": ("yavg", "ylow", "yhigh"), "white_balance": ("uavg", "vavg"), "denoise": ("noise_sigma",),
            "sharpen": ("sharpness",), "stabilize": ("jitter_pct",)}
    for it in items:
        if not it["applied"]:
            continue
        ks = keys.get(it["id"])
        if ks and after:
            it["after"] = {k: after.get(k) for k in ks}
            if it["id"] == "white_balance" and after.get("uavg") is not None:
                it["after"]["cast"] = round(math.hypot(after["uavg"] - 128, after["vavg"] - 128), 2)
            if it["id"] == "exposure" and after.get("yhigh") is not None:
                it["after"]["range"] = after["yhigh"] - after["ylow"]
