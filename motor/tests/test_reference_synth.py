"""Synthetic reference videos with KNOWN ground truth for the style-from-example analyzer tests.

No test cases here (helper module): ffmpeg lavfi generators only, nothing copyrighted, no network.
Truth: 12 s, 540x960, 30 fps, 11 hard cuts, hook text, caption cards (one white, some yellow), beeps on cuts."""
from __future__ import annotations

import os
from pathlib import Path

from tests import support  # noqa: F401  (sets up sys.path and BMEDIT_FFMPEG)
from bmedit import proc

W, H, FPS = 540, 960, 30
SEG = [1.0, 0.6, 1.2, 0.6, 0.6, 1.5, 0.6, 0.9, 1.4, 0.6, 1.2, 1.8]          # 12 shots = 12.0 s
COLORS = [("0x1b3a6b", "0xf2a33a"), ("0x7a1f5c", "0x2fd0a8"), ("0x2d5a1e", "0xe8d44d"), ("0x8a2b2b", "0x3a7bd5"),
          ("0x14584f", "0xd9534f"), ("0x4b3a8c", "0xa8e063"), ("0x6b4f1d", "0x1fa2ff"), ("0x113355", "0xff8a5c"),
          ("0x5c1d45", "0xb6e3a1"), ("0x234a2a", "0xf2c6de"), ("0x6e2020", "0x20b2aa"), ("0x203a7a", "0xffd166")]
CUTS = [round(sum(SEG[:i + 1]), 3) for i in range(len(SEG) - 1)]                # 1.0 1.6 2.8 ...
FONT = "C\:/Windows/Fonts/arialbd.ttf"
HOOK = dict(text="ESTO CAMBIA TODO", t0=0.2, t1=2.6, size=54, y=0.24)
CAPTIONS = [("esto es", 3.0, 3.6, "white"), ("gratis", 3.6, 4.2, "0xFFE600"), ("para ti", 4.6, 5.3, "white"),
            ("hoy mismo", 6.2, 6.9, "white"), ("gratis", 7.2, 7.9, "0xFFE600"), ("sin pagar", 9.2, 9.9, "white")]
CAPTION_SIZE, CAPTION_Y = 48, 0.62
HIT_CUTS = [0, 2, 3, 5, 6, 8, 9, 10]            # indexes in CUTS that get a beep (8 of 11)
HIT_TIMES = [CUTS[i] for i in HIT_CUTS]
BEEP_S = 0.08


def _drawtext(text, size, y_frac, color, t0, t1):
    return (f"drawtext=fontfile='{FONT}':text='{text}':fontsize={size}:fontcolor={color}:borderw=3:bordercolor=black"
            f":x=(w-text_w)/2:y={int(H * y_frac)}-text_h/2:enable='between(t,{t0},{t1})'")


def make_reference(path, *, text=True, hits=True, bed=False, bed_db=-18.0, vf_extra="", seconds=None) -> dict:
    """Build the reference clip. Returns the ground truth dict."""
    inputs = []
    for d, (c0, c1) in zip(SEG, COLORS):
        inputs.append(("lavfi", f"gradients=size={W}x{H}:rate={FPS}:duration={d}:c0={c0}:c1={c1}:seed=7:speed=0"))
    n = len(SEG)
    graph = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0,format=yuv420p"
    if text:
        graph += "," + _drawtext(HOOK["text"], HOOK["size"], HOOK["y"], "white", HOOK["t0"], HOOK["t1"])
        for t, a, b, col in CAPTIONS:
            graph += "," + _drawtext(t, CAPTION_SIZE, CAPTION_Y, col, a, b)
    if vf_extra:
        graph += "," + vf_extra
    graph += "[v]"
    amix_in, k = [], n
    if hits:
        for ht in HIT_TIMES + [HOOK["t0"]]:
            inputs.append(("lavfi", f"sine=frequency=1800:duration={BEEP_S}:sample_rate=44100"))
            ms = int(ht * 1000)
            graph += f";[{k}:a]afade=t=out:st=0.03:d=0.05,adelay={ms}|{ms},apad=whole_dur=12[a{k}]"
            amix_in.append(f"[a{k}]")
            k += 1
    if bed:
        for f in (220, 330, 440):
            inputs.append(("lavfi", f"sine=frequency={f}:duration=12:sample_rate=44100"))
            graph += f";[{k}:a]volume={0.8 * 10 ** ((bed_db + 18.2) / 20):.5f}[a{k}]"
            amix_in.append(f"[a{k}]")
            k += 1
    post = ["-filter_complex", graph, "-map", "[v]"]
    if amix_in:
        post[1] += ";" + "".join(amix_in) + f"amix=inputs={len(amix_in)}:normalize=0,atrim=0:12[aout]"
        post += ["-map", "[aout]", "-c:a", "aac", "-b:a", "160k"]
    post += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS),
             "-t", str(seconds or 12), os.fspath(path)]
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], inputs, post)
    assert r.returncode == 0, r.stderr[-1500:]
    return dict(cuts=CUTS, shots=SEG, hits=HIT_TIMES, hook=HOOK, captions=CAPTIONS, caption_y=CAPTION_Y)


def make_grade(path, *, mix="", seconds=6, vf_extra="") -> Path:
    """Neutral grey gradients (+ optional colour cast / saturation filters) for the colour-grade tests."""
    inputs = [("lavfi", f"gradients=size=360x640:rate=30:duration={seconds}:c0=0x303030:c1=0xd0d0d0:seed=3:speed=0:x0=0:y0=0:x1=360:y1=640")]
    vf = "format=rgb24" + ("," + mix if mix else "") + ("," + vf_extra if vf_extra else "") + ",format=yuv420p"
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], inputs, ["-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", os.fspath(path)])
    assert r.returncode == 0, r.stderr[-800:]
    return Path(path)
