"""OpenTimelineIO export of the edit (Phase 3, task 3.5): `edicion.otio` in the edit package, so the cut can be finished in
Premiere or DaVinci Resolve (both read OTIO; Resolve natively, Premiere through its OTIO import).

Written by hand as plain JSON in the documented OTIO serialisation (Timeline.1 / Stack.1 / Track.1 / Clip.2 /
ExternalReference.1 / TimeRange.1 / RationalTime.1): no extra dependency in the engine and nothing executed. One video track
and one audio track with a clip per kept span of the source (frame-quantised at the source rate), the cuts as markers on the
video track, and the hook and the corrected subtitles in the metadata. The media reference points to the source in raw/."""
from __future__ import annotations

import json
from pathlib import Path

from . import timeline

SCHEMA_VERSION = "bmedit.otio/1"


def _rt(frames: float, rate: float) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(rate), "value": float(frames)}


def _range(start_f: float, dur_f: float, rate: float) -> dict:
    return {"OTIO_SCHEMA": "TimeRange.1", "start_time": _rt(start_f, rate), "duration": _rt(dur_f, rate)}


def _base(schema: str, name: str, **extra) -> dict:
    return {"OTIO_SCHEMA": schema, "metadata": {}, "name": name, **extra}


def _clip(i: int, a_f: int, b_f: int, rate: float, ref: dict) -> dict:
    return _base("Clip.2", f"tramo {i + 1}", source_range=_range(a_f, b_f - a_f, rate), effects=[], markers=[], enabled=True,
                 media_references={"DEFAULT_MEDIA": ref}, active_media_reference_key="DEFAULT_MEDIA")


def build(proj, words=None) -> dict:
    """The OTIO timeline of a project (dict ready for json.dump)."""
    d = proj.data
    src = (d.get("sources") or [None])[0]
    if not src:
        raise ValueError("el proyecto no tiene clip de origen")
    rate = float(src.get("fps") or 30.0)
    dur = float(src.get("duration") or 0.0)
    total_f = int(round(dur * rate))
    # F3-02: the package is meant to be shared: the source is referenced RELATIVE to final/<slug>-paquete/ (relink in the
    # other editor if it was moved); no absolute path, user name or client folder goes in the file.
    rel_url = "../../" + Path(src["path"]).as_posix()
    ref = _base("ExternalReference.1", Path(src["path"]).name, available_range=_range(0, total_f, rate),
                available_image_bounds=None, target_url=rel_url)
    ref["metadata"] = {"bmedit": {"relative_path": src["path"], "sha256": src.get("sha256")}}
    keep = [(float(k["start"]), float(k["end"])) for k in d.get("keep", [])]
    spans = []
    for s, e in keep:
        a_f, b_f = int(round(s * rate)), int(round(e * rate))
        if b_f > a_f:
            spans.append((a_f, b_f))
    video = [_clip(i, a, b, rate, ref) for i, (a, b) in enumerate(spans)]
    audio = [_clip(i, a, b, rate, ref) for i, (a, b) in enumerate(spans)]
    markers = []
    for c in d.get("cuts", []):
        t_out = timeline.to_output(float(c["start"]), keep)
        if t_out is None:
            t_out = sum(e - s for s, e in keep if e <= float(c["start"]))
        markers.append(_base("Marker.2", f"corte: {str(c.get('reason', ''))[:60]}", color="RED",
                             marked_range=_range(int(round(t_out * rate)), 0, rate), comment=str(c.get("reason", ""))[:200]))
    track = lambda kind, name, children, mk: _base("Track.1", name, kind=kind, source_range=None, effects=[], markers=mk,  # noqa: E731
                                                     enabled=True, children=children)
    stack = _base("Stack.1", "tracks", source_range=None, effects=[], markers=[], enabled=True,
                  children=[track("Video", "V1", video, markers), track("Audio", "A1", audio, [])])
    hook = d.get("hook") or {}
    meta = {"bmedit": {"format": SCHEMA_VERSION, "project_id": d.get("id"), "slug": d.get("slug"), "style": d.get("style"),
                       "source_fps": rate, "hook": hook.get("text"),
                       # F3-02: only what stays in the video (output times), never the words that were cut on purpose
                       "words": [{"word": w["word"], "start": w["start"], "end": w["end"]}
                                 for w in timeline.remap_words(words or [], keep)][:20000]}}
    tl = _base("Timeline.1", str(d.get("slug") or "edicion"), global_start_time=None, tracks=stack)
    tl["metadata"] = meta
    return tl


def write(proj, path, words=None) -> Path:
    p = Path(path)
    p.write_text(json.dumps(build(proj, words), indent=2, ensure_ascii=False), encoding="utf-8")
    return p
