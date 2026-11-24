"""Style packs: load, validate against bmedit.style/1, resolve inside the active workspace (P4).

A pack is a folder with style.json (+ fonts/, sfx/ ...). A style that fails validation is never loaded.
Resolution order for an id: workspace folders (only inside the workspace root), then the app's generic
packs (`styles/<id>`), then `styles/oficina-fcb/<id>` only when the workspace kind is `office`."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import schema
from .paths import PathError, check_local_root, check_slug, is_reparse, safe_join

APP_STYLES = Path(__file__).resolve().parents[2] / "styles"
MAX_STYLE_BYTES = 1_000_000


class StyleError(ValueError):
    pass


@dataclass
class Workspace:
    id: str
    kind: str          # "agency" | "office"
    root: Path

    def __post_init__(self):
        if self.kind not in ("agency", "office"):
            raise StyleError(f"tipo de espacio invalido: {self.kind!r}")
        check_slug(self.id, "workspace id")
        self.root = check_local_root(self.root)

    @property
    def owners_dir(self) -> str:
        return "clientes" if self.kind == "agency" else "marcas"

    @property
    def owner_kind(self) -> str:
        return "client" if self.kind == "agency" else "brand"

    def style_dirs(self, owner_slug: str | None = None):
        """Folders (inside this workspace) where packs may live."""
        dirs = []
        if self.kind == "agency":
            dirs.append(self.root / "estilos-video")
            if owner_slug:
                dirs.append(self.root / "clientes" / owner_slug / "estilo-video")
        elif owner_slug:
            dirs.append(self.root / "marcas" / owner_slug / "estilo-video")
        return dirs


@dataclass
class Style:
    data: dict
    dir: Path

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def version(self) -> str:
        return self.data["version"]

    def format(self, fmt: str) -> dict:
        formats = self.data["formats"]
        if fmt not in formats:
            raise StyleError(f"El estilo '{self.id}' no tiene el formato '{fmt}'. Formatos: {', '.join(formats)}")
        return formats[fmt]

    def font_path(self, which: str = "subtitles") -> Path:
        return safe_join(self.dir, self.data[which]["font"])


def load_pack(pack_dir) -> Style:
    d = Path(pack_dir)
    f = d / "style.json"
    if is_reparse(d) or is_reparse(f):
        raise StyleError("Un paquete de estilo no puede ser un enlace.")
    if not f.is_file():
        raise StyleError(f"No hay style.json en {d.name}")
    if f.stat().st_size > MAX_STYLE_BYTES:
        raise StyleError("style.json demasiado grande")
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise StyleError(f"style.json ilegible: {e}")
    try:
        schema.validate(data, "style")
    except schema.SchemaError as e:
        raise StyleError(f"Estilo invalido ({d.name}): {e}")
    if data["id"] != d.name:
        raise StyleError(f"El id '{data['id']}' no coincide con la carpeta '{d.name}'")
    style = Style(data, d.resolve())
    for key in ("subtitles", "hook_text"):
        if key in data:
            try:
                p = style.font_path(key)
            except PathError as e:
                raise StyleError(f"Fuente no permitida: {e}")
            if not p.is_file():
                raise StyleError(f"Falta la fuente {data[key]['font']} en el paquete {d.name}")
    for fid, fcfg in data["formats"].items():
        if fcfg.get("hook_text") and "hook_text" not in data:
            raise StyleError(f"El formato {fid} usa texto de gancho pero el estilo no define 'hook_text'")
    return style


def resolve_pack(pack_id: str, ws: Workspace, owner_slug: str | None = None, app_styles: Path | None = None) -> Style:
    check_slug(pack_id, "id de estilo")
    app = Path(app_styles) if app_styles else APP_STYLES
    for base in ws.style_dirs(owner_slug):
        cand = base / pack_id
        if cand.is_dir():
            return load_pack(cand)
    cand = app / pack_id
    if cand.is_dir() and (cand / "style.json").is_file():
        return load_pack(cand)
    if ws.kind == "office":
        cand = app / "oficina-fcb" / pack_id
        if cand.is_dir():
            return load_pack(cand)
    raise StyleError(f"No se encontro el estilo '{pack_id}' en el espacio '{ws.id}' ({ws.kind}).")


def list_packs(ws: Workspace, owner_slug: str | None = None, app_styles: Path | None = None) -> list:
    app = Path(app_styles) if app_styles else APP_STYLES
    found = {}
    roots = [*ws.style_dirs(owner_slug), app]
    if ws.kind == "office":
        roots.append(app / "oficina-fcb")
    for base in roots:
        if not base.is_dir():
            continue
        for sub in sorted(base.iterdir()):
            if sub.is_dir() and (sub / "style.json").is_file() and sub.name not in found:
                try:
                    found[sub.name] = load_pack(sub)
                except StyleError:
                    continue
    return list(found.values())
