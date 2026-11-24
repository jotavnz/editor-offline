import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support as S
from bmedit import ass, cuts, proc, render, timeline

AGENCY = Path(__file__).resolve().parents[4] / "Agenc.IA - v1" / ".claude" / "skills" / "cache-gabriel-edit-style" / "scripts"
BS = chr(92)


def W(word, s, e):
    return {"word": word, "start": s, "end": e}


class CutLogic(unittest.TestCase):
    CFG = {"noise_db": -32, "min_silence": 0.28, "pad": 0.06, "min_seg": 0.4, "max_hold": 5.0}

    def test_speech_segments_pure(self):
        segs = cuts.speech_segments([(1.0, 1.5), (3.0, 3.4)], 5.0, 0.06, 0.4)
        self.assertEqual(len(segs), 3)
        self.assertAlmostEqual(segs[0][1], 1.06)

    def test_fillers_and_retakes_spanish(self):
        cues = [{"start": 0, "end": 1, "text": "Hoy vamos a hablar de perfumes"},
                {"start": 1.2, "end": 1.6, "text": "Eh..."},
                {"start": 1.8, "end": 3, "text": "Hoy vamos a hablar de marcas"},
                {"start": 3.2, "end": 4, "text": "o sea"},
                {"start": 4.2, "end": 5, "text": "Y listo"}]
        kinds = [(c["kind"], c["start"]) for c in cuts.removal_candidates(cues, ["eh", "o sea"])]
        self.assertIn(("filler", 1.2), kinds)
        self.assertIn(("filler", 3.2), kinds)
        self.assertIn(("retake", 0), kinds)  # earlier take removed, last complete take kept

    def test_este_inside_a_sentence_is_not_a_filler(self):
        cues = [{"start": 0, "end": 2, "text": "Este perfume huele bien"}]
        self.assertEqual(cuts.removal_candidates(cues, ["este"]), [])

    def test_no_cut_splits_a_word(self):
        words = [W("uno", 0.0, 0.5), W("dos", 0.55, 1.2), W("tres", 1.25, 2.0)]
        segs = cuts.snap_to_word_gaps([(0.3, 1.0), (1.5, 2.0)], words, [])
        for s, e in segs:
            for w in words:
                self.assertFalse(w["start"] + 0.005 < s < w["end"] - 0.005)
                self.assertFalse(w["start"] + 0.005 < e < w["end"] - 0.005)

    def test_split_long_falls_in_gaps(self):
        words = [W(f"p{i}", i * 0.5, i * 0.5 + 0.4) for i in range(40)]
        for s, e in cuts.split_long([(0.0, 20.0)], words, 5.0):
            for w in words:
                self.assertFalse(w["start"] + 0.005 < e < w["end"] - 0.005)

    def test_plan_cuts_total_and_reasons(self):
        words = [W("hola", 0.1, 0.5), W("amigos", 0.6, 1.0), W("adios", 3.1, 3.5)]
        plan = cuts.plan_cuts(5.0, [(1.2, 3.0)], words, [], self.CFG, [])
        self.assertEqual(len(plan["keep"]), 2)
        self.assertTrue(plan["cuts"][0]["reason"].startswith("silence"))
        self.assertAlmostEqual(cuts.total(plan["keep"]) + sum(c["end"] - c["start"] for c in plan["cuts"]), 5.0, places=1)

    def test_no_cuts_format_keeps_everything(self):
        self.assertEqual(cuts.plan_cuts(7.0, [], [], [], self.CFG, [], enable=False)["keep"], [(0.0, 7.0)])

    def test_timeline_remap(self):
        keep = [(1.0, 2.0), (4.0, 5.0)]
        self.assertAlmostEqual(timeline.to_output(4.5, keep), 1.5)
        self.assertIsNone(timeline.to_output(3.0, keep))
        out = timeline.remap_words([W("a", 1.1, 1.4), W("b", 2.5, 2.8), W("c", 4.1, 4.4)], keep)
        self.assertEqual([w["word"] for w in out], ["a", "c"])
        self.assertAlmostEqual(out[1]["start"], 1.1)


class SilenceDetectionAndParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clip = S.make_clip(S.tmpdir("cuts1") / "c.mp4", seconds=12)

    def test_detects_known_silences(self):
        sil = cuts.detect_silences(self.clip, -32, 0.28, 12.0)
        self.assertEqual(len(sil), 4)  # gaps at 2-3, 5-6, 8-9, 11-12
        self.assertAlmostEqual(sil[0][0], 2.0, delta=0.1)
        self.assertAlmostEqual(sil[0][1], 3.0, delta=0.1)

    def test_parity_with_jumpcut(self):
        jc = AGENCY / "jumpcut.py"
        if not jc.is_file():
            self.skipTest("scripts originales no disponibles")
        spec = importlib.util.spec_from_file_location("jumpcut_orig", jc)
        mod = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(AGENCY))
        try:
            spec.loader.exec_module(mod)
            orig = mod.speech_segments(str(self.clip), -32, 0.28, 12.0, 0.06, 0.4)
        except Exception as e:  # original needs ffmpeg on PATH
            self.skipTest(f"jumpcut original no ejecutable aqui: {e}")
        finally:
            sys.path.pop(0)
        mine = cuts.speech_segments(cuts.detect_silences(self.clip, -32, 0.28, 12.0), 12.0, 0.06, 0.4)
        self.assertEqual(len(orig), len(mine))
        for a, b in zip(orig, mine):
            self.assertAlmostEqual(a[0], b[0], places=3)
            self.assertAlmostEqual(a[1], b[1], places=3)


class AssTests(unittest.TestCase):
    STYLE = json.loads((Path(__file__).resolve().parents[2] / "styles" / "oficina-fcb" / "gabriel-cache" / "style.json").read_text(encoding="utf-8"))

    def test_escape_neutralises_override_tags_and_newlines(self):
        evil = "{" + BS + "an9}hola" + BS + "Nlinea\nDialogue: 0,0:00:00.00,9:00:00.00,Sub,,0,0,0,,x"
        out = ass.ass_escape(evil)
        self.assertNotIn("{", out)
        self.assertNotIn("}", out)
        self.assertNotIn(BS, out)
        self.assertNotIn("\n", out)
        self.assertLessEqual(len(ass.ass_escape("a" * 999)), 200)

    def test_hostile_words_and_hook_do_not_add_events(self):
        words = [W("{" + BS + "an9}hola", 0, 0.5), W("x" + BS + "Ny", 0.5, 1.0), W("line\nbreak", 1.0, 1.5)]
        text = ass.build_ass(720, 1280, words, self.STYLE, self.STYLE["formats"]["A"] | {"hook_text": self.STYLE["formats"]["E"]["hook_text"]},
                             keep_case=self.STYLE["keep_case"], hook_lines=["{" + BS + "pos(0,0)}PWN", "dos"], total_duration=5)
        events = [l for l in text.splitlines() if l.startswith("Dialogue:")]
        self.assertEqual(len(events), len(ass.group_words(words, 3, {}, True)) + 1)
        for l in events:
            body = l.split(",,", 1)[1] if ",,0,0,0," not in l else l.split(",0,0,0,,", 1)[1]
            self.assertEqual(body.count("{"), 1, msg=l)  # only our own override block
        self.assertNotIn("pos(0,0)", text.replace("(0,0)", ""))

    def test_timestamp_format(self):
        self.assertEqual(ass.ts(59.996), "0:01:00.00")
        self.assertEqual(ass.ts(3725.5), "1:02:05.50")

    def test_hook_upper_and_duration(self):
        t = ass.build_ass(720, 1280, [], self.STYLE, self.STYLE["formats"]["E"] | {"subtitles": False}, hook_lines=["pov: playa", "todo el dia"], total_duration=10)
        self.assertIn("POV: PLAYA" + BS + "NTODO EL DIA", t)
        self.assertIn("0:00:10.00", t)

    def test_parity_with_subtitulos_ass(self):
        orig = AGENCY / "subtitulos_ass.py"
        if not orig.is_file():
            self.skipTest("scripts originales no disponibles")
        words = [W("Muchachos", 0.0, 0.42), W("hoy", 0.5, 0.8), W("les", 0.9, 1.1), W("traigo", 1.2, 1.7), W("Rasasi", 1.8, 2.4),
                 W("Hawas.", 2.5, 3.0), W("Es", 4.5, 4.7), W("bueno?", 4.8, 5.3), W("Dior", 5.4, 5.9)]
        d = S.tmpdir("assparity")
        (d / "w.json").write_text(json.dumps(words), encoding="utf-8")
        r = subprocess.run([sys.executable, str(orig), str(d / "w.json"), str(d / "o.ass"), "--width", "720", "--height", "1280", "--y", "0.72"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        theirs = [l.replace(",Gabriel,,", ",Sub,,") for l in (d / "o.ass").read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue")]
        mine = ass.build_ass(720, 1280, words, self.STYLE, self.STYLE["formats"]["A"], keep_case=self.STYLE["keep_case"])
        mine = [l for l in mine.splitlines() if l.startswith("Dialogue")]
        self.assertEqual(mine, theirs)


class GraphSecurity(unittest.TestCase):
    def test_graph_uses_only_allowed_filters_and_snapshot(self):
        g = render.full_graph([(0.0, 1.0), (2.0, 3.5)], [1.0, 1.2], 360, 640, 30, True, None, -14.0, -1.0, True)
        self.assertLessEqual(set(render.graph_filters(g)), render.ALLOWED_FILTERS)
        self.assertIn("ass=filename=subs.ass:fontsdir=fonts", g)
        self.assertIn("crop=iw/1.2:ih/1.2:(iw-iw/1.2)/2:(ih-ih/1.2)*0.3", g)
        self.assertNotIn(BS, g)
        self.assertNotIn("movie", g)

    def test_fnum_rejects_non_finite(self):
        with self.assertRaises(ValueError):
            render.fnum(float("nan"))
        with self.assertRaises(ValueError):
            render.fnum(float("inf"))

    def test_parse_loudnorm(self):
        txt = 'x {\n"input_i" : "-20.1",\n"input_tp" : "-3.0",\n"input_lra" : "2.0",\n"input_thresh" : "-30.0",\n"target_offset" : "0.5"\n}'
        self.assertAlmostEqual(render.parse_loudnorm_json(txt)["input_i"], -20.1)
        self.assertIsNone(render.parse_loudnorm_json(txt.replace("-20.1", "-inf")))


if __name__ == "__main__":
    unittest.main()
