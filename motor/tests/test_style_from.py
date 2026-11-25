"""Style from a reference, wired to the CLI (`bmedit style-from`) and to the daemon (`style.fromReference` as a queued job with
progress, `style.saveDraft`). R5 integration note (docs/investigacion/R5-estilo-desde-ejemplo.md) is the contract."""
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from tests import test_reference_synth as G
from tests.test_serve import ENTRY, Client, make_home
from bmedit import serve, styles


def _events(srv):
    out = []
    for line in srv.stdout.getvalue().decode("utf-8").splitlines():
        m = json.loads(line)
        if "event" in m:
            out.append(m)
    return out


def _srv(home):
    srv = serve.Server(io.BytesIO(), io.BytesIO(), dev=True)
    with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(home)}):
        srv.m_ws_open({"workspace_id": "agencia-test"})
    return srv


class Cli(unittest.TestCase):
    def test_style_from_writes_a_draft_folder_and_prints_json(self):
        d = S.tmpdir("style-from-cli")
        G.make_reference(d / "ref.mp4")
        out = d / "borradores"
        r = subprocess.run([sys.executable, "-I", str(ENTRY), "style-from", str(d / "ref.mp4"), "--out", str(out), "--no-ocr", "--no-lut"],
                           capture_output=True, timeout=300, cwd=str(d))
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace")[-1500:])
        res = json.loads(r.stdout.decode("utf-8"))
        self.assertRegex(res["style_id"], r"^ref-ref-[0-9a-f]{8}$")
        pack = out / res["style_id"]
        for f in ("style.json", "analysis.json", "01-analisis-referencia.md"):
            self.assertTrue((pack / f).is_file(), f)
        self.assertEqual(sorted(res["paths"]), ["analysis", "report", "style"])
        styles.load_pack(pack)                     # a valid, loadable pack folder

    def test_style_from_needs_an_absolute_out_and_refuses_a_non_video(self):
        d = S.tmpdir("style-from-cli-bad")
        (d / "nota.mp4").write_text("no es un video", encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(ENTRY), "style-from", str(d / "nota.mp4"), "--out", str(d / "o")],
                           capture_output=True, timeout=120, cwd=str(d))
        self.assertEqual(r.returncode, 2)
        self.assertFalse((d / "o").exists() and any((d / "o").iterdir()))
        r = subprocess.run([sys.executable, "-I", str(ENTRY), "style-from", str(d / "nota.mp4"), "--out", "relativa"],
                           capture_output=True, timeout=120, cwd=str(d))
        self.assertEqual(r.returncode, 2)


class Daemon(unittest.TestCase):
    """One real analysis through the queue (same Server object the daemon runs), then saveDraft."""

    @classmethod
    def setUpClass(cls):
        cls.home, cls.root = make_home("style-from-serve")
        cls.refdir = S.tmpdir("style-from-serve-ref")
        G.make_reference(cls.refdir / "mi referencia.mp4")
        cls.srv = _srv(cls.home)
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(cls.home)}):
            r = cls.srv.m_style_from_reference({"path": str(cls.refdir / "mi referencia.mp4")})
            cls.job = cls.srv.jobs[r["job_id"]]
            cls.job.thread.join(timeout=600)
        cls.ev = _events(cls.srv)

    def test_schema_is_closed_and_paths_are_checked(self):
        self.assertTrue(serve.schema.errors_for({"path": "C:\\x.mp4", "extra": 1}, serve.SCHEMAS["style.fromReference"]))
        self.assertTrue(serve.schema.errors_for({}, serve.SCHEMAS["style.fromReference"]))
        self.assertTrue(serve.schema.errors_for({"style_id": "ref-x", "path": "C:\\x"}, serve.SCHEMAS["style.saveDraft"]))
        self.assertTrue(serve.schema.errors_for({"style_id": "../x"}, serve.SCHEMAS["style.saveDraft"]))
        for bad in ("\\\\servidor\\recurso\\ref.mp4", "relativa\\ref.mp4", "C:\\a\\..\\b.mp4", str(self.refdir / "x.txt")):
            with self.assertRaises(Exception) as cm:
                self.srv.m_style_from_reference({"path": bad})
            code, msg = serve._map_error(cm.exception) if not isinstance(cm.exception, serve.RpcError) else (cm.exception.code, cm.exception.message)
            self.assertIn(code, ("E_PATH", "E_NOT_FOUND"))
            self.assertNotIn("servidor", msg)

    def test_owner_must_exist(self):
        with self.assertRaises(serve.RpcError) as cm:
            self.srv.m_style_from_reference({"path": str(self.refdir / "mi referencia.mp4"), "owner": "no-existe"})
        self.assertEqual(cm.exception.code, "E_NOT_FOUND")

    def test_job_reports_stages_and_a_reference_result(self):
        mine = [e for e in self.ev if e.get("job") == self.job.id]
        steps = [e["step"] for e in mine if e["event"] == "progress"]
        for st in ("probe", "shots", "audio", "text", "grade"):
            self.assertIn(st, steps)
        pcts = [e["pct"] for e in mine if e["event"] == "progress"]
        self.assertEqual(pcts, sorted(pcts))
        for e in mine:
            if e["event"] == "progress":
                self.assertTrue(e["label"])
        done = [e for e in mine if e["event"] == "job.done"]
        self.assertEqual(len(done), 1, mine)
        r = done[0]["result"]
        self.assertEqual(r["kind"], "reference")
        self.assertRegex(r["style_id"], r"^ref-mi-referencia-[0-9a-f]{8}$")
        self.assertEqual(r["draft_dir"], f"referencias/borradores/{r['style_id']}")
        self.assertGreater(len(r["fields"]), 10)
        for f in r["fields"]:
            self.assertEqual(set(f), {"path", "value", "confidence", "score", "evidence"})
        self.assertTrue(any(f["confidence"] == "NO DISPONIBLE" for f in r["fields"]))
        text = json.dumps(done[0], ensure_ascii=False)
        self.assertNotRegex(text, r"[A-Za-z]:[\\/]")                 # no absolute path reaches the app
        self.assertNotIn(G.HOOK["text"].lower(), text.lower())         # words read from the reference stay out (R5)
        self.assertEqual(self.job.summary()["kind"], "reference")

    def test_draft_is_not_listed_until_saved_then_saved_unreviewed(self):
        sid = self.job_result()["style_id"]
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.home)}):
            ids = [s["style_id"] for s in self.srv.m_styles_list({})["styles"]]
            self.assertNotIn(sid, ids)                                   # REQ-093: a draft is never used on its own
            r = self.srv.m_style_save_draft({"style_id": sid})
            self.assertEqual(r["style_id"], sid)
            self.assertFalse(r["reviewed"])
            self.assertEqual(r["location"], f"estilos-video/{sid}")
            pack = self.root / "estilos-video" / sid
            self.assertTrue((pack / "style.json").is_file())
            data = json.loads((pack / "style.json").read_text(encoding="utf-8"))
            self.assertEqual(data["provenance"]["review"], "sin revisar")
            self.assertEqual(data["scope"], "agency")
            listed = {s["style_id"]: s for s in self.srv.m_styles_list({})["styles"]}
            self.assertIn(sid, listed)
            self.assertFalse(listed[sid]["reviewed"])
            self.assertEqual(listed[sid]["origin"], "workspace")
            self.assertTrue(listed["base-barketing"]["reviewed"])
            self.assertEqual(listed["base-barketing"]["origin"], "app")
            with self.assertRaises(FileExistsError):                     # never overwrites a saved style
                self.srv.m_style_save_draft({"style_id": sid})
            # owner: saved under the client's own folder
            r2 = self.srv.m_style_save_draft({"style_id": sid, "owner": "cliente-demo"})
            self.assertEqual(r2["location"], f"clientes/cliente-demo/estilo-video/{sid}")
            with self.assertRaises(serve.RpcError) as cm:
                self.srv.m_style_save_draft({"style_id": "ref-no-existe-00000000"})
            self.assertEqual(cm.exception.code, "E_NOT_FOUND")

    def job_result(self):
        return next(e for e in self.ev if e.get("job") == self.job.id and e["event"] == "job.done")["result"]


class Office(unittest.TestCase):
    def test_office_save_needs_a_brand(self):
        home = S.tmpdir("style-from-office")
        root = home / "oficina"
        (root / "marcas" / "marca-a").mkdir(parents=True)
        (home / "workspaces.json").write_text(json.dumps({"workspaces": [
            {"id": "oficina-test", "kind": "office", "root": str(root), "label": "Oficina"}]}), encoding="utf-8")
        draft = root / "referencias" / "borradores" / "ref-x-00000000"
        draft.mkdir(parents=True)
        srv = serve.Server(io.BytesIO(), io.BytesIO(), dev=True)
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(home)}):
            srv.m_ws_open({"workspace_id": "oficina-test"})
            with self.assertRaises(serve.RpcError) as cm:
                srv.m_style_save_draft({"style_id": "ref-x-00000000"})
            self.assertEqual(cm.exception.code, "E_INVALID_PARAMS")


class Queue(unittest.TestCase):
    def test_cancel_a_queued_reference_job_and_the_daemon_path(self):
        home, _root = make_home("style-from-queue")
        refdir = S.tmpdir("style-from-queue-ref")
        G.make_reference(refdir / "r.mp4", seconds=4)
        srv = _srv(home)
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(home)}), mock.patch.object(srv, "_pump"):
            r = srv.m_style_from_reference({"path": str(refdir / "r.mp4")})
            self.assertEqual(r["state"], "queued")
            self.assertEqual(srv.m_job_cancel({"job_id": r["job_id"]})["state"], "cancelled")
        # and the real daemon answers the method by name (closed schema, unknown field refused)
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            self.assertIn("style.fromReference", c.ok("hello")["methods"])
            self.assertIn("style.saveDraft", c.ok("hello")["methods"])
            bad = c.call("style.fromReference", {"path": str(refdir / "r.mp4"), "ocr": False})
            self.assertEqual(bad["error"]["code"], "E_INVALID_PARAMS")
        finally:
            c.close()


class RealDaemon(unittest.TestCase):
    """Regression (takeover 2026-11-25): through the real daemon the analysis hung at "shots" until the app's next request.
    A synchronous read pending on the stdin pipe blocked the native DLL loads of the worker thread on Windows. The client
    sends nothing while it waits, as the app does."""

    def test_reference_job_finishes_while_the_client_stays_silent(self):
        home, _root = make_home("style-from-real-daemon")
        refdir = S.tmpdir("style-from-real-daemon-ref")
        G.make_reference(refdir / "r.mp4", seconds=4)
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            job = c.ok("style.fromReference", {"path": str(refdir / "r.mp4")})["job_id"]
            done = c.until_event("job.done", job, timeout=240)
            self.assertEqual(done["result"]["kind"], "reference")
        finally:
            c.close()

    @unittest.skipUnless(os.name == "nt", "Windows pipe reader")
    def test_pipe_reader_returns_whole_lines_and_eof(self):
        r, w = os.pipe()
        with open(r, "rb", buffering=0) as rf:
            reader = serve._PipeReader.wrap(rf)
            self.assertIsNotNone(reader)
            os.write(w, b'{"a":1}\n{"b"')
            self.assertEqual(reader.readline(100), b'{"a":1}\n')
            os.write(w, b':2}\nxxxxxxxxxx')
            self.assertEqual(reader.readline(100), b'{"b":2}\n')
            self.assertEqual(reader.readline(4), b"xxxx")            # same contract as readline(limit)
            os.close(w)
            self.assertEqual(reader.readline(100), b"xxxxxx")
            self.assertEqual(reader.readline(100), b"")


if __name__ == "__main__":
    unittest.main()
