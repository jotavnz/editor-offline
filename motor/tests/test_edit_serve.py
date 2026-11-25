"""Task 3.1 through `bmedit serve` with a real pass: delete words -> the preview keep changes at once -> re-render -> shorter
draft; a corrected word reaches the subtitles with the same times; restore and undo bring the length back."""
import json
import unittest

from tests import support as S
from tests.test_serve import Client, make_home


class EditOverServe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home, cls.root = make_home("serve-edit")
        cls.c = Client(cls.home)
        cls.c.ok("workspace.open", {"workspace_id": "agencia-test"})

    @classmethod
    def tearDownClass(cls):
        cls.c.close()

    def pdir(self):
        return next((self.root / "clientes" / "cliente-demo" / "videos").glob("*-editar"))

    def test_edit_flow(self):
        c = self.c
        jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "editar",
                                 "style": "base-barketing", "format": "hablado"})["job_id"]
        pid = c.until_event("job.done", jid, timeout=240)["result"]["project_id"]
        dur0 = c.ok("project.get", {"project_id": pid})["duration_out"]

        v = c.ok("edit.get", {"project_id": pid})
        self.assertEqual(v["rev"], 0)
        texts = [w["text"] for w in v["words"]]
        self.assertEqual(texts[:3], ["hola", "amigos", "bienvenidos"])
        self.assertFalse(v["needs_render"])
        self.assertNotIn("abs", json.dumps(v))
        keep0 = sum(k["end"] - k["start"] for k in v["keep"])

        # closed schema and engine checks
        for ops in ([{"op": "words.cut", "from": "0", "to": 1}], [{"op": "drop"}], [{"op": "words.cut", "from": 0, "to": 1, "x": 1}]):
            r = c.call("edit.apply", {"project_id": pid, "base_rev": 0, "ops": ops})
            self.assertEqual(r["error"]["code"], "E_INVALID_PARAMS", ops)
        self.assertEqual(c.call("edit.apply", {"project_id": pid, "base_rev": 0, "ops": [{"op": "words.cut", "from": 0, "to": 9999}]})["error"]["code"], "E_EDIT")
        self.assertEqual(c.call("edit.apply", {"project_id": pid, "base_rev": 7, "ops": [{"op": "words.cut", "from": 0, "to": 0}]})["error"]["code"], "E_CONFLICT")

        # delete "hoy hablamos de videos" (indexes 3-6) and correct "luz" -> "Luz" (times unchanged)
        i_luz = texts.index("luz")
        v = c.ok("edit.apply", {"project_id": pid, "base_rev": 0, "ops": [{"op": "words.cut", "from": 3, "to": 6},
                                                                          {"op": "word.text", "i": i_luz, "text": "LuzRasasi"}]})
        self.assertEqual(v["rev"], 1)
        self.assertTrue(v["needs_render"])
        self.assertEqual([w["state"] for w in v["words"][3:7]], ["cut_manual"] * 4)
        self.assertLess(sum(k["end"] - k["start"] for k in v["keep"]), keep0 - 1.0)
        self.assertTrue(c.ok("project.get", {"project_id": pid})["needs_render"])

        j2 = c.ok("project.rerender", {"project_id": pid})["job_id"]
        self.assertEqual(c.call("edit.apply", {"project_id": pid, "base_rev": 1, "ops": [{"op": "words.cut", "from": 0, "to": 0}]})["error"]["code"],
                         "E_EDIT")                                     # the project is processing: no edits meanwhile
        c.until_event("job.done", j2, timeout=240)
        g = c.ok("project.get", {"project_id": pid})
        self.assertFalse(g["needs_render"])
        self.assertLess(g["duration_out"], dur0 - 1.0)
        subs = (self.pdir() / "work" / "subs.ass").read_text(encoding="utf-8")
        self.assertIn("LUZRASASI", subs.upper())                      # the style may change the case; the corrected word is there
        self.assertNotIn("HABLAMOS", subs.upper())
        v = c.ok("edit.get", {"project_id": pid})
        self.assertEqual([w["state"] for w in v["words"][3:7]], ["cut_manual"] * 4)   # still the person's cut after the rebuild
        self.assertFalse(v["dirty"])

        # undo brings the words back (the preview keep grows again), redo cuts them again
        v = c.ok("edit.undo", {"project_id": pid})
        self.assertEqual([w["state"] for w in v["words"][3:7]], ["kept"] * 4)
        self.assertTrue(v["needs_render"])
        v = c.ok("edit.redo", {"project_id": pid})
        self.assertEqual([w["state"] for w in v["words"][3:7]], ["cut_manual"] * 4)
        self.assertEqual(c.bad_lines, [])


if __name__ == "__main__":
    unittest.main()


class PanelsOverServe(unittest.TestCase):
    """Task 3.3 with a real pass: a fix turned off for this clip shows as "off" after the rebuild; a removed sound is not mixed
    (the project still lists what the rules placed, so it can be brought back)."""

    def test_quality_and_sfx_edits_reach_the_rebuild(self):
        home, root = make_home("serve-panels")
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "paneles",
                                     "style": "base-barketing", "format": "hablado"})["job_id"]
            pid = c.until_event("job.done", jid, timeout=240)["result"]["project_id"]
            v = c.ok("edit.get", {"project_id": pid})
            ids = [q["id"] for q in v["panels"]["quality"]]
            self.assertIn("denoise", ids)
            sounds = v["panels"]["sfx"]
            ops = [{"op": "quality.set", "id": "denoise", "on": False}]
            if sounds:
                ops.append({"op": "sfx.remove", "on": sounds[0]["on"], "t": sounds[0]["t"]})
            bad = c.call("edit.apply", {"project_id": pid, "base_rev": 0, "ops": [{"op": "quality.set", "id": "../x", "on": False}]})
            self.assertEqual(bad["error"]["code"], "E_INVALID_PARAMS")
            v = c.ok("edit.apply", {"project_id": pid, "base_rev": 0, "ops": ops})
            self.assertTrue(next(q for q in v["panels"]["quality"] if q["id"] == "denoise")["off"])
            self.assertTrue(v["needs_render"])
            j2 = c.ok("project.rerender", {"project_id": pid})["job_id"]
            c.until_event("job.done", j2, timeout=240)
            g = c.ok("project.get", {"project_id": pid})
            self.assertTrue(any(d["stage"] == "quality" and d.get("kind") == "denoise" and d["status"] == "off" for d in g["decisions"]))
            v = c.ok("edit.get", {"project_id": pid})
            if sounds:
                self.assertEqual(v["panels"]["sfx"][0]["state"], "removed")           # still listed, can be brought back
                self.assertFalse(any(d["stage"] == "sfx" and abs(d["start"] - sounds[0]["t"]) < 0.25 for d in g["decisions"]))
            self.assertEqual(c.bad_lines, [])
        finally:
            c.close()
