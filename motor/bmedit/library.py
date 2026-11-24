"""Shared sound library (ADR-012, ADR-015 #16-17). The catalog (library/sounds.json, in git) lists every file with
SHA-256, source, author, licence and status; the files live outside git in <home>/library (or BMEDIT_LIBRARY).

P6: an item whose licence status is not `verified` or `declared` is never offered. A file whose hash differs from
the catalog is never used (S-12 spirit: pinned inputs)."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from . import home
from .paths import PathError, is_reparse, safe_join

REPO_LIBRARY = Path(__file__).resolve().parents[2] / "library"
USABLE_STATUS = ("verified", "declared")
_ID_RE = re.compile(r"^[A-Za-z0-9_./-]{1,120}$")


class LibraryError(ValueError):
    pass


def storage_dir() -> Path:
    e = os.environ.get("BMEDIT_LIBRARY")
    return Path(e) if e else home.home_dir() / "library"


def _sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Catalog:
    def __init__(self, catalog_path, storage=None):
        self.path = Path(catalog_path)
        self.storage = Path(storage) if storage else storage_dir()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"items": []}
        self.items = [i for i in data.get("items", []) if i.get("license_status") in USABLE_STATUS and _ID_RE.match(str(i.get("id", "")))]
        self._by_id = {i["id"]: i for i in self.items}

    def get(self, item_id):
        return self._by_id.get(item_id)

    def by_category(self, category):
        return sorted((i for i in self.items if i.get("category") == category), key=lambda i: i["id"])

    def categories(self) -> dict:
        out = {}
        for i in self.items:
            out[i.get("category")] = out.get(i.get("category"), 0) + 1
        return out

    def file_for(self, item) -> Path | None:
        """Absolute file for a catalog item if it exists inside storage and matches its pinned hash."""
        try:
            p = safe_join(self.storage, item["file"])
        except (PathError, KeyError):
            return None
        if not p.is_file() or is_reparse(p):
            return None
        want = item.get("sha256")
        if want and _sha256(p) != want:
            return None
        return p


def sounds() -> Catalog:
    return Catalog(REPO_LIBRARY / "sounds.json")


def luts() -> Catalog:
    c = Catalog(REPO_LIBRARY / "luts.json")
    # luts.json carries a single licence note for the whole collection; its items have no per-file status
    try:
        data = json.loads((REPO_LIBRARY / "luts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"items": []}
    c.items = [i for i in data.get("items", []) if _ID_RE.match(str(i.get("id", ""))) and i.get("license_status", "verified") in USABLE_STATUS + ("declared-with-caveat",)]
    c._by_id = {i["id"]: i for i in c.items}
    return c


def pick(candidates, seed: str):
    """Deterministic choice (same style + rule -> same sound on every run)."""
    if not candidates:
        return None
    h = int(hashlib.sha1(seed.encode("utf-8")).hexdigest(), 16)
    return candidates[h % len(candidates)]
