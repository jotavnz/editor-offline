"""Colour-grade summary: palette (k-means), tone / saturation / cast statistics, and the closest LUT of the
shared library as a SUGGESTION (never applied). LUT files are parsed by our own strict .cube reader (S-10)
before any maths; nothing is sent to ffmpeg here."""
from __future__ import annotations

import colorsys
import re
from pathlib import Path

import cv2
import numpy as np

from .. import library
from . import frames

SAMPLE_WIDTH = 160
MAX_SAMPLE_FRAMES = 90
CUBE_MAX_BYTES = 30_000_000
CUBE_MAX_SIZE = 65
# assumed statistics of "ungraded" footage; LUT suggestions compare the reference against this baseline
BASELINE = {"warmth": 0.02, "saturation": 0.30, "contrast": 0.60, "brightness": 0.45}
SCALE = {"warmth": 0.10, "saturation": 0.15, "contrast": 0.15, "brightness": 0.10}
NEAR_ENOUGH = 2.0              # normalised distance (x1.5) above which no LUT is suggested


def _hex(rgb) -> str:
    r, g, b = (int(round(float(x))) for x in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def aspect_label(w: int, h: int) -> str:
    r = w / h
    for name, val in (("9:16", 9 / 16), ("1:1", 1.0), ("4:5", 4 / 5), ("16:9", 16 / 9), ("3:4", 3 / 4), ("4:3", 4 / 3), ("2:3", 2 / 3)):
        if abs(r - val) / val < 0.02:
            return name
    return f"{w}x{h}"


def analyze_grade(path, info: dict) -> dict:
    dur = info["analyzed_duration"]
    step_fps = min(2.0, MAX_SAMPLE_FRAMES / max(dur, 1.0))
    px = []
    n = 0
    for _, fr in frames.iter_frames(path, info, fps=step_fps, width=SAMPLE_WIDTH, chunk_s=20.0):
        rgb = fr[..., ::-1].reshape(-1, 3)
        px.append(rgb[:: max(1, rgb.shape[0] // 1500)])
        n += 1
    if not px:
        return {}
    P = np.concatenate(px).astype(np.float32)          # RGB 0-255
    lum = (0.2126 * P[:, 0] + 0.7152 * P[:, 1] + 0.0722 * P[:, 2]) / 255.0
    hsv = cv2.cvtColor(P.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2HSV).reshape(-1, 3).astype(np.float32)
    sat = hsv[:, 1] / 255.0
    val = hsv[:, 2] / 255.0
    lit = val > 0.10
    mean_rgb = P.mean(axis=0)
    order = np.argsort(lum)
    k15 = max(1, int(0.15 * len(order)))
    shadows, highs = P[order[:k15]].mean(axis=0), P[order[-k15:]].mean(axis=0)
    out = {
        "frames_sampled": n, "pixels_sampled": int(len(P)),
        "mean_rgb": [round(float(x), 1) for x in mean_rgb],
        "warmth": round(float((mean_rgb[0] - mean_rgb[2]) / 255.0), 3),
        "saturation": round(float(sat[lit].mean()) if lit.any() else 0.0, 3),
        "brightness": round(float(lum.mean()), 3),
        "contrast": round(float(np.percentile(lum, 95) - np.percentile(lum, 5)), 3),
        "black_level": round(float(np.percentile(lum, 1)), 3), "white_level": round(float(np.percentile(lum, 99)), 3),
        "shadow_tint_rb": round(float((shadows[0] - shadows[2]) / 255.0), 3),
        "highlight_tint_rb": round(float((highs[0] - highs[2]) / 255.0), 3),
    }
    from sklearn.cluster import KMeans
    k = int(min(5, max(2, len(np.unique(P.astype(np.uint8), axis=0)))))
    km = KMeans(n_clusters=k, n_init=3, random_state=0).fit(P)
    share = np.bincount(km.labels_, minlength=k) / len(P)
    pal = []
    for i in np.argsort(-share):
        c = km.cluster_centers_[i]
        h, s, v = colorsys.rgb_to_hsv(*(c / 255.0))
        pal.append({"hex": _hex(c), "share": round(float(share[i]), 3), "hue_deg": round(float(h) * 360.0, 1), "sat": round(float(s), 3), "val": round(float(v), 3)})
    out["palette"] = pal
    w = out["warmth"]
    out["cast"] = "warm" if w > 0.06 else "cool" if w < -0.06 else "neutral"
    out["saturation_label"] = "muted" if out["saturation"] < 0.18 else "vivid" if out["saturation"] > 0.5 else "natural"
    out["contrast_label"] = "flat" if out["contrast"] < 0.4 else "punchy" if out["contrast"] > 0.75 else "normal"
    return out


# ------------------------------------------------------------------ LUTs
_NUM = r"(-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)"
_CUBE_NUM = re.compile(rf"^\s*{_NUM}\s+{_NUM}\s+{_NUM}\s*$")


def parse_cube(path) -> np.ndarray:
    """Strict 3D .cube reader -> array (N,N,N,3) indexed [b][g][r]. Raises ValueError on anything unusual."""
    p = Path(path)
    if p.stat().st_size > CUBE_MAX_BYTES:
        raise ValueError("cube too big")
    size = None
    dmin, dmax = np.zeros(3), np.ones(3)
    rows = []
    with open(p, "r", encoding="utf-8", errors="strict") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            m = _CUBE_NUM.match(s)
            if m:
                rows.append((float(m.group(1)), float(m.group(2)), float(m.group(3))))
                if size is not None and len(rows) > size ** 3:
                    raise ValueError("cube has more data than its size")
                continue
            key = s.split(None, 1)[0].upper()
            if key == "LUT_3D_SIZE":
                size = int(s.split()[1])
                if not (2 <= size <= CUBE_MAX_SIZE):
                    raise ValueError("cube size out of range")
            elif key == "DOMAIN_MIN":
                dmin = np.array([float(x) for x in s.split()[1:4]])
            elif key == "DOMAIN_MAX":
                dmax = np.array([float(x) for x in s.split()[1:4]])
            elif key == "LUT_1D_SIZE":
                raise ValueError("1D cube not supported")
    if size is None or len(rows) != size ** 3:
        raise ValueError("cube data does not match its size")
    arr = np.array(rows, dtype=np.float32)
    arr = (arr - dmin) / np.maximum(dmax - dmin, 1e-6)
    return np.clip(arr, 0.0, 1.0).reshape(size, size, size, 3)


def apply_cube(cube: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    """Trilinear lookup. rgb (M,3) in 0-1 -> (M,3)."""
    n = cube.shape[0]
    x = np.clip(rgb, 0, 1) * (n - 1)
    i0 = np.floor(x).astype(int)
    i1 = np.minimum(i0 + 1, n - 1)
    f = x - i0
    out = np.zeros_like(x)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                ir = (i1 if dr else i0)[:, 0]
                ig = (i1 if dg else i0)[:, 1]
                ib = (i1 if db else i0)[:, 2]
                w = (f[:, 0] if dr else 1 - f[:, 0]) * (f[:, 1] if dg else 1 - f[:, 1]) * (f[:, 2] if db else 1 - f[:, 2])
                out += w[:, None] * cube[ib, ig, ir]
    return out


def _probe_points() -> tuple[np.ndarray, np.ndarray]:
    ramp = np.linspace(0.05, 0.95, 9)
    grey = np.stack([ramp] * 3, axis=1)
    cols = np.array([colorsys.hsv_to_rgb(h / 12.0, 0.6, 0.7) for h in range(12)])
    return grey, cols


def _sat(rgb) -> np.ndarray:
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    return np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)


def lut_signature(cube: np.ndarray) -> dict:
    grey, cols = _probe_points()
    og, oc = apply_cube(cube, grey), apply_cube(cube, cols)
    lg = 0.2126 * og[:, 0] + 0.7152 * og[:, 1] + 0.0722 * og[:, 2]
    lin = 0.2126 * grey[:, 0] + 0.7152 * grey[:, 1] + 0.0722 * grey[:, 2]
    return {"warmth": float((og[:, 0] - og[:, 2]).mean()),
            "saturation": float(_sat(oc).mean() - _sat(cols).mean()),
            "contrast": float((lg[7] - lg[1]) - (lin[7] - lin[1])),
            "brightness": float(lg.mean() - lin.mean())}


_SIG_CACHE: dict = {}


def suggest_lut(grade: dict, *, catalog=None) -> dict:
    """Closest LUT of the library for the reference's deviation from an assumed neutral baseline.
    Returns {"id", "file", "distance", "signature", "alternatives"} or {"id": None, "reason": ...}."""
    if not grade:
        return {"id": None, "reason": "sin datos de color"}
    cat = catalog or library.luts()
    delta = {k: grade[k] - BASELINE[k] for k in BASELINE}
    nd = {k: delta[k] / SCALE[k] for k in delta}
    if all(abs(v) < 0.6 for v in nd.values()):
        return {"id": None, "reason": "el color se parece al de una imagen sin correccion: no hace falta LUT",
                "delta": {k: round(v, 3) for k, v in delta.items()}}
    scored = []
    for item in cat.items:
        f = cat.file_for(item)
        if f is None:
            continue
        sig = _SIG_CACHE.get(item["id"])
        if sig is None:
            try:
                sig = lut_signature(parse_cube(f))
            except (ValueError, OSError):
                continue
            _SIG_CACHE[item["id"]] = sig
        d = float(np.sqrt(sum(((delta[k] - sig[k]) / SCALE[k]) ** 2 for k in delta)))
        scored.append((d, item["id"], sig))
    if not scored:
        return {"id": None, "reason": "la biblioteca de LUTs no esta disponible en este equipo"}
    scored.sort(key=lambda x: x[0])
    d, lid, sig = scored[0]
    res = {"id": lid, "file": lid + ".cube", "distance": round(d, 2), "signature": {k: round(v, 3) for k, v in sig.items()},
           "delta": {k: round(v, 3) for k, v in delta.items()},
           "alternatives": [{"id": i, "distance": round(x, 2)} for x, i, _ in scored[1:4]]}
    if d > NEAR_ENOUGH * 1.5:
        res.update(id=None, reason="ningun LUT de la biblioteca se acerca lo suficiente", closest=lid, file=None)
    return res
