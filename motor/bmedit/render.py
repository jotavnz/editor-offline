"""Single-filtergraph render (ADR-002): trim/concat of the kept spans with punch-in zooms, captions and hook
(ASS), and two-pass loudnorm (Phase 0.A: one pass left -14.8 LUFS, outside -14 +- 0.5).

Security review S-02: the graph is generated from numbers (float()/int() formatted by fnum) and fixed filter
names. No text from JSON, transcript or file names enters it. The .ass and the fonts are staged in the work
folder with generated names and ffmpeg runs with cwd=work, so only relative names appear in the graph."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from . import proc

ALLOWED_FILTERS = {"trim", "setpts", "crop", "scale", "setsar", "atrim", "asetpts", "afade", "concat", "fps", "ass",
                   "format", "aformat", "loudnorm", "volume", "adelay", "amix", "asplit", "aresample", "anullsrc", "anull"}
MAX_GRAPH_BYTES = 2_000_000


def fnum(x) -> str:
    v = float(x)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("numero no finito en el grafo")
    return f"{v:.4f}".rstrip("0").rstrip(".") or "0"


def graph_filters(graph: str) -> list:
    """Filter names used by a graph, parsed structurally (for the security tests)."""
    names = []
    for chain in graph.split(";"):
        chain = re.sub(r"\[[^\]]*\]", " ", chain)
        for part in chain.split(","):
            name = part.strip().split("=")[0].strip()
            if name:
                names.append(name)
    return names


def _audio_segments(keep, src_label: str) -> list:
    lines = []
    for i, (s, e) in enumerate(keep):
        d = e - s
        fade = min(0.012, d / 4)
        lines.append(f"{src_label}atrim=start={fnum(s)}:end={fnum(e)},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={fnum(fade)},afade=t=out:st={fnum(d - fade)}:d={fnum(fade)}[a{i}]")
    return lines


def audio_only_graph(keep, has_audio: bool, loud: dict | None, lufs: float, tp: float) -> str:
    """Audio path used for pass 1 (measure) and shared by the final graph."""
    src = "[0:a]" if has_audio else "[1:a]"
    n = len(keep)
    lines = _audio_segments(keep, src)
    lines.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ac]")
    lines.append("[ac]aformat=sample_rates=48000:channel_layouts=stereo[am]")
    lines.append(f"[am]{loudnorm_filter(loud, lufs, tp)}[aout]")
    return ";\n".join(lines)


def loudnorm_filter(loud, lufs: float, tp: float) -> str:
    base = f"loudnorm=I={fnum(lufs)}:TP={fnum(tp)}:LRA=7"
    if loud is None:
        return base + ":print_format=json"
    return (base + f":measured_I={fnum(loud['input_i'])}:measured_TP={fnum(loud['input_tp'])}"
            f":measured_LRA={fnum(loud['input_lra'])}:measured_thresh={fnum(loud['input_thresh'])}"
            f":offset={fnum(loud['target_offset'])}:linear=true")


def full_graph(keep, zooms, w: int, h: int, fps: int, has_audio: bool, loud, lufs: float, tp: float,
               with_ass: bool, hold_audio: bool = True) -> str:
    n = len(keep)
    out_w, out_h = int(w) - int(w) % 2, int(h) - int(h) % 2
    lines = []
    for i, (s, e) in enumerate(keep):
        z = float(zooms[i % len(zooms)])
        v = f"[0:v]trim=start={fnum(s)}:end={fnum(e)},setpts=PTS-STARTPTS"
        if z > 1.0001:
            v += (f",crop=iw/{fnum(z)}:ih/{fnum(z)}:(iw-iw/{fnum(z)})/2:(ih-ih/{fnum(z)})*0.3,"
                  f"scale={out_w}:{out_h}:flags=lanczos,setsar=1")
        elif (out_w, out_h) != (int(w), int(h)):
            v += f",scale={out_w}:{out_h},setsar=1"
        lines.append(v + f"[v{i}]")
    src = "[0:a]" if has_audio else "[1:a]"
    lines += _audio_segments(keep, src)
    lines.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    lines.append("[ac]aformat=sample_rates=48000:channel_layouts=stereo[am]")
    lines.append(f"[am]{loudnorm_filter(loud, lufs, tp)}[aout]")
    if with_ass:
        lines.append(f"[vc]fps={int(fps)},ass=filename=subs.ass:fontsdir=fonts,format=yuv420p[vout]")
    else:
        lines.append(f"[vc]fps={int(fps)},format=yuv420p[vout]")
    g = ";\n".join(lines)
    if len(g) > MAX_GRAPH_BYTES:
        raise ValueError("grafo demasiado grande")
    return g


def parse_loudnorm_json(stderr: str):
    m = None
    for m in re.finditer(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S):
        pass
    if not m:
        return None
    d = json.loads(m.group(0))
    out = {k: float(d[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    if any(v != v or abs(v) == float("inf") for v in out.values()):
        return None
    return out


_GPU_ENC = None


def detect_gpu_encoder() -> str:
    """Ported from _comun._detectar_gpu: first hardware H.264 encoder that really encodes one frame."""
    global _GPU_ENC
    if _GPU_ENC is None:
        _GPU_ENC = ""
        for enc in ("h264_amf", "h264_nvenc", "h264_qsv", "h264_videotoolbox"):
            r = proc.run_ffmpeg(["-loglevel", "error"], [("lavfi", "color=size=320x240:rate=1:duration=1")],
                                ["-frames:v", "1", "-c:v", enc, "-f", "null", "-"], timeout=60)
            if r.returncode == 0:
                _GPU_ENC = enc
                break
    return _GPU_ENC


def encoder_args(gpu: bool, crf: int = 18):
    enc = detect_gpu_encoder() if gpu else ""
    crf = int(crf)
    if enc == "h264_amf":
        return enc, ["-c:v", enc, "-quality", "quality", "-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf), "-bf", "0"]
    if enc == "h264_nvenc":
        return enc, ["-c:v", enc, "-preset", "p5", "-rc", "vbr", "-cq", str(crf), "-b:v", "0", "-bf", "0"]
    if enc == "h264_videotoolbox":
        return enc, ["-c:v", enc, "-q:v", str(max(1, min(100, 100 - crf * 2)))]
    if enc == "h264_qsv":
        return enc, ["-c:v", enc, "-global_quality", str(crf)]
    return "libx264", ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf)]


def stage_work_files(work: Path, ass_text: str | None, font_files) -> None:
    """Copy .ass and fonts into work/ with generated names (S-02)."""
    work = Path(work)
    if ass_text is not None:
        (work / "subs.ass").write_text(ass_text, encoding="utf-8")
        fonts = work / "fonts"
        if fonts.exists():
            shutil.rmtree(fonts)
        fonts.mkdir()
        for i, f in enumerate(font_files):
            shutil.copyfile(f, fonts / f"font_{i}{Path(f).suffix.lower()}")


def render_draft(src, work, keep, zooms, w, h, fps, has_audio, lufs, tp, ass_text=None, font_files=(),
                 gpu=False, crf=18, out_name="draft.mp4") -> dict:
    """Two-pass render. Returns timing/encoder info. Raises RuntimeError with the ffmpeg tail on failure."""
    import time
    work = Path(work)
    stage_work_files(work, ass_text, font_files)
    inputs = [src] + ([] if has_audio else [("lavfi", "anullsrc=r=48000:cl=stereo")])
    info = {"passes": 2}
    t0 = time.perf_counter()
    # Pass 1: measure loudness of the audio path (no video decoding).
    (work / "graph_a.txt").write_text(audio_only_graph(keep, has_audio, None, lufs, tp), encoding="utf-8")
    r = proc.run_ffmpeg_graph(["-y", "-loglevel", "info"], inputs, "graph_a.txt",
                              ["-map", "[aout]", "-vn", "-f", "null", "-"], cwd=str(work))
    loud = parse_loudnorm_json(r.stderr) if r.returncode == 0 else None
    info["loudnorm_measured"] = loud
    info["pass1_s"] = round(time.perf_counter() - t0, 2)
    t1 = time.perf_counter()
    graph = full_graph(keep, zooms, w, h, fps, has_audio, loud, lufs, tp, ass_text is not None)
    if loud is None:  # silent material: nothing to normalise
        graph = graph.replace(loudnorm_filter(None, lufs, tp), "anull")
    (work / "graph.txt").write_text(graph, encoding="utf-8")
    enc_name, enc = encoder_args(gpu, crf)
    out = out_name

    def run_encode(enc_args):
        return proc.run_ffmpeg_graph(["-y", "-loglevel", "error"], inputs, "graph.txt",
                                     ["-map", "[vout]", "-map", "[aout]", *enc_args, "-pix_fmt", "yuv420p",
                                      "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out],
                                     cwd=str(work))
    r = run_encode(enc)
    info["encoder"] = enc_name
    if r.returncode != 0 and enc_name != "libx264":
        info["encoder_fallback"] = f"{enc_name} fallo; se repitio en CPU (libx264)"
        enc_name, enc = "libx264", encoder_args(False, crf)[1]
        r = run_encode(enc)
        info["encoder"] = enc_name
    if r.returncode != 0:
        raise RuntimeError("Fallo el render: " + r.stderr[-600:])
    info["pass2_s"] = round(time.perf_counter() - t1, 2)
    info["graph_filters"] = sorted(set(graph_filters(graph)))
    return info
