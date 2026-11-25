"""Task 3.6: recovery after a close in the middle of a job (edits survive, the last draft comes back) and the Assisted mode
(fillers and retakes are only proposed; silences are still cut)."""
import json
import os
import unittest

from tests import support as S
from tests.test_serve import Client, make_home
from bmedit import cuts


class Recovery(unittest.TestCase):
    def test_interrupted_rebuild_and_interrupted_first_pass(self):
        home, root = make_home("serve-recover")
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "cierre",
                                     "style": "base-barketing", "format": "hablado"})["job_id"]
            pid = c.until_event("job.done", jid, timeout=240)["result"]["project_id"]
            c.ok("edit.apply", {"project_id": pid, "base_rev": 0, "ops": [{"op": "words.cut", "from": 1, "to": 2}]})
        finally:
            c.close()
        vids = root / "clientes" / "cliente-demo" / "videos"
        pdir = next(vids.glob("*-cierre"))
        # simulate the close in the middle of a rebuild: status processing, the draft moved aside
        data = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
        data["status"] = "processing"
        (pdir / "project.json").write_text(json.dumps(data), encoding="utf-8")
        os.replace(pdir / "work" / "draft.mp4", pdir / "work" / "draft.prev.mp4")
        # and a first pass that never produced a draft
        other = vids / "251125-sin-borrador"
        (other / "work").mkdir(parents=True)
        d2 = dict(data, id="11111111-2222-4333-8444-555555555555", slug="sin-borrador", status="processing", edits={})
        (other / "project.json").write_text(json.dumps(d2), encoding="utf-8")

        c = Client(home)
        try:
            r = c.ok("workspace.open", {"workspace_id": "agencia-test"})
            self.assertEqual(r["recovered"], 2)
            g = c.ok("project.get", {"project_id": pid})
            self.assertEqual(g["status"], "draft")
            self.assertTrue(any("se recupero el ultimo borrador" in w for w in g["warnings"]))
            self.assertTrue((pdir / "work" / "draft.mp4").is_file())
            v = c.ok("edit.get", {"project_id": pid})
            self.assertEqual([w["state"] for w in v["words"][1:3]], ["cut_manual", "cut_manual"])   # the edits survived
            self.assertTrue(v["can_undo"])
            g2 = c.ok("project.get", {"project_id": "11111111-2222-4333-8444-555555555555"})
            self.assertEqual(g2["status"], "new")
            # opening again recovers nothing more
            self.assertEqual(c.ok("workspace.open", {"workspace_id": "agencia-test"})["recovered"], 0)
        finally:
            c.close()


class Assisted(unittest.TestCase):
    def test_plan_cuts_proposes_instead_of_cutting(self):
        words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(
            ["hola", "eh", "eh", "este", "perfume", "es", "muy", "fresco"])]
        cfg = {"pad": 0.05, "min_seg": 0.2, "max_hold": 30, "noise_db": -35, "detect_min": 0.3}
        auto = cuts.plan_cuts(4.0, [], words, [], cfg, ["eh", "este"], fps=30)
        asst = cuts.plan_cuts(4.0, [], words, [], cfg, ["eh", "este"], fps=30, assist=True)
        self.assertTrue(any("filler" in c["reason"] for c in auto["cuts"]), auto)
        self.assertFalse(any("filler" in c["reason"] for c in asst["cuts"]), asst)
        self.assertGreaterEqual(len(asst["proposals"]), len([c for c in auto["cuts"] if "filler" in c["reason"]]))

    def test_assisted_pass_over_serve(self):
        home, root = make_home("serve-assisted")
        c = Client(home, {"BMEDIT_IPC_FAKE_ASR": "proposals"})
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            self.assertEqual(c.call("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "x",
                                                  "style": "base-barketing", "format": "hablado", "assist": "si"})["error"]["code"], "E_INVALID_PARAMS")
            jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "asistido",
                                     "style": "base-barketing", "format": "hablado", "assist": True})["job_id"]
            c.until_event("job.done", jid, timeout=240)
            pdir = next((root / "clientes" / "cliente-demo" / "videos").glob("*-asistido"))
            d = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(d["mode"], "assisted")
            self.assertTrue(d["proposals"])
            self.assertTrue(all("silence" in c["reason"] for c in d["cuts"]), d["cuts"])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
