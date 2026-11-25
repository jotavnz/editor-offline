"""Phase 3 task 3.1: the edit model of the corrector editor (REQ-034, REQ-081).

Deleting words creates the equivalent cut, restoring them removes it, correcting a word never moves its times, every change is
saved atomically with a revision (`base_rev` conflicts), and undo/redo keeps at least 50 steps. The draft is rebuilt on request
(`project.rerender`) with the manual cuts, the restored spans and the corrected words."""
import json
import unittest
from pathlib import Path

from tests import support as S
from bmedit import edit, project
from bmedit.styles import Workspace

WORDS = [  # (text, start, end): "hola a todos | eh | este perfume | rasasi es muy fresco"
    ("hola", 0.0, 0.4), ("a", 0.45, 0.55), ("todos", 0.6, 1.0),
    ("eh", 1.5, 1.8),
    ("este", 2.2, 2.5), ("perfume", 2.55, 3.1),
    ("rasasi", 3.6, 4.1), ("es", 4.15, 4.3), ("muy", 4.35, 4.6), ("fresco", 4.65, 5.2),
]


def make_project(name="edit"):
    base = S.tmpdir(name)
    root = base / "espacio"
    (root / "clientes" / "cliente-demo").mkdir(parents=True)
    ws = Workspace("agencia", "agency", root)
    pr = project.create_project(ws, "cliente-demo", "prueba", "hablado", "base-barketing", "1.0.0")
    words = [{"word": t, "start": s, "end": e} for t, s, e in WORDS]
    (pr.work / "words.json").write_text(json.dumps({"model": "fake", "lang": "es", "segments": [], "words": words}), encoding="utf-8")
    d = pr.data
    d["status"] = "draft"
    d["sources"] = [{"id": "s1", "path": "raw/clip.mp4", "duration": 6.0, "sha256": "0" * 64, "has_audio": True, "w": 360, "h": 640, "fps": 30}]
    d["transcript"] = {"source": "s1", "model": "fake", "lang": "es", "words_path": "work/words.json", "brand_flags": []}
    # the automatic pass removed the filler "eh" (1.4-1.9) and kept the rest
    d["keep"] = [{"start": 0.0, "end": 1.4, "zoom": 1.0}, {"start": 1.9, "end": 6.0, "zoom": 1.0}]
    d["cuts"] = [{"id": "c1", "source": "s1", "start": 1.4, "end": 1.9, "reason": "muletilla: eh", "status": "accepted"}]
    d["proposals"] = [{"id": "p1", "source": "s1", "kind": "repeat", "start": 2.2, "end": 2.5, "reason": "repeticion: este",
                       "confidence": 0.5, "status": "proposed"}]
    project.save(pr)
    return pr


def states(view):
    return [w["state"] for w in view["words"]]


class Transcript(unittest.TestCase):
    def test_words_have_index_text_times_and_state(self):
        pr = make_project("edit-view")
        v = edit.view(pr)
        self.assertEqual(v["rev"], 0)
        self.assertEqual([w["text"] for w in v["words"]], [t for t, _, _ in WORDS])
        self.assertEqual(v["words"][3], {"i": 3, "text": "eh", "start": 1.5, "end": 1.8, "state": "cut", "edited": False})
        self.assertEqual(states(v), ["kept", "kept", "kept", "cut", "proposed", "kept", "kept", "kept", "kept", "kept"])
        self.assertEqual((v["can_undo"], v["can_redo"], v["dirty"]), (False, False, False))

    def test_project_without_transcript_gives_an_empty_list(self):
        pr = make_project("edit-notext")
        pr.data["transcript"]["words_path"] = None
        self.assertEqual(edit.view(pr)["words"], [])


class Ops(unittest.TestCase):
    def setUp(self):
        self.pr = make_project(f"edit-{self._testMethodName}"[:50])

    def test_delete_words_creates_the_cut_and_restore_removes_it(self):
        v = edit.apply(self.pr, 0, [{"op": "words.cut", "from": 4, "to": 5}])     # "este perfume"
        self.assertEqual(v["rev"], 1)
        self.assertEqual(states(v)[4:6], ["cut_manual", "cut_manual"])
        self.assertTrue(v["dirty"])
        keep = [(k["start"], k["end"]) for k in project.load(self.pr.dir).data["keep"]]
        self.assertFalse(any(s < 2.83 < e for s, e in keep), keep)                   # the middle of "perfume" is no longer kept
        self.assertTrue(any(s <= 4.0 <= e for s, e in keep))
        v = edit.apply(self.pr, 1, [{"op": "words.restore", "from": 4, "to": 5}])
        self.assertEqual(states(v)[4:6], ["proposed", "kept"])
        self.assertEqual(project.load(self.pr.dir).data["edits"]["cut_words"], [])

    def test_restoring_an_automatic_cut_brings_the_word_back(self):
        v = edit.apply(self.pr, 0, [{"op": "words.restore", "from": 3, "to": 3}])   # the "eh" the engine removed
        self.assertEqual(states(v)[3], "restored")
        keep = [(k["start"], k["end"]) for k in project.load(self.pr.dir).data["keep"]]
        self.assertTrue(any(s <= 1.65 <= e for s, e in keep), keep)
        v = edit.apply(self.pr, 1, [{"op": "words.cut", "from": 3, "to": 3}])
        self.assertEqual(states(v)[3], "cut")

    def test_correcting_a_word_never_changes_its_times(self):
        v = edit.apply(self.pr, 0, [{"op": "word.text", "i": 6, "text": "Rasasi"}])
        w = v["words"][6]
        self.assertEqual((w["text"], w["start"], w["end"], w["edited"]), ("Rasasi", 3.6, 4.1, True))
        before = json.loads((self.pr.work / "words.json").read_text(encoding="utf-8"))
        self.assertEqual(before["words"][6]["word"], "rasasi")     # the transcription itself is kept; corrections live in edits
        self.assertEqual(edit.corrected_words(project.load(self.pr.dir))[6], {"word": "Rasasi", "start": 3.6, "end": 4.1})
        # back to the original text drops the correction
        v = edit.apply(self.pr, 1, [{"op": "word.text", "i": 6, "text": "rasasi"}])
        self.assertFalse(v["words"][6]["edited"])

    def test_hostile_or_out_of_range_ops_are_refused_and_nothing_changes(self):
        before = (self.pr.dir / "project.json").read_bytes()
        bad = [[{"op": "words.cut", "from": 5, "to": 4}], [{"op": "words.cut", "from": -1, "to": 2}],
               [{"op": "words.cut", "from": 0, "to": 99}], [{"op": "word.text", "i": 99, "text": "x"}],
               [{"op": "word.text", "i": 1, "text": ""}], [{"op": "word.text", "i": 1, "text": "a\nb"}],
               [{"op": "word.text", "i": 1, "text": "x" * 61}], [{"op": "word.text", "i": 1, "text": "‮abc"}],
               [{"op": "words.cut", "from": 0, "to": 9}],          # cutting every word leaves nothing to say
               [{"op": "nope"}], [], [{"op": "words.cut", "from": 0, "to": 1}] * 201]
        for ops in bad:
            with self.assertRaises(edit.EditError, msg=ops[:1]):
                edit.apply(self.pr, 0, ops)
        self.assertEqual((self.pr.dir / "project.json").read_bytes(), before)

    def test_base_rev_conflict(self):
        edit.apply(self.pr, 0, [{"op": "words.cut", "from": 0, "to": 0}])
        with self.assertRaises(edit.Conflict):
            edit.apply(self.pr, 0, [{"op": "words.cut", "from": 1, "to": 1}])

    def test_only_a_draft_can_be_edited(self):
        self.pr.data["status"] = "processing"
        project.save(self.pr)
        with self.assertRaises(edit.EditError):
            edit.apply(self.pr, 0, [{"op": "words.cut", "from": 0, "to": 0}])


class UndoRedo(unittest.TestCase):
    def test_fifty_steps_of_undo_and_redo(self):
        pr = make_project("edit-undo")
        rev = 0
        for n in range(55):
            rev = edit.apply(pr, rev, [{"op": "word.text", "i": 0, "text": f"hola{n}"}])["rev"]
        self.assertEqual(edit.view(pr)["words"][0]["text"], "hola54")
        for n in range(50):
            v = edit.undo(pr)
        self.assertEqual(v["words"][0]["text"], "hola4")
        self.assertFalse(v["can_undo"])                    # 50 steps kept, the oldest 5 are gone
        with self.assertRaises(edit.EditError):
            edit.undo(pr)
        for n in range(50):
            v = edit.redo(pr)
        self.assertEqual(v["words"][0]["text"], "hola54")
        self.assertFalse(v["can_redo"])

    def test_undo_restores_the_keep_and_a_new_edit_clears_redo(self):
        pr = make_project("edit-undo2")
        keep0 = project.load(pr.dir).data["keep"]
        edit.apply(pr, 0, [{"op": "words.cut", "from": 7, "to": 9}])
        v = edit.undo(pr)
        self.assertEqual(project.load(pr.dir).data["keep"], keep0)
        self.assertTrue(v["can_redo"])
        v = edit.apply(pr, v["rev"], [{"op": "word.text", "i": 2, "text": "todas"}])
        self.assertFalse(v["can_redo"])

    def test_history_survives_a_reload(self):
        pr = make_project("edit-undo3")
        edit.apply(pr, 0, [{"op": "words.cut", "from": 8, "to": 8}])
        pr2 = project.load(pr.dir)
        self.assertTrue(edit.view(pr2)["can_undo"])
        self.assertEqual(states(edit.undo(pr2))[8], "kept")


class RenderInputs(unittest.TestCase):
    def test_rerender_inputs_carry_manual_cuts_restored_spans_and_corrections(self):
        pr = make_project("edit-render")
        edit.apply(pr, 0, [{"op": "words.cut", "from": 7, "to": 8}, {"op": "words.restore", "from": 3, "to": 3},
                           {"op": "word.text", "i": 6, "text": "Rasasi"}])
        pr = project.load(pr.dir)
        r = edit.render_inputs(pr)
        self.assertEqual([(x["start"], x["end"]) for x in r["removals"]], [(4.15, 4.6)])
        self.assertEqual(r["removals"][0]["kind"], "manual")
        self.assertEqual(r["protect"], [(1.5, 1.8)])
        self.assertEqual(r["words"][6]["word"], "Rasasi")
        edit.mark_rendered(pr)
        self.assertFalse(edit.view(pr)["dirty"])


if __name__ == "__main__":
    unittest.main()


def with_panels(pr):
    d = pr.data
    d["sfx"] = {"rules": 1, "skipped": [], "placements": [
        {"t": 0.1, "sound": "pop", "source": "library:pop", "gain_db": -12, "max_len": 1.2, "on": "hook", "reason": "aparece el gancho"},
        {"t": 3.0, "sound": "ping", "source": "library:ping", "gain_db": -14, "max_len": 1.2, "on": "number", "reason": "numero: 3"}]}
    d["corrections"] = {"s1": {"off": [], "video": [
        {"id": "denoise", "label": "Reduccion de ruido de imagen", "enabled": True, "applied": True, "reason": "ruido medido", "before": {}, "params": {}}],
        "audio": [{"id": "voice_denoise", "label": "Limpieza de voz", "enabled": True, "applied": False, "reason": "no hace falta", "before": {}, "params": {}}]}}
    project.save(pr)
    return pr


class Panels(unittest.TestCase):
    """Task 3.3: cuts without words (silences), sounds and per-clip fixes, all undoable and applied on the next rebuild."""

    def setUp(self):
        self.pr = with_panels(make_project(f"edit-{self._testMethodName}"[:50]))

    def test_view_lists_cuts_sounds_and_fixes(self):
        v = edit.view(self.pr)["panels"]
        self.assertEqual([(c["kind"], c["start"], c["end"]) for c in v["cuts"]], [("auto", 1.4, 1.9), ("proposal", 2.2, 2.5)])
        self.assertEqual([(s["on"], s["t"], s["state"]) for s in v["sfx"]], [("hook", 0.1, "on"), ("number", 3.0, "on")])
        self.assertEqual([(q["id"], q["applied"], q["off"]) for q in v["quality"]], [("denoise", True, False), ("voice_denoise", False, False)])

    def test_restore_a_silence_cut_by_time_and_cut_it_again(self):
        v = edit.apply(self.pr, 0, [{"op": "span.restore", "start": 1.4, "end": 1.9}])
        self.assertTrue(v["panels"]["cuts"][0]["restored"])
        self.assertTrue(any(s <= 1.65 <= e for s, e in [(k["start"], k["end"]) for k in project.load(self.pr.dir).data["keep"]]))
        self.assertEqual(edit.render_inputs(project.load(self.pr.dir))["protect"], [(1.4, 1.9)])
        v = edit.apply(self.pr, 1, [{"op": "span.cut", "start": 1.4, "end": 1.9}])
        self.assertFalse(v["panels"]["cuts"][0]["restored"])
        with self.assertRaises(edit.EditError):
            edit.apply(self.pr, 2, [{"op": "span.restore", "start": 3.0, "end": 2.0}])
        with self.assertRaises(edit.EditError):
            edit.apply(self.pr, 2, [{"op": "span.restore", "start": 0.0, "end": 99.0}])

    def test_remove_restore_and_move_a_sound(self):
        v = edit.apply(self.pr, 0, [{"op": "sfx.remove", "on": "number", "t": 3.0}])
        self.assertEqual([s["state"] for s in v["panels"]["sfx"]], ["on", "removed"])
        v = edit.apply(self.pr, 1, [{"op": "sfx.restore", "on": "number", "t": 3.0}, {"op": "sfx.move", "on": "hook", "t": 0.1, "to": 0.6}])
        self.assertEqual([(s["state"], s["to"]) for s in v["panels"]["sfx"]], [("moved", 0.6), ("on", None)])
        self.assertTrue(v["dirty"])
        # the rebuild applies it to whatever the rules place again (same rule, about the same time)
        placed = [{"t": 0.1, "on": "hook", "sound": "pop"}, {"t": 3.02, "on": "number", "sound": "ping"}]
        out = edit.apply_sfx_edits(placed, project.load(self.pr.dir).data["edits"])
        self.assertEqual([(p["on"], p["t"]) for p in out], [("hook", 0.6), ("number", 3.02)])
        with self.assertRaises(edit.EditError):
            edit.apply(self.pr, 2, [{"op": "sfx.remove", "on": "number", "t": 9.0}])      # no sound there
        with self.assertRaises(edit.EditError):
            edit.apply(self.pr, 2, [{"op": "sfx.move", "on": "hook", "t": 0.1, "to": -1}])

    def test_turn_a_fix_off_for_this_clip(self):
        v = edit.apply(self.pr, 0, [{"op": "quality.set", "id": "denoise", "on": False}])
        self.assertTrue(v["panels"]["quality"][0]["off"])
        self.assertEqual(edit.quality_off(project.load(self.pr.dir)), ["denoise"])
        v = edit.undo(self.pr)
        self.assertFalse(v["panels"]["quality"][0]["off"])
        with self.assertRaises(edit.EditError):
            edit.apply(self.pr, v["rev"], [{"op": "quality.set", "id": "rm -rf", "on": False}])
