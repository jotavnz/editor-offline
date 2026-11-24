"""Security review S-01 (ffmpeg input hardening), S-05 (socket guard + canary), S-11 (child env), S-12 (pinned ffmpeg)."""
import os
import shutil
import socket
import subprocess
import sys
import threading
import unittest
from pathlib import Path

from tests import support as S
from bmedit import guard, media, proc, project
from bmedit.proc import MediaRejected, ToolError


class Canary:
    """Local TCP listener that counts connections; any connection by the engine is a failure."""

    def __init__(self):
        self.count = 0
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(5)
        self.srv.settimeout(0.2)
        self.port = self.srv.getsockname()[1]
        self._stop = False
        self.t = threading.Thread(target=self._loop, daemon=True)
        self.t.start()

    def _loop(self):
        while not self._stop:
            try:
                c, _ = self.srv.accept()
                self.count += 1
                c.close()
            except (socket.timeout, OSError):
                pass

    def close(self):
        self._stop = True
        self.t.join(2)
        self.srv.close()


class FfmpegInputHardening(unittest.TestCase):
    def setUp(self):
        self.dir = S.tmpdir("sec1")
        self.canary = Canary()

    def tearDown(self):
        self.canary.close()

    def _evil(self, name, text):
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def test_hls_playlist_renamed_mp4_does_not_connect(self):
        p = self._evil("evil.mp4", f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nhttp://127.0.0.1:{self.canary.port}/x.ts\n#EXT-X-ENDLIST\n")
        with self.assertRaises(MediaRejected):
            media.probe_summary(p)
        r = proc.run_ffmpeg(["-loglevel", "error"], [p], ["-f", "null", "-"])
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.canary.count, 0)

    def test_playlist_pointing_to_local_file_rejected(self):
        target = self.dir / "otro.txt"
        target.write_text("secreto")
        p = self._evil("evil2.mp4", "#EXTM3U\n#EXTINF:1,\nfile:///" + str(target).replace(os.sep, "/") + "\n#EXT-X-ENDLIST\n")
        with self.assertRaises(MediaRejected):
            media.probe_summary(p)

    def test_concat_demuxer_text_rejected(self):
        target = self.dir / "otro.mp4"
        target.write_bytes(b"x")
        p = self._evil("evil3.mp4", f"ffconcat version 1.0\nfile '{target.name}'\n")
        with self.assertRaises(MediaRejected):
            media.probe_summary(p)

    def test_hostile_file_names_probe_and_import(self):
        base = S.make_clip(self.dir / "base.mp4", seconds=2)
        names = ["-x.mp4", "concat-a-b.mp4", "a'b.mp4", "a b.mp4", "a,b;c.mp4", "a[0]b=1.mp4", "100%.mp4", "\u00f1and\u00fa.mp4", "x" * 150 + ".mp4", " lead.mp4"]
        ws = S.make_workspace("agency", name="sec-ws")
        for i, n in enumerate(names):
            with self.subTest(n=n):
                f = self.dir / n
                shutil.copyfile(base, f)
                info = media.probe_summary(f)
                self.assertGreater(info["duration"], 1.5)
                proj = project.create_project(ws, "cliente-demo", f"hostil-{i}", "hablado", "base-barketing", "0.1.0")
                entry = project.import_clip(proj, f)
                self.assertRegex(entry["path"], r"^raw/[A-Za-z0-9._-]{1,120}$")
                self.assertTrue((proj.dir / entry["path"]).is_file())

    def test_run_requires_argument_list(self):
        with self.assertRaises(TypeError):
            proc.run("ffmpeg -version")
        with self.assertRaises(TypeError):
            proc.run([b"x"])

    def test_every_input_is_whitelisted_file_url(self):
        captured = {}
        real = proc.run

        def fake(cmd, **kw):
            captured["cmd"] = cmd
            return subprocess.CompletedProcess(cmd, 0, "", "")
        proc.run = fake
        try:
            proc.run_ffmpeg(["-y"], [self.dir / "a.mp4", self.dir / "-b.mp4"], ["out.mp4"])
        finally:
            proc.run = real
        cmd = captured["cmd"]
        idx = [i for i, c in enumerate(cmd) if c == "-i"]
        self.assertEqual(len(idx), 2)
        for i in idx:
            self.assertEqual(cmd[i - 2:i], ["-protocol_whitelist", "file,pipe"])
            self.assertTrue(cmd[i + 1].startswith("file:"))
        self.assertIn("-nostdin", cmd)


class ChildEnvironment(unittest.TestCase):
    def test_child_env_has_only_whitelisted_variables(self):
        os.environ["HF_TOKEN"] = "secret-token"
        os.environ["HTTP_PROXY"] = "http://127.0.0.1:9"
        os.environ["GITHUB_TOKEN"] = "x"
        try:
            r = proc.run([sys.executable, "-I", "-c", "import os,json;print(json.dumps(sorted(os.environ)))"])
        finally:
            for k in ("HF_TOKEN", "HTTP_PROXY", "GITHUB_TOKEN"):
                os.environ.pop(k, None)
        import json
        keys = {k.upper() for k in json.loads(r.stdout)}
        allowed = {k.upper() for k in proc.ENV_ALLOW} | {k.upper() for k in proc.ENV_FIXED}
        self.assertLessEqual(keys - allowed, {"SYSTEMROOT", "PATHEXT"} - allowed or set(), msg=str(keys - allowed))
        for bad in ("HF_TOKEN", "HTTP_PROXY", "GITHUB_TOKEN"):
            self.assertNotIn(bad, keys)
        self.assertEqual(proc.child_env()["HF_HUB_OFFLINE"], "1")
        self.assertEqual(proc.child_env()["NO_PROXY"], "*")


class PinnedTools(unittest.TestCase):
    def test_wrong_binary_is_refused(self):
        old = os.environ.get("BMEDIT_FFMPEG")
        proc.set_ffmpeg(sys.executable)  # a real file, but not the pinned build
        try:
            with self.assertRaises(ToolError):
                proc.ffmpeg_path()
        finally:
            proc.set_ffmpeg(None)
            if old:
                os.environ["BMEDIT_FFMPEG"] = old

    def test_relative_or_missing_path_refused(self):
        for bad in ("ffmpeg", "ffmpeg.exe", "C:/no/existe/ffmpeg.exe"):
            proc.set_ffmpeg(bad)
            try:
                with self.assertRaises(ToolError):
                    proc.ffmpeg_path()
            finally:
                proc.set_ffmpeg(None)

    def test_not_resolved_from_path(self):
        old = os.environ.pop("BMEDIT_FFMPEG", None)
        proc.set_ffmpeg(None)
        try:
            with self.assertRaises(ToolError):
                proc.ffmpeg_path()
        finally:
            if old:
                os.environ["BMEDIT_FFMPEG"] = old
            proc.set_ffmpeg(None)


class SocketGuard(unittest.TestCase):
    def setUp(self):
        guard.events.clear()
        guard.install()

    def tearDown(self):
        guard.uninstall()

    def test_connect_resolve_and_create_are_blocked_and_recorded(self):
        with self.assertRaises(guard.NetworkBlocked):
            socket.create_connection(("127.0.0.1", 9), timeout=0.1)
        with self.assertRaises(guard.NetworkBlocked):
            socket.getaddrinfo("example.com", 80)
        with self.assertRaises(guard.NetworkBlocked):
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with self.assertRaises(guard.NetworkBlocked):
            socket.gethostbyname("localhost")
        self.assertGreaterEqual(len(guard.events), 4)

    def test_uninstall_restores(self):
        guard.uninstall()
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.close()
        guard.install()


class NoNetworkCode(unittest.TestCase):
    def test_engine_sources_import_no_network_modules(self):
        import re
        pkg = Path(__file__).resolve().parents[1] / "bmedit"
        rx = re.compile(r"^\s*(import|from)\s+(urllib|http|requests|httpx|ftplib|smtplib|websocket|websockets|aiohttp|xmlrpc|telnetlib)\b", re.M)
        for f in pkg.glob("*.py"):
            self.assertIsNone(rx.search(f.read_text(encoding="utf-8")), msg=f.name)
        rx2 = re.compile(r"^\s*import\s+socket\b|^\s*from\s+socket\b", re.M)
        offenders = [f.name for f in pkg.glob("*.py") if rx2.search(f.read_text(encoding="utf-8"))]
        self.assertEqual(offenders, ["guard.py"])


if __name__ == "__main__":
    unittest.main()
