"""On-screen text of the reference: position, size, case, colour, timing (RapidOCR over ONNX Runtime).

Offline by construction: RapidOCR's models ship inside the pinned wheel; we check their SHA-256 before loading
and build the engine from explicit local paths, so nothing is ever downloaded. Text read from the reference is
DATA: it is trimmed, stripped of control characters and only summarised (case, word count, length); it is never
copied into a style pack (ADR-011: we copy the grammar, not the script).
"""
from __future__ import annotations

import colorsys
import difflib
import hashlib
import re
import statistics
from pathlib import Path

import numpy as np

from . import frames

OCR_WIDTH = 576
MAX_OCR_FRAMES = 240
MAX_FPS = 6.0
CROP_MARGIN = 8
GATE_FRACTION = 0.0015         # share of pixels that changed (by > 24 levels) below which the previous OCR result is reused
MIN_SCORE = 0.6
PERSISTENT_RATIO = 0.8         # a text visible for more than this share of the video is a watermark/logo, not an edit

PINNED_MODELS = {
    "ch_PP-OCRv4_det_infer.onnx": "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    "ch_PP-OCRv4_rec_infer.onnx": "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
    "ch_ppocr_mobile_v2.0_cls_infer.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
}
# font size (px) ~= OCR box height / K. Calibrated on synthetic Arial Bold: the detector pads boxes, more for
# mixed-case text (ascenders / descenders) than for capitals.
SIZE_K = {"upper": 0.85, "lower": 1.2, "mixed": 1.2}


class OcrUnavailable(RuntimeError):
    pass


def _sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_ENGINE = None


def model_dir() -> Path:
    import rapidocr_onnxruntime
    return Path(rapidocr_onnxruntime.__file__).resolve().parent / "models"


def verify_models() -> dict:
    d = model_dir()
    out = {}
    for name, want in PINNED_MODELS.items():
        f = d / name
        if not f.is_file() or _sha256(f).lower() != want:
            raise OcrUnavailable(f"El modelo OCR {name} no coincide con el SHA-256 fijado; no se carga.")
        out[name] = want
    return out


def get_engine():
    global _ENGINE
    if _ENGINE is None:
        import onnxruntime
        onnxruntime.disable_telemetry_events()
        verify_models()
        from rapidocr_onnxruntime import RapidOCR
        d = model_dir()
        _ENGINE = RapidOCR(det_model_path=str(d / "ch_PP-OCRv4_det_infer.onnx"), rec_model_path=str(d / "ch_PP-OCRv4_rec_infer.onnx"),
                           cls_model_path=str(d / "ch_ppocr_mobile_v2.0_cls_infer.onnx"), use_cls=False)
    return _ENGINE


def clean_text(s: str, limit: int = 80) -> str:
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(s))
    return re.sub(r"\s+", " ", s).strip()[:limit]


def case_of(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 3:
        return "unknown"
    up = sum(1 for c in letters if c.isupper()) / len(letters)
    return "upper" if up >= 0.8 else "lower" if up <= 0.1 else "mixed"


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _ocr(engine, frame):
    res, _ = engine(frame)
    out = []
    for box, text, score in res or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        bx = (min(xs), min(ys), max(xs), max(ys))
        H, W = frame.shape[:2]
        X0, Y0 = max(0, int(bx[0]) - CROP_MARGIN), max(0, int(bx[1]) - CROP_MARGIN)
        X1, Y1 = min(W, int(bx[2]) + CROP_MARGIN), min(H, int(bx[3]) + CROP_MARGIN)
        out.append({"text": text, "score": float(score), "box": bx, "crop": frame[Y0:Y1, X0:X1].copy(),
                    "lbox": (bx[0] - X0, bx[1] - Y0, bx[2] - X0, bx[3] - Y0)})
    return out


def scan_frames(path, info: dict) -> tuple[list, dict]:
    """OCR over sampled frames -> (per-sample detections, scan facts)."""
    dur = info["analyzed_duration"]
    fps = max(1.0, min(MAX_FPS, MAX_OCR_FRAMES / max(dur, 1.0)))
    engine = get_engine()
    samples = []
    prev, prev_dets, reused = None, [], 0
    size = None
    for t, fr in frames.iter_frames(path, info, fps=fps, width=OCR_WIDTH, chunk_s=5.0):
        size = fr.shape[:2]
        if prev is not None and float((np.abs(fr.astype(np.int16) - prev.astype(np.int16)).max(axis=2) > 24).mean()) < GATE_FRACTION:
            dets = prev_dets
            reused += 1
        else:
            dets = _ocr(engine, fr)
        samples.append({"t": t, "dets": dets})
        prev, prev_dets = fr, dets
    return samples, {"fps": fps, "frames": len(samples), "reused": reused, "size": size}


def build_events(samples: list, fps: float, size) -> list[dict]:
    """Join detections of consecutive samples (same place, similar text) into events with start/end."""
    H, W = size
    tracks: list[dict] = []
    for si, s in enumerate(samples):
        used = set()
        for d in s["dets"]:
            if d["score"] < MIN_SCORE or len(re.sub(r"\W", "", d["text"])) < 2:
                continue
            best = None
            for ti, tr in enumerate(tracks):
                if ti in used or si - tr["last"] > 2:
                    continue
                if _iou(tr["box"], d["box"]) > 0.5 and difflib.SequenceMatcher(None, tr["text"], d["text"]).ratio() >= 0.5:
                    best = ti
                    break
            if best is None:
                tracks.append({"text": d["text"], "box": d["box"], "first": si, "last": si, "n": 1, "score": d["score"],
                               "best": (d["score"], d), "boxes": [d["box"]], "scores": [d["score"]]})
                used.add(len(tracks) - 1)
            else:
                tr = tracks[best]
                tr["last"] = si
                tr["n"] += 1
                tr["boxes"].append(d["box"])
                tr["scores"].append(d["score"])
                tr["box"] = d["box"]
                if d["score"] >= tr["best"][0]:
                    tr["best"] = (d["score"], d)
                    tr["text"] = d["text"]
                used.add(best)
    events = []
    for tr in tracks:
        sc = statistics.fmean(tr["scores"])
        if tr["n"] < 2 and sc < 0.9:
            continue
        bx = np.median(np.array(tr["boxes"]), axis=0)
        t0 = samples[tr["first"]]["t"]
        t1 = samples[tr["last"]]["t"] + 1.0 / fps
        text = clean_text(tr["text"])
        x0, y0, x1, y1 = bx[0] / W, bx[1] / H, bx[2] / W, bx[3] / H
        events.append({"t0": round(t0, 3), "t1": round(t1, 3), "duration": round(t1 - t0, 3), "text_len": len(text),
                       "n_words": len(text.split()), "case": case_of(text), "score": round(sc, 3),
                       "x0": round(float(x0), 4), "y0": round(float(y0), 4), "x1": round(float(x1), 4), "y1": round(float(y1), 4),
                       "xc": round(float((x0 + x1) / 2), 4), "yc": round(float((y0 + y1) / 2), 4),
                       "h_px": float(bx[3] - bx[1]), "frame_w": W, "frame_h": H, "_best": tr["best"], "_text": text})
    events.sort(key=lambda e: (e["t0"], e["yc"]))
    return events


# ------------------------------------------------------------------ colour of the text
def _family(rgb) -> str:
    h, s, v = colorsys.rgb_to_hsv(*(np.array(rgb) / 255.0))
    if s < 0.25:
        return "white" if v >= 0.7 else "black" if v <= 0.3 else "grey"
    return f"hue{int(h * 360 // 30) * 30}"


def text_colors(frame, box, margin: int = 8) -> dict | None:
    """Foreground colour(s) of a text box: k-means on the pixels inside the box, foreground = the cluster(s) far
    from the colour of the ring around the box. Returns {"fg": rgb, "fg2": rgb|None, "bg": rgb}."""
    from sklearn.cluster import KMeans
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    X0, Y0, X1, Y1 = max(0, x0 - margin), max(0, y0 - margin), min(W, x1 + margin), min(H, y1 + margin)
    rgb = frame[..., ::-1]
    big = rgb[Y0:Y1, X0:X1].astype(np.float32)
    mask = np.ones(big.shape[:2], bool)
    mask[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
    ring = big[mask]
    if len(ring) < 10:
        return None
    bg = np.median(ring, axis=0)
    inner = rgb[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
    if len(inner) > 4000:
        inner = inner[:: len(inner) // 4000]
    km = KMeans(n_clusters=4, n_init=2, random_state=0).fit(inner)
    share = np.bincount(km.labels_, minlength=4) / len(inner)
    cand = []
    for i in np.argsort(-share):
        c = km.cluster_centers_[i]
        if share[i] >= 0.04 and float(np.linalg.norm(c - bg)) > 70.0:
            cand.append((float(share[i]), c))
    if not cand:
        return None
    # fill vs outline: the fill is the most "vivid" candidate (saturated or light), the outline is usually dark
    def vivid(item):
        h, s_, v = colorsys.rgb_to_hsv(*(item[1] / 255.0))
        return v * (0.5 + s_)
    cand.sort(key=vivid, reverse=True)
    fg = cand[0][1]
    fg2 = None
    for sh, c in cand[1:]:
        h, s, v = colorsys.rgb_to_hsv(*(c / 255.0))
        if float(np.linalg.norm(c - fg)) > 80.0 and v > 0.35:       # skip dark outlines
            fg2 = c
            break
    return {"fg": [float(x) for x in fg], "fg2": [float(x) for x in fg2] if fg2 is not None else None, "bg": [float(x) for x in bg],
            "bg_std": float(ring.std(axis=0).mean())}


def attach_colors(events: list, samples: list) -> None:
    for e in events:
        det = e["_best"][1]
        e["colors"] = text_colors(det["crop"], det["lbox"])


# ------------------------------------------------------------------ aggregate
def _hex(rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(int(round(x)) for x in rgb))


def aggregate(events: list, duration: float) -> dict:
    """Roles (hook / captions / persistent), caption stats, highlight colour, margins."""
    persistent = [e for e in events if e["duration"] >= PERSISTENT_RATIO * duration]
    live = [e for e in events if e not in persistent]
    out = {"n_events": len(events), "n_persistent": len(persistent), "persistent": [{"yc": e["yc"], "xc": e["xc"]} for e in persistent]}
    if not live:
        return out
    # caption band = the most populated 0.05-high band of vertical centres, hook excluded below
    def band(e):
        return round(e["yc"] / 0.05)
    first = min(live, key=lambda e: e["t0"])
    hook = None
    if first["t0"] <= 3.0 and first["duration"] >= 0.6:
        others = [e for e in live if e is not first]
        cap_bands = {}
        for e in others:
            cap_bands[band(e)] = cap_bands.get(band(e), 0) + 1
        same_band = cap_bands.get(band(first), 0)
        long_enough = first["duration"] >= 1.5 * (statistics.median([e["duration"] for e in others]) if others else 0.0) + 0.4
        if not others or abs(band(first) - (max(cap_bands, key=cap_bands.get) if cap_bands else -9)) > 1 or (same_band and long_enough):
            hook = first
    caps = [e for e in live if e is not hook]
    if caps:
        counts = {}
        for e in caps:
            counts[band(e)] = counts.get(band(e), 0) + 1
        top = max(counts, key=counts.get)
        caps_in_band = [e for e in caps if abs(band(e) - top) <= 1]
    else:
        caps_in_band = []

    def size_px(e):
        return e["h_px"] / SIZE_K.get(e["case"], 1.0)

    if hook is not None:
        out["hook"] = {"t0": hook["t0"], "duration": hook["duration"], "yc": hook["yc"], "case": hook["case"],
                       "size_px": round(size_px(hook), 1), "size_pct_w": round(size_px(hook) / hook["frame_w"] * 100, 2),
                       "x0": hook["x0"], "x1": hook["x1"], "score": hook["score"], "n_words": hook["n_words"],
                       "color": _hex(hook["colors"]["fg"]) if hook.get("colors") else None}
    if caps_in_band:
        cases = [e["case"] for e in caps_in_band if e["case"] != "unknown"]
        case = max(set(cases), key=cases.count) if cases else "unknown"
        sizes = [size_px(e) for e in caps_in_band]
        out["captions"] = {"n": len(caps_in_band), "yc": round(statistics.median(e["yc"] for e in caps_in_band), 4),
                           "size_px": round(statistics.median(sizes), 1),
                           "size_pct_w": round(statistics.median(sizes) / caps_in_band[0]["frame_w"] * 100, 2),
                           "case": case, "words_per_card_median": statistics.median(e["n_words"] for e in caps_in_band),
                           "card_duration_median": round(statistics.median(e["duration"] for e in caps_in_band), 3),
                           "mean_score": round(statistics.fmean(e["score"] for e in caps_in_band), 3)}
    # colours: base = most common colour family of caption text; highlight = a saturated minority family
    fam_rgb: dict[str, list] = {}
    n_col = 0
    for e in caps_in_band:
        c = e.get("colors")
        if not c:
            continue
        n_col += 1
        for key in ("fg", "fg2"):
            if c.get(key):
                fam_rgb.setdefault(_family(c[key]) + (":2" if key == "fg2" else ""), []).append(c[key])
    if fam_rgb:
        primary = {k: v for k, v in fam_rgb.items() if not k.endswith(":2")}
        if primary:
            base = max(primary, key=lambda k: len(primary[k]))
            out["text_color"] = {"hex": _hex(np.median(np.array(primary[base]), axis=0)), "family": base, "n": len(primary[base]), "of": n_col}
        best = None
        for fam, rgbs in fam_rgb.items():
            f = fam.split(":")[0]
            h, s, v = colorsys.rgb_to_hsv(*(np.median(np.array(rgbs), axis=0) / 255.0))
            if f == (out.get("text_color") or {}).get("family") or s < 0.5 or v < 0.6:
                continue
            if best is None or len(rgbs) > best[1]:
                best = (np.median(np.array(rgbs), axis=0), len(rgbs), f)
        if best is not None:
            out["highlight_color"] = {"hex": _hex(best[0]), "n": best[1], "of": n_col}
    bgs = [e["colors"]["bg_std"] for e in caps_in_band if e.get("colors")]
    if bgs:
        out["color_bg_std"] = round(statistics.median(bgs), 1)      # busy backgrounds make colour reads unreliable
    ext = ([hook] if hook is not None else []) + caps_in_band
    if len(ext) < 3:
        ext = []
    if ext:
            out["extent"] = {"top": round(min(e["y0"] for e in ext), 4), "bottom": round(max(e["y1"] for e in ext), 4),
                         "left": round(min(e["x0"] for e in ext), 4), "right": round(1 - max(e["x1"] for e in ext), 4)}
    out["first_text_t"] = min(e["t0"] for e in live)
    return out


def analyze_text(path, info: dict) -> dict:
    samples, facts = scan_frames(path, info)
    events = build_events(samples, facts["fps"], facts["size"])
    attach_colors(events, samples)
    agg = aggregate(events, info["analyzed_duration"])
    agg["scan"] = {k: v for k, v in facts.items() if k != "size"}
    agg["events"] = [{k: v for k, v in e.items() if not k.startswith("_") and k != "colors"} | {"color": _hex(e["colors"]["fg"]) if e.get("colors") else None}
                     for e in events]
    return agg
