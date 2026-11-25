"""Security review of Phase 3 (F3-01..F3-06): edits read from disk are sanitised, the shared .otio carries no absolute path and
no cut words, the recovery never keeps a half-written draft, the exact view refuses a linked folder, saving a style does not
mark it reviewed unless asked, and the style rollback restores the exact previous bytes."""
import json
import os
import subprocess
import time
import unittest

from tests import support as S
from tests.test_edit import make_project
from tests.test_style_edit import ws_of
from bmedit import edit, otio, project, style_edit as E


class EditsFromDisk(unittest.TestCase):
    def test_f3_01_hostile_edits_and_history_are_sanitised(self):
        pr = make_project("rev-edits")
        d = pr.data
        d["edits"] = {"rev": 3, "cut_words": [[0, 2_000_000_000], ["a", 1], [5, 2]], "restore_words": [[1, 1]] * 9000,
                      "word_text": {"1": "ok", "x": "malo", "2": "a\nb", "3": "x" * 500}, "restore_spans": [[0, 1]] * 5000,
                      "sfx": [{"on": "hook", "t": 0.1, "action": "remove", "evil": 1}, {"on": "nada", "t": 1, "action": "remove"}],
                      "quality_off": ["denoise", "rm -rf"], "base_keep": [{"start": 0, "end": 6}] * 10, "dirty": "si", "extra": 1}
        project.save(pr)
        t0 = time.perf_counter()
        v = edit.view(project.load(pr.dir))
        self.assertLess(time.perf_counter() - t0, 2.0)                  # no giant set from [0, 2e9]
        e = edit._edits(project.load(pr.dir).data, 10)
        self.assertEqual(e["cut_words"], [[0, 9]])                      # clamped to the transcript (10 words)
        self.assertLessEqual(len(e["restore_words"]), edit.MAX_RUNS)
        self.assertEqual(e["word_text"], {"1": "ok"})
        self.assertLessEqual(len(e["restore_spans"]), edit.MAX_SPANS)
        self.assertEqual(e["sfx"], [{"on": "hook", "t": 0.1, "action": "remove"}])
        self.assertEqual(e["quality_off"], ["denoise"])
        self.assertIs(e["dirty"], False)
        self.assertNotIn("extra", e)
        self.assertEqual(len(v["words"]), 10)
        # a planted history entry cannot put arbitrary keys into the edits
        (pr.work / "edits-history.json").write_text(json.dumps({"undo": [{"cut_words": [[0, 10 ** 9]], "evil": {"x": 1}}], "redo": []}))
        pr2 = project.load(pr.dir)
        pr2.data["edits"] = {}
        project.save(pr2)
        edit.undo(pr2)
        e = project.load(pr.dir).data["edits"]
        self.assertNotIn("evil", e)
        self.assertIn(e["cut_words"], ([[0, 9]], []))

    def test_f3_01_restore_spans_have_a_cap(self):
        pr = make_project("rev-spans")
        pr.data["edits"] = {"restore_spans": [[round(i * 0.001, 3), round(i * 0.001 + 0.0005, 4)] for i in range(edit.MAX_SPANS)]}
        project.save(pr)
        with self.assertRaisesRegex(edit.EditError, "demasiados"):
            edit.apply(pr, 0, [{"op": "span.restore", "start": 5.0, "end": 5.5}])


class OtioPrivacy(unittest.TestCase):
    def test_f3_02_no_absolute_path_and_only_kept_words(self):
        pr = make_project("rev-otio")
        edit.apply(pr, 0, [{"op": "words.cut", "from": 6, "to": 6}])     # "rasasi" cut on purpose
        pr = project.load(pr.dir)
        tl = otio.build(pr, edit.corrected_words(pr))
        text = json.dumps(tl)
        self.assertNotIn("file:", text)
        self.assertNotIn(str(pr.dir.parent).replace("\\", "/"), text.replace("\\\\", "/"))
        ref = tl["tracks"]["children"][0]["children"][0]["media_references"]["DEFAULT_MEDIA"]
        self.assertEqual(ref["target_url"], "../../raw/clip.mp4")
        words = [w["word"] for w in tl["metadata"]["bmedit"]["words"]]
        self.assertNotIn("rasasi", words)
        self.assertNotIn("eh", words)                                   # cut by the engine too


class RecoveryIntegrity(unittest.TestCase):
    def test_f3_03_prev_draft_always_wins_and_a_first_pass_goes_back_to_new(self):
        from tests.test_serve import Client, make_home
        home, root = make_home("rev-recover")
        vids = root / "clientes" / "cliente-demo" / "videos"
        base = make_project("rev-recover-src").data
        a = vids / "251125-truncado"                   # a rebuild cut short: truncated draft.mp4 AND the good draft.prev.mp4
        (a / "work").mkdir(parents=True)
        (a / "work" / "draft.mp4").write_bytes(b"medio archivo")
        (a / "work" / "draft.prev.mp4").write_bytes(b"borrador bueno")
        (a / "project.json").write_text(json.dumps(dict(base, id="11111111-1111-4111-8111-111111111111", slug="truncado",
                                                         status="processing", review={"checks": []})), encoding="utf-8")
        b = vids / "251125-primera"                    # a first pass cut short: a partial draft.mp4, no review yet
        (b / "work").mkdir(parents=True)
        (b / "work" / "draft.mp4").write_bytes(b"parcial")
        bd = dict(base, id="22222222-2222-4222-8222-222222222222", slug="primera", status="processing")
        bd.pop("review", None)
        (b / "project.json").write_text(json.dumps(bd), encoding="utf-8")
        c = Client(home)
        try:
            self.assertEqual(c.ok("workspace.open", {"workspace_id": "agencia-test"})["recovered"], 2)
        finally:
            c.close()
        self.assertEqual((a / "work" / "draft.mp4").read_bytes(), b"borrador bueno")
        self.assertEqual(json.loads((a / "project.json").read_text(encoding="utf-8"))["status"], "draft")
        self.assertEqual(json.loads((b / "project.json").read_text(encoding="utf-8"))["status"], "new")


class ExactFolder(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "uniones de Windows")
    def test_f3_04_exact_refuses_a_linked_folder(self):
        from bmedit import auto
        pr = make_project("rev-exact")
        outside = S.tmpdir("rev-exact-outside")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(pr.work / "exact"), str(outside)], check=True, capture_output=True)
        with self.assertRaisesRegex(ValueError, "enlace"):
            auto._exact_dir(pr)


class StyleReview(unittest.TestCase):
    def setUp(self):
        self.ws = ws_of(f"rev-{self._testMethodName}"[:50])
        E.duplicate(self.ws, "base-barketing", "mi-estilo", "Mi estilo")
        self.pack = self.ws.root / "estilos-video" / "mi-estilo"
        d = json.loads((self.pack / "style.json").read_text(encoding="utf-8"))
        d["provenance"]["review"] = "sin revisar"
        (self.pack / "style.json").write_text(json.dumps(d), encoding="utf-8")

    def test_f3_05_saving_keeps_unreviewed_unless_asked(self):
        E.save(self.ws, "mi-estilo", "1.0.0", E.get(self.ws, "mi-estilo")["data"])
        self.assertFalse(E.get(self.ws, "mi-estilo")["reviewed"])
        E.save(self.ws, "mi-estilo", "1.0.1", E.get(self.ws, "mi-estilo")["data"], mark_reviewed=True)
        self.assertTrue(E.get(self.ws, "mi-estilo")["reviewed"])

    def test_f3_06_rollback_restores_the_exact_previous_bytes(self):
        before = (self.pack / "style.json").read_bytes()
        (self.pack / "historial").mkdir()
        (self.pack / "historial" / "1.0.0.json").write_text('{"plantado": true}', encoding="utf-8")
        data = E.get(self.ws, "mi-estilo")["data"]
        data["subtitles"]["font"] = "fonts/no-existe.ttf"
        with self.assertRaises(E.StyleEditError):
            E.save(self.ws, "mi-estilo", "1.0.0", data)
        self.assertEqual((self.pack / "style.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
