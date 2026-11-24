import datetime
import math
import re
import unittest

from tests import support as S
from bmedit import auto, project, proc

TODAY = datetime.date(2026, 11, 24)
HOOK = '<script>alert(1)</script> & "x"'


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = S.tmpdir("report-src")
        cls.dark = S.make_textured(d / "oscuro.mp4", seconds=14, kind="dark")
        cls.clean = S.make_textured(d / "limpio.mp4", seconds=10, kind="clean")
        cls.runs = {}
        for name, clip, kind in (("oscuro", cls.dark, "agency"), ("limpio", cls.clean, "office")):
            ws = S.make_workspace(kind, name=f"rep-{name}", owner="cliente-demo")
            res = auto.run_auto(clip, ws, "cliente-demo", name, "hablado" if kind == "agency" else "A",
                                "base-barketing" if kind == "agency" else "gabriel-cache", today=TODAY, mode="cpu_only",
                                backend=S.fake_backend_for_bursts(14 if name == "oscuro" else 10), hook_text=HOOK if kind == "agency" else None)
            cls.runs[name] = (res, project.load(res["project_dir"]))

    def html(self, name):
        res, _ = self.runs[name]
        with open(res["report"], encoding="utf-8") as f:
            return f.read()

    def test_report_written_with_no_network_resources_and_csp(self):
        h = self.html("oscuro")
        self.assertIn("Content-Security-Policy", h)
        self.assertNotRegex(h, r"(?i)(href|src)=[\"']https?:")
        self.assertNotRegex(h, r"(?i)url\(\s*[\"']?https?:")
        for m in re.finditer(r'src="([^"]+)"', h):
            self.assertTrue(m.group(1).startswith("data:image/jpeg;base64,") or m.group(1) == "work/draft.mp4", m.group(1)[:40])
        self.assertNotRegex(h, r'poster="(?!data:image/jpeg;base64,)')
        self.assertNotIn("<script", h.replace("&lt;script", ""))

    def test_video_player_has_a_poster_and_a_playable_relative_source(self):
        res, proj = self.runs["oscuro"]
        h = self.html("oscuro")
        m = re.search(r'<video[^>]*>', h)
        self.assertIsNotNone(m)
        tag = m.group(0)
        self.assertRegex(tag, r'poster="data:image/jpeg;base64,[A-Za-z0-9+/=]{500,}"')
        self.assertIn('src="work/draft.mp4"', tag)
        draft = proj.path("work/draft.mp4")
        self.assertTrue(draft.is_file())                                     # the relative path resolves from informe.html
        info = proc.probe_media(draft)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((v["codec_name"], v["pix_fmt"]), ("h264", "yuv420p"))   # plays in Edge/Chrome/Safari without codecs
        self.assertIn(v["profile"], ("High", "Main", "Constrained Baseline", "Baseline"))
        head = draft.read_bytes()[:4096 * 64]
        self.assertTrue(0 <= head.find(b"moov") < head.find(b"mdat") if b"mdat" in head else head.find(b"moov") >= 0)  # faststart

    def test_hostile_text_is_escaped(self):
        h = self.html("oscuro")
        self.assertNotIn("<script>alert(1)</script>", h)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", h)

    def test_traffic_light_has_icon_and_text(self):
        h = self.html("oscuro")
        lights = re.findall(r'<li class="light (ok|warn|fail)">(.*?)</li>', h, re.S)
        self.assertGreaterEqual(len(lights), 5)
        for st, body in lights:
            self.assertIn("<svg", body)
            self.assertRegex(body, r"Correcto|Revisar|No cumple")

    def test_contact_sheet_every_3_seconds(self):
        res, proj = self.runs["oscuro"]
        h = self.html("oscuro")
        n = len(re.findall(r'alt="cuadro en', h))
        self.assertIn(n, (math.floor(res["duration_out"] / 3.0), math.ceil(res["duration_out"] / 3.0)), (n, res["duration_out"]))
        self.assertGreaterEqual(n, 3)

    def test_before_after_only_when_a_correction_was_applied(self):
        self.assertEqual(len(re.findall(r'alt="antes,', self.html("oscuro"))), 3)
        self.assertEqual(len(re.findall(r'alt="despues,', self.html("oscuro"))), 3)
        h = self.html("limpio")
        self.assertNotIn('alt="antes,', h)
        self.assertIn("No hacia falta", h)

    def test_decisions_listed_and_workspace_accent(self):
        h = self.html("oscuro")
        for word in ("Cortes", "Candidatos de gancho", "Sonidos", "Correcciones", "Rendimiento", "Exposicion y contraste"):
            self.assertIn(word, h)
        self.assertIn('data-ws="agency"', h)
        self.assertIn('data-ws="fcb"', self.html("limpio"))        # office = amber accent
        self.assertIn("Este estilo no usa sonidos", self.html("limpio"))   # Gabriel A: no SFX

    def test_total_time_is_filled(self):
        self.assertNotIn("n/d s", self.html("oscuro").split("tiempo total")[0][-80:])


if __name__ == "__main__":
    unittest.main()
