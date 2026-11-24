"""Shared helpers for the tests: ffmpeg location, synthetic media, workspaces. Stdlib unittest only."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOTOR = HERE.parent
sys.path.insert(0, str(MOTOR))

from bmedit import proc  # noqa: E402

_DEDICATED = Path(os.environ.get("LOCALAPPDATA", "")) / "bmedit" / "bin" / "ffmpeg.exe"
if not os.environ.get("BMEDIT_FFMPEG"):
    if _DEDICATED.is_file():
        os.environ["BMEDIT_FFMPEG"] = str(_DEDICATED)
    elif shutil.which("ffmpeg"):  # development convenience only; the engine itself never uses PATH
        os.environ["BMEDIT_FFMPEG"] = shutil.which("ffmpeg")

TMP_ROOT = Path(tempfile.gettempdir()) / "bmedit-tests"


def tmpdir(name: str) -> Path:
    d = TMP_ROOT / name
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d


def make_clip(path, seconds=12, size="360x640", tone=True, burst=(3.0, 2.0), audio=True, vf=None, freq=300,
              extra_audio_filter=None):
    """Synthetic clip: testsrc2 video + tone bursts (burst=(period, on)) so silences are known.
    Pass tone=False for continuous tone, audio=False for no audio stream."""
    inputs = [("lavfi", f"testsrc2=size={size}:rate=30:duration={seconds}")]
    post = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if vf:
        post = ["-vf", vf] + post
    if audio:
        period, on = burst
        af = f"sine=frequency={freq}:duration={seconds}:sample_rate=48000"
        if tone:
            af += f",volume='if(lt(mod(t,{period}),{on}),1,0)':eval=frame"
        if extra_audio_filter:
            af += "," + extra_audio_filter
        inputs.append(("lavfi", af))
        post += ["-c:a", "aac", "-b:a", "128k"]
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], inputs, [*post, "-shortest", os.fspath(path)])
    assert r.returncode == 0, r.stderr
    return Path(path)


SENTENCES = [("hola", "amigos", "bienvenidos"), ("hoy", "hablamos", "de", "videos"), ("primero", "grabamos", "con", "luz"),
             ("luego", "cortamos", "los", "silencios"), ("al", "final", "exportamos", "el", "video")]


def fake_backend_for_bursts(seconds=12, period=3.0, on=2.0, sentences=None, repeat_first=False):
    """Words aligned with the tone bursts of make_clip. Each burst says a different sentence unless
    repeat_first=True (then burst 0 is a restarted take of burst 1)."""
    sents = sentences or SENTENCES

    def backend(wav, lang, prompt):
        words, segs = [], []
        b, k = 0.0, 0
        while b < seconds:
            sent = sents[k % len(sents)]
            if repeat_first and k == 0:
                sent = sents[1][:3]
            ws = []
            step = (on - 0.2) / len(sent)
            for i, t in enumerate(sent):
                s = b + 0.1 + i * step
                ws.append({"word": t, "start": s, "end": s + step - 0.05})
            words += ws
            segs.append({"start": b + 0.1, "end": ws[-1]["end"], "text": " ".join(sent)})
            b += period
            k += 1
        return {"segments": segs, "words": words, "duration": float(seconds)}
    return backend


def make_workspace(kind="agency", owner="cliente-demo", name="espacio"):
    from bmedit.styles import Workspace
    root = tmpdir(f"ws-{kind}-{name}")
    (root / ("clientes" if kind == "agency" else "marcas") / owner).mkdir(parents=True)
    return Workspace(name, kind, root)


TEX = "geq=lum='118+40*sin(X*X/9000+Y/13)+35*sin(Y*Y/7000-X/17)+20*cos(X*Y/3000)':cb=128:cr=128"  # non periodic: the stabiliser needs it
GRID = "drawgrid=w=40:h=40:t=2:c=white@0.6"
_KIND_VF = {
    "clean": "",
    "dark": ",eq=brightness=-0.22",
    "blue": ",colorchannelmixer=rr=0.7:bb=1.25",
    "noisy": ",noise=alls=28:allf=t",
    "soft": ",gblur=sigma=9",
}


def make_textured(path, seconds=6, kind="clean", size=(360, 640), audio=True, burst=(3.0, 2.0), audio_filter=None,
                  audio_inputs=()):
    """Synthetic clip with a smooth, detailed, neutral texture (no problems) or one injected problem:
    kind = clean | dark | blue | noisy | soft | shaky. Voice stand-in: 300 Hz tone bursts."""
    w, h = size
    if kind == "shaky":
        base = f"nullsrc=s={w + 40}x{h + 40}:r=30:d={seconds},format=yuv420p,{TEX},{GRID},crop={w}:{h}:20+14*sin(t*7):20+11*cos(t*9)"
    else:
        base = f"nullsrc=s={w}x{h}:r=30:d={seconds},format=yuv420p,{TEX},{GRID}{_KIND_VF[kind]}"
    inputs = [("lavfi", base)]
    post = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p"]
    if audio:
        period, on = burst
        af = f"sine=frequency=300:duration={seconds}:sample_rate=48000,volume='if(lt(mod(t,{period}),{on}),1,0)':eval=frame"
        if audio_filter:
            af += "," + audio_filter
        inputs.append(("lavfi", af))
        for extra in audio_inputs:
            inputs.append(("lavfi", extra))
        if audio_inputs:
            n = 1 + len(audio_inputs)
            post += ["-filter_complex", "".join(f"[{i + 1}:a]" for i in range(n)) + f"amix=inputs={n}:normalize=0[am]",
                     "-map", "0:v", "-map", "[am]"]
        post += ["-c:a", "aac", "-b:a", "160k"]
    r = proc.run_ffmpeg(["-y", "-loglevel", "error"], inputs, [*post, "-shortest", os.fspath(path)])
    assert r.returncode == 0, r.stderr
    return Path(path)
