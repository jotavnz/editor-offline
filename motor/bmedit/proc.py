"""The only place where subprocesses are launched (security review S-01, S-11, S-12).

- Commands are argument lists, never shell strings (`shell=False`).
- ffmpeg/ffprobe are used by absolute path (never resolved through PATH or the current directory);
  an optional SHA-256 pin in tools.json is verified once per process.
- Every input is `-protocol_whitelist file,pipe -i file:<absolute path>`: a hostile file cannot make
  ffmpeg open http:, concat:, HLS lists or other local files over a network protocol.
- ffprobe checks the container (format_name) against a closed list before anything is processed.
- The child process gets a whitelisted environment (no tokens, no proxies) and a time limit.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import time
from pathlib import Path

ALLOWED_FORMATS = {"mov", "mp4", "m4a", "3gp", "3g2", "mj2", "matroska", "webm", "avi", "wav", "mp3", "flac", "ogg", "aac"}
DEFAULT_TIMEOUT = 3600
MAX_STDERR = 2_000_000
TOOLS_JSON = Path(__file__).resolve().parent.parent / "tools.json"

# Variables a child process may inherit. Nothing else (HF_TOKEN, GITHUB_TOKEN, proxies... are dropped).
ENV_ALLOW = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "APPDATA",
             "USERPROFILE", "PROGRAMDATA", "PATHEXT", "HOME", "LANG")
ENV_FIXED = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "DO_NOT_TRACK": "1",
    "NO_PROXY": "*",
    "PYTHONIOENCODING": "utf-8",
}

_FFMPEG: str | None = None
_FFPROBE: str | None = None
_VERIFIED = False


class MediaRejected(ValueError):
    """The input file is not an accepted media container."""


class Cancelled(BaseException):
    """The person cancelled the job: raised inside the worker thread that owns the cancel token.
    BaseException on purpose: the `except Exception` fallbacks (GPU -> CPU, report) must not swallow it."""


_TLS = threading.local()


def set_cancel_token(event) -> None:
    """Attach a threading.Event to the CURRENT thread: while it is set, run() kills its child and raises Cancelled.
    Pass None to detach. Other threads and the CLI (no token) behave exactly as before."""
    _TLS.cancel = event


def check_cancel() -> None:
    ev = getattr(_TLS, "cancel", None)
    if ev is not None and ev.is_set():
        raise Cancelled("cancelado por la persona")


class ToolError(RuntimeError):
    """ffmpeg/ffprobe missing, not absolute, or different from the pinned build."""


def child_env() -> dict:
    env = {k: os.environ[k] for k in ENV_ALLOW if k in os.environ}
    env.update(ENV_FIXED)
    return env


def set_ffmpeg(path) -> None:
    """Configure the ffmpeg binary. Must be an absolute path to an existing file."""
    global _FFMPEG, _FFPROBE, _VERIFIED
    _FFMPEG, _FFPROBE, _VERIFIED = (os.fspath(path) if path else None), None, False


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ffmpeg_path() -> str:
    global _FFMPEG, _VERIFIED
    p = _FFMPEG or os.environ.get("BMEDIT_FFMPEG")
    if not p:
        raise ToolError("Falta la ruta de ffmpeg: defina BMEDIT_FFMPEG (ruta absoluta). No se busca en PATH.")
    if not os.path.isabs(p) or p.startswith("\\\\") or not os.path.isfile(p):
        raise ToolError(f"ffmpeg debe ser una ruta absoluta a un archivo existente: {p!r}")
    if not _VERIFIED:
        pins = _load_pins().get("ffmpeg", {})
        want = pins.get("sha256")
        if want and _sha256(p).lower() != want.lower():
            raise ToolError("El ffmpeg configurado no coincide con el SHA-256 fijado en tools.json; no se ejecuta.")
        _VERIFIED = True
    _FFMPEG = p
    return p


def _load_pins() -> dict:
    try:
        return json.loads(TOOLS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ffprobe_path() -> str:
    global _FFPROBE
    if _FFPROBE:
        return _FFPROBE
    ff = Path(ffmpeg_path())
    sib = ff.with_name("ffprobe" + ff.suffix)
    if not sib.is_file():
        raise ToolError("No se encontro ffprobe junto a ffmpeg.")
    want = _load_pins().get("ffprobe", {}).get("sha256")
    if want and _sha256(str(sib)).lower() != want.lower():
        raise ToolError("El ffprobe configurado no coincide con el SHA-256 fijado en tools.json; no se ejecuta.")
    _FFPROBE = str(sib)
    return _FFPROBE


def run(cmd, timeout=DEFAULT_TIMEOUT, cwd=None, binary_stdout=False) -> subprocess.CompletedProcess:
    if isinstance(cmd, (str, bytes)) or not all(isinstance(c, str) for c in cmd):
        raise TypeError("run() exige una lista de argumentos de texto, nunca una cadena de shell")
    kw = dict(capture_output=True, shell=False, timeout=timeout, cwd=cwd, env=child_env(), stdin=subprocess.DEVNULL)
    tok = getattr(_TLS, "cancel", None)
    if tok is not None:
        return _run_cancellable(cmd, tok, timeout, cwd, binary_stdout)
    if binary_stdout:
        return subprocess.run(cmd, **kw)
    cp = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace", **kw)
    if cp.stderr and len(cp.stderr) > MAX_STDERR:
        cp.stderr = cp.stderr[-MAX_STDERR:]
    return cp


def _run_cancellable(cmd, tok, timeout, cwd, binary_stdout) -> subprocess.CompletedProcess:
    """Same contract as subprocess.run(capture_output=True), but polls the cancel token and kills the child."""
    check_cancel()
    kw = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False, cwd=cwd, env=child_env(), stdin=subprocess.DEVNULL)
    if not binary_stdout:
        kw.update(text=True, encoding="utf-8", errors="replace")
    p = subprocess.Popen(cmd, **kw)
    t0 = time.monotonic()
    try:
        while True:
            try:
                out, err = p.communicate(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                if tok.is_set():
                    p.kill()
                    p.communicate()
                    raise Cancelled("cancelado por la persona")
                if timeout is not None and time.monotonic() - t0 > timeout:
                    p.kill()
                    p.communicate()
                    raise subprocess.TimeoutExpired(cmd, timeout)
    except BaseException:
        if p.poll() is None:
            p.kill()
            p.communicate()
        raise
    cp = subprocess.CompletedProcess(cmd, p.returncode, out, err)
    if not binary_stdout and cp.stderr and len(cp.stderr) > MAX_STDERR:
        cp.stderr = cp.stderr[-MAX_STDERR:]
    return cp


def _inputs(files) -> list:
    out = []
    for f in files:
        if isinstance(f, tuple) and f[0] == "lavfi":  # internal generators only (anullsrc); never user text
            out += ["-f", "lavfi", "-i", f[1]]
        else:
            ap = os.path.abspath(os.fspath(f))
            out += ["-protocol_whitelist", "file,pipe", "-i", "file:" + ap]
    return out


def run_ffmpeg(args, inputs=(), post=(), **kw) -> subprocess.CompletedProcess:
    """ffmpeg <args> <whitelisted inputs> <post>. `args` are global/pre-input options, `post` the rest."""
    return run([ffmpeg_path(), "-hide_banner", "-nostdin", *args, *_inputs(inputs), *post], **kw)


def run_ffmpeg_graph(args, inputs, graph_file, post, **kw) -> subprocess.CompletedProcess:
    """Like run_ffmpeg with the filtergraph read from a file (cwd must hold it; relative name)."""
    r = run_ffmpeg(args, inputs, ["-/filter_complex", graph_file, *post], **kw)
    if r.returncode != 0 and "filter_complex" in r.stderr and ("Unrecognized" in r.stderr or "not found" in r.stderr):
        r = run_ffmpeg(args, inputs, ["-filter_complex_script", graph_file, *post], **kw)
    return r


def probe_media(path) -> dict:
    """ffprobe with the same whitelist; rejects every container outside ALLOWED_FORMATS."""
    ap = os.path.abspath(os.fspath(path))
    cp = run([ffprobe_path(), "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
              "-print_format", "json", "-show_format", "-show_streams", "-i", "file:" + ap], timeout=120)
    if cp.returncode != 0:
        raise MediaRejected("El archivo no es un video o audio valido (ffprobe lo rechazo).")
    try:
        info = json.loads(cp.stdout)
    except ValueError:
        raise MediaRejected("Respuesta de ffprobe ilegible.")
    names = set((info.get("format", {}).get("format_name") or "").split(","))
    if not names or not names <= ALLOWED_FORMATS:
        raise MediaRejected(f"Formato de contenedor no permitido: {sorted(names)}")
    return info


# ---------------------------------------------------------------- DeepFilterNet (voice cleanup, spike R2)
def deepfilter_path():
    """Absolute path of the pinned deep-filter binary, or None when it is not installed / not the pinned build.
    Search: BMEDIT_DEEPFILTER, <home>/bin, %LOCALAPPDATA%/bmedit/bin. The SHA-256 in tools.json must match."""
    pin = _load_pins().get("deep_filter", {})
    name, want = pin.get("file"), pin.get("sha256")
    if not name or not want:
        return None
    from . import home
    cands = []
    if os.environ.get("BMEDIT_DEEPFILTER"):
        cands.append(Path(os.environ["BMEDIT_DEEPFILTER"]))
    try:
        cands.append(home.home_dir() / "bin" / name)
    except ValueError:
        pass
    if os.environ.get("LOCALAPPDATA"):
        cands.append(Path(os.environ["LOCALAPPDATA"]) / "bmedit" / "bin" / name)
    for c in cands:
        if c.is_absolute() and not str(c).startswith("\\\\") and c.is_file():
            if _sha256(str(c)).lower() == want.lower():
                return str(c)
    return None


def run_deepfilter(wav_in, out_dir, timeout=1800) -> subprocess.CompletedProcess | None:
    """deep-filter -D -o <out_dir> <wav_in> (the model is inside the exe; no network). None if unavailable."""
    exe = deepfilter_path()
    if not exe:
        return None
    return run([exe, "-D", "-o", os.path.abspath(os.fspath(out_dir)), os.path.abspath(os.fspath(wav_in))], timeout=timeout)
