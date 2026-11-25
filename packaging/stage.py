"""Build the staging tree that electron-builder packs (R8 spike).  Run:  python -I packaging/stage.py [--pythons-zip PATH] [--no-gpu-tools]

Output (git-ignored):  packaging/staging/
  app/            package.json + out/ (compiled app from ../app/out, main bundle patched for the packaged layout)
  res/python/     official embeddable CPython + engine wheels from the hashed lockfile (installed offline)
  res/motor/      engine source from git HEAD (no tests) + tools.json
  res/bin/        ffmpeg, ffprobe, deep-filter, whisper-vulkan (SHA-256 re-checked against motor/tools.json)
  res/installer/  firewall script used by the installer and uninstaller
Nothing is downloaded here except (once) the python.org zip, which is verified against pins.json.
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
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STAGING = HERE / "staging"
CACHE = HERE / "staging-cache"  # downloaded python zip (git-ignored via *.zip)
PINS = json.loads((HERE / "pins.json").read_text(encoding="utf-8"))
TOOLS = json.loads((REPO / "motor" / "tools.json").read_text(encoding="utf-8"))
LAD = Path(os.environ["LOCALAPPDATA"]) / "bmedit"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def need_hash(p: Path, want: str) -> None:
    got = sha256(p)
    if got != want:
        sys.exit(f"HASH MISMATCH {p}: {got} != {want}")


def fresh(p: Path) -> Path:
    if p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True)
    return p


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
    pth = dest / "python311._pth"
    # Embedded CPython ignores PYTHONPATH/registry when a ._pth exists (isolated by construction).
    pth.write_text("python311.zip\n.\nLib\\site-packages\n", encoding="utf-8")
    sp = dest / "Lib" / "site-packages"
    sp.mkdir(parents=True)
    wheelhouse = Path(os.environ.get("BMEDIT_WHEELHOUSE", LAD / "wheelhouse"))
    # Install with the host interpreter into --target: hashes are enforced, nothing is fetched (--no-index).
    cmd = [sys.executable, "-I", "-m", "pip", "install", "--require-hashes", "--only-binary", ":all:", "--no-deps", "--no-index",
           "--find-links", str(wheelhouse), "--target", str(sp), "--no-compile", "--disable-pip-version-check",
           "-r", str(HERE / PINS["runtime_lock"])]
    subprocess.run(cmd, check=True)
    for d in sp.glob("*.dist-info"):
        pass  # keep metadata (licences)
    shutil.rmtree(sp / "bin", ignore_errors=True)
    # Pre-compile: the install folder is read-only for normal users, so .pyc must exist already.
    subprocess.run([str(dest / "python.exe"), "-I", "-m", "compileall", "-q", str(sp)], check=False)
    # Prune what the engine never imports: package test suites (size + deep paths that hit MAX_PATH on uninstall).
    removed = 0
    for t in sorted(sp.rglob("*"), key=lambda x: -len(x.parts)):
        if t.is_dir() and t.name in ("tests", "test") and t.parent != sp:
            shutil.rmtree(t, ignore_errors=True)
            removed += 1
    print("pruned test dirs:", removed)
    print("python ok:", sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) // 2**20, "MB")


def stage_motor() -> None:
    dest = fresh(STAGING / "res" / "motor")
    tar = STAGING / "_motor.tar"
    subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", "-o", str(tar), "HEAD", "motor"], check=True)
    import tarfile
    with tarfile.open(tar) as t:
        for m in t.getmembers():
            if not m.name.startswith("motor/") or m.isdir():
                continue
            rel = m.name[len("motor/"):]
            if rel.startswith("tests/") or rel.startswith("tools/") or rel in ("ENTORNO.md", "ORIGEN.md", "requirements.lock"):
                continue
            tgt = dest / rel
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_bytes(t.extractfile(m).read())  # type: ignore[union-attr]
    tar.unlink()
    print("motor ok (from git HEAD):", sum(1 for _ in dest.rglob("*.py")), "py files")


def stage_bin(with_gpu_tools: bool) -> None:
    dest = fresh(STAGING / "res" / "bin")
    for key in ("ffmpeg", "ffprobe"):
        src = LAD / "bin" / f"{key}.exe"
        need_hash(src, TOOLS[key]["sha256"])
        shutil.copy2(src, dest / src.name)
    if with_gpu_tools:
        df = TOOLS["deep_filter"]
        src = LAD / "bin" / df["file"]
        need_hash(src, df["sha256"])
        shutil.copy2(src, dest / src.name)
        wd = dest / TOOLS["whisper_cpp"]["dir"]
        wd.mkdir()
        for name, h in TOOLS["whisper_cpp"]["files"].items():
            src = LAD / "bin" / TOOLS["whisper_cpp"]["dir"] / name
            need_hash(src, h)
            shutil.copy2(src, wd / name)
    print("bin ok:", sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) // 2**20, "MB")


def stage_app() -> None:
    dest = fresh(STAGING / "app")
    out = REPO / "app" / "out"
    if not (out / "main" / "index.js").exists():
        sys.exit("app/out is missing: run `npm run build` inside app/ first")
    shutil.copytree(out, dest / "out")
    appj = json.loads((REPO / "app" / "package.json").read_text(encoding="utf-8"))
    pkg = {"name": appj["name"], "productName": "BMEdit Editor Offline", "version": appj["version"], "description": appj["description"],
           "main": appj["main"], "author": "Barketing Media", "license": "UNLICENSED", "private": True}
    (dest / "package.json").write_text(json.dumps(pkg, indent=2), encoding="utf-8")
    # The packaged layout differs from the dev one (python/ffmpeg inside resources, not in %LOCALAPPDATA%).
    # engine-config.ts must grow a packaged branch (see docs/investigacion/R8-empaquetado.md, section "Cambio pedido a la app").
    # Until it does, the SAME logic is applied to the compiled bundle here, with exact-string asserts so it fails loudly on drift.
    f = dest / "out" / "main" / "index.js"
    s = f.read_text(encoding="utf-8")
    subs = [
        ('const python = path.join(lad, "bmedit", "venv", "Scripts", "python.exe");',
         'const RES = o.packaged ? process.resourcesPath : null;\n  const python = RES ? path.join(RES, "python", "python.exe") : path.join(lad, "bmedit", "venv", "Scripts", "python.exe");'),
        ('const ffmpeg = path.join(lad, "bmedit", "bin", "ffmpeg.exe");',
         'const ffmpeg = RES ? path.join(RES, "bin", "ffmpeg.exe") : path.join(lad, "bmedit", "bin", "ffmpeg.exe");'),
        ('const extra = {};',
         'const extra = {};\n  if (RES) {\n    extra["BMEDIT_WHISPER_CPP"] = path.join(RES, "bin", "whisper-vulkan");\n    extra["BMEDIT_DEEPFILTER"] = path.join(RES, "bin", "deep-filter-0.5.6-x86_64-pc-windows-msvc.exe");\n    extra["BMEDIT_WHISPER_MODEL"] = path.join(RES, "..", "packs", "models", "ggml-medium.bin");\n    extra["BMEDIT_LIBRARY"] = path.join(RES, "..", "packs", "library");\n  }'),
    ]
    for a, b in subs:
        if s.count(a) != 1:
            sys.exit(f"patch anchor not found exactly once: {a[:60]}")
        s = s.replace(a, b)
    f.write_text(s, encoding="utf-8")
    print("app ok (bundle patched for packaged layout)")


def stage_installer_files() -> None:
    dest = fresh(STAGING / "res" / "installer")
    shutil.copy2(HERE / "installer" / "firewall.ps1", dest / "firewall.ps1")
    shutil.copy2(HERE / "pins.json", dest / "pins.json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python-zip")
    ap.add_argument("--no-gpu-tools", action="store_true")
    a = ap.parse_args()
    STAGING.mkdir(exist_ok=True)
    stage_python(a.python_zip)
    stage_motor()
    stage_bin(not a.no_gpu_tools)
    stage_app()
    stage_installer_files()
    total = sum(f.stat().st_size for f in STAGING.rglob("*") if f.is_file())
    print("staging total:", total // 2**20, "MB")


if __name__ == "__main__":
    main()
