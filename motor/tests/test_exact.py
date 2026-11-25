"""Task 3.4: the exact view renders up to 5 s of the output with the real engine and the current edits, without touching the
draft, the project status or project.json."""
import json
import unittest

from tests import support as S
from tests.test_serve import Client, make_home
from bmedit import media


class ExactView(unittest.TestCase):
    def test_exact_view_over_serve(self):
        home, root = make_home("serve-exact")
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "exacta",
                                     "style": "base-barketing", "format": "hablado"})["job_id"]
            pid = c.until_event("job.done", jid, timeout=240)["result"]["project_id"]
            pdir = next((root / "clientes" / "cliente-demo" / "videos").glob("*-exacta"))
            # an edit not yet rendered: the exact view must already show it
            c.ok("edit.apply", {"project_id": pid, "base_rev": 0, "ops": [{"op": "word.text", "i": 0, "text": "Hola"}]})
            pj = (pdir / "project.json").read_bytes()
            draft = (pdir / "work" / "draft.mp4").read_bytes()
            for bad in ({"project_id": pid, "start": -1}, {"project_id": pid, "start": 0, "duration": 6}, {"project_id": pid}):
                self.assertEqual(c.call("project.exact", bad)["error"]["code"], "E_INVALID_PARAMS", bad)
            r = c.ok("project.exact", {"project_id": pid, "start": 1.0, "duration": 2.0}, timeout=240)
            self.assertEqual((r["start"], r["duration"]), (1.0, 2.0))
            self.assertTrue(r["file"]["rel"].endswith("work/exact/exact.mp4"))
            info = media.probe_summary(r["file"]["abs"])
            self.assertAlmostEqual(info["duration"], 2.0, delta=0.15)
            self.assertTrue(info["has_audio"])
            subs = (pdir / "work" / "exact" / "subs.ass").read_text(encoding="utf-8")
            self.assertIn("HOLA", subs.upper())
            # the draft, the project and its status are untouched
            self.assertEqual((pdir / "project.json").read_bytes(), pj)
            self.assertEqual((pdir / "work" / "draft.mp4").read_bytes(), draft)
            self.assertTrue(c.ok("project.get", {"project_id": pid})["needs_render"])
            # past the end: clamped to what is left (never longer than 5 s)
            r = c.ok("project.exact", {"project_id": pid, "start": 9999}, timeout=240)
            self.assertLessEqual(r["duration"], 5.0)
            self.assertEqual(c.bad_lines, [])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
