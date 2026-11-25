"""Spike G (Calidad maxima): Real-ESRGAN-ncnn-vulkan and RIFE-ncnn-vulkan on the RX 6800 XT.

Run with: python -I spike/scripts/g_calidad_bench.py <step>
Steps: prep | esrgan | rife | all.  Writes frames to %TEMP%/bmedit-g (scratch, deleted at the end) and
results to spike/out/calidad/results.json. Binaries are the pinned copies in %LOCALAPPDATA%/bmedit/bin.
Measures wall time and peak dedicated VRAM (typeperf "GPU Adapter Memory", baseline subtracted).
"""
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

LA = Path(os.environ["LOCALAPPDATA"]) / "bmedit"
FFMPEG = str(LA / "bin" / "ffmpeg.exe")
ESR = LA / "bin" / "realesrgan"
RIFE = LA / "bin" / "rife"
HERE = Path(__file__).resolve().parent.parent
MEDIA = HERE / "media"
OUT = HERE / "out" / "calidad"
WORK = Path(os.environ["TEMP"]) / "bmedit-g"
ENV = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE") if k in os.environ}
RES = OUT / "results.json"


def ff(*a):
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-v", "error", "-y", *a], env=ENV, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])


def vram_now():
    cp = subprocess.run(["typeperf", r"\GPU Adapter Memory(*)\Dedicated Usage", "-sc", "1"], capture_output=True, text=True, env=ENV)
    for row in csv.reader(io.StringIO(cp.stdout)):
        try:
            return max(float(x) for x in row[1:]) / 2**20
        except ValueError:
            continue
    return 0.0


def timed(cmd, cwd):
    """-> (seconds, peak VRAM MiB above baseline, returncode, stderr tail)"""
    base = vram_now()
    sam = subprocess.Popen(["typeperf", r"\GPU Adapter Memory(*)\Dedicated Usage", "-si", "1", "-sc", "600"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=ENV)
    peak = [0.0]

    def rd():
        for line in sam.stdout:
            try:
                v = max(float(x.strip('"')) for x in line.strip().split(",")[1:]) / 2**20
                peak[0] = max(peak[0], v)
            except ValueError:
                pass
    t = threading.Thread(target=rd, daemon=True)
    t.start()
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    dt = time.perf_counter() - t0
    time.sleep(1.2)
    sam.kill()
    return dt, max(0.0, peak[0] - base), r.returncode, r.stderr[-300:]


def load():
    return json.loads(RES.read_text()) if RES.exists() else {}


def save(d):
    RES.write_text(json.dumps(d, indent=1))


def prep():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, ss in (("a", 20), ("b", 100)):
        src = MEDIA / f"clip_{name}.mp4"
        for tag, vf in (("720", "scale=720:1280:flags=lanczos"), ("1080", "null")):
            d = WORK / f"{name}{tag}"
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
            ff("-ss", str(ss), "-t", "10", "-i", str(src), "-vf", vf, str(d / "%05d.png"))
            print("prep", d, len(list(d.glob("*.png"))))


def esrgan(model, scale, src, nmax, tag):
    d = WORK / src
    frames = sorted(d.glob("*.png"))[:nmax]
    inp = WORK / f"in_{tag}"
    if inp.exists():
        shutil.rmtree(inp)
    inp.mkdir(parents=True)
    for f in frames:
        shutil.copy(f, inp / f.name)
    outd = WORK / f"out_{tag}"
    if outd.exists():
        shutil.rmtree(outd)
    outd.mkdir()
    cmd = [str(ESR / "realesrgan-ncnn-vulkan.exe"), "-i", str(inp), "-o", str(outd), "-n", model, "-s", str(scale),
           "-m", str(ESR / "models"), "-f", "png"]
    dt, vr, rc, err = timed(cmd, str(ESR))
    n = len(list(outd.glob("*.png")))
    res = {"model": model, "scale": scale, "src": src, "frames_in": len(frames), "frames_out": n, "seconds": round(dt, 2),
           "fps": round(n / dt, 2), "vram_mib": round(vr), "rc": rc, "err": err}
    print(tag, res)
    return res


def rife(model, src, nmax, tag, uhd=False):
    d = WORK / src
    frames = sorted(d.glob("*.png"))[:nmax]
    inp = WORK / f"in_{tag}"
    if inp.exists():
        shutil.rmtree(inp)
    inp.mkdir(parents=True)
    for f in frames:
        shutil.copy(f, inp / f.name)
    outd = WORK / f"out_{tag}"
    if outd.exists():
        shutil.rmtree(outd)
    outd.mkdir()
    cmd = [str(RIFE / "rife-ncnn-vulkan.exe"), "-i", str(inp), "-o", str(outd), "-m", str(RIFE / model), "-n", str(2 * len(frames)),
           "-f", "%08d.png"] + (["-u"] if uhd else [])
    dt, vr, rc, err = timed(cmd, str(RIFE))
    n = len(list(outd.glob("*.png")))
    res = {"model": model, "src": src, "uhd": uhd, "frames_in": len(frames), "frames_out": n, "seconds": round(dt, 2),
           "out_fps": round(n / dt, 2), "vram_mib": round(vr), "rc": rc, "err": err}
    print(tag, res)
    return res


def main():
    step = sys.argv[1]
    d = load()
    if step in ("prep", "all"):
        prep()
    if step in ("esrgan", "all"):
        d["esrgan"] = [
            esrgan("realesr-animevideov3-x2", 2, "a720", 60, "e_anime_a720"),
            esrgan("realesrgan-x4plus", 2, "a720", 30, "e_x4plus_a720"),
            esrgan("realesr-animevideov3-x2", 2, "a1080", 20, "e_anime_a1080"),
            esrgan("realesr-animevideov3-x2", 2, "b720", 60, "e_anime_b720"),
        ]
        save(d)
    if step in ("rife", "all"):
        d["rife"] = [
            rife("rife-v4.6", "a720", 300, "r_v46_a720"),
            rife("rife-v4.6", "a1080", 300, "r_v46_a1080"),
            rife("rife-v4.6", "b1080", 300, "r_v46_b1080"),
            rife("rife-UHD", "a1080", 90, "r_uhd_a1080", uhd=True),
            rife("rife-v4", "a1080", 90, "r_v4_a1080"),
        ]
        save(d)


if __name__ == "__main__":
    main()
