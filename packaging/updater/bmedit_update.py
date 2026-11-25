"""BMEdit updater prototype (R8). Separate, opt-in, stdlib only. The editor itself never calls it and never touches the network.

    python bmedit_update.py check    --install <dir> --source folder:<dir> --signers <allowed_signers>
    python bmedit_update.py apply    --install <dir> --source folder:<dir> --signers <allowed_signers> [--python <exe>]
    python bmedit_update.py rollback --install <dir>
    --source gh:<owner/repo>[@tag]   downloads the release assets with the `gh` CLI into a temp folder, then runs the SAME code path
                                     (only with --allow-network; the prototype has never run it).

Trust chain: release.json is signed with an Ed25519 key (OpenSSH `ssh-keygen -Y sign`, namespace bmedit-release); the public key ships
in the installer. A file is used only if (1) the signature verifies, (2) its SHA-256 equals the signed manifest, (3) it unpacks inside
an allow-listed folder. Swap = rename old folder to .update/backup, rename new folder in; any failure (or failed health check) restores.
Exit codes: 0 ok / nothing to do, 2 bad usage, 3 verification failed (nothing changed), 4 apply failed and rolled back.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

NAMESPACE = "bmedit-release"
PRINCIPAL = "release@barketing"
SSH_KEYGEN = os.environ.get("BMEDIT_SSH_KEYGEN") or r"C:\Windows\System32\OpenSSH\ssh-keygen.exe"
# Folders (relative to the install root) a component may replace. Anything else is refused even if the manifest is signed.
ALLOWED_DEST = re.compile(r"^(resources/(motor|python|bin|styles)|packs/[a-z0-9_-]{1,40})$")
MAX_UNPACKED = 8 * 2**30
SCHEMA = 1


class UpdateError(Exception):
    def __init__(self, msg: str, code: int = 3):
        super().__init__(msg)
        self.code = code


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def verify_signature(manifest: Path, sig: Path, signers: Path) -> None:
    if not Path(SSH_KEYGEN).exists():
        raise UpdateError(f"ssh-keygen no encontrado: {SSH_KEYGEN}")
    with open(manifest, "rb") as f:
        r = subprocess.run([SSH_KEYGEN, "-Y", "verify", "-f", str(signers), "-I", PRINCIPAL, "-n", NAMESPACE, "-s", str(sig)],
                           stdin=f, capture_output=True, timeout=30)
    if r.returncode != 0:
        raise UpdateError("firma del manifiesto invalida: " + (r.stderr or r.stdout).decode("utf-8", "replace").strip())


def load_manifest(src: Path, signers: Path) -> dict:
    m, s = src / "release.json", src / "release.json.sig"
    if not m.is_file() or not s.is_file():
        raise UpdateError("faltan release.json o release.json.sig en el origen")
    verify_signature(m, s, signers)  # verify the bytes BEFORE parsing them
    data = json.loads(m.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise UpdateError(f"schema no soportado: {data.get('schema')}")
    for c in data["components"]:
        if not re.fullmatch(r"[a-z0-9_-]{1,40}", c["name"]) or not re.fullmatch(r"[A-Za-z0-9._+-]{1,40}", c["version"]):
            raise UpdateError(f"nombre o version invalidos: {c['name']!r}")
        if not ALLOWED_DEST.match(c["dest"]):
            raise UpdateError(f"destino no permitido: {c['dest']!r}")
        if not re.fullmatch(r"[0-9a-f]{64}", c["sha256"]) or "/" in c["file"] or "\\" in c["file"]:
            raise UpdateError(f"entrada invalida: {c['name']}")
    return data


def installed_state(install: Path) -> dict:
    p = install / "installed.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"components": {}}


def plan(install: Path, manifest: dict) -> list[dict]:
    have = installed_state(install)["components"]
    return [c for c in manifest["components"] if have.get(c["name"]) != c["version"]]


def safe_extract(zpath: Path, dest: Path) -> None:
    total = 0
    with zipfile.ZipFile(zpath) as z:
        for i in z.infolist():
            name = PurePosixPath(i.filename.replace("\\", "/"))
            if name.is_absolute() or ".." in name.parts or ":" in i.filename:
                raise UpdateError(f"ruta peligrosa en el zip: {i.filename!r}")
            if (i.external_attr >> 16) & 0o170000 == 0o120000:
                raise UpdateError(f"enlace simbolico en el zip: {i.filename!r}")
            total += i.file_size
            if total > MAX_UNPACKED:
                raise UpdateError("el zip descomprimido excede el tope")
        z.extractall(dest)


def run_healthcheck(c: dict, install: Path, python: str | None) -> None:
    hc = c.get("healthcheck")
    if not hc:
        return
    py = python or str(install / "resources" / "python" / "python.exe")
    argv = [py if a == "@python" else (str(install / a[2:]) if a.startswith("@/") else a) for a in hc]
    r = subprocess.run(argv, capture_output=True, timeout=120, cwd=str(install))
    if r.returncode != 0:
        raise UpdateError(f"health check fallo ({c['name']}): " + (r.stderr or r.stdout).decode("utf-8", "replace")[-300:], 4)


def _index(install: Path) -> dict:
    p = install / ".update" / "backup" / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_index(install: Path, idx: dict) -> None:
    p = install / ".update" / "backup" / "index.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(idx, indent=1), encoding="utf-8")


def apply(install: Path, src: Path, signers: Path, python: str | None = None) -> list[str]:
    manifest = load_manifest(src, signers)
    todo = plan(install, manifest)
    if not todo:
        return []
    work = install / ".update"
    shutil.rmtree(work / "staging", ignore_errors=True)
    (work / "staging").mkdir(parents=True)
    (work / "backup").mkdir(exist_ok=True)
    # Phase 1: verify and unpack everything BEFORE touching the install. Any problem here changes nothing.
    for c in todo:
        f = src / c["file"]
        if not f.is_file() or f.stat().st_size != c["size"] or sha256_file(f) != c["sha256"]:
            raise UpdateError(f"hash o tamano distinto al manifiesto: {c['file']}")
        safe_extract(f, work / "staging" / c["name"])
    # Phase 2: swap with rollback. Only the previous version is kept (one level of undo).
    done: list[tuple[dict, Path | None, Path]] = []
    state = installed_state(install)
    idx = _index(install)
    try:
        for c in todo:
            dest = install / c["dest"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            old = state["components"].get(c["name"], "none")
            bak: Path | None = None
            if dest.exists():
                bak = work / "backup" / c["name"]
                shutil.rmtree(bak, ignore_errors=True)
                os.replace(dest, bak)
            os.replace(work / "staging" / c["name"], dest)
            done.append((c, bak, dest))
            run_healthcheck(c, install, python)
        new_state = {"components": {**state["components"], **{c["name"]: c["version"] for c, _, _ in done}}}
        for c, bak, _ in done:
            if bak is not None:
                idx[c["name"]] = {"dest": c["dest"], "version": state["components"].get(c["name"], "none")}
        _save_index(install, idx)
        tmp = install / "installed.json.tmp"
        tmp.write_text(json.dumps(new_state, indent=1), encoding="utf-8")
        os.replace(tmp, install / "installed.json")
    except Exception as e:
        for c, bak, dest in reversed(done):
            shutil.rmtree(dest, ignore_errors=True)
            if bak is not None:
                os.replace(bak, dest)
        shutil.rmtree(work / "staging", ignore_errors=True)
        raise UpdateError(f"fallo al aplicar, se restauro la version anterior: {e}", 4) from e
    shutil.rmtree(work / "staging", ignore_errors=True)
    return [f"{c['name']} {c['version']}" for c, _, _ in done]


def rollback(install: Path) -> list[str]:
    idx = _index(install)
    state = installed_state(install)
    out = []
    for name, info in list(idx.items()):
        bak = install / ".update" / "backup" / name
        if not bak.exists() or not ALLOWED_DEST.match(info["dest"]):
            continue
        dest = install / info["dest"]
        shutil.rmtree(dest, ignore_errors=True)
        os.replace(bak, dest)
        state["components"][name] = info["version"]
        out.append(f"{name} {info['version']}")
        del idx[name]
    _save_index(install, idx)
    (install / "installed.json").write_text(json.dumps(state, indent=1), encoding="utf-8")
    return out


def fetch_gh(spec: str, allow: bool) -> Path:
    if not allow:
        raise UpdateError("--source gh: requiere --allow-network (el editor nunca lo hace solo)", 2)
    repo, _, tag = spec.partition("@")
    tmp = Path(tempfile.mkdtemp(prefix="bmedit-rel-"))
    cmd = ["gh", "release", "download", *([tag] if tag else []), "--repo", repo, "--dir", str(tmp)]
    subprocess.run(cmd, check=True, timeout=3600)
    return tmp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "apply", "rollback"])
    ap.add_argument("--install", required=True)
    ap.add_argument("--source")
    ap.add_argument("--signers")
    ap.add_argument("--python")
    ap.add_argument("--allow-network", action="store_true")
    a = ap.parse_args(argv)
    install = Path(a.install).resolve()
    try:
        if a.cmd == "rollback":
            print("restaurado:", rollback(install) or "nada")
            return 0
        if not a.source or not a.signers:
            raise UpdateError("--source y --signers son obligatorios", 2)
        kind, _, rest = a.source.partition(":")
        src = Path(rest) if kind == "folder" else fetch_gh(rest, a.allow_network) if kind == "gh" else None
        if src is None:
            raise UpdateError("--source debe ser folder:<ruta> o gh:<repo>", 2)
        if a.cmd == "check":
            todo = plan(install, load_manifest(src, Path(a.signers)))
            print("pendiente:", [f"{c['name']} {c['version']}" for c in todo] or "nada")
            return 0
        print("aplicado:", apply(install, src, Path(a.signers), a.python) or "nada que hacer")
        return 0
    except UpdateError as e:
        print("ERROR:", e, file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
