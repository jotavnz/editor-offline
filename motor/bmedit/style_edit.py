"""Style editor, engine side (Phase 3, task 3.E1; ADR-018 §1).

The engine validates, the app never decides: every save is checked against the closed schema `bmedit.style/1` (and the pack
rules of styles.load_pack), refused with a message per field, never "fixed" silently. Rules:
  - only packs inside the OPEN workspace are edited; the app's own packs (styles/) are duplicated first;
  - `base_version` is the version the person was editing: a different current version is a conflict;
  - every save bumps the patch version (1.2.0 -> 1.2.1) and keeps the previous style.json in historial/<version>.json;
    "Volver a esta version" restores one of them as a NEW version (nothing is overwritten);
  - a duplicate gets a new id, version 1.0.0 and its origin in provenance;
  - saving a style marked "sin revisar" (an import or a draft from a reference) records the review.
Writes are atomic (temp file in the same folder + os.replace); copies refuse links and oversized files."""
from __future__ import annotations

import copy
import datetime
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from . import schema, styles
from .paths import PathError, check_slug, is_inside, is_reparse, safe_join

UNREVIEWED = "sin revisar"
REVIEWED = "revisado"
HISTORY_DIR = "historial"
MAX_HISTORY = 100
MAX_PACK_FILES = 200
MAX_PACK_BYTES = 50 * 1024 * 1024
COPY_DIRS = ("fonts", "sfx", "luts", "assets")
CURRENT_SCHEMA = "bmedit.style/1"
_VERSION = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,6})\Z")


class StyleEditError(ValueError):
    """The change is not possible; the message is for the person."""


class StyleConflict(StyleEditError):
    """The style changed since the person opened it."""


class StyleFields(StyleEditError):
    """Values outside the schema: one message per field."""

    def __init__(self, errors):
        self.errors = errors
        super().__init__("; ".join(f"{e['path']}: {e['message']}" for e in errors[:6]))


# ------------------------------------------------------------------ schema versions
def migrate(data: dict) -> dict:
    """Converts an older style document to the current schema. Today there is only bmedit.style/1; a document without a
    schema name is treated as /1 (the first packs had it implicit). Anything else is refused clearly, never guessed."""
    d = copy.deepcopy(data)
    name = d.get("schema")
    if name in (None, CURRENT_SCHEMA):
        d["schema"] = CURRENT_SCHEMA
        return d
    raise StyleEditError(f"version de esquema de estilo no soportada: {str(name)[:40]} (esta version del programa usa {CURRENT_SCHEMA})")


def field_errors(data) -> list:
    """[{path, message}] for a style document; [] when it is valid. Does not touch the disk."""
    if not isinstance(data, dict):
        return [{"path": "$", "message": "se esperaba un objeto"}]
    out = []
    for e in schema.errors_for(data, schema.load_schema("style")):
        path, _, msg = e.partition(": ")
        out.append({"path": path, "message": msg or e})
    for fid, fcfg in (data.get("formats") or {}).items() if isinstance(data.get("formats"), dict) else []:
        if isinstance(fcfg, dict) and fcfg.get("hook_text") and "hook_text" not in data:
            out.append({"path": f"$.formats.{fid}.hook_text", "message": "el formato usa texto de gancho pero el estilo no define 'hook_text'"})
    return out[:200]


# ------------------------------------------------------------------ where a pack lives
def _bump(version: str) -> str:
    m = _VERSION.match(str(version))
    if not m:
        return "1.0.0"
    return f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"


def _workspace_base(ws: styles.Workspace, owner: str | None) -> Path:
    if owner:
        check_slug(owner, "cliente/marca")
        if not safe_join(ws.root, f"{ws.owners_dir}/{owner}").is_dir():
            raise StyleEditError(f"no existe {ws.owners_dir}/{owner} en este espacio")
        return safe_join(ws.root, f"{ws.owners_dir}/{owner}/estilo-video")
    if ws.kind == "office":
        raise StyleEditError("en la oficina un estilo se guarda en una marca: elija la marca")
    return safe_join(ws.root, "estilos-video")


def open_pack(ws, style_id: str, owner: str | None = None) -> tuple:
    """(Style, editable): editable only when the pack lives inside the open workspace."""
    st = styles.resolve_pack(style_id, ws, owner)
    return st, is_inside(os.path.realpath(ws.root), st.dir)


def get(ws, style_id: str, owner: str | None = None) -> dict:
    st, editable = open_pack(ws, style_id, owner)
    return {"style_id": st.id, "version": st.version, "editable": editable, "origin": "workspace" if editable else "app",
            "reviewed": (st.data.get("provenance") or {}).get("review") != UNREVIEWED, "data": st.data}


# ------------------------------------------------------------------ writing
def _write_json_atomic(path: Path, data) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".style-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".style-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _history(pack: Path) -> Path:
    h = pack / HISTORY_DIR
    if os.path.lexists(h) and is_reparse(h):
        raise StyleEditError("historial/ no puede ser un enlace")
    h.mkdir(exist_ok=True)
    return h


def save(ws, style_id: str, base_version: str, data, owner: str | None = None, now=None, mark_reviewed: bool = False) -> dict:
    st, editable = open_pack(ws, style_id, owner)
    if not editable:
        raise StyleEditError("los estilos incluidos en el programa no se editan: duplique este estilo y edite la copia")
    if st.version != base_version:
        raise StyleConflict(f"el estilo cambio mientras tanto (ahora es la version {st.version}): se recargo la ultima version")
    new = migrate(data)
    if new.get("id") != st.id:
        raise StyleEditError("el id del estilo no se cambia al guardar (use Duplicar)")
    new["version"] = _bump(st.version)
    new["scope"] = st.data.get("scope", ws.kind)
    prov = dict(new.get("provenance") or {})
    # F3-05: the review mark is a decision, never a side effect of saving: it changes only when asked (mark_reviewed); otherwise
    # the stored value stays, whatever the incoming document says
    current = (st.data.get("provenance") or {}).get("review")
    if mark_reviewed:
        prov["review"] = REVIEWED
    elif current is not None:
        prov["review"] = current
    else:
        prov.pop("review", None)
    prov["saved"] = (now or datetime.datetime.now()).isoformat(timespec="seconds")
    new["provenance"] = prov
    errs = field_errors(new)
    if errs:
        raise StyleFields(errs)
    pack = st.dir
    hist = _history(pack)
    original = (pack / "style.json").read_bytes()          # F3-06: the rollback restores exactly these bytes
    keep_old = hist / f"{st.version}.json"
    if os.path.lexists(keep_old) and is_reparse(keep_old):
        raise StyleEditError("el historial del estilo tiene un enlace: no se guarda")
    if not os.path.lexists(keep_old):
        keep_old.write_bytes(original)
    olds = sorted(hist.glob("*.json"), key=lambda p: p.stat().st_mtime)
    for p in olds[:-MAX_HISTORY]:
        p.unlink()
    _write_json_atomic(pack / "style.json", new)
    try:
        styles.load_pack(pack)            # fonts and pack rules still hold; otherwise go back to the previous version
    except styles.StyleError as e:
        _write_bytes_atomic(pack / "style.json", original)
        raise StyleEditError(f"el estilo no se pudo usar con esos valores: {e}")
    return {"style_id": st.id, "version": new["version"], "previous": st.version}


def history(ws, style_id: str, owner: str | None = None) -> list:
    st, editable = open_pack(ws, style_id, owner)
    h = st.dir / HISTORY_DIR
    if not editable or not h.is_dir() or is_reparse(h):
        return []
    out = []
    for p in h.glob("*.json"):
        if _VERSION.match(p.stem) and not is_reparse(p):
            out.append({"version": p.stem, "saved": datetime.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")})
    return sorted(out, key=lambda x: [int(n) for n in x["version"].split(".")], reverse=True)


def restore(ws, style_id: str, version: str, base_version: str, owner: str | None = None) -> dict:
    """'Volver a esta version': the old document is saved again as a NEW version (the current one goes to the history)."""
    if not _VERSION.match(str(version)):
        raise StyleEditError("version no valida")
    st, editable = open_pack(ws, style_id, owner)
    if not editable:
        raise StyleEditError("los estilos incluidos en el programa no tienen historial")
    f = st.dir / HISTORY_DIR / f"{version}.json"
    if not f.is_file() or is_reparse(f) or f.stat().st_size > styles.MAX_STYLE_BYTES:
        raise FileNotFoundError("esa version no esta en el historial")
    data = json.loads(f.read_text(encoding="utf-8"))
    data["id"] = st.id
    return save(ws, style_id, base_version, data, owner)


def _copy_tree(src: Path, dst: Path) -> None:
    files = total = 0
    for sub in COPY_DIRS:
        s = src / sub
        if not s.exists():
            continue
        if is_reparse(s):
            raise StyleEditError(f"{sub}/ del estilo es un enlace: no se copia")
        for root, dirs, names in os.walk(s):
            rp = Path(root)
            for dname in list(dirs):
                if is_reparse(rp / dname):
                    raise StyleEditError("el estilo tiene enlaces o uniones: no se copia")
            for n in names:
                fp = rp / n
                if is_reparse(fp) or not fp.is_file():
                    raise StyleEditError("el estilo tiene enlaces o archivos especiales: no se copia")
                files += 1
                total += fp.stat().st_size
                if files > MAX_PACK_FILES or total > MAX_PACK_BYTES:
                    raise StyleEditError("el estilo es demasiado grande para duplicarlo")
                out = dst / fp.relative_to(src)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(fp, out)


def duplicate(ws, style_id: str, new_id: str, name: str, owner: str | None = None, now=None) -> dict:
    check_slug(new_id, "id del estilo nuevo")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        raise StyleEditError("escriba un nombre de 1 a 80 caracteres")
    st, _ = open_pack(ws, style_id, owner)
    base = _workspace_base(ws, owner)
    base.mkdir(parents=True, exist_ok=True)
    dest = safe_join(base, new_id)
    if os.path.lexists(dest):
        raise FileExistsError(f"ya existe un estilo con el id {new_id}: elija otro")
    try:
        styles.resolve_pack(new_id, ws, owner)
        raise FileExistsError(f"ya existe un estilo con el id {new_id}: elija otro")
    except styles.StyleError:
        pass
    data = migrate(st.data)
    data.update(id=new_id, name=name.strip(), version="1.0.0", scope=ws.kind)
    prov = {k: v for k, v in (data.get("provenance") or {}).items() if k in ("review",)}
    prov["duplicated_from"] = f"{st.id}@{st.version}"
    prov["created"] = (now or datetime.datetime.now()).isoformat(timespec="seconds")
    data["provenance"] = prov
    errs = field_errors(data)
    if errs:
        raise StyleFields(errs)
    tmp = Path(tempfile.mkdtemp(prefix=".dup-", dir=base))
    try:
        _copy_tree(st.dir, tmp)
        _write_json_atomic(tmp / "style.json", data)
        os.rename(tmp, dest)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    try:
        new = styles.load_pack(dest)
    except styles.StyleError:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    rel = Path(os.path.relpath(dest, ws.root)).as_posix()
    return {"style_id": new.id, "name": new.data["name"], "version": new.version, "location": rel}


__all__ = ["StyleEditError", "StyleConflict", "StyleFields", "migrate", "field_errors", "get", "save", "history", "restore",
           "duplicate", "PathError"]
