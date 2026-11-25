"""Phase 2 task 2.3, engine side: clip intake (clip.check), proposals (project.decide), re-render, thumbnails, review data,
and the security items S-4 (links in final/), S-5 (no absolute paths in errors), S-6 (queue cap, job history cap)."""
import io
import json
import os
import re
import subprocess
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from tests.test_serve import AUTO, Client, make_home
from bmedit import export, paths, project, serve


def _srv(name, dev=True):
    h, root = make_home(name)
    srv = serve.Server(io.BytesIO(), io.BytesIO(), dev=dev)
    with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(h)}):
        srv.m_ws_open({"workspace_id": "agencia-test"})
    return srv, h, root


class Hardening(unittest.TestCase):
    def test_busy_project_refuses_edits_and_workspace_switch(self):
        srv, h, _root = _srv("busy-project")
        proj = project.create_project(srv.ws, "cliente-demo", "busy", "hablado", "base-barketing", "1.0.0")
        pid = proj.data["id"]
        srv.busy_projects.add(pid)
        for method in (srv.m_project_decide, srv.m_project_hook, srv.m_project_rerender):
            with self.assertRaises(serve.RpcError) as err:
                method({"project_id": pid})
            self.assertEqual(err.exception.code, "E_BUSY")
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(h)}):
            with self.assertRaises(serve.RpcError) as err:
                srv.m_ws_open({"workspace_id": "agencia-test"})
            self.assertEqual(err.exception.code, "E_BUSY")

    def test_p3_export_in_flight_blocks_a_second_export_and_decisions_on_the_same_project(self):
        import threading
        srv, _h, _root = _srv("busy-dispatch")
        proj = project.create_project(srv.ws, "cliente-demo", "busy-dispatch", "hablado", "base-barketing", "1.0.0")
        pid = proj.data["id"]
        proj.data["status"] = "draft"
        proj.data["proposals"] = [{"id": "p1", "kind": "silence", "start": 1.0, "end": 2.0, "reason": "x", "confidence": 0.5,
                                   "status": "proposed"}]
        project.save(proj)
        gate, started = threading.Event(), threading.Event()

        def slow_export(_p):
            started.set()
            gate.wait(10)
            return {"exported": True}
        srv.methods["project.export"] = (slow_export, True)
        out = io.BytesIO()
        srv.stdout = out
        line = lambda rid, method, params: json.dumps({"id": rid, "method": method, "params": params}).encode() + b"\n"
        srv.handle_line(line(1, "project.export", {"project_id": pid, "approve": True}))
        self.assertTrue(started.wait(5))
        before = (proj.dir / "project.json").read_bytes()
        srv.handle_line(line(2, "project.export", {"project_id": pid, "approve": True}))
        srv.handle_line(line(3, "project.decide", {"project_id": pid, "decisions": [{"id": "p1", "status": "accepted"}]}))
        srv.handle_line(line(4, "project.rerender", {"project_id": pid}))
        self.assertEqual((proj.dir / "project.json").read_bytes(), before)
        gate.set()
        for t in list(srv.threads):
            t.join(10)
        replies = {r["id"]: r for r in (json.loads(x) for x in out.getvalue().decode().splitlines()) if "id" in r}
        self.assertEqual(replies[1]["result"], {"exported": True})
        for rid in (2, 3, 4):
            self.assertEqual(replies[rid]["error"]["code"], "E_BUSY", replies[rid])
        self.assertEqual(srv.busy_projects, set())               # released when the export finished

    def test_p4_a_failed_run_keeps_no_absolute_path_in_the_project_warnings(self):
        from bmedit import auto
        src = S.make_clip(S.tmpdir("p4-src") / "clip.mp4", seconds=4)
        ws = S.make_workspace("agency", name="p4-ws")
        secret = "C:\\Users\\Job\\clientes\\acme-secreto\\videos\\x.wav"

        def backend(_wav, _lang, _prompt):
            raise FileNotFoundError(2, "No such file", secret)
        with self.assertRaises(Exception):
            auto.run_auto(src, ws, "cliente-demo", "p4", "hablado", "base-barketing", backend=backend, report=False,
                          mode="cpu_only")
        pj = next(ws.root.glob("clientes/cliente-demo/videos/*/project.json"))
        warnings = json.loads(pj.read_text(encoding="utf-8"))["warnings"]
        self.assertTrue(warnings)
        for w in warnings:
            self.assertNotIn("acme-secreto", w)
            self.assertNotRegex(w, r"[A-Za-z]:[\\/]")

    def test_clip_from_other_registered_workspace_is_refused(self):
        srv, h, root = _srv("clip-owner")
        other = S.tmpdir("other-workspace")
        clip = other / "clip.mp4"
        clip.touch()
        registers = [{"id": srv.ws.id, "root": str(root)}, {"id": "office", "root": str(other)}]
        with mock.patch.object(serve.launcher, "load_workspaces", return_value=registers):
            with self.assertRaises(paths.PathError):
                srv.m_clip_check({"path": str(clip)})


    def test_s5_errors_never_carry_absolute_paths(self):
        for exc in (FileNotFoundError(2, "No such file", "C:\\Users\\Job\\clientes\\acme-secreto\\videos\\x.mp4"),
                    paths.PathError("segmento '..' no permitido: 'C:\\\\Users\\\\Job\\\\clientes\\\\acme\\\\x.mp4'"),
                    FileExistsError("El proyecto ya existe: C:\\Users\\Job\\espacio\\clientes\\acme\\videos\\261125-x"),
                    ValueError("no se pudo abrir \\\\servidor\\recurso\\carpeta\\clip.mp4 por alguna razon")):
            code, msg = serve._map_error(exc)
            self.assertNotRegex(msg, r"[A-Za-z]:[\\/]", msg)
            self.assertNotIn("Users", msg)
            self.assertNotIn("servidor", msg)
            self.assertNotIn("acme-secreto", msg)
        self.assertIn("x.mp4", serve.redact("falta C:\\a\\b\\c\\x.mp4"))        # the file name stays: it helps the person
        self.assertEqual(serve.redact("sin rutas aqui"), "sin rutas aqui")

    def test_disk_full_and_gpu_fallback_have_their_own_codes(self):
        import errno
        code, msg = serve._map_error(OSError(errno.ENOSPC, "No space left on device", "C:" + chr(92) + "Users" + chr(92) + "Job" + chr(92) + "x.mp4"))
        self.assertEqual(code, "E_DISK_FULL")
        self.assertNotIn("Users", msg)
        self.assertEqual(serve._fallbacks(["x", "render: h264_amf fallo; se repitio en CPU (libx264)"]),
                         ["render: h264_amf fallo; se repitio en CPU (libx264)"])

    def test_s6_queue_is_capped_and_history_trimmed(self):
        srv, _h, _root = _srv("serve-cap")
        with mock.patch.object(srv, "_pump"):                       # nothing runs: jobs stay queued
            for i in range(serve.MAX_QUEUE):
                srv.m_job_start(dict(AUTO, name=f"v{i}"))
            with self.assertRaises(serve.RpcError) as cm:
                srv.m_job_start(dict(AUTO, name="uno-mas"))
        self.assertEqual(cm.exception.code, "E_BUSY")
        self.assertEqual(len(srv.queue), serve.MAX_QUEUE)
        # history: finished jobs beyond the cap are dropped, unfinished ones never
        for i in range(serve.MAX_FINISHED_JOBS + 50):
            j = serve._Job(f"j{1000 + i}", {"owner": "o", "name": "n"}, srv.ws, None)
            j.state = "done"
            srv.jobs[j.id] = j
        srv._trim_jobs()
        done = [j for j in srv.jobs.values() if j.state == "done"]
        self.assertEqual(len(done), serve.MAX_FINISHED_JOBS)
        self.assertEqual(sum(1 for j in srv.jobs.values() if j.state == "queued"), serve.MAX_QUEUE)
        self.assertNotIn("j1000", srv.jobs)                          # the oldest finished went first
        self.assertIn(f"j{1000 + serve.MAX_FINISHED_JOBS + 49}", srv.jobs)

    def test_s4_export_refuses_a_junction_in_final_and_writes_nothing_outside(self):
        ws = S.make_workspace("agency", name="s4-ws")
        proj = project.create_project(ws, "cliente-demo", "x", "hablado", "base-barketing", "1.0.0")
        (proj.work / "draft.mp4").write_bytes(b"not-really-a-video")
        proj.data["status"] = "draft"
        project.save(proj)
        outside = S.tmpdir("s4-outside")
        shutil_final = proj.dir / "final"
        shutil_final.rmdir()
        if os.name == "nt":
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(shutil_final), str(outside)], capture_output=True)
            if r.returncode != 0:
                self.skipTest("no se pudo crear una union NTFS")
        else:
            os.symlink(outside, shutil_final)
        with self.assertRaises(export.ExportError):
            export.export_project(proj.dir, approved=True)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(project.load(proj.dir).data["status"], "draft")

    def test_s4_workspace_cannot_change_while_exporting(self):
        srv, h, _root = _srv("serve-exporting")
        srv.exporting = 1
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(h)}):
            with self.assertRaises(serve.RpcError) as cm:
                srv.m_ws_open({"workspace_id": "agencia-test"})
        self.assertEqual(cm.exception.code, "E_BUSY")

    def test_decide_schema_is_closed(self):
        from bmedit import schema
        sch = serve.SCHEMAS["project.decide"]
        pid = "12345678-1234-1234-1234-123456789abc"
        ok = {"project_id": pid, "decisions": [{"id": "p1", "status": "accepted"}]}
        self.assertEqual(schema.errors_for(ok, sch), [])
        for bad in ({"project_id": pid, "decisions": []},
                    {"project_id": pid, "decisions": [{"id": "../x", "status": "accepted"}]},
                    {"project_id": pid, "decisions": [{"id": "p1", "status": "borrar"}]},
                    {"project_id": pid, "decisions": [{"id": "p1", "status": "accepted", "extra": 1}]},
                    {"project_id": pid, "decisions": [{"id": "p1\n", "status": "accepted"}]}):
            self.assertTrue(schema.errors_for(bad, sch), bad)


class Flow(unittest.TestCase):
    """The real flow the app drives: a dropped clip (by path) -> pass -> review data -> decide -> re-render -> export x2."""

    @classmethod
    def setUpClass(cls):
        cls.home, cls.root = make_home("serve-app-flow")
        cls.clipdir = S.tmpdir("serve-app-clip")
        cls.clip = S.make_clip(cls.clipdir / "mi clip de prueba.mp4", seconds=8)
        cls.c = Client(cls.home, {"BMEDIT_IPC_FAKE_ASR": "proposals"})
        cls.c.ok("workspace.open", {"workspace_id": "agencia-test"})

    @classmethod
    def tearDownClass(cls):
        cls.c.close()

    def pdir(self):
        return next((self.root / "clientes" / "cliente-demo" / "videos").glob("*-flujo"))

    def test_flow(self):
        c = self.c
        # --- clip.check: facts, never the path; bad inputs without paths in the message
        info = c.ok("clip.check", {"path": str(self.clip)}, timeout=60)
        self.assertEqual(info["name"], "mi clip de prueba.mp4")
        self.assertEqual((info["w"], info["h"]), (360, 640))
        self.assertTrue(info["has_audio"])
        self.assertAlmostEqual(info["duration"], 8.0, delta=0.3)
        self.assertNotIn(str(self.clipdir), json.dumps(info))
        txt = self.clipdir / "nota.txt"
        txt.write_text("hola", encoding="utf-8")
        err = c.call("clip.check", {"path": str(txt)})["error"]
        self.assertEqual(err["code"], "E_PATH")
        fake = self.clipdir / "falso.mp4"
        fake.write_bytes(b"esto no es un video")
        err = c.call("clip.check", {"path": str(fake)})["error"]
        self.assertIn(err["code"], ("E_MEDIA", "E_TOOL"))
        self.assertNotIn(str(self.clipdir), json.dumps(err))
        self.assertNotRegex(err["message"], r"[A-Za-z]:[\\/]")
        self.assertEqual(c.call("clip.check", {"path": "\\\\?\\UNC\\127.0.0.1\\x\\a.mp4"})["error"]["code"], "E_PATH")
        silent = S.make_clip(self.clipdir / "mudo.mp4", seconds=3, audio=False)
        self.assertFalse(c.ok("clip.check", {"path": str(silent)})["has_audio"])

        # --- the pass with the real file: copied to raw/ with SHA-256
        jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "file", "path": str(self.clip)}, "owner": "cliente-demo",
                                 "name": "flujo", "style": "base-barketing", "format": "hablado"})["job_id"]
        done = c.until_event("job.done", jid, timeout=240)["result"]
        pid = done["project_id"]
        data = json.loads((self.pdir() / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(data["sources"][0]["sha256"], __import__("bmedit.media", fromlist=["x"]).sha256_file(self.clip))
        self.assertTrue((self.pdir() / data["sources"][0]["path"]).is_file())

        # --- thumbnail and review data
        self.assertTrue((self.pdir() / "thumbnails" / "poster.jpg").is_file())
        lst = c.ok("project.list")["projects"]
        self.assertTrue(lst[0]["poster"]["rel"].endswith("thumbnails/poster.jpg"))
        self.assertTrue(paths.is_inside(self.root, lst[0]["poster"]["abs"]))
        g = c.ok("project.get", {"project_id": pid})
        self.assertTrue(g["contact_sheet"], "hoja de contactos")
        self.assertEqual(g["contact_sheet"][0]["t"], 0)
        self.assertTrue(all(paths.is_inside(self.root, x["file"]["abs"]) for x in g["contact_sheet"]))
        self.assertTrue(g["decisions"])
        self.assertTrue(g["routing"]["devices"])
        self.assertGreater(g["duration_in"], 7)
        self.assertGreater(g["duration_out"], 1)
        self.assertFalse(g["needs_render"])
        props = [x for x in (self.pdir() / "project.json",) for x in json.loads(x.read_text(encoding="utf-8"))["proposals"]]
        self.assertEqual(len(props), 1, props)
        self.assertEqual(props[0]["status"], "proposed")
        self.assertTrue(0.5 <= props[0]["confidence"] < 0.75)
        dur0 = g["duration_out"]

        # --- decide: unknown / invalid
        self.assertEqual(c.call("project.decide", {"project_id": pid, "decisions": [{"id": "p99", "status": "accepted"}]})["error"]["code"], "E_NOT_FOUND")
        self.assertEqual(c.call("project.decide", {"project_id": pid, "decisions": [{"id": "p1", "status": "ya"}]})["error"]["code"], "E_INVALID_PARAMS")
        # --- accept -> needs_render -> re-render -> shorter draft, same proposal still accepted
        dec = c.ok("project.decide", {"project_id": pid, "decisions": [{"id": props[0]["id"], "status": "accepted"}]})
        self.assertTrue(dec["needs_render"])
        self.assertEqual(c.ok("project.get", {"project_id": pid})["needs_render"], True)
        j2 = c.ok("project.rerender", {"project_id": pid})["job_id"]
        # while it runs: no decisions, no second re-render, no export
        self.assertEqual(c.call("project.decide", {"project_id": pid, "decisions": [{"id": "p1", "status": "rejected"}]})["error"]["code"], "E_STATE")
        self.assertEqual(c.call("project.rerender", {"project_id": pid})["error"]["code"], "E_STATE")
        self.assertEqual(c.call("project.export", {"project_id": pid, "approve": True})["error"]["code"], "E_STATE")
        r2 = c.until_event("job.done", j2, timeout=240)["result"]
        self.assertEqual(r2["status"], "draft")
        g2 = c.ok("project.get", {"project_id": pid})
        self.assertFalse(g2["needs_render"])
        self.assertLess(g2["duration_out"], dur0 - 0.1)
        self.assertEqual([x["status"] for x in json.loads((self.pdir() / "project.json").read_text(encoding="utf-8"))["proposals"]], ["accepted"])
        self.assertFalse((self.pdir() / "work" / "draft.prev.mp4").exists())
        rer = [e for e in c.events if e["event"] == "progress" and e["job"] == j2]
        self.assertTrue(rer and rer[0]["step"] == "import")
        wj = json.loads((self.pdir() / "project.json").read_text(encoding="utf-8"))["timings"]
        self.assertTrue(wj.get("transcribe_reused"))                          # the transcript was not computed again
        self.assertTrue(any(d["status"] == "applied" and "aceptada" in d["reason"] for d in g2["decisions"]))

        # --- reject -> re-render restores the length
        c.ok("project.decide", {"project_id": pid, "decisions": [{"id": "p1", "status": "rejected"}]})
        j3 = c.ok("project.rerender", {"project_id": pid})["job_id"]
        c.until_event("job.done", j3, timeout=240)
        g3 = c.ok("project.get", {"project_id": pid})
        self.assertAlmostEqual(g3["duration_out"], dur0, delta=0.2)
        self.assertTrue(any(d["status"] == "rejected" for d in g3["decisions"]))

        # --- export, re-render an exported project, export again: the first final goes to final/_anteriores
        ex = c.ok("project.export", {"project_id": pid, "approve": True}, timeout=120)
        self.assertTrue((self.root / ex["final"]["rel"]).is_file())
        j4 = c.ok("project.rerender", {"project_id": pid})["job_id"]
        c.until_event("job.done", j4, timeout=240)
        self.assertEqual(c.ok("project.get", {"project_id": pid})["status"], "draft")
        c.ok("project.export", {"project_id": pid, "approve": True}, timeout=120)
        self.assertEqual(len(list((self.pdir() / "final" / "_anteriores").glob("*.mp4"))), 1)
        self.assertEqual(c.bad_lines, [])

    def test_cancelling_a_queued_rerender_restores_the_status(self):
        c = self.c
        c.ok("settings.set", {"parallel_videos": 1})
        try:
            base = c.ok("job.start", dict(AUTO, name="base-cola"))["job_id"]
            done = c.until_event("job.done", base, timeout=240)["result"]
            pid = done["project_id"]
            blocker = c.ok("job.start", dict(AUTO, name="bloqueo"))["job_id"]
            rr = c.ok("project.rerender", {"project_id": pid})
            self.assertEqual(rr["state"], "queued")
            self.assertEqual(c.ok("project.get", {"project_id": pid})["status"], "processing")
            self.assertEqual(c.ok("job.cancel", {"job_id": rr["job_id"]})["state"], "cancelled")
            self.assertEqual(c.ok("project.get", {"project_id": pid})["status"], "draft")
            c.ok("job.cancel", {"job_id": blocker})
        finally:
            c.until_event("job.cancelled", blocker, timeout=120)


if __name__ == "__main__":
    unittest.main()
