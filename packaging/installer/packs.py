"""BMEdit component packs (.bmpkg): the Whisper models and the shared sound/LUT library (task 2.7, ADR-017, R8 section 2).

They do not fit in the NSIS base installer (~2 GB limit), so they travel next to it:
    BMEdit-Setup-<version>.exe
    componentes/bmedit-<name>-<version>.bmpkg
The installer (elevated in per-machine mode) runs this script with the embedded Python of the install:
    python -I -B packs.py install   --index packs.json --layout layout.json --install-dir <INSTDIR> --source <folder of the setup>
    python -I -B packs.py verify    --index packs.json --layout layout.json --install-dir <INSTDIR>
    python -I -B packs.py uninstall --layout layout.json --install-dir <INSTDIR>

Trust: only `packs.json` embedded in the installer (written at build time) is trusted. A pack is applied only when its size
and SHA-256 match that index, and each file inside matches the per-file SHA-256 of its pack.json. Nothing is downloaded.
Data root (layout.json): "programdata" = %ProgramData%\\BMEdit, made read-only for users (per-machine); "install" =
<install>\\data (per-user TEST build). Uninstall removes only the files this script recorded; it never deletes a folder
that still holds anything else (workspaces, projects and user files are never touched).

Stdlib only. Exit codes: 0 ok, 2 usage, 5 some pack missing next to the installer, 6 a pack or file failed verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

PACK_SCHEMA = "bmedit.pack/1"
INDEX_SCHEMA = "bmedit.packs/1"
LAYOUT_SCHEMA = "bmedit.layout/1"
RECORD = "installed-packs.json"
DESTS = ("models", "library")
EXIT_OK, EXIT_USAGE, EXIT_MISSING, EXIT_BAD = 0, 2, 5, 6
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
VERSION_RE = re.compile(r"^[0-9A-Za-z.+-]{1,40}$")
FILE_RE = re.compile(r"^bmedit-[a-z0-9-]{1,40}-[0-9A-Za-z.+-]{1,40}\.bmpkg$")
PART_RE = re.compile(r"^[A-Za-z0-9 _.()+-]{1,120}$")
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
MAX_FILES = 20000
MAX_FILE = 4 * 2**30
MAX_MANIFEST = 8 * 2**20
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
# Well-known SIDs (language-independent): SYSTEM, Administrators, Users, Authenticated Users
ACL_GRANTS = ["*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-32-545:(OI)(CI)RX", "*S-1-5-11:(OI)(CI)RX"]
# The same, as a security descriptor applied atomically when the data root is created: owner Administrators, protected DACL.
ROOT_SDDL = "O:BAG:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)(A;OICI;0x1200a9;;;AU)"
ADMIN_OWNERS = ("S-1-5-32-544", "S-1-5-18")


class PackError(RuntimeError):
    pass


# ---------------------------------------------------------------- helpers
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel(rel: str) -> str:
    """A relative POSIX path made of plain names: no drive, no root, no '..', no backslash, no ADS, no device names."""
    if not isinstance(rel, str) or not rel or len(rel) > 240 or rel.startswith("/") or "\\" in rel or ":" in rel:
        raise PackError(f"nombre no permitido: {rel!r}")
    parts = rel.split("/")
    for part in parts:
        if part in ("", ".", "..") or not PART_RE.match(part) or part.endswith((".", " ")) \
                or part.split(".")[0].lower() in RESERVED:
            raise PackError(f"nombre no permitido: {rel!r}")
    return rel


def is_reparse(p: Path) -> bool:
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) or stat.S_ISLNK(st.st_mode)


def _no_reparse_below(root: Path) -> None:
    """Refuse a data folder that holds links or junctions anywhere (a user could plant one before the elevated install)."""
    if not root.exists():
        return
    if is_reparse(root):
        raise PackError(f"{root} es un enlace o una union")
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for n in dirnames + filenames:
            if is_reparse(Path(dirpath) / n):
                raise PackError(f"hay un enlace o una union dentro de {root}: {n}")


def _write_json(p: Path, data: dict) -> None:
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------- build (packaging machine)
def build_pack(name: str, version: str, dest: str, files: dict, out: Path, expected: dict | None = None) -> dict:
    """Write a deterministic, uncompressed pack. `files` maps the relative name inside the pack to a source file;
    `expected` (optional) pins the SHA-256 each source must have. Returns the index entry for packs.json."""
    if not NAME_RE.match(name) or not VERSION_RE.match(version) or dest not in DESTS:
        raise PackError("nombre, version o destino de componente no validos")
    entries = {}
    for rel in sorted(files):
        safe_rel(rel)
        src = Path(files[rel])
        if not src.is_file() or is_reparse(src):
            raise PackError(f"falta el archivo de origen {src}")
        h = sha256_file(src)
        if expected and expected.get(rel, h).lower() != h:
            raise PackError(f"{rel}: el SHA-256 no coincide con el fijado ({h})")
        entries[rel] = {"sha256": h, "size": src.stat().st_size}
    manifest = {"schema": PACK_SCHEMA, "name": name, "version": version, "dest": dest, "files": entries}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        zi = zipfile.ZipInfo("pack.json", FIXED_TIME)
        zi.external_attr = 0o644 << 16
        z.writestr(zi, json.dumps(manifest, indent=1, sort_keys=True).encode("utf-8"))
        for rel in sorted(entries):
            zi = zipfile.ZipInfo(rel, FIXED_TIME)
            zi.external_attr = 0o644 << 16
            zi.file_size = entries[rel]["size"]
            with open(files[rel], "rb") as src, z.open(zi, "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    os.replace(tmp, out)
    return {"name": name, "version": version, "dest": dest, "file": out.name, "sha256": sha256_file(out),
            "size": out.stat().st_size, "files": {k: v["sha256"] for k, v in entries.items()},
            "content_bytes": sum(e["size"] for e in entries.values())}


def write_index(entries: list, path: Path) -> None:
    for e in entries:
        if not FILE_RE.match(e["file"]):
            raise PackError(f"nombre de archivo de componente no valido: {e['file']}")
    _write_json(Path(path), {"schema": INDEX_SCHEMA, "packs": entries})


# ---------------------------------------------------------------- install side
def load_index(path: Path) -> list:
    try:
        idx = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PackError(f"indice de componentes ilegible: {e}")
    if idx.get("schema") != INDEX_SCHEMA or not isinstance(idx.get("packs"), list):
        raise PackError("indice de componentes no valido")
    for e in idx["packs"]:
        if not (NAME_RE.match(str(e.get("name"))) and FILE_RE.match(str(e.get("file"))) and e.get("dest") in DESTS
                and VERSION_RE.match(str(e.get("version"))) and re.fullmatch(r"[0-9a-f]{64}", str(e.get("sha256")))
                and isinstance(e.get("size"), int) and isinstance(e.get("files"), dict) and e["files"]
                and len(e["files"]) <= MAX_FILES
                and all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h) for h in e["files"].values())):
            raise PackError("entrada de componente no valida")
        for rel in e["files"]:
            safe_rel(rel)
    return idx["packs"]


def system_dir() -> str:
    """System32 from GetSystemDirectoryW, never from SystemRoot/windir: the elevated installer inherits the user's
    HKCU\Environment, which the user can write (security sign-off 2.7, I-2)."""
    import ctypes
    buf = ctypes.create_unicode_buffer(520)
    n = ctypes.WinDLL("kernel32", use_last_error=True).GetSystemDirectoryW(buf, len(buf))
    if not n or n >= len(buf) or not Path(buf.value).is_absolute():
        raise PackError("no se pudo leer la carpeta del sistema")
    return buf.value


def program_data_dir() -> str:
    """%ProgramData% from SHGetKnownFolderPath(FOLDERID_ProgramData), never from the environment (I-2)."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]
    # FOLDERID_ProgramData {62AB5D82-FDC1-4DC3-A9DD-070D1D495D97}
    fid = GUID(0x62AB5D82, 0xFDC1, 0x4DC3, (ctypes.c_ubyte * 8)(0xA9, 0xDD, 0x07, 0x0D, 0x1D, 0x49, 0x5D, 0x97))
    out = ctypes.c_wchar_p()
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32", use_last_error=True)
    shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
    shell32.SHGetKnownFolderPath.restype = ctypes.c_long
    # KF_FLAG_DONT_VERIFY (0x4000) | KF_FLAG_NO_ALIAS (0x1000): the registered path, no environment expansion by us
    hr = shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0x5000, None, ctypes.byref(out))
    try:
        if hr != 0 or not out.value or not Path(out.value).is_absolute():
            raise PackError(f"no se pudo leer la carpeta ProgramData (0x{hr & 0xFFFFFFFF:08x})")
        value = out.value
    finally:
        ole32.CoTaskMemFree(out)
    # The registered value is "%SystemDrive%\ProgramData", expanded with the process environment. The drive of System32
    # (GetSystemDirectoryW) does not depend on the environment: anything other than <that drive>\ProgramData is refused.
    expected = os.path.join(os.path.splitdrive(system_dir())[0] + os.sep, "ProgramData")
    if os.path.normcase(os.path.normpath(value)) != os.path.normcase(expected):
        raise PackError(f"ProgramData inesperado: {value} (se esperaba {expected})")
    return expected


def icacls_path() -> Path:
    return Path(system_dir()) / "icacls.exe"


def data_root(layout: Path, install_dir: Path, program_data: str | None = None) -> Path:
    """`program_data` is for tests; the installer always uses the known folder (program_data_dir)."""
    try:
        lay = json.loads(Path(layout).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PackError("layout.json ilegible")
    if lay.get("schema") != LAYOUT_SCHEMA or lay.get("data") not in ("programdata", "install"):
        raise PackError("layout.json no valido")
    if lay["data"] == "install":
        return Path(install_dir) / "data"
    pd = program_data if program_data is not None else program_data_dir()
    if not pd or not Path(pd).is_absolute():
        raise PackError("ProgramData no esta definido")
    return Path(pd) / "BMEdit"


# ---------------------------------------------------------------- per-machine data root (elevated)
def _owner_sid(p: Path) -> str | None:
    """Owner SID of a file or folder (Windows), None if it cannot be read."""
    import ctypes
    from ctypes import wintypes
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
    rc = advapi.GetNamedSecurityInfoW(ctypes.c_wchar_p(str(p)), 1, 1, ctypes.byref(owner), None, None, None, ctypes.byref(sd))
    if rc != 0:
        return None
    try:
        s = wintypes.LPWSTR()
        if not advapi.ConvertSidToStringSidW(owner, ctypes.byref(s)):
            return None
        try:
            return s.value
        finally:
            kernel.LocalFree(s)
    finally:
        kernel.LocalFree(sd)


def _create_secure_dir(p: Path) -> None:
    """CreateDirectoryW with ROOT_SDDL: the folder never exists, even for a moment, with the ProgramData permissions
    (where Users may create files and folders)."""
    import ctypes
    from ctypes import wintypes
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    class SA(ctypes.Structure):
        _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", wintypes.BOOL)]
    sd = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(ctypes.c_wchar_p(ROOT_SDDL), 1, ctypes.byref(sd), None):
        raise PackError(f"no se pudo preparar el descriptor de seguridad ({ctypes.get_last_error()})")
    try:
        sa = SA(ctypes.sizeof(SA), sd, False)
        if not kernel.CreateDirectoryW(ctypes.c_wchar_p(str(p)), ctypes.byref(sa)):
            err = ctypes.get_last_error()
            if err == 183:
                raise FileExistsError(str(p))
            raise PackError(f"no se pudo crear {p} ({err})")
    finally:
        kernel.LocalFree(sd)


def lock_acl(root: Path, log=print) -> None:
    """Re-lock an existing Administrators-owned root: no inheritance, users read-only, then the owner of every entry
    (last, so nothing created in between can stay user-owned). icacls by absolute path; /L acts on links, not targets."""
    icacls = icacls_path()   # GetSystemDirectoryW, not SystemRoot (I-2)
    for args in (["/inheritance:r", "/grant:r", *ACL_GRANTS, "/Q"], ["/setowner", "*S-1-5-32-544", "/T", "/C", "/L", "/Q"]):
        r = subprocess.run([str(icacls), str(root), *args], capture_output=True, text=True)
        if r.returncode != 0:
            raise PackError(f"icacls {args[0]} fallo: {(r.stdout + r.stderr).strip()[:300]}")
    log(f"[acl] {root}: propietario Administradores, solo lectura para usuarios")


_OPS = {"owner": _owner_sid, "create": _create_secure_dir, "lock": lock_acl}


def secure_root(root: Path, *, log=print, ops=None) -> None:
    """Per-machine data root. A folder (or link) not owned by Administrators/SYSTEM was not made by this installer: it is
    moved aside untouched (anyone may create folders in ProgramData before the elevated install runs). A missing root is
    created with the locked descriptor in one call; an existing Administrators-owned root is re-locked."""
    ops = {**_OPS, **(ops or {})}
    root = Path(root)
    for attempt in range(3):
        if os.path.lexists(root):
            if is_reparse(root) or ops["owner"](root) not in ADMIN_OWNERS:
                aside = root.with_name(f"{root.name}.apartado-{os.getpid()}-{attempt}")
                os.rename(root, aside)
                log(f"[aviso] {root} no lo creo el instalador (enlace o de otro propietario): se aparto como {aside.name}")
                continue
            ops["lock"](root)
            return
        try:
            ops["create"](root)
            return
        except FileExistsError:
            continue
    raise PackError(f"no se pudo preparar {root}")


def _read_record(root: Path) -> dict:
    p = root / RECORD
    if not p.is_file() or is_reparse(p):
        return {"schema": "bmedit.installed-packs/1", "packs": {}}
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(rec.get("packs"), dict):
            return rec
    except ValueError:
        pass
    return {"schema": "bmedit.installed-packs/1", "packs": {}}


def _copy_hashed(src: Path, dst: Path, limit: int) -> tuple:
    """One pass: copy and hash. The copy (inside the data root) is what gets checked and extracted, so changing the
    source after the check changes nothing."""
    h, n = hashlib.sha256(), 0
    with open(src, "rb") as f, open(dst, "xb") as out:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            n += len(chunk)
            if n > limit:
                raise PackError("el componente es mas grande de lo que fija el instalador")
            h.update(chunk)
            out.write(chunk)
    return h.hexdigest(), n


def _extract_verified(pack_file: Path, entry: dict, stage: Path) -> dict:
    """Extract into `stage`. pack.json must agree with the trusted index entry (name, version, dest, the exact file list and
    every SHA-256), and every extracted file must match its SHA-256."""
    with zipfile.ZipFile(pack_file) as z:
        infos = z.infolist()
        if not infos or infos[0].filename != "pack.json" or infos[0].file_size > MAX_MANIFEST:
            raise PackError("el componente no empieza con pack.json")
        if any(i.flag_bits & 1 for i in infos):
            raise PackError("el componente trae archivos cifrados")
        man = json.loads(z.read("pack.json").decode("utf-8"))
        if man.get("schema") != PACK_SCHEMA or man.get("name") != entry["name"] or man.get("dest") != entry["dest"] \
                or man.get("version") != entry["version"] or not isinstance(man.get("files"), dict):
            raise PackError("pack.json no corresponde al componente esperado")
        want = {safe_rel(k): v for k, v in man["files"].items()}
        if {k: str(v.get("sha256", "")).lower() for k, v in want.items()} != entry["files"]:
            raise PackError("la lista de archivos o sus SHA-256 no coinciden con los que fija el instalador")
        members = {i.filename: i for i in infos[1:]}
        if set(members) != set(want) or len(members) != len(infos) - 1:
            raise PackError("el componente trae archivos que su pack.json no declara (o le faltan)")
        for rel in sorted(want):
            info, size, digest = members[rel], int(want[rel]["size"]), entry["files"][rel]
            if info.file_size != size or size > MAX_FILE or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise PackError(f"{rel}: tamano o compresion inesperados")
            target = stage.joinpath(*rel.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            h, n = hashlib.sha256(), 0
            with z.open(info) as src, open(target, "xb") as dst:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    n += len(chunk)
                    if n > size:
                        raise PackError(f"{rel}: mas datos de los declarados")
                    h.update(chunk)
                    dst.write(chunk)
            if n != size or h.hexdigest() != digest:
                raise PackError(f"{rel}: el SHA-256 no coincide")
        return man


def _installed_ok(root: Path, rec: dict, e: dict) -> bool:
    """The same version of this pack is already in place and every file still matches the trusted hashes."""
    p = rec["packs"].get(e["name"])
    if not p or p.get("version") != e["version"] or p.get("dest") != e["dest"] or p.get("files") != e["files"]:
        return False
    for rel, digest in e["files"].items():
        f = (root / e["dest"]).joinpath(*rel.split("/"))
        if not f.is_file() or is_reparse(f) or sha256_file(f) != digest:
            return False
    return True


def _clear(p: Path) -> None:
    if p.is_dir() and not is_reparse(p):
        shutil.rmtree(p)
    elif os.path.lexists(p):
        os.unlink(p)


def install(index_path, source_dir, root, *, lock_acl: bool = False, log=print, ops=None) -> int:
    root = Path(root)
    try:
        entries = load_index(index_path)
        if lock_acl:
            secure_root(root, log=log, ops=ops)
        else:
            _no_reparse_below(root)
            root.mkdir(parents=True, exist_ok=True)
        _no_reparse_below(root)
    except (PackError, OSError) as ex:
        log(f"[error] {ex}. No se instalo ningun componente.")
        return EXIT_BAD
    rec = _read_record(root)
    missing = bad = 0
    for e in entries:
        try:
            if _installed_ok(root, rec, e):
                log(f"[ya instalado] {e['name']} {e['version']}: archivos verificados, no se copia de nuevo")
                continue
        except (OSError, PackError):
            pass
        f = Path(source_dir) / "componentes" / e["file"]
        if not f.is_file():
            log(f"[falta] {e['file']} (no esta en 'componentes' junto al instalador)")
            missing += 1
            continue
        stage = root / f".{e['name']}.nuevo"
        copy = root / f".{e['name']}.bmpkg"
        try:
            _clear(stage)
            _clear(copy)
            if is_reparse(f):
                raise PackError("el componente es un enlace")
            digest, size = _copy_hashed(f, copy, e["size"])
            if size != e["size"] or digest != e["sha256"]:
                raise PackError("tamano o SHA-256 distinto del que fija el instalador")
            stage.mkdir()
            man = _extract_verified(copy, e, stage)
            dest = root / e["dest"]
            _no_reparse_below(dest)
            for rel in sorted(man["files"]):
                target = dest.joinpath(*rel.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                if is_reparse(target) or is_reparse(target.parent):
                    raise PackError(f"{rel}: el destino es un enlace")
                os.replace(stage.joinpath(*rel.split("/")), target)
            old = rec["packs"].get(e["name"], {})
            old_dest = old.get("dest") if old.get("dest") in DESTS else e["dest"]
            keep = set(e["files"]) if old_dest == e["dest"] else set()
            for rel in set(old.get("files", {})) - keep:
                _remove_file(root / old_dest, rel)
            rec["packs"][e["name"]] = {"version": e["version"], "dest": e["dest"], "file": e["file"], "files": dict(e["files"])}
            _write_json(root / RECORD, rec)
            log(f"[ok] {e['name']} {e['version']}: {len(e['files'])} archivos en {dest}")
        except (PackError, OSError, ValueError, TypeError, RuntimeError, zipfile.BadZipFile, KeyError) as ex:
            log(f"[error] {e['file']}: {ex}. No se instalo este componente.")
            bad += 1
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            try:
                copy.unlink()
            except OSError:
                pass
    return EXIT_BAD if bad else EXIT_MISSING if missing else EXIT_OK


def verify(index_path, root, *, log=print) -> int:
    root = Path(root)
    try:
        entries = load_index(index_path)
        _no_reparse_below(root)
    except PackError as ex:
        log(f"[error] {ex}")
        return EXIT_BAD
    log(f"[raiz] {root}")
    rec = _read_record(root)
    status = EXIT_OK
    for e in entries:
        p = rec["packs"].get(e["name"])
        if not p:
            log(f"[falta] {e['name']}")
            status = max(status, EXIT_MISSING)
            continue
        if p.get("version") != e["version"] or p.get("files") != e["files"]:
            log(f"[error] {e['name']}: lo instalado no es la version que fija este instalador")
            status = EXIT_BAD
            continue
        broken = []
        for rel, digest in sorted(e["files"].items()):
            f = (root / e["dest"]).joinpath(*rel.split("/"))
            if not f.is_file() or sha256_file(f) != digest:
                broken.append(rel)
        if broken:
            log(f"[error] {e['name']}: {len(broken)} archivos faltan o no coinciden (p. ej. {broken[0]})")
            status = EXIT_BAD
        else:
            log(f"[ok] {e['name']} {e['version']}: {len(e['files'])} archivos verificados")
    return status


def _remove_file(base: Path, rel: str) -> None:
    f = base.joinpath(*safe_rel(rel).split("/"))
    if f.is_file() and not is_reparse(f) and not is_reparse(f.parent):
        f.unlink()


def _prune_empty(root: Path) -> None:
    """Remove folders left empty below and including `root` (bottom-up), never through a link, never a folder with content."""
    for dirpath, _dirs, _files in sorted(os.walk(root, followlinks=False), key=lambda t: -len(t[0])):
        d = Path(dirpath)
        if not is_reparse(d):
            try:
                d.rmdir()   # fails (and is skipped) unless empty
            except OSError:
                pass


def uninstall(root, *, log=print) -> int:
    root = Path(root)
    if not root.is_dir() or is_reparse(root):
        log(f"[nada] {root} no existe")
        return EXIT_OK
    rec = _read_record(root)
    n = 0
    for name, p in rec["packs"].items():
        if p.get("dest") not in DESTS:
            continue
        for rel in p.get("files", {}):
            try:
                _remove_file(root / p["dest"], rel)
                n += 1
            except (PackError, OSError) as ex:
                log(f"[aviso] {name}: {rel}: {ex}")
    try:
        if (root / RECORD).is_file():
            (root / RECORD).unlink()
    except OSError:
        pass
    _prune_empty(root)
    log(f"[ok] {n} archivos de componentes quitados; lo demas no se toca")
    return EXIT_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="packs.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("install", "verify", "uninstall"):
        s = sub.add_parser(c)
        s.add_argument("--layout", required=True)
        s.add_argument("--install-dir", required=True)
        if c != "uninstall":
            s.add_argument("--index", required=True)
        if c == "install":
            s.add_argument("--source", required=True, help="carpeta del instalador (con 'componentes')")
            s.add_argument("--lock-acl", action="store_true", help="solo lectura para usuarios (instalacion por maquina)")
    a = ap.parse_args(argv)
    try:
        root = data_root(Path(a.layout), Path(a.install_dir))
        if a.cmd == "install":
            return install(Path(a.index), Path(a.source), root, lock_acl=a.lock_acl)
        if a.cmd == "verify":
            return verify(Path(a.index), root)
        return uninstall(root)
    except PackError as ex:
        print(f"[error] {ex}")
        return EXIT_BAD


if __name__ == "__main__":
    sys.exit(main())
