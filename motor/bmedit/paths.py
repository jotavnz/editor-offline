"""Path confinement for Windows and POSIX (security review S-03).

Every path that comes from a project, a style pack, a CLI argument or a file name goes through here.
Rejected: absolute paths, UNC (\\\\server\\share), \\\\?\\ and \\\\.\\ prefixes, drive letters, ':' (NTFS
alternate data streams), '..' segments, reserved device names, trailing spaces or dots, wildcard
characters, and any symlink/junction/reparse point inside the confined tree. Comparison is case-insensitive."""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\Z")  # \Z, not $: a trailing newline is not a slug
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_BAD_CHARS = set('<>"|?*\x00') | {chr(i) for i in range(1, 32)}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class PathError(ValueError):
    """A path or name is unsafe or points outside its allowed base."""


def check_slug(value, what="slug"):
    if not isinstance(value, str) or not SLUG_RE.match(value) or value.split(".")[0] in RESERVED:
        raise PathError(f"{what} invalido: {value!r} (use minusculas, numeros y guiones)")
    return value


def _real(p) -> str:
    return os.path.normcase(os.path.realpath(os.fspath(p)))


def is_reparse(p) -> bool:
    """True for symlinks, junctions and other reparse points."""
    try:
        st = os.lstat(os.fspath(p))
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def _check_segment(seg: str, full: str) -> None:
    if seg == "":
        return
    if seg in ("..",):
        raise PathError(f"segmento '..' no permitido: {full!r}")
    if any(c in _BAD_CHARS for c in seg):
        raise PathError(f"caracter no permitido en la ruta: {full!r}")
    if ":" in seg:
        raise PathError(f"':' no permitido (flujos alternos NTFS): {full!r}")
    if seg != seg.rstrip(" .") and seg not in (".",):
        raise PathError(f"espacio o punto final no permitido: {full!r}")
    if seg.split(".")[0].lower() in RESERVED:
        raise PathError(f"nombre reservado de Windows: {full!r}")


def check_untrusted_relative(rel) -> str:
    s = os.fspath(rel)
    if not s:
        raise PathError("ruta vacia")
    norm = s.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        raise PathError(f"ruta absoluta, UNC o con unidad no permitida: {s!r}")
    for seg in norm.split("/"):
        _check_segment(seg, s)
    return norm


def _no_reparse_between(root: str, target: str) -> None:
    rel = os.path.relpath(target, root)
    cur = root
    if rel == ".":
        return
    for part in rel.split(os.sep):
        cur = os.path.join(cur, part)
        if os.path.lexists(cur) and is_reparse(cur):
            raise PathError(f"enlace o junction no permitido dentro de la carpeta: {part!r}")


def safe_join(root, rel) -> Path:
    """Join a RELATIVE untrusted path to `root`; result must stay inside `root`, with no links."""
    norm = check_untrusted_relative(rel)
    root_real = os.path.realpath(os.fspath(root))
    joined = os.path.join(root_real, *[p for p in norm.split("/") if p not in ("", ".")])
    if not is_inside(root_real, joined):
        raise PathError(f"la ruta sale de su carpeta base: {os.fspath(rel)!r}")
    _no_reparse_between(root_real, os.path.abspath(joined))
    return Path(joined)


def is_inside(base, candidate) -> bool:
    b, c = _real(base), _real(candidate)
    try:
        return os.path.commonpath([b, c]) == b
    except ValueError:  # different drives
        return False


def confine(root, path) -> Path:
    """An absolute path (e.g. recorded earlier) must already lie inside `root` with no links on the way."""
    s = os.fspath(path)
    if s.startswith("\\\\") or s.startswith("//") or "\x00" in s:
        raise PathError(f"ruta UNC o de dispositivo no permitida: {s!r}")
    if not os.path.isabs(s):
        return safe_join(root, s)
    root_real = os.path.realpath(os.fspath(root))
    if not is_inside(root_real, s):
        raise PathError(f"la ruta sale de su carpeta base: {s!r}")
    real = os.path.realpath(s)
    _no_reparse_between(root_real, os.path.abspath(s))
    return Path(real)


def check_local_root(path) -> Path:
    """A workspace/app root: existing local folder, not UNC, not a network drive, not a link."""
    s = os.fspath(path)
    if s.startswith("\\\\") or s.startswith("//") or "\x00" in s:
        raise PathError(f"las carpetas raiz deben ser locales (UNC rechazada): {s!r}")
    if not os.path.isabs(s):
        raise PathError(f"la carpeta raiz debe ser absoluta: {s!r}")
    if not os.path.isdir(s):
        raise PathError(f"la carpeta raiz no existe: {s!r}")
    if is_reparse(s):
        raise PathError(f"la carpeta raiz no puede ser un enlace: {s!r}")
    if is_remote_drive(s):
        raise PathError(f"unidad de red no permitida: {s!r}")
    return Path(os.path.realpath(s))


def is_remote_drive(path) -> bool:
    """True when the drive of `path` is a network drive (DRIVE_REMOTE). Windows only; one place, used for roots and clips."""
    if os.name != "nt":
        return False
    import ctypes
    drive = os.path.splitdrive(os.path.abspath(os.fspath(path)))[0] + "\\"
    return ctypes.windll.kernel32.GetDriveTypeW(drive) == 4  # DRIVE_REMOTE


def check_relative_asset(rel) -> str:
    """A relative path declared inside a style pack."""
    return check_untrusted_relative(rel)


def sanitize_filename(name: str) -> str:
    """Letters, digits, dot, dash and underscore only; never empty, never a reserved device name."""
    base = os.path.basename(str(name).replace("\\", "/"))
    clean = _SAFE_NAME_RE.sub("-", base).strip("-. ")
    clean = clean[:120] or "clip"
    if clean.split(".")[0].lower() in RESERVED:
        clean = "_" + clean
    return clean


CLIP_EXTS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
_CLIP_PATH = re.compile(r"[A-Za-z]:[\\/](?!.*[\\/]{2})[^\x00]+")


def check_clip_path(path: str) -> str:
    """The one path a request may carry: a clip the person chose. Read-only. Allow-list (S-1): a drive letter, then plain
    segments. NT prefixes, UNC, device paths, NTFS streams, network or mapped drives, reserved names and links
    anywhere on the way are all refused before any tool opens the file (an SMB path would leak the NTLM hash)."""
    if not isinstance(path, str) or "\x00" in path or not _CLIP_PATH.fullmatch(path):
        raise PathError("la ruta del clip debe ser local y absoluta, con letra de unidad (sin rutas de red ni de dispositivo)")
    if ":" in path[2:]:
        raise PathError("':' no permitido en la ruta del clip (flujos alternos NTFS)")
    segs = re.split(r"[\\/]", path[3:])
    for seg in segs:
        _check_segment(seg, path)
    if os.path.splitext(path)[1].lower() not in CLIP_EXTS:
        raise PathError("tipo de archivo no permitido (mp4, mov, m4v, mkv, webm o avi)")
    if is_remote_drive(path):
        raise PathError("unidad de red no permitida para el clip")
    cur = path[:3]
    for seg in segs:
        cur = os.path.join(cur, seg)
        if is_reparse(cur):
            raise PathError("enlaces o uniones no permitidos en la ruta del clip")
    if not os.path.isfile(path):
        raise FileNotFoundError("el clip no existe")
    real = os.path.realpath(path)
    if os.path.splitdrive(real)[0].lower() != path[:2].lower():
        raise PathError("la ruta del clip sale de su unidad")
    return path


_ABS_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|//)[^'\"\r\n]*")


def redact(text) -> str:
    """S-5: an absolute path (drive, UNC) in a message becomes its file name: no folders or client names from the tree."""
    def name(m):
        tail = re.split(r"[\\/]+", m.group(0).rstrip("\\/"))[-1]
        return tail[:80] or "<ruta>"
    return _ABS_PATH.sub(name, str(text))


