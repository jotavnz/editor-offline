"""`bmedit serve`: the engine as a daemon for the desktop app (ADR-007, Phase 2 task 2.1).

Transport: the parent writes ONE JSON object per line on stdin and reads ONE JSON object per line on stdout (UTF-8,
at most MAX_LINE bytes per line). Logs go to stderr only; a stray print() is redirected there. No ports, no network
(guard.install() stays on). When stdin closes (the app died or quit) the engine cancels its jobs and exits.

Protocol `bmedit.ipc/1`
  request   {"id": <int>, "method": "<name>", "params": {...}}
  response  {"id": <int>, "result": {...}}  |  {"id": <int|null>, "error": {"code": "E_...", "message": "..."}}
  event     {"event": "progress"|"job.done"|"job.error"|"job.cancelled", ...}
Methods: hello, system.info, settings.get, settings.set, workspace.list, workspace.open, workspace.check, workspace.add,
workspace.rename, workspace.remove (task 3.W1), edit.get, edit.apply, edit.undo, edit.redo (3.1), styles.list, job.start,
job.cancel, job.list, project.list, project.get, report.path, project.export (needs approve=true), clip.check, project.decide,
project.rerender, project.proxy (540p preview of the source, ADR-005), project.hook (choose 1 of the 3 hooks), style.fromReference (queued job: style draft from a reference video, ADR-011/R5), style.saveDraft.

Rules: every request is checked against a closed schema (unknown fields are rejected); the renderer-facing ids are
workspace ids, project ids (uuid) and job ids; the only path a request may carry is the clip a person dropped
(job.start source.path, read-only, container checked by ffprobe); every other path is derived from the OPEN workspace and
goes through paths.py (no escape, no links). One scheduler honours "videos a la vez" (settings.parallel_videos, 1-3)."""
from __future__ import annotations

import collections
import errno
import json
import os
import re
import shutil
import tempfile
import sys
import threading
import time
import traceback
from pathlib import Path

from . import export as export_mod
from . import edit as edit_mod
from . import style_edit
from . import guard, home, jobqueue, launcher, media, perf, proc, project, schema, styles, workspaces
from . import paths
from .paths import PathError, check_clip_path as _check_clip, redact, check_slug, is_reparse, safe_join

PROTOCOL = "bmedit.ipc/1"
ENGINE = "bmedit 0.1.0"
MAX_LINE = 1_000_000
CLIP_EXTS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
STEP_LABELS = {"queued": "En cola", "import": "Importando el clip", "transcribe": "Transcribiendo", "cuts": "Buscando cortes",
               "quality": "Midiendo luz, color y voz", "render": "Armando el borrador", "review": "Revisando el borrador",
               "report": "Escribiendo el informe", "done": "Listo",
               # style from a reference (R5): the analyzer's stages
               "probe": "Leyendo la referencia", "shots": "Midiendo el ritmo de cortes", "audio": "Escuchando golpes y musica",
               "text": "Leyendo los textos en pantalla", "grade": "Midiendo el color", "draft": "Escribiendo el borrador de estilo"}
DRAFTS_DIR = "referencias/borradores"     # R5: drafts live next to the references, outside the style folders until saved
DRAFT_FILES = ("analysis.json", "01-analisis-referencia.md")
DRAFT_FONT_FILES = ("Inter-Medium.ttf", "LICENSE-Inter-OFL.txt")
MAX_FIELDS = 200
MAX_PROJECT_SCAN = 500
MAX_QUEUE = 20            # S-6: jobs waiting; more are refused with E_BUSY
MAX_FINISHED_JOBS = 200   # S-6: finished jobs kept in memory (job.list)
MAX_CONTACT_FRAMES = 60
MAX_DECISIONS = 500
UNREVIEWED = "sin revisar"

SLUG = {"type": "string", "pattern": r"^[a-z0-9][a-z0-9-]{0,62}\Z"}
UUID = {"type": "string", "pattern": r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z"}
JOB_ID = {"type": "string", "pattern": r"^j[0-9]{1,9}\Z"}
EMPTY = {"type": "object", "additionalProperties": False, "properties": {}}
ROOT = {"type": "string", "minLength": 3, "maxLength": 1024}
LABEL = {"type": "string", "minLength": 1, "maxLength": 80}


def _obj(required=(), **props):
    return {"type": "object", "additionalProperties": False, "required": list(required), "properties": props}


SCHEMAS = {
    "hello": EMPTY,
    "system.info": EMPTY,
    "perf.table": _obj(["mode"], mode={"enum": list(perf.MODES)}),
    "settings.get": EMPTY,
    "settings.set": {**_obj(performance_mode={"enum": list(perf.MODES)}, parallel_videos={"type": "integer", "minimum": 1, "maximum": 3},
                            upscale={"type": "boolean"}, interpolate={"type": "boolean"}),
                     "minProperties": 1},
    "workspace.list": EMPTY,
    "workspace.open": _obj(["workspace_id"], workspace_id=SLUG),
    # task 3.W1: the root is chosen in a native dialog of the app's main process; the engine validates it (workspaces.py)
    "workspace.check": _obj(["kind", "root"], kind={"enum": ["agency", "office"]}, root=ROOT),
    "workspace.add": _obj(["kind", "root", "label"], kind={"enum": ["agency", "office"]}, root=ROOT, label=LABEL),
    "workspace.rename": _obj(["workspace_id", "label"], workspace_id=SLUG, label=LABEL),
    "workspace.remove": _obj(["workspace_id"], workspace_id=SLUG),
    # Phase 3 (3.1): the corrector editor. Ops are closed objects; the engine checks ranges against the transcript.
    "edit.get": _obj(["project_id"], project_id=UUID),
    "edit.apply": _obj(["project_id", "base_rev", "ops"], project_id=UUID, base_rev={"type": "integer", "minimum": 0, "maximum": 10 ** 9},
                       ops={"type": "array", "minItems": 1, "maxItems": 200, "items": _obj(
                           ["op"], op={"enum": ["words.cut", "words.restore", "word.text", "span.restore", "span.cut",
                                                "sfx.remove", "sfx.restore", "sfx.move", "quality.set"]},
                           **{"from": {"type": "integer", "minimum": 0, "maximum": 200000}},
                           to={"anyOf": [{"type": "integer", "minimum": 0, "maximum": 200000}, {"type": "number", "minimum": 0, "maximum": 100000}]},
                           i={"type": "integer", "minimum": 0, "maximum": 200000},
                           text={"type": "string", "minLength": 1, "maxLength": 60},
                           start={"type": "number", "minimum": 0, "maximum": 100000}, end={"type": "number", "minimum": 0, "maximum": 100000},
                           t={"type": "number", "minimum": 0, "maximum": 100000},
                           on={"anyOf": [{"type": "boolean"}, {"enum": ["hook", "cut", "keyword", "number", "periodic"]}]},
                           id={"enum": list(edit_mod.QUALITY_IDS)})}),
    "edit.undo": _obj(["project_id"], project_id=UUID),
    "edit.redo": _obj(["project_id"], project_id=UUID),
    "styles.list": _obj(owner=SLUG),
    "job.start": _obj(
        ["kind", "source", "owner", "name", "style", "format"],
        kind={"enum": ["auto"]},
        source=_obj(["kind"], kind={"enum": ["file", "test_clip"]}, path={"type": "string", "minLength": 1, "maxLength": 1024}),
        owner=SLUG, name=SLUG, style=SLUG, format=SLUG,
        hook_text={"type": "string", "maxLength": 200}, gpu={"type": "boolean"}, mode={"enum": list(perf.MODES)},
        assist={"type": "boolean"}),
    "job.cancel": _obj(["job_id"], job_id=JOB_ID),
    "job.list": EMPTY,
    "project.list": EMPTY,
    "project.get": _obj(["project_id"], project_id=UUID),
    "report.path": _obj(["project_id"], project_id=UUID),
    "project.export": _obj(["project_id", "approve"], project_id=UUID, approve={"type": "boolean"},
                           profile={"enum": ["draft", "final"]}, resolution={"enum": ["source", "720"]}, fps={"enum": [24, 30]}),
    "clip.check": _obj(["path"], path={"type": "string", "minLength": 1, "maxLength": 1024}),
    "project.decide": _obj(["project_id", "decisions"], project_id=UUID,
                           decisions={"type": "array", "minItems": 1, "maxItems": 200, "items": _obj(
                               ["id", "status"], id={"type": "string", "pattern": r"^p[0-9]{1,6}\Z"},
                               status={"enum": ["proposed", "accepted", "rejected"]})}),
    "project.rerender": _obj(["project_id"], project_id=UUID),
    "project.proxy": _obj(["project_id"], project_id=UUID),
    # Phase 3 (3.4): exact view: up to 5 s of the OUTPUT rendered by the real engine with the current edits
    "project.exact": _obj(["project_id", "start"], project_id=UUID, start={"type": "number", "minimum": 0, "maximum": 100000},
                          duration={"type": "number", "minimum": 0.2, "maximum": 5}),
    "project.hook": _obj(["project_id", "choice"], project_id=UUID, choice={"type": "integer", "minimum": 0, "maximum": 9}),
    "style.fromReference": _obj(["path"], path={"type": "string", "minLength": 1, "maxLength": 1024}, owner=SLUG),
    "style.saveDraft": _obj(["style_id"], style_id=SLUG, owner=SLUG),
    # Phase 3 (3.E1): style editor. `data` is checked against the closed style schema by style_edit (never trusted here).
    "style.get": _obj(["style_id"], style_id=SLUG, owner=SLUG),
    "style.validate": _obj(["data"], data={"type": "object"}),
    "style.save": _obj(["style_id", "base_version", "data"], style_id=SLUG, owner=SLUG, mark_reviewed={"type": "boolean"},
                       base_version={"type": "string", "pattern": r"^\d{1,4}\.\d{1,4}\.\d{1,6}\Z"}, data={"type": "object"}),
    "style.duplicate": _obj(["style_id", "new_id", "name"], style_id=SLUG, new_id=SLUG, owner=SLUG,
                            name={"type": "string", "minLength": 1, "maxLength": 80}),
    "style.history": _obj(["style_id"], style_id=SLUG, owner=SLUG),
    "style.restore": _obj(["style_id", "version", "base_version"], style_id=SLUG, owner=SLUG,
                          version={"type": "string", "pattern": r"^\d{1,4}\.\d{1,4}\.\d{1,6}\Z"},
                          base_version={"type": "string", "pattern": r"^\d{1,4}\.\d{1,4}\.\d{1,6}\Z"}),
}


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class _Job:
    def __init__(self, jid, params, ws, style):
        self.id, self.params, self.ws, self.style = jid, params, ws, style
        self.state = "queued"
        self.cancel = threading.Event()
        self.thread = None
        self.step, self.pct = "queued", 0
        self.t0 = time.monotonic()
        self.on_cancel = None     # called when the job is cancelled while still queued (restores a re-rendered project)

    @property
    def kind(self):
        return self.params.get("_kind", "auto")

    def summary(self):
        return {"job_id": self.id, "kind": self.kind, "state": self.state, "step": self.step, "pct": self.pct,
                "owner": self.params.get("owner", ""), "name": self.params.get("name", "")}


class Server:
    def __init__(self, stdin, stdout, dev: bool = False):
        self.stdin, self.stdout, self.dev = stdin, stdout, dev
        self._wlock = threading.Lock()
        self.lock = threading.RLock()
        self.ws = None
        self.projects: dict = {}      # project id -> project dir (inside the open workspace)
        self.queue = collections.deque()
        self.jobs: dict = {}
        self.running: dict = {}
        self.limits = jobqueue.ResourceLimits()
        self.next_job = 1
        self.in_flight: set = set()
        self.threads: list = []
        self.exporting = 0            # S-4: exports in flight; the workspace cannot change meanwhile
        self.stopping = False
        self.busy_projects: set[str] = set()
        self.busy_kind: dict = {}     # project id -> the threaded method that holds it (edits wait only for an export)
        self.methods = {
            "hello": (self.m_hello, False), "system.info": (self.m_system_info, True), "settings.get": (self.m_settings_get, False),
            "perf.table": (self.m_perf_table, True),
            "settings.set": (self.m_settings_set, False), "workspace.list": (self.m_ws_list, False),
            "workspace.open": (self.m_ws_open, False), "workspace.check": (self.m_ws_check, False),
            "workspace.add": (self.m_ws_add, False), "workspace.rename": (self.m_ws_rename, False),
            "workspace.remove": (self.m_ws_remove, False), "styles.list": (self.m_styles_list, False),
            "job.start": (self.m_job_start, False), "job.cancel": (self.m_job_cancel, False), "job.list": (self.m_job_list, False),
            "project.list": (self.m_project_list, False), "project.get": (self.m_project_get, False),
            "report.path": (self.m_report_path, False), "project.export": (self.m_export, True),
            "clip.check": (self.m_clip_check, True), "project.decide": (self.m_project_decide, False),
            "project.rerender": (self.m_project_rerender, False),
            "project.proxy": (self.m_project_proxy, True), "project.hook": (self.m_project_hook, False),
            "project.exact": (self.m_project_exact, True),
            "style.fromReference": (self.m_style_from_reference, False), "style.saveDraft": (self.m_style_save_draft, False),
            "edit.get": (self.m_edit_get, False), "edit.apply": (self.m_edit_apply, False),
            "style.get": (self.m_style_get, False), "style.validate": (self.m_style_validate, False),
            "style.save": (self.m_style_save, False), "style.duplicate": (self.m_style_duplicate, False),
            "style.history": (self.m_style_history, False), "style.restore": (self.m_style_restore, False),
            "edit.undo": (self.m_edit_undo, False), "edit.redo": (self.m_edit_redo, False),
        }

    # ------------------------------------------------------------ output
    def emit(self, obj: dict) -> None:
        line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        data = (line + "\n").encode("utf-8")
        with self._wlock:
            try:
                self.stdout.write(data)
                self.stdout.flush()
            except (OSError, ValueError):   # the parent is gone: stop quietly
                self.stopping = True

    def error(self, rid, code, message):
        self.emit({"id": rid, "error": {"code": code, "message": message}})

    # ------------------------------------------------------------ main loop
    def run(self) -> int:
        reader = _PipeReader.wrap(self.stdin)
        if reader is not None:
            self.stdin = reader
        while not self.stopping:
            try:
                raw = self.stdin.readline(MAX_LINE + 1)
            except (OSError, ValueError):
                break
            if not raw:
                break  # EOF: the parent closed stdin
            if len(raw) > MAX_LINE and not raw.endswith(b"\n"):
                self._drain_line()
                self.error(None, "E_TOO_LARGE", f"linea mayor de {MAX_LINE} bytes")
                continue
            self.handle_line(raw)
        self.shutdown()
        return 0

    def _drain_line(self):
        while True:
            chunk = self.stdin.readline(65536)
            if not chunk or chunk.endswith(b"\n"):
                return

    def handle_line(self, raw: bytes) -> None:
        if not raw.strip():
            return
        try:
            msg = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError, RecursionError):
            return self.error(None, "E_BAD_JSON", "el mensaje no es JSON valido en UTF-8")
        if not isinstance(msg, dict):
            return self.error(None, "E_BAD_REQUEST", "se esperaba un objeto JSON")
        rid = msg.get("id")
        if not isinstance(rid, int) or isinstance(rid, bool) or not 0 <= rid <= 2 ** 53:
            return self.error(None, "E_BAD_REQUEST", "id debe ser un entero")
        if set(msg) - {"id", "method", "params"}:
            return self.error(rid, "E_BAD_REQUEST", "campos no permitidos en la peticion")
        method = msg.get("method")
        if not isinstance(method, str) or method not in self.methods:
            return self.error(rid, "E_UNKNOWN_METHOD", "metodo desconocido")
        params = msg.get("params", {})
        errs = schema.errors_for(params, SCHEMAS[method])
        if errs:
            return self.error(rid, "E_INVALID_PARAMS", "; ".join(errs[:4]))
        with self.lock:
            if rid in self.in_flight:
                return self.error(rid, "E_BAD_REQUEST", "id ya en uso")
            self.in_flight.add(rid)
        fn, threaded = self.methods[method]
        if threaded:
            self.threads = [t for t in self.threads if t.is_alive()]
            if len(self.threads) >= MAX_QUEUE:
                self.in_flight.discard(rid)
                return self.error(rid, "E_BUSY", "hay demasiadas operaciones pendientes")
            if method in ("project.export", "project.proxy", "project.exact"):
                with self.lock:
                    if params["project_id"] in self.busy_projects:
                        self.in_flight.discard(rid)
                        return self.error(rid, "E_BUSY", "el proyecto esta ocupado")
                    self.busy_projects.add(params["project_id"])
                    self.busy_kind[params["project_id"]] = method
            t = threading.Thread(target=self._dispatch, args=(rid, method, fn, params), daemon=True)
            self.threads.append(t)
            t.start()
        else:
            self._dispatch(rid, method, fn, params)

    def _dispatch(self, rid, method, fn, params):
        try:
            result = fn(params)
            self.emit({"id": rid, "result": result})
        except RpcError as e:
            self.error(rid, e.code, e.message)
        except Exception as e:  # noqa: BLE001
            code, msg = _map_error(e)
            if code == "E_INTERNAL":
                print(f"[serve] {method}: {redact(traceback.format_exc())}", file=sys.stderr)
            self.error(rid, code, msg)
        finally:
            with self.lock:
                self.in_flight.discard(rid)
                if method in ("project.export", "project.proxy", "project.exact"):
                    self.busy_projects.discard(params["project_id"])
                    self.busy_kind.pop(params["project_id"], None)

    def shutdown(self):
        with self.lock:
            self.stopping = True
            for j in self.queue:
                if j.on_cancel:
                    j.on_cancel()
            self.queue.clear()
            for j in self.running.values():
                j.cancel.set()
            ts = [j.thread for j in self.running.values() if j.thread]
        for t in ts + self.threads:
            t.join(timeout=20)

    # ------------------------------------------------------------ helpers
    def need_ws(self):
        if self.ws is None:
            raise RpcError("E_NO_WORKSPACE", "abra un espacio de trabajo primero (workspace.open)")
        return self.ws

    def rel(self, p) -> str:
        return Path(os.path.relpath(p, self.ws.root)).as_posix()

    def scan_projects(self):
        ws = self.need_ws()
        found, out = {}, []
        base = ws.root / ws.owners_dir
        if base.is_dir() and not is_reparse(base):
            for owner in sorted(base.iterdir()):
                vids = owner / "videos"
                if not owner.is_dir() or is_reparse(owner) or not vids.is_dir() or is_reparse(vids):
                    continue
                for pdir in sorted(vids.iterdir()):
                    if len(out) >= MAX_PROJECT_SCAN:
                        break
                    if not pdir.is_dir() or is_reparse(pdir):
                        continue
                    try:
                        d = project.load(pdir).data
                    except (OSError, ValueError):
                        continue
                    found[d["id"]] = pdir
                    out.append({"project_id": d["id"], "owner": d["owner"]["slug"], "slug": d["slug"], "format": d["format"],
                                "status": d["status"], "created": d["created"], "style": d["style"]["pack"],
                                "poster": self._file_in(pdir, "thumbnails/poster.jpg"),
                                "duration": (d.get("review", {}).get("measured", {}) or {}).get("duration")})
        self.projects = found
        return out

    def project_by_id(self, pid):
        ws = self.need_ws()
        if pid not in self.projects:
            self.scan_projects()
        pdir = self.projects.get(pid)
        if pdir is None:
            raise RpcError("E_NOT_FOUND", "proyecto desconocido")
        safe_join(ws.root, self.rel(pdir))    # still inside the workspace, no links on the way
        return project.load(pdir)

    # ------------------------------------------------------------ methods
    def m_hello(self, _p):
        return {"protocol": PROTOCOL, "engine": ENGINE, "methods": sorted(self.methods), "dev": self.dev, "max_line": MAX_LINE}

    def m_system_info(self, _p):
        hw = perf.detect()
        st = perf.load_settings()
        return {"hardware": hw, "settings": st, "modes": _modes(), "routes": perf.routes(st["performance_mode"], hw),
                "speeds": perf.speed_summary()}

    def m_perf_table(self, p):
        from . import enhance_ai
        st = perf.load_settings()
        # Q-1: the optional Real-ESRGAN exe only runs (GPU probe) once the person has switched Calidad maxima on
        available = enhance_ai.available(probe_gpu=bool(st.get("upscale") or st.get("interpolate")))
        quality = dict(available, estimate_upscale_s=enhance_ai.estimate(60, 30),
                       estimate_interpolate_s=enhance_ai.estimate(60, 30, upscale=False, interpolate=True),
                       estimate_both_s=enhance_ai.estimate(60, 30, interpolate=True))
        speeds = perf.speed_summary()
        rows = []
        for task, route in perf.routes(p["mode"]).items():
            if task == "max_quality":
                gpu = available["upscale"] or available["interpolate"]
                enabled = gpu and p["mode"] != "cpu_only"
                route.update(device="gpu" if enabled else "off", backend="Vulkan" if enabled else "",
                             note="Opcional" if enabled else "Solo CPU" if gpu else "Falta modelo o GPU compatible")
            measured = speeds.get(f"{task}/{route['device']}", {}).get("median_rtf")
            rows.append(dict(route, label=perf.TASK_LABELS[task], measured=None if measured is None else f"{measured:g} s/s",
                             measured_rtf=measured))
        return {"rows": rows, "quality": quality}

    def m_settings_get(self, _p):
        return {"settings": perf.load_settings(), "modes": _modes()}

    def m_settings_set(self, p):
        return {"settings": perf.save_settings(**p), "modes": _modes()}

    def m_ws_list(self, _p):
        # every registered workspace, with `available` false when its folder is not reachable now (disk not connected)
        return {"workspaces": workspaces.list_public()}

    # ---- task 3.W1: register, rename and remove workspaces from the app
    def m_ws_check(self, p):
        return workspaces.check(p["kind"], p["root"])

    def m_ws_add(self, p):
        return workspaces.add(p["kind"], p["root"], p["label"])

    def m_ws_rename(self, p):
        return workspaces.rename(p["workspace_id"], p["label"])

    def m_ws_remove(self, p):
        """Only the registry entry goes; the folder is never touched. The open workspace is closed first (refused while busy)."""
        with self.lock:
            is_open = self.ws is not None and self.ws.id == p["workspace_id"]
            if is_open and (self.running or self.queue or self.exporting or self.busy_projects):
                raise RpcError("E_BUSY", "hay videos en proceso en este espacio: espere o cancele antes de quitarlo")
            r = workspaces.remove(p["workspace_id"])
            if is_open:
                self.ws, self.projects = None, {}
        return {**r, "closed": is_open}

    def m_ws_open(self, p):
        known = {w["id"]: w for w in launcher.load_workspaces()}
        w = known.get(p["workspace_id"])
        if w is None:
            raise RpcError("E_NOT_FOUND", "espacio desconocido")
        with self.lock:
            if self.running or self.queue or self.exporting or self.busy_projects:
                raise RpcError("E_BUSY", "hay videos en proceso: espere o cancele antes de cambiar de espacio")
            self.ws = styles.Workspace(w["id"], w["kind"], Path(w["root"]))
            self.projects = {}
        base = self.ws.root / self.ws.owners_dir
        owners = [d.name for d in sorted(base.iterdir()) if d.is_dir() and not is_reparse(d) and _is_slug(d.name)] if base.is_dir() else []
        recovered = self._recover_interrupted()
        # `root` is for the app's main process only (it confines bmedit-media://); the preload never forwards it.
        return {"workspace_id": w["id"], "kind": w["kind"], "label": w["label"], "root": str(self.ws.root), "owners": owners,
                "recovered": recovered}

    def _recover_interrupted(self) -> int:
        """Phase 3 (3.6): a project left "processing" by a close in the middle of a job (no job of this engine runs when a
        workspace opens: workspace.open is refused while busy). The last good draft comes back (draft.prev.mp4 if the rebuild
        had moved it away), the person's edits stay as they are in project.json, and a notice says what happened."""
        n = 0
        try:
            self.scan_projects()
        except Exception:  # noqa: BLE001 - recovery never blocks opening a workspace
            return 0
        for pdir in list(self.projects.values()):
            try:
                pr = project.load(pdir)
            except (OSError, ValueError, schema.SchemaError):
                continue
            d = pr.data
            if d.get("status") != "processing":
                continue
            draft, prev = pr.work / "draft.mp4", pr.work / "draft.prev.mp4"
            # F3-03: draft.prev.mp4 only exists while a rebuild has not finished, so it is the good one even if a (maybe
            # half-written) draft.mp4 is there; without it, a draft counts only if a pass had finished before (review data)
            if prev.is_file() and not is_reparse(prev):
                os.replace(prev, draft)
                good = True
            else:
                good = draft.is_file() and not is_reparse(draft) and bool(d.get("review"))
            if good:
                d["status"] = "draft"
                note = "El programa se cerro mientras trabajaba: se recupero el ultimo borrador. Tus ediciones estan guardadas."
            else:
                d["status"] = "new"
                note = "El programa se cerro antes del primer borrador: vuelve a procesar el clip."
            d["warnings"] = (list(d.get("warnings", [])) + [note])[-200:]
            project.save(pr)
            n += 1
        return n

    def m_styles_list(self, p):
        ws = self.need_ws()
        packs = styles.list_packs(ws, p.get("owner"))
        root = os.path.realpath(ws.root)
        return {"styles": [{"style_id": s.id, "name": s.data["name"], "version": s.version, "scope": s.data["scope"],
                            "origin": "workspace" if paths.is_inside(root, s.dir) else "app",
                            "reviewed": (s.data.get("provenance") or {}).get("review") != UNREVIEWED,
                            "formats": [{"format": k, "label": v["label"]} for k, v in s.data["formats"].items()]} for s in packs]}

    # ---- style from a reference (R5 / ADR-011)
    def m_style_from_reference(self, p):
        """Queued job (15 s to 2 min): measure a reference video and write a DRAFT pack in referencias/borradores/<id>/.
        The draft is not a style yet: styles.list does not see it until style.saveDraft copies it (REQ-093)."""
        ws = self.need_ws()
        clip = self._workspace_clip(p["path"])
        owner = p.get("owner")
        if owner and not safe_join(ws.root, f"{ws.owners_dir}/{owner}").is_dir():
            raise RpcError("E_NOT_FOUND", f"no existe {ws.owners_dir}/{owner} en este espacio")
        job = self._enqueue({"_kind": "reference", "_clip": clip, "owner": owner or "", "name": "estilo-desde-ejemplo"}, ws, None)
        return {"job_id": job.id, "state": job.state}

    def _run_reference(self, job, cb):
        from .reference import style_from_reference   # heavy imports (librosa, onnxruntime) only when a reference is analysed
        ws = job.ws
        drafts = safe_join(ws.root, DRAFTS_DIR)        # no link on the way (same rule as every folder we write into)
        drafts.mkdir(parents=True, exist_ok=True)
        floor = {"probe": 2, "shots": 10, "audio": 30, "text": 50, "grade": 90}
        last = [0]

        def progress(stage, frac):
            if stage in floor:
                pct = max(last[0], floor[stage], min(95, int(round(frac * 95))))
                last[0] = pct
                cb(stage, pct)
        cb("probe", 1)
        with tempfile.TemporaryDirectory(dir=drafts) as stage:
            # Q-11: ref.wav and frames stay inside the workspace (this confined temp folder), never in %TEMP%
            r = style_from_reference(self._workspace_clip(job.params["_clip"]), stage, progress=progress, work_root=stage)
            proc.check_cancel()
            sid = check_slug(r["style_id"])
            dest = safe_join(drafts, sid)
            # A repeated analysis can have the same style id. Publish only complete drafts.
            with self.lock:
                fresh = safe_join(stage, sid)
                if dest.exists():
                    # Same input digest and the same generated pack. A person can reopen
                    # an unfinished review after restarting the application.
                    existing = safe_join(drafts, f"{sid}/style.json")
                    if existing.stat().st_size > styles.MAX_STYLE_BYTES or existing.read_bytes() != (fresh / "style.json").read_bytes():
                        raise FileExistsError("Ya existe un borrador distinto con este identificador.")
                else:
                    os.rename(fresh, dest)
        cb("draft", max(last[0], 97))
        fields = [{"path": k, "value": v.get("value"), "confidence": v.get("confidence"), "score": v.get("score"),
                   "evidence": str(v.get("evidence", ""))[:300]} for k, v in list(r["fields"].items())[:MAX_FIELDS]]
        return {"kind": "reference", "style_id": r["style_id"], "draft_dir": f"{DRAFTS_DIR}/{r['style_id']}", "fields": fields,
                "warnings": [redact(w)[:300] for w in r.get("warnings", [])][:50], "elapsed_s": r.get("elapsed_s")}

    def m_style_save_draft(self, p):
        """Copy a draft into the workspace's style folder, marked "sin revisar" (provenance.review) until the style editor
        (phase 3) records a review. Fixed file names only; never overwrites; the copy must load as a pack."""
        ws = self.need_ws()
        sid, owner = p["style_id"], p.get("owner")
        if ws.kind == "office" and not owner:
            raise RpcError("E_INVALID_PARAMS", "en la oficina un estilo se guarda en una marca: indique owner")
        src = safe_join(ws.root, f"{DRAFTS_DIR}/{sid}")
        if not (src / "style.json").is_file() or is_reparse(src / "style.json"):
            raise RpcError("E_NOT_FOUND", "no hay un borrador con ese id en este espacio")
        if owner and not safe_join(ws.root, f"{ws.owners_dir}/{owner}").is_dir():
            raise RpcError("E_NOT_FOUND", f"no existe {ws.owners_dir}/{owner} en este espacio")
        rel_base = f"{ws.owners_dir}/{owner}/estilo-video" if owner else "estilos-video"
        styles.load_pack(src)                                   # the draft itself must be a valid pack
        data = json.loads((src / "style.json").read_text(encoding="utf-8"))
        data["scope"] = ws.kind
        data.setdefault("provenance", {})["review"] = UNREVIEWED
        base = safe_join(ws.root, rel_base)
        base.mkdir(parents=True, exist_ok=True)
        dest = safe_join(base, sid)
        if dest.exists():
            raise FileExistsError(f"Ya existe un estilo con el id {sid} en {rel_base}: no se reemplaza.")
        tmp = Path(tempfile.mkdtemp(prefix=".draft-", dir=base))
        try:
            (tmp / "fonts").mkdir(parents=True)
            (tmp / "style.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            for name in DRAFT_FILES:
                f = safe_join(src, name)
                if f.is_file() and not is_reparse(f):
                    shutil.copyfile(f, tmp / name)
            for name in DRAFT_FONT_FILES:
                f = safe_join(src, "fonts/" + name)
                if f.is_file() and not is_reparse(f):
                    shutil.copyfile(f, tmp / "fonts" / name)
            os.rename(tmp, dest)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        try:
            st = styles.load_pack(dest)
        except styles.StyleError:
            shutil.rmtree(dest, ignore_errors=True)
            raise
        return {"style_id": st.id, "name": st.data["name"], "reviewed": False, "location": f"{rel_base}/{sid}"}

    # ---- jobs
    def m_job_start(self, p):
        ws = self.need_ws()
        src = p["source"]
        if src["kind"] == "file":
            if "path" not in src:
                raise RpcError("E_INVALID_PARAMS", "source.path es obligatorio para un archivo")
            clip = self._workspace_clip(src["path"])
        else:
            if not self.dev:
                raise RpcError("E_FORBIDDEN", "el clip de prueba solo existe en modo desarrollo")
            if "path" in src:
                raise RpcError("E_INVALID_PARAMS", "el clip de prueba no lleva ruta")
            clip = None
        check_slug(p["name"], "nombre del video")
        owner_dir = safe_join(ws.root, f"{ws.owners_dir}/{p['owner']}")
        if not owner_dir.is_dir():
            raise RpcError("E_NOT_FOUND", f"no existe {ws.owners_dir}/{p['owner']} en este espacio")
        style = styles.resolve_pack(p["style"], ws, p["owner"])
        if (style.data.get("provenance") or {}).get("review") == UNREVIEWED:
            raise RpcError("E_STYLE", "Este estilo todavia esta sin revisar.")
        style.format(p["format"])
        job = self._enqueue(dict(p, _clip=clip), ws, style)
        return {"job_id": job.id, "state": job.state}

    def _enqueue(self, params, ws, style, on_cancel=None):
        with self.lock:
            if self.stopping:
                raise RpcError("E_BUSY", "el motor se esta cerrando")
            if len(self.queue) >= MAX_QUEUE:      # S-6
                raise RpcError("E_BUSY", f"hay {MAX_QUEUE} videos en cola: espere a que termine alguno")
            job = _Job(f"j{self.next_job}", params, ws, style)
            job.on_cancel = on_cancel
            self.next_job += 1
            self.jobs[job.id] = job
            self.queue.append(job)
        self._pump()
        return job

    def _trim_jobs(self):
        """S-6: keep only the last MAX_FINISHED_JOBS finished jobs (queued and running ones are never dropped)."""
        with self.lock:
            done = [k for k, j in self.jobs.items() if j.state in ("done", "error", "cancelled")]
            for k in done[:max(0, len(done) - MAX_FINISHED_JOBS)]:
                del self.jobs[k]

    def _pump(self):
        with self.lock:
            par = perf.load_settings()["parallel_videos"]
            while self.queue and len(self.running) < par and not self.stopping:
                job = self.queue.popleft()
                job.state = "running"
                self.running[job.id] = job
                job.thread = threading.Thread(target=self._run_job, args=(job,), daemon=True)
                job.thread.start()

    def _progress_cb(self, job):
        def cb(step, pct, device=None):
            job.step, job.pct = step, pct
            ev = {"event": "progress", "job": job.id, "step": step, "label": STEP_LABELS[step], "pct": pct,
                  "elapsed_s": round(time.monotonic() - job.t0, 1)}
            if device:
                ev["device"] = device
            self.emit(ev)
        return cb

    def _run_job(self, job):
        proc.set_cancel_token(job.cancel)
        try:
            cb = self._progress_cb(job)
            if job.cancel.is_set():
                raise proc.Cancelled()
            if job.kind == "reference":
                result = self._run_reference(job, cb)
                job.state, job.pct, job.step = "done", 100, "done"
                self.emit({"event": "job.done", "job": job.id, "result": result})
                return
            cb("import", 2)
            from . import auto
            kw = {}
            fake = os.environ.get("BMEDIT_IPC_FAKE_ASR") if self.dev else None
            if fake in ("1", "proposals"):
                kw["backend"] = _fake_asr_backend(proposals=(fake == "proposals"))
            if job.params.get("_rerender"):
                pr = job.params["_rerender"]
                dd = pr.data
                res = auto.run_auto(None, job.ws, dd["owner"]["slug"], dd["slug"], dd["format"], dd["style"]["pack"], reuse=pr,
                                    hook_text=_hook_for_render(dd.get("hook") or {}),
                                    hook_source=(dd.get("hook") or {}).get("source") if (dd.get("hook") or {}).get("source") in ("manual", "chosen") else None,
                                    style=job.style, limits=self.limits, progress=cb, **kw)
            else:
                clip = job.params["_clip"] or self._make_test_clip()
                res = auto.run_auto(clip, job.ws, job.params["owner"], job.params["name"], job.params["format"], job.params["style"],
                                    hook_text=job.params.get("hook_text"), gpu=bool(job.params.get("gpu")), mode=job.params.get("mode"),
                                    assist=bool(job.params.get("assist")), style=job.style, limits=self.limits, progress=cb, **kw)
            self.scan_projects()
            summary = self._summary(project.load(res["project_dir"]), res)
            job.state, job.pct, job.step = "done", 100, "done"
            self.emit({"event": "job.done", "job": job.id, "result": summary})
        except proc.Cancelled:
            if job.on_cancel:
                job.on_cancel()
            job.state = "cancelled"
            self.emit({"event": "job.cancelled", "job": job.id})
        except Exception as e:  # noqa: BLE001
            if job.on_cancel:
                job.on_cancel()
            code, msg = _map_error(e)
            if code == "E_INTERNAL":
                print(f"[serve] job {job.id}: {redact(traceback.format_exc())}", file=sys.stderr)
            job.state = "error"
            self.emit({"event": "job.error", "job": job.id, "error": {"code": code, "message": msg}})
        finally:
            proc.set_cancel_token(None)
            with self.lock:
                self.running.pop(job.id, None)
            self._trim_jobs()
            self._pump()

    def _summary(self, pr, res):
        d = pr.data
        return {"project_id": d["id"], "status": d["status"], "owner": d["owner"]["slug"], "slug": d["slug"],
                "report": self.rel(pr.dir / "informe.html") if res.get("report") else None,
                "fallbacks": _fallbacks(res["warnings"]),
                "draft": self.rel(pr.work / "draft.mp4"), "checks": res["checks"], "warnings": res["warnings"],
                "duration_in": res["duration_in"], "duration_out": res["duration_out"], "timings": res["timings"], "mode": res["mode"]}

    def _make_test_clip(self) -> str:
        out = home.home_dir() / "debug"
        out.mkdir(parents=True, exist_ok=True)
        f = out / "test-clip.mp4"
        af = "sine=frequency=300:duration=8:sample_rate=48000,volume='if(lt(mod(t,3),2),1,0)':eval=frame"
        r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [("lavfi", "testsrc2=size=360x640:rate=30:duration=8"), ("lavfi", af)],
                            ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                             "-shortest", os.fspath(f)])
        if r.returncode != 0:
            raise RuntimeError("no se pudo crear el clip de prueba")
        return str(f)

    def m_job_cancel(self, p):
        with self.lock:
            job = self.jobs.get(p["job_id"])
            if job is None:
                raise RpcError("E_NOT_FOUND", "trabajo desconocido")
            if job.state == "queued":
                self.queue.remove(job)
                job.state = "cancelled"
                if job.on_cancel:
                    job.on_cancel()
                self.emit({"event": "job.cancelled", "job": job.id})
                return {"job_id": job.id, "state": "cancelled"}
            if job.state == "running":
                job.cancel.set()
                return {"job_id": job.id, "state": "cancelling"}
            raise RpcError("E_STATE", f"el trabajo ya termino ({job.state})")

    def m_job_list(self, _p):
        with self.lock:
            return {"jobs": [j.summary() for j in self.jobs.values()]}

    # ---- projects
    def m_project_list(self, _p):
        return {"projects": self.scan_projects()}

    def _file(self, pr, rel):
        return self._file_in(pr.dir, rel)

    def _file_in(self, pdir, rel):
        p = Path(pdir) / rel
        if not p.is_file() or is_reparse(p) or is_reparse(p.parent):
            return None
        return {"rel": self.rel(p), "abs": str(p)}

    def _contact_sheet(self, pr, dur):
        from . import report as report_mod
        step = report_mod.contact_step(dur)
        out = []
        for i in range(MAX_CONTACT_FRAMES):
            f = self._file(pr, f"work/report/cs_{i + 1:03d}.jpg")
            if f is None:
                break
            out.append({"t": i * step, "file": f})
        return out

    def m_project_get(self, p):
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        return {
            "project_id": d["id"], "owner": d["owner"]["slug"], "slug": d["slug"], "format": d["format"], "status": d["status"],
            "style": d["style"], "created": d["created"],
            "sources": [{k: s.get(k) for k in ("id", "duration", "has_audio", "w", "h", "fps")} for s in d["sources"]],
            "keep": d.get("keep", []), "cuts": d.get("cuts", []), "proposals": d.get("proposals", []),
            "hook": d.get("hook"), "checks": d.get("review", {}).get("checks", []), "warnings": [redact(w) for w in d.get("warnings", [])],
            "timings": d.get("timings", {}),
            "decisions": [x for x in d.get("decisions", []) if isinstance(x, dict)][:MAX_DECISIONS],
            "duration_in": (d["sources"][0]["duration"] if d["sources"] else None),
            "duration_out": (d.get("review", {}).get("measured", {}) or {}).get("duration"),
            "routing": {"mode": (d.get("routing") or {}).get("mode"), "label": (d.get("routing") or {}).get("label"),
                        "devices": {k: v.get("device") for k, v in ((d.get("routing") or {}).get("tasks") or {}).items()
                                    if isinstance(v, dict)}},
            "contact_sheet": self._contact_sheet(pr, (d.get("review", {}).get("measured", {}) or {}).get("duration") or 0.0),
            "needs_render": _needs_render(d),
            "hook_on_screen": self._hook_on_screen(d),
            "fallbacks": _fallbacks(d.get("warnings", [])),
            "files": {"draft": self._file(pr, "work/draft.mp4"), "report": self._file(pr, "informe.html"),
                      "final": self._file(pr, f"final/{d['slug']}.mp4"), "poster": self._file(pr, "thumbnails/poster.jpg"),
                      "proxy": self._file(pr, "work/proxy.mp4")},
        }

    def _hook_on_screen(self, d) -> bool:
        """True when the project's format puts a hook text on screen (choosing a hook then changes the draft)."""
        try:
            fm = styles.resolve_pack(d["style"]["pack"], self.need_ws(), d["owner"]["slug"]).format(d["format"])
        except (styles.StyleError, PathError, KeyError):
            return False
        return bool(fm.get("hook_text"))

    # ---- review (task 2.4): preview proxy and hook choice
    def m_project_proxy(self, p):
        """540p proxy of the source with a short GOP (ADR-005); built once, then reused. Threaded: a 10 min clip takes a while."""
        ws = self.need_ws()
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        if not d["sources"]:
            raise RpcError("E_NOT_FOUND", "este proyecto no tiene clip")
        src = d["sources"][0]
        rel = self.rel(pr.dir)
        safe_join(ws.root, rel + "/work")
        clip = safe_join(ws.root, rel + "/" + src["path"])
        if not clip.is_file():
            raise RpcError("E_NOT_FOUND", "falta el clip original en raw/")
        from . import proxy as proxy_mod
        info = proxy_mod.ensure_proxy(clip, safe_join(ws.root, rel + "/work/proxy.mp4"), fps=src.get("fps"))
        if not info["reused"]:
            perf.log_speed("proxy", "cpu", info["elapsed_s"], info["duration"])
        f = self._file(pr, "work/proxy.mp4")
        if f is None:
            raise RpcError("E_NOT_FOUND", "no se pudo preparar la vista previa")
        return {"proxy": f, "duration": info["duration"], "w": info["w"], "h": info["h"], "fps": info["fps"], "reused": info["reused"],
                "elapsed_s": info["elapsed_s"], "keep": d.get("keep", []), "cuts": d.get("cuts", [])}

    def m_project_hook(self, p):
        """Choose one of the hook candidates. The draft changes on the next re-render (needs_render until then)."""
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        with self.lock:
            if d["id"] in self.busy_projects:
                raise RpcError("E_BUSY", "el proyecto esta ocupado")
            if d["status"] not in ("draft", "reviewed", "exported"):
                raise RpcError("E_STATE", f"el proyecto esta en estado '{d['status']}': espere a que termine")
            if not self._hook_on_screen(d):
                raise RpcError("E_STATE", "este formato no lleva texto de gancho en pantalla")
            h = d.get("hook") or {}
            cands = [c for c in (h.get("candidates") or []) if isinstance(c, dict) and isinstance(c.get("text"), str)]
            if p["choice"] >= len(cands):
                raise RpcError("E_NOT_FOUND", "no existe esa opcion de gancho")
            c = cands[p["choice"]]
            lines = [str(x)[:120] for x in (c.get("lines") or []) if isinstance(x, str)][:3] or [c["text"][:200]]
            rendered = h["rendered"] if isinstance(h.get("rendered"), str) else (h.get("text") or "").replace("\n", " ").strip()
            h.update(source="chosen", text=c["text"][:200], lines=lines, rendered=rendered, pending=(rendered != c["text"].strip()))
            d["hook"] = h
            project.save(pr)
        return {"hook": h, "needs_render": _needs_render(d)}

    def m_report_path(self, p):
        f = self._file(self.project_by_id(p["project_id"]), "informe.html")
        if f is None:
            raise RpcError("E_NOT_FOUND", "este proyecto todavia no tiene informe")
        return f

    def m_export(self, p):
        if p["approve"] is not True:
            raise RpcError("E_APPROVAL_REQUIRED", "exportar a final/ requiere la aprobacion explicita de la persona (approve: true)")
        ws = self.need_ws()
        pr = self.project_by_id(p["project_id"])
        rel = self.rel(pr.dir)
        safe_join(ws.root, rel + "/final")            # S-4: no link in final/ or work/ (a junction would divert the write)
        safe_join(ws.root, rel + "/work/draft.mp4")
        if _needs_render(pr.data):
            raise RpcError("E_STATE", "arme el borrador con los cambios antes de exportar")
        with self.lock:
            self.exporting += 1
        try:
            with self.limits.slot("export"):
                res = export_mod.export_project(pr.dir, approved=True, **{k: p[k] for k in ("profile", "resolution", "fps") if k in p})
            return {"final": {"rel": self.rel(res["final"]), "abs": res["final"]},
                    "package": {"rel": self.rel(res["package"]), "abs": res["package"]}}
        finally:
            with self.lock:
                self.exporting -= 1

    # ---- clip intake, proposals, re-render
    def _workspace_clip(self, path):
        clip = _check_clip(path)
        ws = self.need_ws()
        for other in launcher.load_workspaces():
            if other["id"] != ws.id and paths.is_inside(other["root"], clip):
                raise PathError("el clip pertenece a otro espacio")
        return clip

    def m_clip_check(self, p):
        """Validates the clip a person chose (same allow-list as job.start) and probes it. Returns facts, never the path."""
        path = self._workspace_clip(p["path"])
        info = media.probe_summary(path)
        if not info.get("has_video"):
            raise proc.MediaRejected("El archivo no tiene video: el editor necesita imagen.")
        return {"name": os.path.basename(path)[:200], "size_bytes": os.path.getsize(path), "duration": info["duration"],
                "w": info.get("w"), "h": info.get("h"), "fps": info.get("fps"), "has_audio": info["has_audio"]}

    def m_project_decide(self, p):
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        with self.lock:
            if d["id"] in self.busy_projects:
                raise RpcError("E_BUSY", "el proyecto esta ocupado")
            if d["status"] not in ("draft", "reviewed", "exported"):
                raise RpcError("E_STATE", f"el proyecto esta en estado '{d['status']}': espere a que termine")
            by_id = {x["id"]: x for x in d.get("proposals", [])}
            for dec in p["decisions"]:
                if dec["id"] not in by_id:
                    raise RpcError("E_NOT_FOUND", f"propuesta desconocida: {dec['id']}")
            for dec in p["decisions"]:
                by_id[dec["id"]]["status"] = dec["status"]
            project.save(pr)
        return {"proposals": d.get("proposals", []), "needs_render": _needs_render(d)}

    # ---- Phase 3 (3.E1): style editor (ADR-018). The engine validates; the app shows the per-field errors.
    def m_style_get(self, p):
        return style_edit.get(self.need_ws(), p["style_id"], p.get("owner"))

    def m_style_validate(self, p):
        try:
            data = style_edit.migrate(p["data"])
        except style_edit.StyleEditError as e:
            return {"ok": False, "errors": [{"path": "$.schema", "message": str(e)}]}
        errs = style_edit.field_errors(data)
        return {"ok": not errs, "errors": errs}

    def m_style_save(self, p):
        with self.lock:
            return style_edit.save(self.need_ws(), p["style_id"], p["base_version"], p["data"], p.get("owner"),
                                   mark_reviewed=p.get("mark_reviewed") is True)

    def m_style_duplicate(self, p):
        with self.lock:
            return style_edit.duplicate(self.need_ws(), p["style_id"], p["new_id"], p["name"], p.get("owner"))

    def m_style_history(self, p):
        return {"versions": style_edit.history(self.need_ws(), p["style_id"], p.get("owner"))}

    def m_style_restore(self, p):
        with self.lock:
            return style_edit.restore(self.need_ws(), p["style_id"], p["version"], p["base_version"], p.get("owner"))

    # ---- Phase 3 (3.4): exact view
    def m_project_exact(self, p):
        ws = self.need_ws()
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        if d["status"] not in ("draft", "reviewed", "exported"):
            raise RpcError("E_STATE", f"el proyecto esta en estado '{d['status']}': espere a que termine")
        if not d["sources"] or not pr.path(d["sources"][0]["path"]).is_file():
            raise RpcError("E_NOT_FOUND", "falta el clip original en raw/")
        from . import auto
        style = styles.resolve_pack(d["style"]["pack"], ws, d["owner"]["slug"])
        kw = {}
        fake = os.environ.get("BMEDIT_IPC_FAKE_ASR") if self.dev else None
        if fake in ("1", "proposals"):
            kw["backend"] = _fake_asr_backend(proposals=(fake == "proposals"))
        h = d.get("hook") or {}
        r = auto.run_auto(None, ws, d["owner"]["slug"], d["slug"], d["format"], d["style"]["pack"], reuse=pr, report=False,
                          hook_text=_hook_for_render(h), hook_source=h.get("source") if h.get("source") in ("manual", "chosen") else None,
                          style=style, limits=self.limits, exact=(p["start"], p.get("duration", 5.0)), **kw)
        return {"file": {"rel": self.rel(r["exact"]), "abs": r["exact"]}, "start": r["start"], "duration": r["duration"],
                "encoder": r["encoder"], "elapsed_s": r["seconds"]}

    # ---- Phase 3 (3.1): the corrector editor (REQ-034, REQ-081)
    def _edit_target(self, p):
        """Edits wait for an export (it reads the project to copy it); the proxy and the exact view never write project.json, so
        the person can keep editing while the preview is prepared."""
        pr = self.project_by_id(p["project_id"])
        if pr.data["id"] in self.busy_projects and self.busy_kind.get(pr.data["id"]) == "project.export":
            raise RpcError("E_BUSY", "el proyecto se esta exportando: espere a que termine")
        return pr

    def _edit_result(self, pr, v):
        return {**v, "keep": [{"start": k["start"], "end": k["end"]} for k in pr.data.get("keep", [])],
                "needs_render": _needs_render(pr.data)}

    def m_edit_get(self, p):
        pr = self.project_by_id(p["project_id"])
        return self._edit_result(pr, edit_mod.view(pr))

    def m_edit_apply(self, p):
        with self.lock:
            pr = self._edit_target(p)
            return self._edit_result(pr, edit_mod.apply(pr, p["base_rev"], p["ops"]))

    def m_edit_undo(self, p):
        with self.lock:
            pr = self._edit_target(p)
            return self._edit_result(pr, edit_mod.undo(pr))

    def m_edit_redo(self, p):
        with self.lock:
            pr = self._edit_target(p)
            return self._edit_result(pr, edit_mod.redo(pr))

    def m_project_rerender(self, p):
        ws = self.need_ws()
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        with self.lock:
            if d["id"] in self.busy_projects:
                raise RpcError("E_BUSY", "el proyecto esta ocupado")
            if d["status"] not in ("draft", "reviewed", "exported"):
                raise RpcError("E_STATE", f"el proyecto esta en estado '{d['status']}': solo se vuelve a armar un borrador")
            if not d["sources"] or not pr.path(d["sources"][0]["path"]).is_file():
                raise RpcError("E_NOT_FOUND", "falta el clip original en raw/")
            style = styles.resolve_pack(d["style"]["pack"], ws, d["owner"]["slug"])
            prev = d["status"]
            d["status"] = "processing"
            project.save(pr)

            def restore():
                d["status"] = prev
                project.save(pr)
            try:
                job = self._enqueue({"owner": d["owner"]["slug"], "name": d["slug"], "_rerender": pr}, ws, style, on_cancel=restore)
            except RpcError:
                restore()
                raise
        return {"job_id": job.id, "state": job.state}


# ---------------------------------------------------------------- module helpers
def _modes():
    return [{"id": m, "label": perf.MODE_LABELS[m]} for m in perf.MODES]


def _reject_constant(name):
    raise ValueError(f"constante no permitida: {name}")


def _is_slug(name: str) -> bool:
    try:
        check_slug(name)
        return True
    except PathError:
        return False


def _hook_for_render(h: dict):
    """The hook text a re-render must keep: the person's own text, or the candidate they chose (with its line breaks)."""
    if h.get("source") == "manual":
        return h.get("text")
    if h.get("source") == "chosen":
        lines = [x for x in (h.get("lines") or []) if isinstance(x, str) and x.strip()]
        return "\n".join(lines) if lines else h.get("text")
    return None


def _needs_render(d) -> bool:
    """True when a decision (accepted/rejected cut, chosen hook) is not yet reflected in the draft. Cuts are snapped to whole
    frames, so a proposal counts as applied when most of its span (>= 60 %) lies inside the applied cuts."""
    if (d.get("hook") or {}).get("pending"):
        return True
    if (d.get("edits") or {}).get("dirty"):     # Phase 3: edits in the editor not yet in the draft
        return True
    cuts = [(c["start"], c["end"]) for c in d.get("cuts", [])]
    for x in d.get("proposals", []):
        span = max(1e-6, x["end"] - x["start"])
        covered = sum(max(0.0, min(x["end"], b) - max(x["start"], a)) for a, b in cuts)
        if (x["status"] == "accepted") != (covered / span >= 0.6):
            return True
    return False


def _map_error(e):
    code, msg = _map_error_raw(e)
    return code, redact(msg)[:300]


def _fallbacks(warnings) -> list:
    """GPU -> CPU notices the engine wrote (transcription or encoder): the person is told, the run is not stopped."""
    return [redact(w)[:200] for w in warnings if "se repitio en CPU" in str(w)]


def _map_error_raw(e):
    if isinstance(e, OSError) and getattr(e, "errno", None) == errno.ENOSPC:
        return "E_DISK_FULL", "No hay espacio en el disco. Libere espacio y vuelva a intentarlo; el proyecto no se perdio."
    if isinstance(e, style_edit.StyleConflict):
        return "E_CONFLICT", str(e)[:300]
    if isinstance(e, style_edit.StyleFields):
        return "E_STYLE_FIELDS", str(e)[:300]
    if isinstance(e, style_edit.StyleEditError):
        return "E_STYLE", str(e)[:300]
    if isinstance(e, edit_mod.Conflict):
        return "E_CONFLICT", str(e)[:300]
    if isinstance(e, edit_mod.EditError):
        return "E_EDIT", str(e)[:300]
    if isinstance(e, workspaces.WorkspaceError):
        return "E_WORKSPACE", str(e)[:300]
    if isinstance(e, PathError):
        return "E_PATH", str(e)[:300]
    if isinstance(e, styles.StyleError):
        return "E_STYLE", str(e)[:300]
    if isinstance(e, export_mod.ExportError):
        return "E_EXPORT", str(e)[:300]
    if isinstance(e, proc.MediaRejected) or type(e).__name__ == "ReferenceError":
        return "E_MEDIA", str(e)[:300]
    if isinstance(e, proc.ToolError):
        return "E_TOOL", str(e)[:300]
    if isinstance(e, guard.NetworkBlocked):
        return "E_NETWORK_BLOCKED", "el motor no abre conexiones de red"
    if isinstance(e, FileExistsError):
        return "E_EXISTS", str(e)[:300]
    if isinstance(e, FileNotFoundError):
        return "E_NOT_FOUND", str(e)[:300]
    if isinstance(e, (ValueError, schema.SchemaError)):
        return "E_INVALID", str(e)[:300]
    return "E_INTERNAL", "error interno del motor (ver el registro)"


def _fake_asr_backend(seconds=8, period=3.0, on=2.0, proposals=False):
    """Dev/E2E only (needs --dev and BMEDIT_IPC_FAKE_ASR=1 or =proposals): words aligned with the tone bursts of the test
    clip. `proposals` puts a hesitation with a comma ("este,") in the second burst: the filler rules rate it 0.7, so it is
    a proposal for the person to accept, not an applied cut."""
    sents = [("hola", "amigos", "bienvenidos"), ("hoy", "hablamos", "de", "videos"), ("primero", "grabamos", "con", "luz")]
    if proposals:
        sents[1] = ("hoy", "este,", "hablamos", "de", "videos")

    def backend(wav, lang, prompt):
        words, segs, b, k = [], [], 0.0, 0
        while b < seconds:
            sent = sents[k % len(sents)]
            step = (on - 0.2) / len(sent)
            ws = []
            for i, t in enumerate(sent):
                s = b + 0.1 + i * step
                ws.append({"word": t, "start": s, "end": s + step - 0.05})
            words += ws
            segs.append({"start": b + 0.1, "end": ws[-1]["end"], "text": " ".join(sent)})
            b += period
            k += 1
        return {"segments": segs, "words": words, "duration": float(seconds)}
    return backend


class _PipeReader:
    """Windows only. A synchronous ReadFile left pending on the stdin pipe blocks other calls on the same handle; loading a
    native DLL in a worker thread (numpy, cv2, numba, soundfile, onnxruntime: the reference analyzer) then hangs until the
    app sends its next request, which it does not do while it waits for the job's events. So the main loop never leaves a
    read pending: it asks PeekNamedPipe how many bytes are there and reads only those (10 ms polling while idle)."""
    POLL_S = 0.01

    def __init__(self, fd: int, handle: int, peek):
        self.fd, self.handle, self.peek = fd, handle, peek
        self.buf = b""
        self.eof = False

    @classmethod
    def wrap(cls, stream):
        if os.name != "nt":
            return None
        try:
            fd = stream.fileno()
        except (AttributeError, OSError, ValueError):
            return None                       # tests pass BytesIO: plain reads are fine there
        import ctypes
        import msvcrt
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = msvcrt.get_osfhandle(fd)
        k32.GetFileType.argtypes = [wintypes.HANDLE]
        if k32.GetFileType(handle) != 3:     # FILE_TYPE_PIPE; a console or a file keeps the plain reader
            return None
        peek = k32.PeekNamedPipe
        peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                         ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        peek.restype = wintypes.BOOL

        def available():
            n = wintypes.DWORD(0)
            return n.value if peek(handle, None, 0, None, ctypes.byref(n), None) else None
        return cls(fd, handle, available)

    def readline(self, limit: int = -1) -> bytes:
        while True:
            i = self.buf.find(b"\n")
            if i >= 0 and (limit < 0 or i < limit):
                line, self.buf = self.buf[:i + 1], self.buf[i + 1:]
                return line
            if 0 <= limit <= len(self.buf):
                line, self.buf = self.buf[:limit], self.buf[limit:]
                return line
            if self.eof:
                line, self.buf = self.buf, b""
                return line
            n = self.peek()
            if n is None:                     # the writer closed the pipe: EOF
                self.eof = True
            elif n == 0:
                time.sleep(self.POLL_S)
            else:
                self.buf += os.read(self.fd, min(n, 1 << 20))


def serve(dev: bool = False, stdin=None, stdout=None) -> int:
    # Import the common heavy modules (numpy...) on the MAIN thread before the read loop (faster first job). The hang they used
    # to work around (a DLL load in a worker thread while the main thread sits in a blocking pipe read) is fixed for every
    # module by _PipeReader, which never leaves a read pending.
    import numpy  # noqa: F401
    from . import auto, quality, transcribe, voice  # noqa: F401
    guard.install()
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    sys.stdout = sys.stderr      # nothing but protocol lines may reach the real stdout
    # Security review F-3/F-5: hash the pinned whisper.cpp files and model in the background at start, so the first job does not wait
    # for the 1.5 GB hash and a swapped file is noticed early. Failures only mean "GPU transcription unavailable" (CPU fallback).
    if os.environ.get("BMEDIT_SERVE_NO_PREVERIFY") != "1":
        from . import whispercpp
        threading.Thread(target=whispercpp.available, daemon=True).start()
    return Server(stdin, stdout, dev=dev).run()
