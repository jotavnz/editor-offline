"""Export the approved draft to final/ (REQ-005, REQ-012, REQ-084). Never overwrites: the previous version moves
to final/_anteriores/. Requires an explicit approval flag from the caller (the person)."""
from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path

from . import ass, project, timeline
from .paths import check_slug, is_reparse


class ExportError(RuntimeError):
    pass


def _srt_ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def export_project(proj_dir, approved: bool, now: datetime.datetime | None = None) -> dict:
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
    if target.exists():
        old = final / "_anteriores"
        old.mkdir(exist_ok=True)
        shutil.move(str(target), str(old / f"{slug}-{stamp}.mp4"))
    shutil.copyfile(draft, target)
    pkg = _write_package(proj, final / f"{slug}-paquete")
    d["status"] = "exported"
    d.setdefault("exports", []).append({"path": f"final/{slug}.mp4", "at": stamp, "engine": "bmedit 0.1.0",
                                        "encoder": d.get("review", {}).get("render", {}).get("encoder")})
    project.save(proj)
    return {"final": str(target), "package": str(pkg)}


def _write_package(proj, pdir: Path) -> Path:
    """Edit package (REQ-084): cut list (JSON + text), .srt and .ass if there are captions."""
    d = proj.data
    pdir.mkdir(exist_ok=True)
    (pdir / "cortes.json").write_text(json.dumps({"keep": d.get("keep", []), "cuts": d.get("cuts", [])}, indent=2), encoding="utf-8")
    lines = ["tramo | entrada | salida | duracion | escala"]
    for i, k in enumerate(d.get("keep", [])):
        lines.append(f"{i + 1} | {k['start']:.3f} | {k['end']:.3f} | {k['end'] - k['start']:.2f}s | {k.get('zoom', 1.0):.2f}")
    (pdir / "cortes.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ass_file = proj.work / "subs.ass"
    if ass_file.is_file():
        shutil.copyfile(ass_file, pdir / "subtitulos.ass")
    words_file = proj.work / "words.json"
    if words_file.is_file():
        data = json.loads(words_file.read_text(encoding="utf-8"))
        keep = [(k["start"], k["end"]) for k in d.get("keep", [])]
        ow = timeline.remap_words(data["words"], keep)
        groups = ass.group_words(ow, 3, {}, False)
        srt = []
        for i, (text, s, e) in enumerate(groups, 1):
            srt.append(f"{i}\n{_srt_ts(s)} --> {_srt_ts(max(e, s + 0.05))}\n{ass.ass_escape(text)}\n")
        (pdir / "subtitulos.srt").write_text("\n".join(srt), encoding="utf-8")
    return pdir
