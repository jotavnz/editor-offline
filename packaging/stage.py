"""Build the staging tree that electron-builder packs, plus the component packs (task 2.7, ADR-017, R8).

    python -I packaging/stage.py [--python-zip PATH] [--allow-dirty] [--skip-app-build] [--skip-packs]

Release builds come only from a clean git HEAD (security sign-off Q-9): app/, motor/, styles/, library/ and packaging/ must
have no uncommitted or untracked files, the app bundle is rebuilt from that tree, and the engine, the generic style and the
library catalog are taken from `git archive HEAD`. `--allow-dirty` exists for local experiments only: it is recorded in
BUILD.json and `node build.mjs machine` refuses such a staging tree.

Output (git-ignored):  packaging/staging/
  app/              package.json + out/ (compiled app, rebuilt here)
  res/python/       official embeddable CPython (zip and python.exe pinned in pins.json) + engine wheels (hashed lockfile, offline)
  res/motor/        engine source from git HEAD (no tests) + tools.json
  res/styles/       generic base style from git HEAD
  res/library/      library catalog (sounds.json, luts.json) from git HEAD; the files themselves go in the library pack
  res/bin/          ffmpeg, ffprobe, deep-filter, whisper-vulkan, realesrgan, rife (every file SHA-256 checked against motor/tools.json)
  res/installer/    firewall.ps1, packs.py, packs.json (trusted pack index), pins.json
  res/BUILD.json    commit, clean-tree flag, date, hashes of every pin file
  componentes/      bmedit-<pack>-<version>.bmpkg (models, library) + packs.json: copied NEXT TO the installer exe
Nothing is downloaded except (once) the python.org zip, verified against pins.json.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STAGING = HERE / "staging"
CACHE = HERE / "staging-cache"
PINS = json.loads((HERE / "pins.json").read_text(encoding="utf-8"))
TOOLS = json.loads((REPO / "motor" / "tools.json").read_text(encoding="utf-8"))
LAD = Path(os.environ["LOCALAPPDATA"]) / "bmedit"
CLEAN_PATHS = ["app", "motor", "styles", "library", "packaging"]
sys.path.insert(0, str(HERE / "installer"))
import packs  # noqa: E402


def sha256(p: Path) -> str:
    return packs.sha256_file(p)


def need_hash(p: Path, want: str) -> None:
    got = sha256(p)
    if got != want.lower():
        sys.exit(f"HASH MISMATCH {p}: {got} != {want}")


def fresh(p: Path) -> Path:
    if p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True)
    return p


def git(*args) -> str:
    return subprocess.check_output(["git", "-C", str(REPO), *args], text=True).strip()


def dirty_paths() -> list:
    out = git("status", "--porcelain", "--untracked-files=all", "--", *CLEAN_PATHS)
    return [line for line in out.splitlines() if line.strip()]


def check_clean(allow_dirty: bool) -> bool:
    dirty = dirty_paths()
    if dirty and not allow_dirty:
        sys.exit("The tree is not clean (commit first, release builds come from HEAD only):\n  " + "\n  ".join(dirty[:20]))
    if dirty:
        print("WARNING: dirty tree (--allow-dirty): this staging cannot produce a per-machine installer")
    return not dirty


def build_app() -> None:
    r = subprocess.run([shutil.which("node") or "node", "scripts/run.mjs", "electron-vite", "build"], cwd=REPO / "app")
    if r.returncode:
        sys.exit("app build failed")


def stage_python(zip_override: str | None) -> None:
    py = PINS["python"]
    z = Path(zip_override) if zip_override else CACHE / "python-3.11.9-embed-amd64.zip"
    if not z.exists():
        CACHE.mkdir(exist_ok=True)
        print("downloading", py["url"])
        urllib.request.urlretrieve(py["url"], z)
    need_hash(z, py["sha256"])
    dest = fresh(STAGING / "res" / "python")
    with zipfile.ZipFile(z) as zf:
        zf.extractall(dest)
    need_hash(dest / "python.exe", py["python_exe_sha256"])
    # Embedded CPython ignores PYTHONPATH/registry when a ._pth exists (isolated by construction).
    (dest / "python311._pth").write_text("python311.zip\n.\nLib\\site-packages\n", encoding="utf-8")
    sp = dest / "Lib" / "site-packages"
    sp.mkdir(parents=True)
    wheelhouse = Path(os.environ.get("BMEDIT_WHEELHOUSE", LAD / "wheelhouse"))
    # Install with the host interpreter into --target: hashes are enforced, nothing is fetched (--no-index).
    subprocess.run([sys.executable, "-I", "-m", "pip", "install", "--require-hashes", "--only-binary", ":all:", "--no-deps",
                    "--no-index", "--find-links", str(wheelhouse), "--target", str(sp), "--no-compile",
                    "--disable-pip-version-check", "-r", str(HERE / PINS["runtime_lock"])], check=True)
    shutil.rmtree(sp / "bin", ignore_errors=True)
    # Prune what the engine never imports: package test suites (size + deep paths that hit MAX_PATH on uninstall).
    removed = 0
    for t in sorted(sp.rglob("*"), key=lambda x: -len(x.parts)):
        if t.is_dir() and t.name in ("tests", "test") and t.parent != sp:
            shutil.rmtree(t, ignore_errors=True)
            removed += 1
    # Pre-compile: the install folder is read-only for normal users, so .pyc must exist already.
    subprocess.run([str(dest / "python.exe"), "-I", "-m", "compileall", "-q", "--invalidation-mode", "checked-hash", str(sp)], check=False)
    print("pruned test dirs:", removed)
    print("python ok:", sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) // 2**20, "MB")


def stage_sources() -> None:
    """Engine, generic style and library catalog from git HEAD (never the working tree)."""
    res = STAGING / "res"
    for d in ("motor", "styles", "library"):
        fresh(res / d)
    tar = STAGING / "_sources.tar"
    subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", "-o", str(tar), "HEAD", "motor", "styles/base-barketing",
                    "library/sounds.json", "library/luts.json"], check=True)
    with tarfile.open(tar) as sources:
        for m in sources:
            if not m.isfile() or m.name.startswith(("motor/tests/", "motor/tools/")):
                continue
            if m.name in ("motor/ENTORNO.md", "motor/ORIGEN.md", "motor/requirements.lock"):
                continue
            target = res / m.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(sources.extractfile(m).read())
    tar.unlink()
    # Program Files is read-only: ship the bytecode (hash-checked, so copy timestamps do not matter).
    subprocess.run([str(res / "python" / "python.exe"), "-I", "-m", "compileall", "-q", "--invalidation-mode", "checked-hash",
                    str(res / "motor")], check=True)
    print("sources ok (git HEAD):", sum(1 for _ in (res / "motor").rglob("*.py")), "py files")


def _copy_pinned(src_dir: Path, dest_dir: Path, files: dict) -> None:
    for name, h in files.items():
        src = src_dir / name
        need_hash(src, h)
        (dest_dir / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest_dir / name)


def stage_bin() -> None:
    dest = fresh(STAGING / "res" / "bin")
    _copy_pinned(LAD / "bin", dest, {"ffmpeg.exe": TOOLS["ffmpeg"]["sha256"], "ffprobe.exe": TOOLS["ffprobe"]["sha256"],
                                     TOOLS["deep_filter"]["file"]: TOOLS["deep_filter"]["sha256"]})
    for key in ("whisper_cpp", "realesrgan_ncnn", "rife_ncnn"):
        t = TOOLS[key]
        _copy_pinned(LAD / "bin" / t["dir"], dest / t["dir"], t["files"])
    print("bin ok:", sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) // 2**20, "MB")


def stage_app() -> None:
    dest = fresh(STAGING / "app")
    out = REPO / "app" / "out"
    if not (out / "main" / "index.js").exists():
        sys.exit("app/out is missing: the app build did not run")
    shutil.copytree(out, dest / "out")
    appj = json.loads((REPO / "app" / "package.json").read_text(encoding="utf-8"))
    pkg = {"name": appj["name"], "productName": "BMEdit", "version": appj["version"], "description": appj["description"],
           "main": appj["main"], "author": "Barketing Media", "license": "UNLICENSED", "private": True}
    (dest / "package.json").write_text(json.dumps(pkg, indent=2), encoding="utf-8")
    print("app ok")


def build_packs() -> Path:
    """Models and library as separately verified packs (they do not fit in the NSIS base installer)."""
    out = fresh(STAGING / "componentes")
    m = PINS["packs"]
    fw = Path(os.path.expandvars(m["whisper-cpu"]["source"]))
    lib_src = Path(os.path.expandvars(m["biblioteca"]["source"]))
    catalog = {}
    for cat in ("sounds.json", "luts.json"):
        for item in json.loads((REPO / "library" / cat).read_text(encoding="utf-8"))["items"]:
            catalog[item["file"]] = item["sha256"]
    lib_files = {rel: lib_src / rel for rel in catalog}
    for extra in m["biblioteca"]["licence_files"]:
        lib_files[extra] = lib_src / extra
    specs = [
        ("whisper-gpu", "models", {"ggml-medium.bin": LAD / "models" / "ggml-medium.bin"},
         {"ggml-medium.bin": TOOLS["whisper_cpp"]["model"]["sha256"]}),
        ("whisper-cpu", "models", {f"faster-whisper-medium/{n}": fw / n for n in m["whisper-cpu"]["files"]},
         {f"faster-whisper-medium/{n}": h for n, h in m["whisper-cpu"]["files"].items()}),
        ("biblioteca", "library", lib_files, catalog),
    ]
    entries = []
    for name, dest, files, expected in specs:
        version = m[name]["version"]
        e = packs.build_pack(name, version, dest, files, out / f"bmedit-{name}-{version}.bmpkg", expected=expected)
        print(f"pack {name}: {e['size'] / 2**20:.0f} MB, {len(e['files'])} files, sha256 {e['sha256'][:16]}...")
        entries.append(e)
    packs.write_index(entries, out / "packs.json")
    shutil.copy2(out / "packs.json", STAGING / "res" / "installer" / "packs.json")
    return out


def stage_installer_files() -> None:
    dest = fresh(STAGING / "res" / "installer")
    for f in ("firewall.ps1", "packs.py"):
        shutil.copy2(HERE / "installer" / f, dest / f)
    shutil.copy2(HERE / "pins.json", dest / "pins.json")


def write_build_info(clean: bool) -> None:
    hashed = {p: sha256(REPO / p) for p in ("packaging/pins.json", "motor/tools.json", "packaging/requirements.runtime.lock",
                                            "packaging/package-lock.json", "app/package-lock.json")}
    idx = STAGING / "res" / "installer" / "packs.json"
    info = {"schema": "bmedit.build/1", "commit": git("rev-parse", "HEAD"), "clean": clean,
            "dirty": dirty_paths() if not clean else [],
            "built": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "app_version": json.loads((REPO / "app" / "package.json").read_text(encoding="utf-8"))["version"],
            "python": PINS["python"]["version"], "pins_sha256": hashed,
            "packs_index_sha256": sha256(idx) if idx.exists() else None}
    (STAGING / "res" / "BUILD.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print("BUILD.json:", info["commit"][:12], "clean" if clean else "DIRTY")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python-zip")
    ap.add_argument("--allow-dirty", action="store_true", help="local experiments only; machine builds refuse it")
    ap.add_argument("--skip-app-build", action="store_true", help="reuse app/out (only with --allow-dirty)")
    ap.add_argument("--skip-packs", action="store_true", help="keep staging/componentes from a previous run")
    a = ap.parse_args()
    if (a.skip_app_build or a.skip_packs) and not a.allow_dirty:
        sys.exit("--skip-app-build and --skip-packs are only allowed with --allow-dirty (release builds rebuild everything)")
    clean = check_clean(a.allow_dirty)
    STAGING.mkdir(exist_ok=True)
    if not a.skip_app_build:
        build_app()
    stage_python(a.python_zip)
    stage_sources()
    stage_bin()
    stage_app()
    stage_installer_files()
    if a.skip_packs and (STAGING / "componentes" / "packs.json").exists():
        shutil.copy2(STAGING / "componentes" / "packs.json", STAGING / "res" / "installer" / "packs.json")
    else:
        build_packs()
    write_build_info(clean and not a.skip_app_build and not a.skip_packs)
    if clean and dirty_paths():
        sys.exit("the tree changed during the build (BUILD.json would lie): run again")
    total = sum(f.stat().st_size for f in (STAGING / "res").rglob("*") if f.is_file())
    print("staging res total:", total // 2**20, "MB")


if __name__ == "__main__":
    main()
