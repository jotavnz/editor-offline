"""`bmedit serve` (protocol bmedit.ipc/1): valid, invalid and hostile messages, path confinement, cancel, queue order,
shutdown. The daemon runs as a real child process, exactly as the app starts it (python -I bmedit_cli.py serve)."""
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import guard, paths, proc, serve

MOTOR = Path(__file__).resolve().parents[1]
ENTRY = MOTOR / "bmedit_cli.py"


class Client:
    """Minimal JSON Lines client. Every stdout line must be valid JSON (anything else fails the test)."""

    def __init__(self, home: Path, extra_env=None):
        env = {**os.environ, "BMEDIT_HOME": str(home), "BMEDIT_IPC_FAKE_ASR": "1", **(extra_env or {})}
        self.errlog = open(home / "serve.stderr.log", "wb")
        self.p = subprocess.Popen([sys.executable, "-I", str(ENTRY), "serve", "--dev"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.errlog, env=env, cwd=str(home))
        self.q: "queue.Queue" = queue.Queue()
        self.bad_lines = []
        self.events = []
        self.next_id = 1
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for raw in self.p.stdout:
            try:
                self.q.put(json.loads(raw.decode("utf-8")))
            except ValueError:
                self.bad_lines.append(raw)
        self.q.put(None)

    def send_raw(self, data: bytes):
        self.p.stdin.write(data)
        self.p.stdin.flush()

    def send(self, method, params=None, rid=None):
        rid = rid if rid is not None else self.next_id
        self.next_id = max(self.next_id, rid) + 1
        msg = {"id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.send_raw((json.dumps(msg) + "\n").encode())
        return rid

    def recv(self, timeout=60):
        """Next message of any kind (events are also stored in self.events)."""
        m = self.q.get(timeout=timeout)
        if m is not None and "event" in m:
            self.events.append(m)
        return m

    def response(self, rid=None, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            m = self.recv(max(0.1, end - time.time()))
            if m is None:
                raise AssertionError("el motor cerro stdout")
            if "event" not in m and (rid is None or m.get("id") == rid):
                return m
        raise AssertionError("sin respuesta")

    def call(self, method, params=None, timeout=60):
        return self.response(self.send(method, params), timeout)

    def ok(self, method, params=None, timeout=60):
        r = self.call(method, params, timeout)
        assert "result" in r, r
        return r["result"]

    def until_event(self, name, job=None, timeout=120):
        end = time.time() + timeout
        for e in self.events:
            if e["event"] == name and (job is None or e["job"] == job):
                return e
        while time.time() < end:
            m = self.recv(max(0.1, end - time.time()))
            if m is None:
                raise AssertionError("el motor cerro stdout")
            if m.get("event") == name and (job is None or m.get("job") == job):
                return m
        raise AssertionError(f"no llego el evento {name}")

    def close(self, wait=30):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            rc = self.p.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            self.p.kill()
            rc = None
        self.errlog.close()
        return rc


def make_home(name):
    home = S.tmpdir(name)
    root = home / "espacio"
    (root / "clientes" / "cliente-demo").mkdir(parents=True)
    (root / "clientes" / "otro-cliente").mkdir(parents=True)
    (home / "workspaces.json").write_text(json.dumps({"workspaces": [
        {"id": "agencia-test", "kind": "agency", "root": str(root), "label": "Agencia de prueba"}]}), encoding="utf-8")
    return home, root


AUTO = {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "prueba", "style": "base-barketing",
        "format": "hablado"}


class Protocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home, cls.root = make_home("serve-proto")
        cls.c = Client(cls.home)

    @classmethod
    def tearDownClass(cls):
        cls.rc = cls.c.close()

    def test_hello_and_methods(self):
        r = self.c.ok("hello")
        self.assertEqual(r["protocol"], "bmedit.ipc/1")
        self.assertIn("job.start", r["methods"])
        self.assertTrue(r["dev"])
        self.assertEqual(r["max_line"], 1_000_000)

    def test_malformed_and_hostile_messages_are_rejected_and_the_daemon_survives(self):
        c = self.c
        bad = [
            (b"not json\n", "E_BAD_JSON"),
            (b"\xff\xfe\n", "E_BAD_JSON"),
            (b'{"id":1,"method":"hello","params":{"x":NaN}}\n', "E_BAD_JSON"),
            (b"[1,2]\n", "E_BAD_REQUEST"),
            (b'"hola"\n', "E_BAD_REQUEST"),
            (b'{"method":"hello"}\n', "E_BAD_REQUEST"),
            (b'{"id":"7","method":"hello"}\n', "E_BAD_REQUEST"),
            (b'{"id":true,"method":"hello"}\n', "E_BAD_REQUEST"),
            (b'{"id":-1,"method":"hello"}\n', "E_BAD_REQUEST"),
            (b'{"id":1.5,"method":"hello"}\n', "E_BAD_REQUEST"),
            (b'{"id":5,"method":"hello","extra":1}\n', "E_BAD_REQUEST"),
            (b'{"id":5,"method":"__import__"}\n', "E_UNKNOWN_METHOD"),
            (b'{"id":5,"method":["hello"]}\n', "E_UNKNOWN_METHOD"),
            (b'{"id":5,"method":"hello","params":[]}\n', "E_INVALID_PARAMS"),
            (b'{"id":5,"method":"hello","params":{"x":1}}\n', "E_INVALID_PARAMS"),
            (b"[" * 20000 + b"\n", "E_BAD_JSON"),
        ]
        for raw, code in bad:
            c.send_raw(raw)
            r = c.response()
            self.assertEqual(r["error"]["code"], code, raw[:40])
        self.assertEqual(c.ok("hello")["protocol"], "bmedit.ipc/1")

    def test_oversized_line_is_rejected_then_the_stream_recovers(self):
        c = self.c
        c.send_raw(b'{"id":1,"method":"hello","params":{"pad":"' + b"a" * 1_100_000 + b'"}}\n')
        self.assertEqual(c.response()["error"]["code"], "E_TOO_LARGE")
        self.assertEqual(c.ok("hello")["protocol"], "bmedit.ipc/1")

    def test_param_schemas_are_closed(self):
        c = self.c
        for method, params in [("settings.set", {}), ("settings.set", {"parallel_videos": 4}), ("settings.set", {"parallel_videos": True}),
                               ("settings.set", {"performance_mode": "turbo"}), ("settings.set", {"nope": 1}),
                               ("workspace.open", {"workspace_id": "../x"}), ("workspace.open", {"workspace_id": "a\n"}),
                               ("workspace.open", {"workspace_id": "A"}), ("project.get", {"project_id": "../../etc"}),
                               ("project.get", {"project_id": "0" * 36}), ("job.cancel", {"job_id": "j1; rm"}),
                               ("styles.list", {"owner": "..\\x"})]:
            r = c.call(method, params)
            self.assertEqual(r["error"]["code"], "E_INVALID_PARAMS", (method, params))

    def test_everything_needing_a_workspace_refuses_without_one(self):
        # a fresh daemon: nothing opened yet
        h, _ = make_home("serve-nows")
        c = Client(h)
        try:
            for method, params in [("styles.list", {}), ("project.list", {}), ("job.start", AUTO),
                                   ("project.get", {"project_id": "00000000-0000-4000-8000-000000000000"})]:
                self.assertEqual(c.call(method, params)["error"]["code"], "E_NO_WORKSPACE", method)
        finally:
            c.close()

    def test_settings_roundtrip_and_clamp(self):
        h, _ = make_home("serve-settings")
        c = Client(h)
        try:
            self.assertEqual(c.ok("settings.get")["settings"]["parallel_videos"], 1)
            r = c.ok("settings.set", {"performance_mode": "cpu_only", "parallel_videos": 2})
            self.assertEqual(r["settings"], {"performance_mode": "cpu_only", "parallel_videos": 2, "upscale": False, "interpolate": False})
            self.assertEqual(c.ok("settings.get")["settings"]["performance_mode"], "cpu_only")
        finally:
            c.close()

    def test_workspace_list_open_and_styles(self):
        c = self.c
        lst = c.ok("workspace.list")["workspaces"]
        self.assertEqual(lst, [{"workspace_id": "agencia-test", "kind": "agency", "label": "Agencia de prueba", "available": True}])
        self.assertNotIn(str(self.root), json.dumps(lst))      # the list never carries a path
        self.assertEqual(c.call("workspace.open", {"workspace_id": "no-existe"})["error"]["code"], "E_NOT_FOUND")
        o = c.ok("workspace.open", {"workspace_id": "agencia-test"})
        self.assertEqual(sorted(o["owners"]), ["cliente-demo", "otro-cliente"])
        self.assertEqual(os.path.normcase(o["root"]), os.path.normcase(str(self.root.resolve())))
        st = c.ok("styles.list")["styles"]
        self.assertIn("base-barketing", [s["style_id"] for s in st])
        self.assertIn("hablado", [f["format"] for s in st for f in s["formats"]])

    def test_job_start_path_escape_and_bad_input_attempts(self):
        c = self.c
        c.ok("workspace.open", {"workspace_id": "agencia-test"})
        outside = S.tmpdir("serve-outside")
        (outside / "nota.txt").write_text("x", encoding="utf-8")
        garbage = outside / "falso.mp4"
        garbage.write_bytes(b"esto no es un video" * 10)
        link_target = outside / "real.mp4"
        link_target.write_bytes(b"x")
        cases = [
            (dict(AUTO, owner="..-x"), "E_INVALID_PARAMS"),                       # schema: slug only
            (dict(AUTO, owner="cliente-demo\n"), "E_INVALID_PARAMS"),             # trailing newline is not a slug
            (dict(AUTO, style="../../evil"), "E_INVALID_PARAMS"),
            (dict(AUTO, name="con"), "E_PATH"),                                    # reserved Windows device name
            (dict(AUTO, owner="no-existe"), "E_NOT_FOUND"),
            (dict(AUTO, style="no-existe"), "E_STYLE"),
            (dict(AUTO, format="no-existe"), "E_STYLE"),
            (dict(AUTO, source={"kind": "file"}), "E_INVALID_PARAMS"),
            (dict(AUTO, source={"kind": "test_clip", "path": "C:\\x.mp4"}), "E_INVALID_PARAMS"),
            (dict(AUTO, source={"kind": "file", "path": "relativo.mp4"}), "E_PATH"),
            (dict(AUTO, source={"kind": "file", "path": "\\\\servidor\\share\\x.mp4"}), "E_PATH"),
            (dict(AUTO, source={"kind": "file", "path": "//servidor/share/x.mp4"}), "E_PATH"),
            (dict(AUTO, source={"kind": "file", "path": "\\\\?\\C:\\Windows\\x.mp4"}), "E_PATH"),
            (dict(AUTO, source={"kind": "file", "path": str(outside / "nota.txt")}), "E_PATH"),   # extension
            (dict(AUTO, source={"kind": "file", "path": str(outside / "no-esta.mp4")}), "E_NOT_FOUND"),
            (dict(AUTO, source={"kind": "file", "path": str(outside)}), "E_PATH"),               # a directory, no extension
            (dict(AUTO, source={"kind": "file", "path": "C:\\x\x00.mp4"}), "E_PATH"),
            (dict(AUTO, source={"kind": "file", "path": "\\??\\UNC\\127.0.0.1\\nada\\x.mp4"}), "E_PATH"),   # S-1
            (dict(AUTO, source={"kind": "file", "path": "\\??\\C:\\x.mp4"}), "E_PATH"),
            (dict(AUTO, source={"kind": "file", "path": str(outside / "nota.txt") + ":s.mp4"}), "E_PATH"),    # NTFS stream
        ]
        for params, code in cases:
            r = c.call("job.start", params)
            self.assertEqual(r.get("error", {}).get("code"), code, params)
        self.assertEqual(c.ok("job.list")["jobs"], [])                                # nothing was queued
        self.assertEqual(os.listdir(self.root / "clientes" / "cliente-demo"), [])    # and nothing was created

    def test_unreadable_clip_becomes_a_job_error_not_a_crash(self):
        c = self.c
        c.ok("workspace.open", {"workspace_id": "agencia-test"})
        bad = S.tmpdir("serve-garbage") / "falso.mp4"
        bad.write_bytes(b"esto no es un video" * 10)
        jid = c.ok("job.start", dict(AUTO, name="falso", source={"kind": "file", "path": str(bad)}))["job_id"]
        e = c.until_event("job.error", jid)
        self.assertEqual(e["error"]["code"], "E_MEDIA")
        self.assertEqual(c.ok("hello")["protocol"], "bmedit.ipc/1")

    def test_export_needs_explicit_approval_and_known_project(self):
        c = self.c
        c.ok("workspace.open", {"workspace_id": "agencia-test"})
        pid = "00000000-0000-4000-8000-000000000000"
        for params in ({"project_id": pid}, {"project_id": pid, "approve": "true"}, {"project_id": pid, "approve": 1}):
            self.assertEqual(c.call("project.export", params)["error"]["code"], "E_INVALID_PARAMS", params)
        self.assertEqual(c.call("project.export", {"project_id": pid, "approve": False})["error"]["code"], "E_APPROVAL_REQUIRED")
        self.assertEqual(c.call("project.export", {"project_id": pid, "approve": True})["error"]["code"], "E_NOT_FOUND")
        self.assertEqual(c.call("project.get", {"project_id": pid})["error"]["code"], "E_NOT_FOUND")
        self.assertEqual(c.call("report.path", {"project_id": pid})["error"]["code"], "E_NOT_FOUND")
        self.assertEqual(c.call("job.cancel", {"job_id": "j999"})["error"]["code"], "E_NOT_FOUND")

    def test_no_stray_output_on_stdout(self):
        self.assertEqual(self.c.bad_lines, [])


class EndToEnd(unittest.TestCase):
    """One real automatic pass with a synthetic clip (fake transcription backend, dev only)."""

    @classmethod
    def setUpClass(cls):
        cls.home, cls.root = make_home("serve-e2e")
        cls.c = Client(cls.home)
        cls.c.ok("workspace.open", {"workspace_id": "agencia-test"})

    @classmethod
    def tearDownClass(cls):
        cls.c.close()

    def test_auto_progress_done_project_report_export(self):
        c = self.c
        started = c.ok("job.start", AUTO)
        jid = started["job_id"]
        done = c.until_event("job.done", jid, timeout=180)
        prog = [e for e in c.events if e["event"] == "progress" and e["job"] == jid]
        steps = [e["step"] for e in prog]
        self.assertEqual(steps[0], "import")
        for s in ("transcribe", "cuts", "quality", "render", "review", "report"):
            self.assertIn(s, steps)
        pcts = [e["pct"] for e in prog]
        self.assertEqual(pcts, sorted(pcts))                              # monotonic
        self.assertTrue(all(0 <= p <= 100 for p in pcts))
        self.assertTrue(all(e["label"] for e in prog))
        r = done["result"]
        self.assertEqual(r["status"], "draft")
        self.assertTrue(r["report"].endswith("informe.html"))
        self.assertFalse(os.path.isabs(r["report"]))                       # relative to the workspace root
        self.assertTrue((self.root / r["report"]).is_file())
        self.assertTrue((self.root / r["draft"]).is_file())
        self.assertTrue(r["checks"])
        # project.list / get / report.path / confinement of reported files
        lst = c.ok("project.list")["projects"]
        self.assertEqual([p["project_id"] for p in lst], [r["project_id"]])
        g = c.ok("project.get", {"project_id": r["project_id"]})
        self.assertEqual(g["status"], "draft")
        self.assertTrue(g["keep"])
        self.assertIsNone(g["files"]["final"])
        for kind in ("draft", "report"):
            f = g["files"][kind]
            self.assertTrue(paths.is_inside(self.root, f["abs"]), f)
        rp = c.ok("report.path", {"project_id": r["project_id"]})
        self.assertEqual(rp["rel"], r["report"])
        # export only with approval, then final/ exists and the project is exported
        self.assertEqual(c.call("project.export", {"project_id": r["project_id"], "approve": False})["error"]["code"], "E_APPROVAL_REQUIRED")
        self.assertFalse(any((self.root / "clientes" / "cliente-demo" / "videos").glob("*/final/*.mp4")))
        ex = c.ok("project.export", {"project_id": r["project_id"], "approve": True}, timeout=120)
        self.assertTrue((self.root / ex["final"]["rel"]).is_file())
        self.assertEqual(c.ok("project.get", {"project_id": r["project_id"]})["status"], "exported")
        self.assertEqual(c.bad_lines, [])

    def test_workspace_cannot_change_while_a_job_runs_and_cancel_is_clean(self):
        c = self.c
        jid = c.ok("job.start", dict(AUTO, name="cancelame"))["job_id"]
        c.until_event("progress", jid)
        self.assertEqual(c.call("workspace.open", {"workspace_id": "agencia-test"})["error"]["code"], "E_BUSY")
        self.assertEqual(c.ok("job.cancel", {"job_id": jid})["state"], "cancelling")
        c.until_event("job.cancelled", jid, timeout=90)
        self.assertEqual(c.call("job.cancel", {"job_id": jid})["error"]["code"], "E_STATE")
        # the project folder exists but is consistent: status "new", no draft, no final
        pdirs = list((self.root / "clientes" / "cliente-demo" / "videos").glob("*-cancelame"))
        if pdirs:
            data = json.loads((pdirs[0] / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "new")
            self.assertFalse((pdirs[0] / "work" / "draft.mp4").exists())
            self.assertFalse(any((pdirs[0] / "final").glob("*.mp4")))
            self.assertIn("Cancelado por la persona.", data["warnings"])
        self.assertEqual(c.ok("hello")["protocol"], "bmedit.ipc/1")
        self.assertEqual(c.ok("job.list")["jobs"][-1]["state"], "cancelled")

    def test_queue_honours_videos_a_la_vez_and_cancels_queued_jobs(self):
        h, root = make_home("serve-queue")
        c = Client(h)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            c.ok("settings.set", {"parallel_videos": 1})
            j1 = c.ok("job.start", dict(AUTO, name="uno"))["job_id"]
            j2 = c.ok("job.start", dict(AUTO, name="dos"))
            self.assertEqual(j2["state"], "queued")
            j2 = j2["job_id"]
            j3 = c.ok("job.start", dict(AUTO, name="tres"))["job_id"]
            self.assertEqual(c.ok("job.cancel", {"job_id": j3})["state"], "cancelled")     # queued: immediate
            c.until_event("job.done", j1, timeout=180)
            c.until_event("job.done", j2, timeout=180)
            order = [(e["event"], e["job"]) for e in c.events if e["event"] in ("job.done", "job.cancelled")
                     or (e["event"] == "progress" and e["job"] == j2 and e["step"] == "import")]
            # j2 starts only after j1 finished (one video at a time)
            self.assertLess(order.index(("job.done", j1)), order.index(("progress", j2)))
            self.assertIn(("job.cancelled", j3), order)
            self.assertFalse(any(e["job"] == j3 for e in c.events if e["event"] == "progress"))
        finally:
            c.close()


class Shutdown(unittest.TestCase):
    def test_closing_stdin_stops_the_engine_even_with_a_job_running(self):
        h, _ = make_home("serve-shutdown")
        c = Client(h)
        c.ok("workspace.open", {"workspace_id": "agencia-test"})
        jid = c.ok("job.start", AUTO)["job_id"]
        c.until_event("progress", jid)
        t = time.time()
        rc = c.close(wait=60)
        self.assertEqual(rc, 0)
        self.assertLess(time.time() - t, 60)

    def test_killed_engine_ends_the_stream(self):
        h, _ = make_home("serve-kill")
        c = Client(h)
        c.ok("hello")
        c.p.kill()
        self.assertIsNone(c.q.get(timeout=10))
        c.close(wait=5)


class Guards(unittest.TestCase):
    def test_serve_installs_the_network_guard_and_keeps_stdout_clean(self):
        out = io.BytesIO()
        guard.uninstall()
        fake_stdout = io.StringIO()
        with mock.patch.object(sys, "stdout", fake_stdout):
            rc = serve.serve(dev=False, stdin=io.BytesIO(b'{"id":1,"method":"hello"}\n'), stdout=out)
            print("stray print")      # sys.stdout was redirected to stderr by serve(); never to the protocol stream
        try:
            self.assertEqual(rc, 0)
            self.assertTrue(guard._installed)
            self.assertEqual(len(out.getvalue().splitlines()), 1)
            self.assertEqual(json.loads(out.getvalue())["result"]["protocol"], "bmedit.ipc/1")
            self.assertNotIn(b"stray", out.getvalue())
        finally:
            guard.uninstall()

    def test_test_clip_is_refused_outside_dev_mode(self):
        h, _ = make_home("serve-nodev")
        srv = serve.Server(io.BytesIO(), io.BytesIO(), dev=False)
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(h)}):
            srv.m_ws_open({"workspace_id": "agencia-test"})
            with self.assertRaises(serve.RpcError) as cm:
                srv.m_job_start(AUTO)
        self.assertEqual(cm.exception.code, "E_FORBIDDEN")

    def test_clip_path_allow_list_s1(self):
        """S-1: NT prefixes, UNC, streams, odd segments, network drives and links never reach ffprobe/ffmpeg."""
        d = S.tmpdir("clip-s1")
        good = d / "clip.mp4"
        good.write_bytes(b"x")
        self.assertEqual(serve._check_clip(str(good)), str(good))            # a plain local clip still works
        bad = [
            "\\\\?\\UNC\\127.0.0.1\\nada\\x.mp4",
            "\\??\\UNC\\127.0.0.1\\nada\\x.mp4",      # NT prefix: os.path.isabs() is True for it
            "\\??\\C:\\x.mp4",
            "\\\\.\\C:\\x.mp4",                        # device namespace
            "//127.0.0.1/nada/x.mp4",
            "C:\\x\\a.txt:s.mp4",                      # NTFS alternate data stream
            "C:\\x\\a.mp4:Zone.Identifier",
            "C:\\x\\\\a.mp4",                          # doubled separator
            "C:\\x\\..\\a.mp4",
            "C:\\con.mp4",                             # reserved device name
            "C:\\x\\a.mp4 ",                           # trailing space
            "C:x.mp4",                                 # drive-relative
            "x.mp4",
            "C:\\x\\a\x00.mp4",
            "",
        ]
        for p in bad:
            with self.assertRaises(paths.PathError, msg=repr(p)):
                serve._check_clip(p)
        with self.assertRaises(paths.PathError):
            serve._check_clip(str(d / "a.txt"))                               # not a video container
        with self.assertRaises(FileNotFoundError):
            serve._check_clip(str(d / "no-esta.mp4"))
        with mock.patch.object(paths, "is_remote_drive", return_value=True):  # a mapped network drive
            with self.assertRaises(paths.PathError):
                serve._check_clip(str(good))

    def test_clip_path_refuses_a_link_in_any_parent_folder(self):
        d = S.tmpdir("clip-s1-link")
        real = d / "real"
        real.mkdir()
        (real / "c.mp4").write_bytes(b"x")
        link = d / "enlace"
        if os.name == "nt":
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], capture_output=True)
            if r.returncode != 0:
                self.skipTest("no se pudo crear una union NTFS")
        else:
            os.symlink(real, link)
        with self.assertRaises(paths.PathError):
            serve._check_clip(str(link / "c.mp4"))

    def test_slug_rejects_trailing_newline(self):
        with self.assertRaises(paths.PathError):
            paths.check_slug("abc\n")


class CancellableRun(unittest.TestCase):
    def test_token_kills_the_child_and_raises_cancelled(self):
        ev = threading.Event()
        threading.Timer(0.6, ev.set).start()
        res = {}

        def work():
            proc.set_cancel_token(ev)
            t = time.time()
            try:
                proc.run([sys.executable, "-I", "-c", "import time; time.sleep(60)"], timeout=120)
            except proc.Cancelled:
                res["cancelled"] = time.time() - t
            finally:
                proc.set_cancel_token(None)
        th = threading.Thread(target=work)
        th.start()
        th.join(30)
        self.assertLess(res.get("cancelled", 999), 10)

    def test_cancelled_is_not_swallowed_by_except_exception(self):
        self.assertFalse(issubclass(proc.Cancelled, Exception))

    def test_without_a_token_run_is_unchanged(self):
        r = proc.run([sys.executable, "-I", "-c", "print('ok')"], timeout=30)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"))
        ev = threading.Event()
        proc.set_cancel_token(ev)
        try:
            r = proc.run([sys.executable, "-I", "-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"], timeout=30)
            self.assertEqual((r.returncode, r.stdout.strip(), r.stderr.strip()), (3, "out", "err"))
        finally:
            proc.set_cancel_token(None)


if __name__ == "__main__":
    unittest.main()
