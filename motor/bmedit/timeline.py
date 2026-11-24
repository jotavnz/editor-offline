"""Source time <-> output time for a list of kept spans."""
from __future__ import annotations


def offsets(keep) -> list:
    out, acc = [], 0.0
    for s, e in keep:
        out.append(acc)
        acc += e - s
    return out


def output_duration(keep) -> float:
    return sum(e - s for s, e in keep)


def to_output(t: float, keep):
    """Output time of a source time, or None if it falls in a removed span."""
    off = offsets(keep)
    for (s, e), o in zip(keep, off):
        if s <= t <= e:
            return o + (t - s)
    return None


def remap_words(words, keep) -> list:
    """Words whose midpoint lies inside a kept span, with start/end on the output timeline (P3: each one
    inside a kept span, in order)."""
    off = offsets(keep)
    out = []
    for w in words:
        mid = (w["start"] + w["end"]) / 2
        for (s, e), o in zip(keep, off):
            if s <= mid <= e:
                a = o + (max(w["start"], s) - s)
                b = o + (min(w["end"], e) - s)
                out.append({"word": w["word"], "start": round(a, 3), "end": round(max(b, a), 3)})
                break
    return out
