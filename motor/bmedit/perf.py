"""Performance layer (ADR-013, REQ-130 to 137): hardware detection, the four modes, the per-task device router with
automatic CPU fallback, local settings and the measured-speed log.

Modes: auto (Automatico), split (Repartir CPU + GPU), gpu_first (Priorizar GPU), cpu_only (Solo CPU).
Tasks: transcribe, silences, proxy, quality, export, max_quality.
The table below is the one in the mockup (screen 13). A GPU route is only taken when a real GPU path exists on this
machine; otherwise the router says CPU and why (e.g. GPU transcription needs the pinned whisper.cpp Vulkan build and model).
No speed-up is ever claimed without a measurement: `speed_summary()` reads what this PC actually did."""
from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import platform
import threading
import time
from pathlib import Path

from . import home, proc

MODES = ("auto", "split", "gpu_first", "cpu_only")
MODE_LABELS = {"auto": "Automático", "split": "Repartir CPU + GPU", "gpu_first": "Priorizar GPU", "cpu_only": "Solo CPU"}
TASKS = ("transcribe", "silences", "proxy", "quality", "export", "max_quality")
TASK_LABELS = {"transcribe": "Transcribir", "silences": "Silencios y cortes", "proxy": "Proxy de vista previa",
               "quality": "Luz, color y ruido", "export": "Exportar", "max_quality": "Calidad máxima"}
# order: auto, split, gpu_first, cpu_only (ADR-013)
TABLE = {
    "transcribe": ("gpu", "gpu", "gpu", "cpu"),
    "silences": ("cpu", "cpu", "cpu", "cpu"),
    "proxy": ("cpu", "cpu", "gpu", "cpu"),
    "quality": ("cpu", "cpu", "gpu", "cpu"),
    "export": ("gpu", "cpu+gpu", "gpu", "cpu"),
    "max_quality": ("gpu", "gpu", "gpu", "cpu"),
}
VIDEO_FILTERS = ("signalstats", "eq", "hqdn3d", "cas", "colorchannelmixer", "lut3d", "vidstabdetect", "vidstabtransform",
                 "nlmeans_vulkan", "sidechaincompress", "afftdn", "deesser", "loudnorm")


class SettingsError(ValueError):
    pass


# ---------------------------------------------------------------- settings.json (local, outside git)
DEFAULT_SETTINGS = {"performance_mode": "auto", "parallel_videos": 1, "upscale": False, "interpolate": False}


def settings_path() -> Path:
    return home.home_dir() / "settings.json"


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        raw = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return s
    if isinstance(raw, dict):
        for key in ("upscale", "interpolate"):
            if isinstance(raw.get(key), bool):
                s[key] = raw[key]
        if raw.get("performance_mode") in MODES:
            s["performance_mode"] = raw["performance_mode"]
        v = raw.get("parallel_videos")
        if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 3:
            s["parallel_videos"] = v
    return s


def save_settings(performance_mode=None, parallel_videos=None, upscale=None, interpolate=None) -> dict:
    s = load_settings()
    if performance_mode is not None:
        if performance_mode not in MODES:
            raise SettingsError(f"modo de rendimiento invalido: {performance_mode!r}")
        s["performance_mode"] = performance_mode
    if parallel_videos is not None:
        if not isinstance(parallel_videos, int) or isinstance(parallel_videos, bool) or not 1 <= parallel_videos <= 3:
            raise SettingsError("videos a la vez: de 1 a 3")
        s["parallel_videos"] = parallel_videos
    for key, value in (("upscale", upscale), ("interpolate", interpolate)):
        if value is not None:
            if not isinstance(value, bool):
                raise SettingsError("la mejora debe ser una casilla")
            s[key] = value
    p = settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(s, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return s


# ---------------------------------------------------------------- hardware detection
_HW = None
_HW_LOCK = threading.Lock()


class _MemStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _ram_gb():
    try:
        st = _MemStatus()
        st.dwLength = ctypes.sizeof(st)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return round(st.ullTotalPhys / 2 ** 30, 1)
    except Exception:
        return None


def _powershell_names(query: str):
    if os.name != "nt":
        return []
    try:
        ps = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        r = proc.run([ps, "-NoProfile", "-NonInteractive", "-Command", query], timeout=25)
    except Exception:
        return []
    return [l.strip() for l in (r.stdout or "").splitlines() if l.strip()] if r.returncode == 0 else []


def _encoders() -> list:
    """Hardware H.264 encoders that really encode one frame (a name in -encoders is not enough)."""
    found = []
    for enc in ("h264_amf", "h264_nvenc", "h264_qsv", "h264_videotoolbox"):
        r = proc.run_ffmpeg(["-loglevel", "error"], [("lavfi", "color=size=320x240:rate=1:duration=1")],
                            ["-frames:v", "1", "-c:v", enc, "-f", "null", "-"], timeout=60)
        if r.returncode == 0:
            found.append(enc)
    return found


def detect(force: bool = False) -> dict:
    """Detected once per process (REQ-130): CPU, RAM, GPU, working hardware encoders, filters, backends."""
    global _HW
    with _HW_LOCK:
        if _HW is not None and not force:
            return _HW
        t = time.perf_counter()
        cpu_names = _powershell_names("(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)")
        gpu_names = _powershell_names("(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name })")
        r = proc.run_ffmpeg(["-hide_banner"], [], ["-filters"])
        have = {f for f in VIDEO_FILTERS if f" {f} " in r.stdout}
        encs = _encoders()
        from . import transcribe, whispercpp
        try:
            model = str(transcribe.find_local_model("medium"))
        except Exception:
            model = None
        backends = {
            "faster-whisper-cpu": bool(importlib.util.find_spec("faster_whisper")) and model is not None,
            "whisper-cpp-vulkan": whispercpp.available(),   # pinned binary + model present and SHA-256 verified (spike M8)
            "deepfilternet": proc.deepfilter_path() is not None,
        }
        _HW = {"cpu": {"name": cpu_names[0] if cpu_names else platform.processor() or "desconocido", "threads": os.cpu_count()},
               "ram_gb": _ram_gb(), "gpus": gpu_names, "encoders": encs, "filters": sorted(have),
               "backends": backends, "os": platform.platform(), "detect_s": round(time.perf_counter() - t, 2)}
        return _HW


# ---------------------------------------------------------------- device router
def gpu_path(task: str, hw: dict):
    """-> (available, backend, note). Only real, wired GPU paths count."""
    if task == "export":
        if hw["encoders"]:
            return True, hw["encoders"][0], ""
        return False, None, "no hay codificador GPU que funcione en esta PC"
    if task == "transcribe":
        if hw["backends"].get("whisper-cpp-vulkan"):
            return True, "whisper-cpp-vulkan", ""
        return False, None, "la transcripcion en GPU no esta disponible (whisper.cpp con Vulkan no esta instalado o no coincide con el SHA-256 fijado)"
    if task == "quality":
        return False, None, "los filtros de imagen y voz corren en CPU (nlmeans_vulkan aun no esta conectado)"
    if task == "proxy":
        return False, None, "el proxy se calcula en CPU"
    if task == "max_quality":
        return False, None, "Requiere herramientas Vulkan y activacion en Ajustes"
    return False, None, ""


def route(task: str, mode: str, hw: dict | None = None) -> dict:
    """Which device a task will use in this mode on this machine, and why (shown in Ajustes and the report)."""
    if task not in TASKS:
        raise ValueError(f"tarea desconocida: {task!r}")
    if mode not in MODES:
        raise ValueError(f"modo desconocido: {mode!r}")
    hw = hw or detect()
    wanted = TABLE[task][MODES.index(mode)]
    out = {"task": task, "mode": mode, "wanted": wanted, "device": "cpu", "backend": "cpu", "note": ""}
    if wanted == "cpu":
        return out
    ok, backend, note = gpu_path(task, hw)
    if not ok:
        out["note"] = note
        return out
    out.update(device="gpu", backend=backend, note="")
    if wanted == "cpu+gpu":
        out["device"] = "cpu+gpu"
        out["note"] = "la GPU codifica mientras la CPU prepara el siguiente video"
    return out


def routes(mode: str, hw: dict | None = None) -> dict:
    hw = hw or detect()
    return {t: route(t, mode, hw) for t in TASKS}


def execute(task: str, rt: dict, gpu_fn, cpu_fn, log=None):
    """Run the GPU path when routed there; on any failure repeat on CPU and say so. Returns (result, device_used, note)."""
    if rt["device"] in ("gpu", "cpu+gpu") and gpu_fn is not None:
        try:
            return gpu_fn(), rt["device"], ""
        except Exception as e:  # noqa: BLE001 - any GPU failure falls back to CPU
            note = f"{task}: la GPU fallo ({type(e).__name__}); se repitio en CPU"
            if log:
                log(note)
            return cpu_fn(), "cpu", note
    return cpu_fn(), "cpu", ""


# ---------------------------------------------------------------- measured speeds ("Medido en esta PC")
_LOG_LOCK = threading.Lock()


def speed_log_path() -> Path:
    """<home>/speed-log.jsonl. `BMEDIT_SPEED_LOG` (absolute) overrides it: the test suite points it at a temp file so
    synthetic runs never reach "Medido en esta PC"."""
    e = os.environ.get("BMEDIT_SPEED_LOG")
    if e:
        p = Path(e)
        if not p.is_absolute():
            raise ValueError("BMEDIT_SPEED_LOG debe ser una ruta absoluta")
        return p
    return home.home_dir() / "speed-log.jsonl"


def log_speed(task: str, device: str, seconds: float, media_s: float | None = None, ok: bool = True, backend: str | None = None,
              note: str = "") -> None:
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "task": task, "device": device, "backend": backend,
           "seconds": round(float(seconds), 3), "media_s": round(float(media_s), 2) if media_s else None,
           "rtf": round(float(seconds) / float(media_s), 3) if media_s else None, "ok": bool(ok), "note": note[:200]}
    p = speed_log_path()
    with _LOG_LOCK:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def speed_summary(max_lines: int = 5000) -> dict:
    """{(task, device): {"runs", "median_rtf", "median_s"}} from the log. Empty when nothing was measured."""
    try:
        lines = speed_log_path().read_text(encoding="utf-8").splitlines()[-max_lines:]
    except OSError:
        return {}
    acc = {}
    for l in lines:
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if r.get("ok"):
            acc.setdefault(f"{r['task']}/{r['device']}", []).append(r)
    out = {}
    for k, rs in acc.items():
        med = lambda xs: sorted(xs)[len(xs) // 2]
        rtf = [r["rtf"] for r in rs if r.get("rtf")]
        out[k] = {"runs": len(rs), "median_s": med([r["seconds"] for r in rs]), "median_rtf": med(rtf) if rtf else None}
    return out
