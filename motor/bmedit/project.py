"""Project folder and project.json (REQ-003 to REQ-006). The clip is copied to raw/ and never modified (P1)."""
from __future__ import annotations

import datetime
import json
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import media, schema
from .paths import PathError, check_clip_path, check_slug, is_reparse, safe_join, sanitize_filename
from .styles import Workspace

MAX_PROJECT_JSON = 20_000_000


@dataclass
class Project:
    dir: Path
    data: dict

    def path(self, rel: str) -> Path:
        return safe_join(self.dir, rel)

    @property
    def work(self) -> Path:
        return self.dir / "work"


def today_code(now: datetime.date | None = None) -> str:
    return (now or datetime.date.today()).strftime("%y%m%d")


def create_project(ws: Workspace, owner_slug: str, slug: str, fmt: str, style_id: str, style_version: str,
                   mode: str = "auto", today: datetime.date | None = None) -> Project:
    check_slug(owner_slug, "cliente/marca")
    check_slug(slug, "nombre del video")
    owner_dir = safe_join(ws.root, f"{ws.owners_dir}/{owner_slug}")
    if not owner_dir.is_dir():
        raise PathError(f"No existe {ws.owners_dir}/{owner_slug} en el espacio '{ws.id}'. Creelo primero con sus datos reales.")
    videos = owner_dir / "videos"
    videos.mkdir(exist_ok=True)
    if is_reparse(videos):
        raise PathError("La carpeta videos no puede ser un enlace.")
    now = today or datetime.date.today()
    pdir = videos / f"{today_code(now)}-{slug}"
    if pdir.exists():
        raise FileExistsError(f"El proyecto ya existe: {pdir.name}. No se reprocesa por cuenta propia (REQ-007).")
    for sub in ("raw", "work", "final", "thumbnails"):
        (pdir / sub).mkdir(parents=True)
    data = {
        "schema": "bmedit.project/1", "id": str(uuid.uuid4()), "workspace_id": ws.id,
        "owner": {"kind": ws.owner_kind, "slug": owner_slug}, "slug": slug, "created": now.isoformat(),
        "format": fmt, "style": {"pack": style_id, "version": style_version},
        "mode": mode, "status": "new", "sources": [], "cuts": [], "decisions": [], "warnings": [], "timings": {}, "exports": [],
    }
    proj = Project(pdir.resolve(), data)
    save(proj)
    return proj


def import_clip(proj: Project, src_path) -> dict:
    """Validate (container whitelist), copy to raw/, hash, register. The original is only read."""
    s = os.fspath(src_path)
    if s.startswith("\\\\") or s.startswith("//") or "\x00" in s:
        raise PathError("Rutas de red o de dispositivo no permitidas para el clip.")
    if not os.path.isabs(s):
        s = os.path.abspath(s)
    if os.name == "nt":
        s = check_clip_path(s)
    elif is_reparse(s) or not os.path.isfile(s):
        raise FileNotFoundError(f"El clip no existe o es un enlace: {os.path.basename(s)}")
    info = media.probe_summary(s)
    sha_src = media.sha256_file(s)
    name = sanitize_filename(os.path.basename(s))
    raw = proj.dir / "raw"
    dest = raw / name
    n = 1
    while dest.exists():
        stem, ext = os.path.splitext(name)
        dest = raw / f"{stem}-{n}{ext}"
        n += 1
    shutil.copyfile(s, dest)
    sha_dst = media.sha256_file(dest)
    if sha_dst != sha_src:
        dest.unlink()
        raise IOError("La copia a raw/ no coincide con el original (SHA-256).")
    sid = f"s{len(proj.data['sources']) + 1}"
    entry = {"id": sid, "path": f"raw/{dest.name}", "sha256": sha_dst, "duration": info["duration"],
             "has_audio": info["has_audio"]}
    for k in ("w", "h", "fps"):
        if k in info:
            entry[k] = info[k]
    proj.data["sources"].append(entry)
    save(proj)
    return entry


def write_thumbnail(proj: Project, dur: float) -> bool:
    """thumbnails/poster.jpg: one frame of the draft (about 1 s in, past a fade) for the library cards. Failure is not fatal."""
    from . import proc
    draft = proj.work / "draft.mp4"
    out = proj.dir / "thumbnails" / "poster.jpg"
    try:
        if not draft.is_file() or is_reparse(proj.dir / "thumbnails") or is_reparse(out):
            return False
        out.parent.mkdir(exist_ok=True)
        r = proc.run_ffmpeg(["-y", "-loglevel", "error", "-ss", f"{min(1.0, max(0.0, float(dur) / 2)):.2f}"], [draft],
                            ["-an", "-frames:v", "1", "-vf", "scale=270:-2", "-q:v", "5", os.fspath(out)])
        return r.returncode == 0 and out.is_file()
    except (OSError, ValueError):
        return False


def save(proj: Project) -> None:
    schema.validate(proj.data, "project")
    tmp = proj.dir / "project.json.tmp"
    tmp.write_text(json.dumps(proj.data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, proj.dir / "project.json")


def load(proj_dir) -> Project:
    d = Path(proj_dir)
    f = d / "project.json"
    if not f.is_file() or is_reparse(f) or f.stat().st_size > MAX_PROJECT_JSON:
        raise FileNotFoundError("project.json no encontrado o no valido")
    data = json.loads(f.read_text(encoding="utf-8"))
    schema.validate(data, "project")
    return Project(d.resolve(), data)
