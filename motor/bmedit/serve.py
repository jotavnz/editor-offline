"""`bmedit serve`: the engine as a daemon for the desktop app (ADR-007, Phase 2 task 2.1).

Transport: the parent writes ONE JSON object per line on stdin and reads ONE JSON object per line on stdout (UTF-8,
at most MAX_LINE bytes per line). Logs go to stderr only; a stray print() is redirected there. No ports, no network
(guard.install() stays on). When stdin closes (the app died or quit) the engine cancels its jobs and exits.

Protocol `bmedit.ipc/1`
  request   {"id": <int>, "method": "<name>", "params": {...}}
  response  {"id": <int>, "result": {...}}  |  {"id": <int|null>, "error": {"code": "E_...", "message": "..."}}
  event     {"event": "progress"|"job.done"|"job.error"|"job.cancelled", ...}
Methods: hello, system.info, settings.get, settings.set, workspace.list, workspace.open, styles.list, job.start,
job.cancel, job.list, project.list, project.get, report.path, project.export (needs approve=true).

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
import sys
import threading
import time
import traceback
from pathlib import Path

from . import export as export_mod
from . import guard, home, jobqueue, launcher, media, perf, proc, project, schema, styles
from . import paths
from .paths import PathError, _check_segment, check_slug, is_reparse, safe_join

PROTOCOL = "bmedit.ipc/1"
ENGINE = "bmedit 0.1.0"
MAX_LINE = 1_000_000
CLIP_EXTS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
STEP_LABELS = {"queued": "En cola", "import": "Importando el clip", "transcribe": "Transcribiendo", "cuts": "Buscando cortes",
               "quality": "Midiendo luz, color y voz", "render": "Armando el borrador", "review": "Revisando el borrador",
               "report": "Escribiendo el informe", "done": "Listo"}
MAX_PROJECT_SCAN = 500
MAX_QUEUE = 20            # S-6: jobs waiting; more are refused with E_BUSY
MAX_FINISHED_JOBS = 200   # S-6: finished jobs kept in memory (job.list)
MAX_CONTACT_FRAMES = 60
MAX_DECISIONS = 500

SLUG = {"type": "string", "pattern": r"^[a-z0-9][a-z0-9-]{0,62}\Z"}
UUID = {"type": "string", "pattern": r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z"}
JOB_ID = {"type": "string", "pattern": r"^j[0-9]{1,9}\Z"}
EMPTY = {"type": "object", "additionalProperties": False, "properties": {}}


def _obj(required=(), **props):
    return {"type": "object", "additionalProperties": False, "required": list(required), "properties": props}


SCHEMAS = {
    "hello": EMPTY,
    "system.info": EMPTY,
    "settings.get": EMPTY,
    "settings.set": {**_obj(performance_mode={"enum": list(perf.MODES)}, parallel_videos={"type": "integer", "minimum": 1, "maximum": 3}),
                     "minProperties": 1},
    "workspace.list": EMPTY,
    "workspace.open": _obj(["workspace_id"], workspace_id=SLUG),
    "styles.list": _obj(owner=SLUG),
    "job.start": _obj(
        ["kind", "source", "owner", "name", "style", "format"],
        kind={"enum": ["auto"]},
        source=_obj(["kind"], kind={"enum": ["file", "test_clip"]}, path={"type": "string", "minLength": 1, "maxLength": 1024}),
        owner=SLUG, name=SLUG, style=SLUG, format=SLUG,
        hook_text={"type": "string", "maxLength": 200}, gpu={"type": "boolean"}, mode={"enum": list(perf.MODES)}),
    "job.cancel": _obj(["job_id"], job_id=JOB_ID),
    "job.list": EMPTY,
    "project.list": EMPTY,
    "project.get": _obj(["project_id"], project_id=UUID),
    "report.path": _obj(["project_id"], project_id=UUID),
    "project.export": _obj(["project_id", "approve"], project_id=UUID, approve={"type": "boolean"}),
    "clip.check": _obj(["path"], path={"type": "string", "minLength": 1, "maxLength": 1024}),
    "project.decide": _obj(["project_id", "decisions"], project_id=UUID,
                           decisions={"type": "array", "minItems": 1, "maxItems": 200, "items": _obj(
                               ["id", "status"], id={"type": "string", "pattern": r"^p[0-9]{1,6}\Z"},
                               status={"enum": ["proposed", "accepted", "rejected"]})}),
    "project.rerender": _obj(["project_id"], project_id=UUID),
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

    def summary(self):
        return {"job_id": self.id, "state": self.state, "step": self.step, "pct": self.pct,
                "owner": self.params["owner"], "name": self.params["name"]}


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
        self.methods = {
            "hello": (self.m_hello, False), "system.info": (self.m_system_info, True), "settings.get": (self.m_settings_get, False),
            "settings.set": (self.m_settings_set, False), "workspace.list": (self.m_ws_list, False),
            "workspace.open": (self.m_ws_open, False), "styles.list": (self.m_styles_list, False),
            "job.start": (self.m_job_start, False), "job.cancel": (self.m_job_cancel, False), "job.list": (self.m_job_list, False),
            "project.list": (self.m_project_list, False), "project.get": (self.m_project_get, False),
            "report.path": (self.m_report_path, False), "project.export": (self.m_export, True),
            "clip.check": (self.m_clip_check, True), "project.decide": (self.m_project_decide, False),
            "project.rerender": (self.m_project_rerender, False),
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

    def m_settings_get(self, _p):
        return {"settings": perf.load_settings(), "modes": _modes()}

    def m_settings_set(self, p):
        return {"settings": perf.save_settings(p.get("performance_mode"), p.get("parallel_videos")), "modes": _modes()}

    def m_ws_list(self, _p):
        return {"workspaces": [{"workspace_id": w["id"], "kind": w["kind"], "label": w["label"]} for w in launcher.load_workspaces()]}

    def m_ws_open(self, p):
        known = {w["id"]: w for w in launcher.load_workspaces()}
        w = known.get(p["workspace_id"])
        if w is None:
            raise RpcError("E_NOT_FOUND", "espacio desconocido")
        with self.lock:
            if self.running or self.queue or self.exporting:
                raise RpcError("E_BUSY", "hay videos en proceso: espere o cancele antes de cambiar de espacio")
            self.ws = styles.Workspace(w["id"], w["kind"], Path(w["root"]))
            self.projects = {}
        base = self.ws.root / self.ws.owners_dir
        owners = [d.name for d in sorted(base.iterdir()) if d.is_dir() and not is_reparse(d) and _is_slug(d.name)] if base.is_dir() else []
        # `root` is for the app's main process only (it confines bmedit-media://); the preload never forwards it.
        return {"workspace_id": w["id"], "kind": w["kind"], "label": w["label"], "root": str(self.ws.root), "owners": owners}

    def m_styles_list(self, p):
        ws = self.need_ws()
        packs = styles.list_packs(ws, p.get("owner"))
        return {"styles": [{"style_id": s.id, "name": s.data["name"], "version": s.version, "scope": s.data["scope"],
                            "formats": [{"format": k, "label": v["label"]} for k, v in s.data["formats"].items()]} for s in packs]}

    # ---- jobs
    def m_job_start(self, p):
        ws = self.need_ws()
        src = p["source"]
        if src["kind"] == "file":
            if "path" not in src:
                raise RpcError("E_INVALID_PARAMS", "source.path es obligatorio para un archivo")
            clip = _check_clip(src["path"])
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
                                    hook_text=(dd.get("hook") or {}).get("text") if (dd.get("hook") or {}).get("source") == "manual" else None,
                                    style=job.style, limits=self.limits, progress=cb, **kw)
            else:
                clip = job.params["_clip"] or self._make_test_clip()
                res = auto.run_auto(clip, job.ws, job.params["owner"], job.params["name"], job.params["format"], job.params["style"],
                                    hook_text=job.params.get("hook_text"), gpu=bool(job.params.get("gpu")), mode=job.params.get("mode"),
                                    style=job.style, limits=self.limits, progress=cb, **kw)
            self.scan_projects()
            summary = self._summary(project.load(res["project_dir"]), res)
            job.state, job.pct, job.step = "done", 100, "done"
            self.emit({"event": "job.done", "job": job.id, "result": summary})
        except proc.Cancelled:
            job.state = "cancelled"
            self.emit({"event": "job.cancelled", "job": job.id})
        except Exception as e:  # noqa: BLE001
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
            "hook": d.get("hook"), "checks": d.get("review", {}).get("checks", []), "warnings": d.get("warnings", []),
            "timings": d.get("timings", {}),
            "decisions": [x for x in d.get("decisions", []) if isinstance(x, dict)][:MAX_DECISIONS],
            "duration_in": (d["sources"][0]["duration"] if d["sources"] else None),
            "duration_out": (d.get("review", {}).get("measured", {}) or {}).get("duration"),
            "routing": {"mode": (d.get("routing") or {}).get("mode"), "label": (d.get("routing") or {}).get("label"),
                        "devices": {k: v.get("device") for k, v in ((d.get("routing") or {}).get("tasks") or {}).items()
                                    if isinstance(v, dict)}},
            "contact_sheet": self._contact_sheet(pr, (d.get("review", {}).get("measured", {}) or {}).get("duration") or 0.0),
            "needs_render": _needs_render(d),
            "fallbacks": _fallbacks(d.get("warnings", [])),
            "files": {"draft": self._file(pr, "work/draft.mp4"), "report": self._file(pr, "informe.html"),
                      "final": self._file(pr, f"final/{d['slug']}.mp4"), "poster": self._file(pr, "thumbnails/poster.jpg")},
        }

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
        with self.lock:
            self.exporting += 1
        try:
            with self.limits.slot("export"):
                res = export_mod.export_project(pr.dir, approved=True)
            return {"final": {"rel": self.rel(res["final"]), "abs": res["final"]},
                    "package": {"rel": self.rel(res["package"]), "abs": res["package"]}}
        finally:
            with self.lock:
                self.exporting -= 1

    # ---- clip intake, proposals, re-render
    def m_clip_check(self, p):
        """Validates the clip a person chose (same allow-list as job.start) and probes it. Returns facts, never the path."""
        path = _check_clip(p["path"])
        info = media.probe_summary(path)
        if not info.get("has_video"):
            raise proc.MediaRejected("El archivo no tiene video: el editor necesita imagen.")
        return {"name": os.path.basename(path)[:200], "size_bytes": os.path.getsize(path), "duration": info["duration"],
                "w": info.get("w"), "h": info.get("h"), "fps": info.get("fps"), "has_audio": info["has_audio"]}

    def m_project_decide(self, p):
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        with self.lock:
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

    def m_project_rerender(self, p):
        ws = self.need_ws()
        pr = self.project_by_id(p["project_id"])
        d = pr.data
        with self.lock:
            if d["status"] not in ("draft", "reviewed", "exported"):
                raise RpcError("E_STATE", f"el proyecto esta en estado '{d['status']}': solo se vuelve a armar un borrador")
            if not d["sources"] or not (pr.dir / d["sources"][0]["path"]).is_file():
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


_CLIP_PATH = re.compile(r"[A-Za-z]:[\\/](?!.*[\\/]{2})[^\x00]+")


def _check_clip(path: str) -> str:
    """The one path a request may carry: a clip the person chose. Read-only. Allow-list (S-1): a drive letter, then plain
    segments. NT prefixes, UNC, device paths, NTFS streams, network or mapped drives, reserved names and links
    anywhere on the way are all refused before any tool opens the file (an SMB path would leak the NTLM hash)."""
    if not isinstance(path, str) or "\x00" in path or not _CLIP_PATH.fullmatch(path):
        raise PathError("la ruta del clip debe ser local y absoluta, con letra de unidad (sin rutas de red ni de dispositivo)")
    if ":" in path[2:]:
        raise PathError("':' no permitido en la ruta del clip (flujos alternos NTFS)")
    segs = re.split(r"[\\/]", path[3:])
    for seg in segs:
        _check_segment(seg, path)
    if os.path.splitext(path)[1].lower() not in CLIP_EXTS:
        raise PathError("tipo de archivo no permitido (mp4, mov, m4v, mkv, webm o avi)")
    if paths.is_remote_drive(path):
        raise PathError("unidad de red no permitida para el clip")
    if not os.path.isfile(path):
        raise FileNotFoundError("el clip no existe")
    cur = path[:3]
    for seg in segs:
        cur = os.path.join(cur, seg)
        if is_reparse(cur):
            raise PathError("enlaces o uniones no permitidos en la ruta del clip")
    real = os.path.realpath(path)
    if os.path.splitdrive(real)[0].lower() != path[:2].lower():
        raise PathError("la ruta del clip sale de su unidad")
    return path


_ABS_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|//)[^'\"\r\n]*")


def redact(text) -> str:
    """S-5: an absolute path (drive, UNC) in a message becomes its file name: no folders or client names from the tree."""
    def name(m):
        tail = re.split(r"[\\/]+", m.group(0).rstrip("\\/"))[-1]
        return tail[:80] or "<ruta>"
    return _ABS_PATH.sub(name, str(text))


def _needs_render(d) -> bool:
    """True when a decision (accepted/rejected) is not yet reflected in the draft. Cuts are snapped to whole frames, so a
    proposal counts as applied when most of its span (>= 60 %) lies inside the applied cuts."""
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
    return [str(w)[:200] for w in warnings if "se repitio en CPU" in str(w)]


def _map_error_raw(e):
    if isinstance(e, OSError) and getattr(e, "errno", None) == errno.ENOSPC:
        return "E_DISK_FULL", "No hay espacio en el disco. Libere espacio y vuelva a intentarlo; el proyecto no se perdio."
    if isinstance(e, PathError):
        return "E_PATH", str(e)[:300]
    if isinstance(e, styles.StyleError):
        return "E_STYLE", str(e)[:300]
    if isinstance(e, export_mod.ExportError):
        return "E_EXPORT", str(e)[:300]
    if isinstance(e, proc.MediaRejected):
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


def serve(dev: bool = False, stdin=None, stdout=None) -> int:
    # Import the heavy modules (numpy...) on the MAIN thread before the read loop: importing numpy for the first time from a
    # worker thread while the main thread sits in a blocking pipe read hangs on Windows (seen in the first E2E run).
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
