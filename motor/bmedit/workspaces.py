"""Workspace registry (task 3.W1): BMEDIT_HOME/workspaces.json, written only by the engine.

A workspace is a LOCAL folder with a marker sub-folder: `clientes/` for the agency (turquoise) or `marcas/` for the FCB office
(amber). The engine is the authority on what may be registered:
  - an absolute path with a drive letter; no UNC, no NT or device prefixes, no NTFS streams, no '..', no reserved names;
  - not a network drive, not a drive root, no link or junction on the way (the folder, any parent, or the marker folder);
  - exactly one marker: a folder with both `clientes/` and `marcas/` is refused (it could not be told apart);
  - agency and office never overlap: the same folder, a folder inside a registered one or one that contains it are refused,
    including registered folders whose disk is not connected right now;
  - never the engine's own data folder.
Writes are atomic (temp file in the same folder, fsync, os.replace) and serialised by a lock. Entries whose folder is offline are
kept untouched by every write. Removing an entry never touches the folder. A corrupt file is moved aside, never deleted."""
from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

from . import home
from .paths import PathError, _check_segment, check_local_root, is_inside, is_reparse

WS_FILE = "workspaces.json"
LOCK_FILE = "workspaces.lock"
MAX_WORKSPACES = 20
MAX_LABEL = 60
MARKERS = {"agency": "clientes", "office": "marcas"}
KIND_NAMES = {"agency": "agencia", "office": "oficina"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
_DRIVE_PATH = re.compile(r"[A-Za-z]:[\\/][^\x00]*")
_OWNER_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\Z")
MAX_OWNER_SCAN = 2000
_lock = threading.RLock()


class WorkspaceError(ValueError):
    """The folder or the name cannot be registered; the message is for the person (Spanish, no full paths)."""


def _file() -> Path:
    return home.home_dir() / WS_FILE


# ------------------------------------------------------------------ reading
def _shape_ok(w) -> bool:
    return (isinstance(w, dict) and w.get("kind") in MARKERS and isinstance(w.get("id"), str) and ID_RE.match(w["id"]) is not None
            and isinstance(w.get("root"), str) and 0 < len(w["root"]) <= 1024 and "\x00" not in w["root"])


def _norm(w) -> dict:
    label = w.get("label")
    label = label.strip()[:MAX_LABEL] if isinstance(label, str) and label.strip() else w["id"]
    return {"id": w["id"], "kind": w["kind"], "root": w["root"], "label": label}


def _aside(p: Path, tag: str) -> Path:
    """A unique name next to the registry (W1-03: a second copy in the same second never overwrites the first)."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    n = 0
    while True:
        cand = p.with_name(f"{WS_FILE}.{tag}-{stamp}-{os.getpid()}" + (f"-{n}" if n else ""))
        if not os.path.lexists(cand):
            return cand
        n += 1


def read_raw(move_corrupt: bool = False) -> list:
    """Every well-formed entry, WITHOUT touching the folders (an offline disk keeps its entry). Duplicated ids keep the first.

    For display (`move_corrupt=False`) an unreadable file reads as empty. For a WRITE (`move_corrupt=True`):
      - a file that exists but cannot be read (antivirus lock, permissions) raises: writing would wipe the registry (W1-01);
      - a file that is not valid JSON is moved aside under a unique name, never deleted (W1-03);
      - if any entry is malformed or duplicated, a copy of the whole file is kept aside before it is rewritten (W1-02)."""
    p = _file()
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError):
        if move_corrupt:
            raise WorkspaceError("no se pudo leer el registro de espacios (quizas otro programa lo tiene abierto): intente de nuevo")
        return []
    try:
        data = json.loads(text)
        items = data.get("workspaces", []) if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValueError("forma inesperada")
    except ValueError:
        if move_corrupt:
            os.replace(p, _aside(p, "danado"))   # kept for the person to look at; never deleted
        return []
    out, seen = [], set()
    for w in items:
        if _shape_ok(w) and w["id"] not in seen:
            seen.add(w["id"])
            out.append(_norm(w))
    if move_corrupt and len(out) != len(items):
        import shutil
        shutil.copy2(p, _aside(p, "descartado"))   # entries that will not survive the rewrite stay readable here
    return out


@contextlib.contextmanager
def _locked():
    """W1-04: one writer at a time across PROCESSES too (the console launcher and `bmedit serve`): a lock file in the data folder,
    held with msvcrt on Windows (fcntl elsewhere) around read, validate and save. Waits up to ~10 s, then gives up."""
    d = home.home_dir()
    d.mkdir(parents=True, exist_ok=True)
    with _lock:
        f = open(d / LOCK_FILE, "a+b")
        try:
            got = False
            for _ in range(100):
                try:
                    if os.name == "nt":
                        import msvcrt
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    got = True
                    break
                except OSError:
                    time.sleep(0.1)
            if not got:
                raise WorkspaceError("otro programa esta cambiando los espacios en este momento: intente de nuevo")
            try:
                yield
            finally:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    try:
                        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                    except OSError:
                        pass
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        finally:
            f.close()


def available(w) -> bool:
    try:
        check_registered(w["kind"], w["root"])
        return True
    except (PathError, OSError, ValueError):
        return False


def list_public() -> list:
    """What the app may see: id, kind, label and whether the folder is reachable now. Never the path."""
    return [{"workspace_id": w["id"], "kind": w["kind"], "label": w["label"], "available": available(w)} for w in read_raw()]


# ------------------------------------------------------------------ validation
def check_label(label) -> str:
    if not isinstance(label, str):
        raise WorkspaceError("el nombre del espacio debe ser texto")
    s = unicodedata.normalize("NFC", label).strip()
    if not s:
        raise WorkspaceError("escriba un nombre para el espacio")
    if len(s) > MAX_LABEL:
        raise WorkspaceError(f"el nombre del espacio admite hasta {MAX_LABEL} caracteres")
    for ch in s:
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"):
            raise WorkspaceError("el nombre del espacio tiene caracteres no permitidos")
    return s


def _slug_id(label: str, taken: set) -> str:
    base = unicodedata.normalize("NFKD", label.lower()).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:32].strip("-") or "espacio"
    s, n = base, 2
    while s in taken:
        s = f"{base}-{n}"
        n += 1
    return s


def _check_shape(root) -> str:
    if not isinstance(root, str) or not root or len(root) > 1024 or "\x00" in root:
        raise WorkspaceError("elija una carpeta de esta PC")
    if not _DRIVE_PATH.fullmatch(root):
        raise PathError("la carpeta debe estar en una unidad local de esta PC (con letra de unidad; sin rutas de red ni de dispositivo)")
    if ":" in root[2:]:
        raise PathError("':' no permitido en la ruta (flujos alternos NTFS)")
    rest = re.split(r"[\\/]", root[3:])
    if any(seg == "" for seg in rest[:-1]):
        raise PathError("la ruta tiene separadores repetidos")
    for seg in rest:
        if seg in (".",):
            raise PathError("segmento '.' no permitido en la ruta")
        _check_segment(seg, root)
    if not [seg for seg in rest if seg]:
        raise WorkspaceError("no se puede usar la raiz de una unidad como espacio: elija la carpeta de la agencia o de la oficina")
    return root


def _no_links_on_the_way(root: str) -> None:
    cur = root[:3]
    for seg in [s for s in re.split(r"[\\/]", root[3:]) if s]:
        cur = os.path.join(cur, seg)
        if is_reparse(cur):
            raise PathError("enlace o union no permitido en la ruta de la carpeta")
    a = os.path.normcase(os.path.abspath(root))
    r = os.path.normcase(os.path.realpath(root))
    if a != r:
        raise PathError("la ruta de la carpeta pasa por un enlace o union")


def _owner_count(marker: Path) -> int:
    n = 0
    try:
        for i, p in enumerate(marker.iterdir()):
            if i >= MAX_OWNER_SCAN:
                break
            if _OWNER_RE.match(p.name) and not p.name.startswith("_") and p.is_dir() and not is_reparse(p):
                n += 1
    except OSError:
        return 0
    return n


def check_registered(kind: str, root) -> Path:
    """W1-05: a registered root is checked again when it is opened (the disk may have changed, or the file was edited by hand)."""
    _check_shape(root)
    real = check_local_root(root)
    _no_links_on_the_way(root)
    _check_markers(kind, real)
    return real


def _check_markers(kind: str, real: Path) -> None:
    want, other = MARKERS[kind], MARKERS["office" if kind == "agency" else "agency"]
    marker, wrong = real / want, real / other
    if os.path.lexists(marker) and is_reparse(marker):
        raise WorkspaceError(f"la carpeta {want}/ de este espacio es un enlace o union: no se admite")
    if not marker.is_dir():
        hint = f" Tiene {other}/: quizas es de la {KIND_NAMES['office' if kind == 'agency' else 'agency']}." if wrong.is_dir() else ""
        raise WorkspaceError(f"esta carpeta no tiene {want}/: no parece la carpeta de la {KIND_NAMES[kind]}.{hint}")
    if os.path.lexists(wrong):
        raise WorkspaceError(f"esta carpeta tiene {want}/ y {other}/ a la vez: no se sabe si es de la agencia o de la oficina, "
                             "y las dos deben quedar separadas")


def validate_root(kind: str, root, existing: list, ignore_id: str | None = None) -> Path:
    """Returns the real path of a folder that may be registered as `kind`, or raises with a message for the person."""
    if kind not in MARKERS:
        raise WorkspaceError("tipo de espacio desconocido")
    _check_shape(root)
    real = check_local_root(root)          # exists, absolute, not UNC, not a link itself, not a network drive
    _no_links_on_the_way(root)
    _check_markers(kind, real)
    data = home.home_dir()
    if is_inside(data, real) or is_inside(real, data):
        raise WorkspaceError("esa carpeta es (o contiene) la carpeta de datos del programa: elija la de la agencia o la de la oficina")
    for w in existing:
        if w["id"] == ignore_id:
            continue
        name = f"«{w['label']}» ({KIND_NAMES[w['kind']]})"
        if is_inside(w["root"], real) and is_inside(real, w["root"]):
            raise WorkspaceError(f"esa carpeta ya esta registrada como {name}")
        if is_inside(w["root"], real):
            raise WorkspaceError(f"esa carpeta esta dentro del espacio {name}: los espacios no pueden quedar uno dentro de otro")
        if is_inside(real, w["root"]):
            raise WorkspaceError(f"esa carpeta contiene el espacio {name}: los espacios no pueden quedar uno dentro de otro")
    return real


# ------------------------------------------------------------------ writing
def save(entries: list) -> None:
    p = _file()
    p.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps({"workspaces": [{"id": w["id"], "kind": w["kind"], "root": w["root"], "label": w["label"]} for w in entries]},
                      indent=2, ensure_ascii=False)
    fd, tmp = tempfile.mkstemp(prefix=".workspaces-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def check(kind: str, root) -> dict:
    """Validation only (nothing is written): the folder's NAME, how many clients or brands it has and a suggested label."""
    with _lock:
        real = validate_root(kind, root, read_raw())   # read only: no lock file needed
    name = real.name[:200]
    return {"name": name, "owners": _owner_count(real / MARKERS[kind]), "suggested_label": (name.strip() or KIND_NAMES[kind].capitalize())[:MAX_LABEL]}


def add(kind: str, root, label) -> dict:
    with _locked():
        entries = read_raw(move_corrupt=True)
        if len(entries) >= MAX_WORKSPACES:
            raise WorkspaceError(f"ya hay {MAX_WORKSPACES} espacios registrados (es el maximo): quite uno antes de agregar otro")
        clean = check_label(label)
        if any(w["label"].casefold() == clean.casefold() for w in entries):
            raise WorkspaceError("ya hay un espacio con ese nombre: use otro")
        real = validate_root(kind, root, entries)
        entry = {"id": _slug_id(clean, {w["id"] for w in entries}), "kind": kind, "root": str(real), "label": clean}
        save([*entries, entry])
    return {"workspace_id": entry["id"], "kind": kind, "label": clean}


def remove(ws_id: str) -> dict:
    """Takes the entry out of the registry. The folder and everything in it stay exactly as they are."""
    with _locked():
        entries = read_raw(move_corrupt=True)
        hit = next((w for w in entries if w["id"] == ws_id), None)
        if hit is None:
            raise FileNotFoundError("espacio desconocido")
        save([w for w in entries if w["id"] != ws_id])
    return {"workspace_id": hit["id"], "kind": hit["kind"], "label": hit["label"]}


def rename(ws_id: str, label) -> dict:
    with _locked():
        entries = read_raw(move_corrupt=True)
        hit = next((w for w in entries if w["id"] == ws_id), None)
        if hit is None:
            raise FileNotFoundError("espacio desconocido")
        clean = check_label(label)
        if any(w["id"] != ws_id and w["label"].casefold() == clean.casefold() for w in entries):
            raise WorkspaceError("ya hay un espacio con ese nombre: use otro")
        hit["label"] = clean
        save(entries)
    return {"workspace_id": hit["id"], "kind": hit["kind"], "label": clean}
