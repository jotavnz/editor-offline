"""Level 2 "Calidad maxima" (ADR-014): AI upscale (Real-ESRGAN-ncnn-vulkan) and frame interpolation (RIFE-ncnn-vulkan).

Spike G, measured on the RX 6800 XT (see spike/RESULTADOS-calidad-maxima.md). NOT wired into the engine yet: this module is
self-contained so the coordinator can call `enhance()` from the render step (integration note in the results document).

Same rules as ffmpeg and whisper.cpp (security review S-01, S-11, S-12):
- both programs are used by absolute path from `<home>/bin/realesrgan/` and `<home>/bin/rife/` (or %LOCALAPPDATA%/bmedit/bin);
  the SHA-256 of the exe, vcomp140.dll and the model files in use is pinned in tools.json (`realesrgan_ncnn`, `rife_ncnn`);
  the folder may hold no executable/library that is not pinned and no links; never PATH, never the current directory;
- commands are argument lists (shell=False) through `proc.run` (minimal environment, time limit, cancellable); the child's
  cwd is a private temp folder; no network is needed or used (firewall rule applied by Job);
- every ffmpeg call goes through `proc.run_ffmpeg` (protocol whitelist, `file:` inputs);
- model names are a closed enumeration (never a string from a project or style file).

Pipeline (chunked so the disk never holds more than ~one chunk of PNG frames):
  per chunk: ffmpeg extracts PNG frames -> Real-ESRGAN (x2) -> RIFE (x2 frames) -> ffmpeg encodes the chunk (libx264)
  at the end: ffmpeg concatenates the chunks and copies the ORIGINAL audio stream untouched.
Without a Vulkan GPU (or without the pinned tools) nothing runs: `enhance()` returns a result with `skipped=True` and a
Spanish notice, and the caller keeps the original clip (no CPU fallback: ncnn on CPU is far too slow to offer).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import tempfile
import time
import zlib
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from . import home, media, proc
from .paths import is_reparse

EXECUTABLE_EXT = {".dll", ".exe", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".scr", ".msi", ".sys", ".ocx", ".drv", ".cpl", ".pyd"}

# Closed enumeration: key -> (model folder/name, native scale of the model, files that must be pinned)
UPSCALE_MODELS = {
    "fast": ("realesr-animevideov3-x2", 2),   # ~9 fps at 720p->1440p on the RX 6800 XT; looks clean on real footage (see results)
    "photo": ("realesrgan-x4plus", 2),        # ncnn runs x4 then reduces to x2: ~0.3 fps, ~30x slower; never the default
}
RIFE_MODEL = "rife-v4.6"                      # only rife-v4* accept -n (frame count)
TILE = 400                                    # measured best tile for the 16 GB card (100: -35 %, 400/800: equal)
THREADS = "2:4:4"                             # load:proc:save, measured best
SOFTWARE_GPU = re.compile(r"llvmpipe|swiftshader|software|basic render|lavapipe", re.I)

# Measured total seconds per SOURCE frame (extract + AI + encode) on the RX 6800 XT, 10 s clips 720x1280 (spike G, 2026-11-25).
# `estimate()` scales them; re-measure on another card. up_rife = Real-ESRGAN x2 then RIFE x2 then 1080p encode at 60 fps.
COST = {"up": 0.12, "rife": 0.065, "up_rife": 0.32, "photo_extra": 3.4}

CHUNK_FRAMES = 90


class EnhanceError(RuntimeError):
    pass


@dataclass
class EnhanceResult:
    path: str                                  # the clip to use: dst when processed, src when skipped
    skipped: bool = False
    notice: str | None = None                  # Spanish text for the person when skipped
    seconds: float = 0.0
    frames_in: int = 0
    frames_out: int = 0
    steps: list = field(default_factory=list)  # e.g. ["upscale:fast", "interpolate:x2"]


# ---------------------------------------------------------------- location and pins
def _pins(key: str) -> dict:
    return proc._load_pins().get(key, {})


def _folder(pins: dict, env_name: str) -> Path | None:
    cands = []
    if os.environ.get(env_name):
        cands.append(Path(os.environ[env_name]))
    try:
        cands.append(home.home_dir() / "bin" / pins.get("dir", ""))
    except ValueError:
        pass
    if os.environ.get("LOCALAPPDATA"):
        cands.append(Path(os.environ["LOCALAPPDATA"]) / "bmedit" / "bin" / pins.get("dir", ""))
    for c in cands:
        if c.is_absolute() and not str(c).startswith("\\\\") and (c / pins.get("exe", "?")).is_file():
            return c
    return None


def _check_folder(folder: Path, files: dict) -> None:
    if is_reparse(folder):
        raise EnhanceError("la carpeta de la herramienta no puede ser un enlace")
    allowed = {k.lower() for k in files}
    for p in folder.rglob("*"):
        if is_reparse(p):
            raise EnhanceError(f"enlace no permitido: {p.name}")
        rel = p.relative_to(folder).as_posix().lower()
        if p.is_file() and p.suffix.lower() in EXECUTABLE_EXT and rel not in allowed:
            raise EnhanceError(f"archivo ejecutable no fijado: {p.name}; no se ejecuta")


_OK: dict = {}


def _locate(key: str, env_name: str, needed: list) -> dict:
    """-> {"exe", "dir"}; every file in `needed` (relative names) is hashed against tools.json. Raises EnhanceError."""
    pins = _pins(key)
    if not pins or not pins.get("files"):
        raise EnhanceError(f"tools.json no fija {key}")
    folder = _folder(pins, env_name)
    if folder is None:
        raise EnhanceError(f"{key} no esta instalado")
    _check_folder(folder, pins["files"])
    names = [pins["exe"], "vcomp140.dll", *needed]
    try:
        stamp = tuple((n, folder.joinpath(n).stat().st_size, folder.joinpath(n).stat().st_mtime_ns) for n in names)
    except OSError as e:
        raise EnhanceError(f"falta un archivo fijado de {key}: {e.filename}")
    ck = (str(folder), stamp, json.dumps(pins["files"], sort_keys=True))
    if ck in _OK:
        return _OK[ck]
    for n in names:
        want = pins["files"].get(n)
        if not want:
            raise EnhanceError(f"{n} no esta fijado en tools.json")
        if proc._sha256(str(folder / n)).lower() != want.lower():
            raise EnhanceError(f"{n} no coincide con el SHA-256 fijado en tools.json; no se ejecuta")
    res = {"exe": str(folder / pins["exe"]), "dir": str(folder)}
    _OK[ck] = res
    return res


def locate_esrgan(quality: str = "fast") -> dict:
    model, _ = _upscale_model(quality)
    return _locate("realesrgan_ncnn", "BMEDIT_REALESRGAN", [f"models/{model}.bin", f"models/{model}.param"])


def locate_rife() -> dict:
    return _locate("rife_ncnn", "BMEDIT_RIFE", [f"{RIFE_MODEL}/flownet.bin", f"{RIFE_MODEL}/flownet.param"])


def _upscale_model(quality: str):
    if quality not in UPSCALE_MODELS:
        raise EnhanceError(f"calidad de escalado desconocida: {quality!r}")
    return UPSCALE_MODELS[quality]


# ---------------------------------------------------------------- commands (argument lists, never strings)
def esrgan_command(exe: str, folder: str, indir: str, outdir: str, quality: str = "fast") -> list:
    model, scale = _upscale_model(quality)
    return [exe, "-i", indir, "-o", outdir, "-n", model, "-s", str(scale), "-m", os.path.join(folder, "models"),
            "-t", str(TILE), "-j", THREADS, "-f", "png"]


def rife_command(exe: str, folder: str, indir: str, outdir: str, n_out: int) -> list:
    return [exe, "-i", indir, "-o", outdir, "-m", os.path.join(folder, RIFE_MODEL), "-n", str(int(n_out)), "-f", "%08d.png"]


# ---------------------------------------------------------------- GPU detection
def _tiny_png(path: Path, size: int = 32) -> None:
    """A valid size x size RGB PNG (stdlib only) used to ask Real-ESRGAN which GPU it picks."""
    raw = b"".join(bytes([0]) + bytes((x * 7 + y * 3 + c) % 256 for x in range(size) for c in range(3)) for y in range(size))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    sig = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10])
    path.write_bytes(sig + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


_GPU: dict = {}


def gpu_device(refresh: bool = False) -> str | None:
    """Name of the Vulkan GPU Real-ESRGAN can use (e.g. 'AMD Radeon RX 6800 XT'), or None (no Vulkan device, software
    renderer, tools missing). Runs a 32x32 image once per process (~1 s)."""
    if "d" in _GPU and not refresh:
        return _GPU["d"]
    name = None
    try:
        loc = locate_esrgan("fast")
        td = Path(tempfile.mkdtemp(prefix="bmedit-gpu-"))
        try:
            _tiny_png(td / "t.png")
            cp = proc.run(esrgan_command(loc["exe"], loc["dir"], str(td / "t.png"), str(td / "o.png"), "fast"), timeout=120, cwd=str(td))
            if cp.returncode == 0 and (td / "o.png").is_file():
                m = re.search(r"\[\d+ ([^\]]+)\]", cp.stderr or "")
                if m and not SOFTWARE_GPU.search(m.group(1)):
                    name = m.group(1).strip()
        finally:
            shutil.rmtree(td, ignore_errors=True)
    except (EnhanceError, OSError, proc.ToolError):
        name = None
    _GPU["d"] = name
    return name


def available(probe_gpu: bool = False) -> dict:
    """What can run: {"upscale": bool, "interpolate": bool, "gpu": str | None}.
    By default only files and SHA-256 are checked (nothing is executed: security sign-off Q-1). `probe_gpu=True` (the
    person switched Calidad maxima on) also runs the 32x32 Real-ESRGAN probe once per process to learn the GPU."""
    out = {"gpu": _GPU.get("d"), "upscale": False, "interpolate": False}
    for k, fn in (("upscale", locate_esrgan), ("interpolate", locate_rife)):
        try:
            fn()
            out[k] = True
        except (EnhanceError, OSError):
            pass
    if probe_gpu and (out["upscale"] or out["interpolate"]):
        out["gpu"] = gpu_device()
    if (probe_gpu or "d" in _GPU) and not out["gpu"]:
        out["upscale"] = out["interpolate"] = False   # probed: no usable Vulkan GPU
    return out


# ---------------------------------------------------------------- planning
def inspect(src) -> dict:
    """Probe + the checks the pipeline needs. Raises EnhanceError with a Spanish message when the clip is not supported."""
    info = proc.probe_media(src)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic", 0) != 1), None)
    if v is None:
        raise EnhanceError("El archivo no tiene video.")
    try:
        rfr, afr = Fraction(v.get("r_frame_rate") or "0/1"), Fraction(v.get("avg_frame_rate") or "0/1")
    except (ZeroDivisionError, ValueError):
        raise EnhanceError("Velocidad de cuadros ilegible.")
    if rfr <= 0 or afr <= 0 or abs(float(rfr) - float(afr)) / float(rfr) > 0.01:
        raise EnhanceError("El video tiene velocidad de cuadros variable (VFR): conviertalo a cuadros constantes antes de mejorarlo.")
    if v.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise EnhanceError("El video es HDR: la mejora con IA solo admite SDR.")
    if "10" in str(v.get("pix_fmt", "")) or "12" in str(v.get("pix_fmt", "")):
        raise EnhanceError("El video es de 10 bits: la mejora con IA solo admite 8 bits.")
    dur = float(v.get("duration") or info["format"].get("duration") or 0)
    return {"w": int(v["width"]), "h": int(v["height"]), "fps": rfr, "duration": dur,
            "frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else int(round(dur * float(rfr))),
            "has_audio": any(s.get("codec_type") == "audio" for s in info.get("streams", []))}


def estimate(duration_s: float, fps: float, *, upscale: bool = True, interpolate: bool = False, quality: str = "fast") -> float:
    """Seconds the job will take on the RX 6800 XT, from the spike measurements (a slower card takes longer)."""
    n = max(0.0, duration_s) * fps
    key = "up_rife" if (upscale and interpolate) else "up" if upscale else "rife" if interpolate else None
    if key is None:
        return 0.0
    t = n * COST[key]
    if upscale and quality == "photo":
        t += n * COST["photo_extra"]
    return round(t, 1)


def should_offer(info: dict) -> dict:
    """Suggest what is worth offering for a clip (the button stays off by default, ADR-014)."""
    return {"upscale": min(info["w"], info["h"]) < 1080, "interpolate": float(info["fps"]) < 50}


# ---------------------------------------------------------------- pipeline
def _fps_str(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}"


def _count(d: Path) -> int:
    return sum(1 for _ in d.glob("*.png"))


def _ffmpeg(args, inputs, post, timeout=1800, cwd=None):
    r = proc.run_ffmpeg(args, inputs, post, timeout=timeout, cwd=cwd)
    if r.returncode != 0:
        raise EnhanceError("ffmpeg fallo: " + (r.stderr or "")[-400:])
    return r


def _extract(src: str, start: int, count: int, fps: Fraction, dst: Path, cwd: str) -> int:
    """Frames [start, start+count) as PNG (BT.709 -> RGB). Returns how many were written (fewer at the end of the clip)."""
    for f in dst.glob("*.png"):
        f.unlink()
    pre = ["-y", "-v", "error"]
    if start:
        pre += ["-ss", f"{float(Fraction(2 * start - 1, 2) / fps):.6f}"]   # half a frame before: keeps frame `start`, drops start-1
    _ffmpeg(pre, [src], ["-map", "0:v:0", "-vf", "scale=in_color_matrix=bt709:in_range=tv", "-frames:v", str(count),
                         "-fps_mode", "passthrough", "-pix_fmt", "rgb24", str(dst / "%05d.png")], cwd=cwd)
    return _count(dst)


def _encode_chunk(frames_dir: Path, pattern: str, fps_out: Fraction, n_frames: int, target: tuple | None, dst: Path, cwd: str) -> None:
    vf = ["scale=" + (f"{target[0]}:{target[1]}:flags=lanczos:" if target else "") + "out_color_matrix=bt709:out_range=tv"]
    _ffmpeg(["-y", "-v", "error", "-framerate", _fps_str(fps_out)], [str(frames_dir / pattern)],
            ["-frames:v", str(n_frames), "-vf", vf[0], "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an", str(dst)], cwd=cwd)


def _free_ok(path: Path, need: int) -> None:
    if shutil.disk_usage(path).free < need:
        raise EnhanceError(f"Poco espacio en disco: se necesitan ~{need // 2**20} MiB libres para trabajar.")


def enhance(src, dst, *, upscale: bool = True, interpolate: bool = False, quality: str = "fast",
            target_size: tuple | None = None, cancel=None, progress=None, work_dir=None, chunk_frames: int = CHUNK_FRAMES,
            _no_gpu_check: bool = False) -> EnhanceResult:
    """Improve `src` into `dst` (mp4, H.264 CRF 16, original audio copied). `upscale`: Real-ESRGAN x2 (then, if `target_size`
    (w, h) is given, Lanczos down to it: 720x1280 -> 1080x1920). `interpolate`: RIFE, 2x the frame rate (30 -> 60 fps).
    `cancel`: a threading.Event; when set, the running child is killed, temp files are removed and proc.Cancelled is raised.
    `progress(done, total, stage)` is called after each chunk. Never raises for "cannot run here": returns skipped=True + notice.
    Temp frames go to `work_dir` (default: the system temp)."""
    steps = (["upscale:" + quality] if upscale else []) + (["interpolate:x2"] if interpolate else [])
    src, dst = os.path.abspath(os.fspath(src)), os.path.abspath(os.fspath(dst))
    if not steps:
        return EnhanceResult(path=src, skipped=True, notice="No se pidio ninguna mejora.")
    if not _no_gpu_check and not gpu_device():
        return EnhanceResult(path=src, skipped=True, steps=steps, notice=(
            "Calidad maxima necesita una tarjeta grafica con Vulkan y las herramientas instaladas; no se encontro. "
            "Se usa el video original sin cambios."))
    try:
        esr = locate_esrgan(quality) if upscale else None
        rif = locate_rife() if interpolate else None
    except EnhanceError as e:
        return EnhanceResult(path=src, skipped=True, steps=steps, notice=f"Calidad maxima no esta disponible ({e}). Se usa el video original.")
    info = inspect(src)
    if interpolate and float(info["fps"]) >= 50:
        interpolate, rif = False, None
        steps = [s for s in steps if not s.startswith("interpolate")]
        if not steps:
            return EnhanceResult(path=src, skipped=True, notice="El video ya tiene 50 cuadros por segundo o mas; no hace falta interpolar.")
    if target_size and not (isinstance(target_size, tuple) and len(target_size) == 2 and all(isinstance(x, int) and 16 <= x <= 8192 and x % 2 == 0 for x in target_size)):
        raise EnhanceError("target_size debe ser (ancho, alto) pares entre 16 y 8192")
    fps = info["fps"]
    fps_out = fps * 2 if interpolate else fps
    scale = _upscale_model(quality)[1] if upscale else 1
    out_w, out_h = (target_size or (info["w"] * scale, info["h"] * scale))
    chunk_frames = max(4, int(chunk_frames))
    overlap = 1 if interpolate else 0
    t0 = time.perf_counter()
    base = Path(work_dir) if work_dir else Path(tempfile.gettempdir())
    base.mkdir(parents=True, exist_ok=True)
    _free_ok(base, chunk_frames * info["w"] * info["h"] * scale * scale * 3 * 2)
    work = Path(tempfile.mkdtemp(prefix="bmedit-enh-", dir=str(base)))
    prev_tok = getattr(proc._TLS, "cancel", None)
    if cancel is not None:
        proc.set_cancel_token(cancel)
    part = dst + ".part.mp4"
    n_in = n_out = 0
    try:
        fin, fup, frf = work / "in", work / "up", work / "rife"
        chunks = work / "chunks"
        for d in (fin, fup, frf, chunks):
            d.mkdir()
        cwd = str(work)
        k = 0
        while True:
            proc.check_cancel()
            start = k * chunk_frames
            got = _extract(src, start, chunk_frames + overlap, fps, fin, cwd)
            if got == 0:
                break
            last = got < chunk_frames + overlap
            take = got if last else chunk_frames           # frames of this chunk that belong to it
            cur = fin
            if upscale:
                for f in fup.glob("*.png"):
                    f.unlink()
                cp = proc.run(esrgan_command(esr["exe"], esr["dir"], str(fin), str(fup), quality), timeout=3600, cwd=cwd)
                if cp.returncode != 0 or _count(fup) != got:
                    raise EnhanceError(f"Real-ESRGAN fallo (codigo {cp.returncode}): {(cp.stderr or '')[-300:]}")
                cur = fup
            pattern = "%05d.png"
            frames_for_encode = take
            if interpolate:
                for f in frf.glob("*.png"):
                    f.unlink()
                if got == 1:                                # RIFE needs two frames: a lone last frame is simply repeated
                    shutil.copy(next(cur.glob("*.png")), frf / "00000001.png")
                    shutil.copy(next(cur.glob("*.png")), frf / "00000002.png")
                else:
                    cp = proc.run(rife_command(rif["exe"], rif["dir"], str(cur), str(frf), 2 * got), timeout=3600, cwd=cwd)
                    if cp.returncode != 0 or _count(frf) < 2 * take:
                        raise EnhanceError(f"RIFE fallo (codigo {cp.returncode}): {(cp.stderr or '')[-300:]}")
                cur, pattern, frames_for_encode = frf, "%08d.png", 2 * take
            _encode_chunk(cur, pattern, fps_out, frames_for_encode, (out_w, out_h) if (upscale or target_size) else None,
                          chunks / f"c{k:05d}.mp4", cwd)
            n_in += take
            n_out += frames_for_encode
            if progress:
                progress(n_in, info["frames"], "+".join(steps))
            k += 1
            if last:
                break
        if n_in == 0:
            raise EnhanceError("No se pudo leer ningun cuadro del video.")
        lst = chunks / "list.txt"
        lst.write_text("".join(f"file 'c{i:05d}.mp4'\n" for i in range(k)), encoding="ascii")
        mux_in = [str(lst)] + ([src] if info["has_audio"] else [])
        post = ["-map", "0:v:0"] + (["-map", "1:a:0", "-c:a", "copy"] if info["has_audio"] else []) + \
               ["-c:v", "copy", "-movflags", "+faststart", "-f", "mp4", part]
        r = proc.run([proc.ffmpeg_path(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-protocol_whitelist", "file,pipe",
                      "-f", "concat", "-safe", "1", "-i", "file:" + str(lst)] +
                     (["-protocol_whitelist", "file,pipe", "-i", "file:" + src] if info["has_audio"] else []) + post,
                     timeout=1800, cwd=str(chunks))
        if r.returncode != 0:
            raise EnhanceError("ffmpeg (unir) fallo: " + (r.stderr or "")[-400:])
        os.replace(part, dst)
        return EnhanceResult(path=dst, seconds=round(time.perf_counter() - t0, 1), frames_in=n_in, frames_out=n_out, steps=steps)
    finally:
        proc.set_cancel_token(prev_tok)
        shutil.rmtree(work, ignore_errors=True)
        try:
            os.unlink(part)
        except OSError:
            pass
