"""Shot / cut rhythm: PySceneDetect ContentDetector fed with frames WE decode (so the file is opened only by
the whitelisted ffmpeg, never by OpenCV or PySceneDetect itself). A second, cheap HSV difference score tells hard
cuts from soft transitions (spike vs ramp)."""
from __future__ import annotations

import statistics

import cv2
import numpy as np
from scenedetect import FrameTimecode
from scenedetect.detectors import ContentDetector

from . import frames

DETECT_WIDTH = 192
THRESHOLD = 24.0


def _hsv_score(prev, cur) -> float:
    a = cv2.cvtColor(prev, cv2.COLOR_BGR2HSV).astype(np.int16)
    b = cv2.cvtColor(cur, cv2.COLOR_BGR2HSV).astype(np.int16)
    d = np.abs(a - b)
    d[..., 0] = np.minimum(d[..., 0], 180 - d[..., 0]) * 1.4167  # hue is circular, 0-179 -> comparable to 0-255
    return float(d.mean())


def analyze_shots(path, info: dict) -> dict:
    fps = float(info.get("fps") or 30.0)
    fps = min(max(fps, 10.0), 60.0)
    det = ContentDetector(threshold=THRESHOLD, min_scene_len=max(2, int(round(fps * 0.1))))
    cut_frames: list[int] = []
    scores: list[float] = [0.0]
    prev = None
    last_idx = 0
    for idx, (t, fr) in enumerate(frames.iter_frames(path, info, fps=fps, width=DETECT_WIDTH, chunk_s=10.0)):
        if prev is not None:
            scores.append(_hsv_score(prev, fr))
        for c in det.process_frame(FrameTimecode(idx, fps), fr):
            cut_frames.append(c.frame_num)
        prev = fr
        last_idx = idx
    for c in det.post_process(FrameTimecode(last_idx, fps)):
        cut_frames.append(c.frame_num)
    cut_frames = sorted(set(f for f in cut_frames if 0 < f <= last_idx))
    duration = (last_idx + 1) / fps
    cuts = [round(f / fps, 3) for f in cut_frames]
    bounds = [0.0] + cuts + [round(duration, 3)]
    lengths = [round(b - a, 3) for a, b in zip(bounds, bounds[1:])]

    sc = np.array(scores)
    kinds = []
    for f in cut_frames:
        lo, hi = max(0, f - 3), min(len(sc), f + 4)
        total = float(sc[lo:hi].sum()) or 1.0
        kinds.append("hard" if sc[f] / total >= 0.5 else "soft")
    hard = sum(1 for k in kinds if k == "hard")
    out = {"fps": fps, "duration": round(duration, 3), "cuts": cuts, "cut_kinds": kinds, "shot_lengths": lengths,
           "n_shots": len(lengths), "n_cuts": len(cuts)}
    if lengths:
        out.update(mean_shot_s=round(statistics.fmean(lengths), 3), median_shot_s=round(statistics.median(lengths), 3),
                   min_shot_s=min(lengths), max_shot_s=max(lengths), cuts_per_min=round(len(cuts) * 60.0 / duration, 2),
                   hard_cut_ratio=round(hard / len(cuts), 3) if cuts else None)
        # pacing curve: cuts per second in thirds of the video
        thirds = [0, duration / 3, 2 * duration / 3, duration + 1e-9]
        out["pacing_cuts_per_s_thirds"] = [round(sum(1 for c in cuts if thirds[i] <= c < thirds[i + 1]) / (duration / 3), 3) for i in range(3)]
    out["first_cut_s"] = cuts[0] if cuts else None
    return out
