"""Export the approved draft to final/ (REQ-005, REQ-012, REQ-084). Never overwrites: the previous version moves
to final/_anteriores/. Requires an explicit approval flag from the caller (the person)."""
from __future__ import annotations

import datetime
import json
import shutil
import errno
import os
import tempfile
from pathlib import Path

from . import ass, proc, project, timeline
from .paths import check_slug, is_reparse, safe_join


class ExportError(RuntimeError):
    pass


def _srt_ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def export_project(proj_dir, approved: bool, now: datetime.datetime | None = None, *,
                   profile: str | None = None, resolution: str | None = None, fps: int | None = None) -> dict:
    if not approved:
        raise ExportError("Exportar a final/ requiere la aprobacion explicita de la persona (REQ-060).")
    proj = project.load(proj_dir)
    d = proj.data
    if d["status"] not in ("draft", "reviewed"):
        raise ExportError(f"El proyecto esta en estado '{d['status']}'; solo se exporta desde draft o reviewed.")
    draft = proj.work / "draft.mp4"
    if not draft.is_file():
        raise ExportError("No hay borrador (work/draft.mp4).")
    slug = check_slug(d["slug"])
    final = proj.dir / "final"
    # S-4: a junction or symlink in final/, work/ or the draft would divert the copy outside the project
    for link in (proj.dir, proj.work, draft, final, final / "_anteriores", final / f"{slug}.mp4", final / f"{slug}-paquete"):
        if is_reparse(link):
            raise ExportError("final/ y work/ no pueden ser enlaces ni uniones: la exportacion se detuvo.")
    final.mkdir(exist_ok=True)
    target = final / f"{slug}.mp4"
    stamp = (now or datetime.datetime.now()).strftime("%y%m%d-%H%M%S")
    if profile not in (None, "draft", "final") or resolution not in (None, "source", "720") or fps not in (None, 24, 30):
        raise ExportError("Perfil, resolucion o fps no admitidos.")
    pkg = final / f"{slug}-paquete"
    _clean_stale_staging(final)
    with tempfile.TemporaryDirectory(prefix=".export-", dir=final) as tmp:
        stage = Path(tmp)
        movie = stage / "new.mp4"
        if any(v is not None for v in (profile, resolution, fps)):
            filters = []
            if resolution == "720":
                filters.append("scale='if(lte(iw,ih),720,-2)':'if(lte(iw,ih),-2,720)'")
            if fps:
                filters.append(f"fps={fps}")
            opts = ["-map", "0:v:0", "-map", "0:a:0?"]
            if filters:
                opts += ["-vf", ",".join(filters)]
            opts += ["-c:v", "libx264", "-crf", "26" if profile == "draft" else "17", "-preset", "veryfast",
                     "-c:a", "copy", "-movflags", "+faststart", str(movie)]
            result = proc.run_ffmpeg(["-loglevel", "error"], [draft], opts, timeout=3600)
            if result.returncode:
                if "no space left" in (result.stderr or "").lower():
                    raise OSError(errno.ENOSPC, "disco lleno")
                raise ExportError("No se pudo codificar el archivo con el perfil seleccionado.")
        else:
            shutil.copyfile(draft, movie)
        _write_package(proj, stage / "package")
        archived = archived_pkg = None
        installed_movie = installed_pkg = False
        old = final / "_anteriores"
        try:
            if target.exists():
                old.mkdir(exist_ok=True)
                archived = _free_name(old, f"{slug}-{stamp}", ".mp4")
                os.rename(target, archived)
            if pkg.exists():
                # Q-10: the previous edit package is kept next to the previous video, never deleted
                old.mkdir(exist_ok=True)
                archived_pkg = _free_name(old, f"{slug}-{stamp}", "-paquete")
                os.rename(pkg, archived_pkg)
            os.rename(movie, target)
            installed_movie = True
            os.rename(stage / "package", pkg)
            installed_pkg = True
            d["status"] = "exported"
            d.setdefault("exports", []).append({"path": f"final/{slug}.mp4", "at": stamp, "engine": "bmedit 0.1.0",
                                                "encoder": "libx264" if profile or resolution or fps else
                                                d.get("review", {}).get("render", {}).get("encoder")})
            project.save(proj)
        except BaseException:
            # Q-10: every restore step is tried even if an earlier one fails (e.g. a locked file)
            steps = []
            if installed_pkg:
                steps.append(lambda: os.rename(pkg, stage / "package"))
            if installed_movie:
                steps.append(target.unlink)
            if archived_pkg is not None and archived_pkg.exists():
                steps.append(lambda: os.rename(archived_pkg, pkg))
            if archived is not None and archived.exists():
                steps.append(lambda: os.rename(archived, target))
            for step in steps:
                try:
                    step()
                except OSError:
                    pass
            raise
    return {"final": str(target), "package": str(pkg)}


def _free_name(folder: Path, base: str, suffix: str) -> Path:
    """folder/<base><suffix>, or <base>-<n><suffix> when taken. Never overwrites."""
    p = safe_join(folder, f"{base}{suffix}")
    n = 1
    while p.exists():
        p = safe_join(folder, f"{base}-{n}{suffix}")
        n += 1
    return p


def _clean_stale_staging(final: Path) -> None:
    """Q-10: a crashed export leaves final/.export-* (a full copy of the video). Only real folders with that prefix,
    never links; the project is reserved (busy_projects), so no export of it is running now."""
    for p in final.iterdir():
        if p.name.startswith(".export-") and not is_reparse(p) and p.is_dir():
            shutil.rmtree(p, ignore_errors=True)


def _write_package(proj, pdir: Path) -> Path:
    """Edit package (REQ-084): cut list (JSON + text), .srt and .ass if there are captions, and the OpenTimelineIO timeline."""
    d = proj.data
    pdir.mkdir(exist_ok=True)
    (pdir / "cortes.json").write_text(json.dumps({"keep": d.get("keep", []), "cuts": d.get("cuts", [])}, indent=2), encoding="utf-8")
    lines = ["tramo | entrada | salida | duracion | escala"]
    for i, k in enumerate(d.get("keep", [])):
        lines.append(f"{i + 1} | {k['start']:.3f} | {k['end']:.3f} | {k['end'] - k['start']:.2f}s | {k.get('zoom', 1.0):.2f}")
    (pdir / "cortes.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ass_file = proj.path("work/subs.ass")
    if ass_file.is_file():
        shutil.copyfile(ass_file, pdir / "subtitulos.ass")
    from . import edit as edit_mod, otio
    words = edit_mod.corrected_words(proj)          # Phase 3: the person's corrections (times unchanged)
    if d.get("sources"):
        otio.write(proj, pdir / "edicion.otio", words)  # Phase 3 (3.5): finish the cut in Premiere or DaVinci Resolve
    if words:
        keep = [(k["start"], k["end"]) for k in d.get("keep", [])]
        ow = timeline.remap_words(words, keep)
        groups = ass.group_words(ow, 3, {}, False)
        srt = []
        for i, (text, s, e) in enumerate(groups, 1):
            srt.append(f"{i}\n{_srt_ts(s)} --> {_srt_ts(max(e, s + 0.05))}\n{ass.ass_escape(text)}\n")
        (pdir / "subtitulos.srt").write_text("\n".join(srt), encoding="utf-8")
    return pdir
