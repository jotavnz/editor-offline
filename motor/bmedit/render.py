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
                   "format", "aformat", "loudnorm", "volume", "adelay", "amix", "asplit", "aresample", "anullsrc", "anull",
                   "sidechaincompress",
                   # level-1 corrections (quality.py): every one is built from numbers, never from text
                   "eq", "colorchannelmixer", "hqdn3d", "cas", "unsharp", "vidstabtransform", "lut3d",
                   "highpass", "bandreject", "deesser", "afftdn"}
MAX_GRAPH_BYTES = 2_000_000
FRAME_EPS = 0.003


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


def input_map(has_audio: bool, fx: dict | None) -> dict:
    """Input index of every optional input. Order: source, [silence], [cleaned voice], SFX files."""
    fx = fx or {}
    m, i = {"sfx": []}, 1
    if not has_audio:
        m["silent"], i = i, i + 1
    if fx.get("voice_file"):
        m["voice"], i = i, i + 1
    for _ in fx.get("sfx", []):
        m["sfx"].append(i)
        i += 1
    return m


def input_files(src, has_audio: bool, fx: dict | None) -> list:
    fx = fx or {}
    files = [src] + ([] if has_audio else [("lavfi", "anullsrc=r=48000:cl=stereo")])
    if fx.get("voice_file"):
        files.append(fx["voice_file"])
    files += [p["file"] for p in fx.get("sfx", [])]
    return files


def _audio_source(has_audio: bool, fx: dict | None, m: dict):
    """(label, prelude lines). The source of the voice: cleaned wav, original audio or silence, with optional
    pre-filters (hum, high-pass, de-esser, afftdn) applied to the whole signal before trimming."""
    fx = fx or {}
    src = f"[{m['voice']}:a]" if "voice" in m else ("[0:a]" if has_audio else f"[{m['silent']}:a]")
    pre = fx.get("audio_pre")
    if pre and (has_audio or "voice" in m):
        return "[asrc]", [f"{src}{pre}[asrc]"]
    return src, []


def _audio_segments(keep, src_label: str, gains=None) -> list:
    lines = []
    for i, (s, e) in enumerate(keep):
        d = e - s
        fade = min(0.012, d / 4)
        g = ""
        if gains and abs(float(gains[i])) > 0.01:
            g = f",volume={fnum(gains[i])}dB"
        lines.append(f"{src_label}atrim=start={fnum(s)}:end={fnum(e)},asetpts=PTS-STARTPTS{g},"
                     f"afade=t=in:d={fnum(fade)},afade=t=out:st={fnum(d - fade)}:d={fnum(fade)}[a{i}]")
    return lines


def _audio_seg_lines(keep, has_audio: bool, fx: dict | None) -> list:
    """Prelude (source pre-filters) + one trimmed, faded, level-matched segment per kept span ([a0]..[aN])."""
    fx = fx or {}
    m = input_map(has_audio, fx)
    src, lines = _audio_source(has_audio, fx, m)
    return list(lines) + _audio_segments(keep, src, fx.get("seg_gain_db"))


def _audio_tail_lines(has_audio: bool, fx: dict | None, loud, lufs: float, tp: float) -> list:
    """From [ac] (concatenated voice): stereo 48 kHz, SFX mixed under the voice (ducked), two-pass loudnorm."""
    fx = fx or {}
    m = input_map(has_audio, fx)
    lines = ["[ac]aformat=sample_rates=48000:channel_layouts=stereo[am]"]
    sfx = fx.get("sfx", [])
    if sfx:
        labels = []
        for k, (p, idx) in enumerate(zip(sfx, m["sfx"])):
            ms = int(round(float(p["t"]) * 1000))
            ml = float(p.get("max_len", 1.2))
            lines.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=end={fnum(ml)},asetpts=PTS-STARTPTS,"
                         f"afade=t=out:st={fnum(max(0.0, ml - 0.08))}:d=0.08,volume={fnum(p['gain_db'])}dB,adelay={ms}|{ms}[sx{k}]")
            labels.append(f"[sx{k}]")
        if len(labels) == 1:
            lines.append(f"{labels[0]}anull[sbus]")
        else:
            lines.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:dropout_transition=0[sbus]")
        lines.append("[am]asplit=2[vo][sc]")
        lines.append("[sbus][sc]sidechaincompress=threshold=0.03:ratio=10:attack=5:release=250[sduck]")
        lines.append("[vo][sduck]amix=inputs=2:normalize=0:duration=first[amx]")
        lines.append(f"[amx]{loudnorm_filter(loud, lufs, tp)}[aout]")
    else:
        lines.append(f"[am]{loudnorm_filter(loud, lufs, tp)}[aout]")
    return lines


def audio_only_graph(keep, has_audio: bool, loud: dict | None, lufs: float, tp: float, fx: dict | None = None) -> str:
    """Audio path used for pass 1 (measure)."""
    n = len(keep)
    lines = _audio_seg_lines(keep, has_audio, fx)
    lines.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ac]")
    lines += _audio_tail_lines(has_audio, fx, loud, lufs, tp)
    return ";\n".join(lines)


def loudnorm_filter(loud, lufs: float, tp: float) -> str:
    base = f"loudnorm=I={fnum(lufs)}:TP={fnum(tp)}:LRA=7"
    if loud is None:
        return base + ":print_format=json"
    return (base + f":measured_I={fnum(loud['input_i'])}:measured_TP={fnum(loud['input_tp'])}"
            f":measured_LRA={fnum(loud['input_lra'])}:measured_thresh={fnum(loud['input_thresh'])}"
            f":offset={fnum(loud['target_offset'])}:linear=true")


def full_graph(keep, zooms, w: int, h: int, fps: int, has_audio: bool, loud, lufs: float, tp: float,
               with_ass: bool, hold_audio: bool = True, fx: dict | None = None) -> str:
    fx = fx or {}
    n = len(keep)
    out_w, out_h = int(w) - int(w) % 2, int(h) - int(h) % 2
    lines = []
    vsrc = "[0:v]"
    if fx.get("video_pre"):  # per-clip corrections on the whole source (denoise, exposure, colour, stabiliser)
        lines.append(f"[0:v]{fx['video_pre']}[vsrc]")
        vsrc = "[vsrc]"
    for i, (s, e) in enumerate(keep):
        z = float(zooms[i % len(zooms)])
        # frame-aligned spans (cuts.quantize_keep): shift the video trim back 3 ms so the frame sitting exactly on the end is
        # excluded and the one on the start is kept, whatever float rounding says; the audio keeps the exact times
        v = f"{vsrc}trim=start={fnum(max(0.0, s - FRAME_EPS))}:end={fnum(max(0.0, e - FRAME_EPS))},setpts=PTS-STARTPTS"
        if z > 1.0001:
            v += (f",crop=iw/{fnum(z)}:ih/{fnum(z)}:(iw-iw/{fnum(z)})/2:(ih-ih/{fnum(z)})*0.3,"
                  f"scale={out_w}:{out_h}:flags=lanczos,setsar=1")
        elif (out_w, out_h) != (int(w), int(h)):
            v += f",scale={out_w}:{out_h},setsar=1"
        lines.append(v + f"[v{i}]")
    lines += _audio_seg_lines(keep, has_audio, fx)
    lines.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    lines += _audio_tail_lines(has_audio, fx, loud, lufs, tp)
    post = (fx.get("video_post") or "")
    post = post + "," if post else ""
    if with_ass:
        lines.append(f"[vc]{post}fps={int(fps)},ass=filename=subs.ass:fontsdir=fonts,format=yuv420p[vout]")
    else:
        lines.append(f"[vc]{post}fps={int(fps)},format=yuv420p[vout]")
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


def stage_fx_files(work: Path, fx: dict | None) -> None:
    """Copy fixed-name extras (LUT, stabiliser transforms are written by ffmpeg itself) into work/ (S-02)."""
    for name, src in ((fx or {}).get("stage") or {}).items():
        if not name.replace(".", "").isalnum():
            raise ValueError("nombre de archivo de trabajo invalido")
        shutil.copyfile(src, Path(work) / name)


def render_draft(src, work, keep, zooms, w, h, fps, has_audio, lufs, tp, ass_text=None, font_files=(),
                 gpu=False, crf=18, out_name="draft.mp4", fx: dict | None = None, out_range=None) -> dict:
    """Two-pass render. Returns timing/encoder info. Raises RuntimeError with the ffmpeg tail on failure."""
    import time
    work = Path(work)
    fx = fx or {}
    stage_work_files(work, ass_text, font_files)
    stage_fx_files(work, fx)
    inputs = input_files(src, has_audio, fx)
    has_src_audio = has_audio or bool(fx.get("voice_file"))
    info = {"passes": 2}
    t0 = time.perf_counter()
    # Pass 1: measure loudness of the audio path (no video decoding).
    (work / "graph_a.txt").write_text(audio_only_graph(keep, has_audio, None, lufs, tp, fx), encoding="utf-8")
    r = proc.run_ffmpeg_graph(["-y", "-loglevel", "info"], inputs, "graph_a.txt",
                              ["-map", "[aout]", "-vn", "-f", "null", "-"], cwd=str(work))
    loud = parse_loudnorm_json(r.stderr) if r.returncode == 0 else None
    info["loudnorm_measured"] = loud
    info["pass1_s"] = round(time.perf_counter() - t0, 2)
    t1 = time.perf_counter()
    graph = full_graph(keep, zooms, w, h, fps, has_audio, loud, lufs, tp, ass_text is not None, fx=fx)
    if loud is None:  # silent material: nothing to normalise
        graph = graph.replace(loudnorm_filter(None, lufs, tp), "anull")
    (work / "graph.txt").write_text(graph, encoding="utf-8")
    enc_name, enc = encoder_args(gpu, crf)
    out = out_name

    trim = ["-ss", fnum(out_range[0]), "-t", fnum(out_range[1])] if out_range else []   # Phase 3 (3.4): exact view

    def run_encode(enc_args):
        return proc.run_ffmpeg_graph(["-y", "-loglevel", "error"], inputs, "graph.txt",
                                     [*trim, "-map", "[vout]", "-map", "[aout]", *enc_args, "-pix_fmt", "yuv420p",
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
    info["sfx_mixed"] = len(fx.get("sfx", []))
    return info
