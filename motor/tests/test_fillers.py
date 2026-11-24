"""Fillers, stutters and repeated takes over synthetic transcripts with known answers."""
import unittest

from bmedit import cuts, fillers


def mk(spec):
    """spec: list of tokens; a float is a pause (seconds) before the next word. Words last 0.3 s, 0.05 s apart."""
    words, t = [], 0.0
    for tok in spec:
        if isinstance(tok, float):
            t += tok
            continue
        words.append({"word": tok, "start": round(t, 3), "end": round(t + 0.3, 3)})
        t += 0.35
    return words


def found(words, kind=None, action="cut", extra=()):
    return [d for d in fillers.analyze(words, extra) if (kind is None or d["kind"] == kind) and d["action"] == action]


def texts(words, decisions):
    return [" ".join(w["word"] for w in words if d["start"] - 1e-6 <= w["start"] and w["end"] <= d["end"] + 1e-6) for d in decisions]


class Fillers(unittest.TestCase):
    def test_hesitation_sounds_are_always_cut(self):
        w = mk(["Hoy", "eh,", "vamos", "mmm", "a", "hablar", "ehh"])
        self.assertEqual(texts(w, found(w, "filler")), ["eh,", "mmm", "ehh"])
        for d in found(w, "filler"):
            self.assertGreaterEqual(d["confidence"], 0.9)
            self.assertIn("muletilla", d["why"])

    def test_este_as_determiner_is_kept(self):
        for spec in (["Este", "producto", "es", "bueno"], ["Me", "gusta", "este", "perfume", "mucho"],
                     ["Compre", "este", "perfume"]):
            self.assertEqual(fillers.analyze(mk(spec)), [], spec)

    def test_este_hesitation_with_pause_is_cut(self):
        w = mk(["Entonces", "fui", "y", "este", 0.4, "compre", "el", "frasco"])
        self.assertEqual(texts(w, found(w, "filler")), ["este"])

    def test_este_followed_by_eh_cut_as_one_span(self):
        w = mk(["Pues", "este", "eh", "vamos", "a", "ver"])
        d = found(w, "filler")
        self.assertEqual(len(d), 1)
        self.assertEqual(texts(w, d), ["este eh"])

    def test_o_sea_needs_context(self):
        sure = mk(["Es", "caro,", "o", "sea,", "no", "alcanza"])
        self.assertEqual(texts(sure, found(sure, "filler")), ["o sea,"])
        weak = mk(["Es", "caro", "o", "sea", "que", "no", "alcanza"])
        self.assertEqual(found(weak, "filler", "cut") + found(weak, "filler", "propose"), [])
        # one side of context only: proposal, not an applied cut
        half = mk(["Es", "caro", "o", "sea,", "no", "alcanza"])
        self.assertEqual(found(half, "filler", "cut"), [])
        self.assertEqual(len(found(half, "filler", "propose")), 1)

    def test_bueno_adjective_vs_filler(self):
        self.assertEqual(fillers.analyze(mk(["Este", "perfume", "es", "muy", "bueno", "para", "la", "playa"])), [])
        self.assertEqual(fillers.analyze(mk(["Huele", "bueno,", "dura", "mucho"])), [])
        fil = mk(["Bueno,", "vamos", "a", "empezar"])
        self.assertEqual(texts(fil, found(fil, "filler")), ["Bueno,"])

    def test_bueno_pues_pair(self):
        w = mk(["Bueno", "pues,", "vamos", "a", "empezar"])
        self.assertEqual(texts(w, found(w, "filler")), ["Bueno pues,"])

    def test_tipo_noun_vs_filler(self):
        self.assertEqual(fillers.analyze(mk(["Es", "un", "tipo", "de", "perfume", "fresco"])), [])
        self.assertEqual(fillers.analyze(mk(["Cual", "tipo", "de", "piel", "tienes"])), [])
        fil = mk(["Es", "como,", "tipo,", "muy", "fresco"])
        self.assertEqual(len(found(fil, "filler", "propose")), 1)

    def test_digamos_is_a_proposal(self):
        w = mk(["Es", "digamos,", "muy", "fuerte"])
        self.assertEqual(len(found(w, "filler", "propose")), 1)
        self.assertEqual(found(w, "filler", "cut"), [])

    def test_tag_question_no(self):
        tag = mk(["Es", "un", "perfume", "caro,", "no?", "Pero", "vale", "la", "pena"])
        self.assertEqual(len(found(tag, "filler", "propose")), 1)
        self.assertEqual(fillers.analyze(mk(["¿No?", "Dime", "la", "verdad"])), [])
        self.assertEqual(fillers.analyze(mk(["No", "quiero", "ese", "perfume"])), [])

    def test_style_list_extra_fillers(self):
        w = mk(["Hoy", "vaina", "vamos", "a", "ver"])
        self.assertEqual(found(w, "filler"), [])
        self.assertEqual(texts(w, found(w, "filler", extra=["vaina"])), ["vaina"])
        # contextual words in a style list never override the context rules
        self.assertEqual(fillers.analyze(mk(["Este", "producto", "sirve"]), ["este"]), [])

    def test_absurd_span_is_not_cut(self):
        w = [{"word": "eh", "start": 0.0, "end": 4.0}, {"word": "hola", "start": 4.1, "end": 4.5}]
        self.assertEqual(fillers.analyze(w), [])

    def test_hostile_text_is_bounded_and_inert(self):
        for d in fillers.analyze(mk(["x", "eh" + "h" * 500, "y"])):
            self.assertLessEqual(len(d["why"]), 190)
        self.assertEqual(fillers.analyze(mk(["a", "{" + chr(92) + "an9}", "b"])), [])


class RepeatedTakes(unittest.TestCase):
    def test_aborted_take_is_removed_last_complete_kept(self):
        w = mk(["Hoy", "vamos", "a", 0.8, "Hoy", "vamos", "a", "hablar", "de", "perfumes"])
        d = found(w, "retake")
        self.assertEqual(texts(w, d), ["Hoy vamos a"])
        self.assertGreaterEqual(d[0]["confidence"], 0.85)
        self.assertIn("retake", d[0]["why"])

    def test_same_phrase_twice_removes_first(self):
        w = mk(["Este", "perfume", "dura", "todo", "el", "dia", 0.7, "Este", "perfume", "dura", "todo", "el", "dia"])
        d = found(w, "retake")
        self.assertEqual(len(d), 1)
        self.assertAlmostEqual(d[0]["start"], 0.0)
        self.assertAlmostEqual(d[0]["end"], w[5]["end"])

    def test_chain_of_restarts_keeps_only_the_last(self):
        w = mk(["Voy", "a", "contar", 0.6, "Voy", "a", "contar", "algo", 0.6, "Voy", "a", "contar", "algo", "bueno"])
        d = found(w, "retake")
        self.assertEqual(len(d), 2)
        self.assertLess(d[1]["end"], w[8]["start"])

    def test_filler_between_takes_does_not_hide_the_retake(self):
        w = mk(["Hoy", "vamos", "a", "eh", "hoy", "vamos", "a", "hablar", "de", "marcas"])
        self.assertEqual(len(found(w, "retake")), 1)
        self.assertEqual(texts(w, found(w, "filler")), ["eh"])

    def test_two_word_prefix_is_only_a_proposal(self):
        w = mk(["Mira", "esto", 0.8, "Mira", "esto", "que", "bonito"])
        self.assertEqual(found(w, "retake", "cut"), [])
        self.assertEqual(len(found(w, "retake", "propose")), 1)

    def test_similar_starts_far_apart_are_not_cut(self):
        w = mk(["Primero", "vamos", "a", "ver", "el", "precio", 5.0, "Primero", "vamos", "a", "ver", "la", "marca"])
        self.assertEqual(found(w, "retake", "cut"), [])

    def test_parallel_structure_after_full_sentence_is_proposal(self):
        w = mk(["Primero", "vamos", "a", "ver", "el", "precio.", 0.8, "Primero", "vamos", "a", "ver", "la", "marca"])
        self.assertEqual(found(w, "retake", "cut"), [])
        self.assertEqual(len(found(w, "retake", "propose")), 1)

    def test_unrelated_sentences_untouched(self):
        self.assertEqual(fillers.analyze(mk(["Hola", "amigos", "bienvenidos", 0.8, "Hoy", "hablamos", "de", "videos"])), [])

    def test_stutter(self):
        w = mk(["Es", "el", "el", "mejor", "perfume"])
        d = found(w, "stutter")
        self.assertEqual(texts(w, d), ["el"])
        self.assertAlmostEqual(d[0]["start"], w[1]["start"])
        self.assertEqual(found(mk(["Es", "muy", "muy", "bueno", "y", "no", "no", "quiero", "otro"]), "stutter"), [])

    def test_spoken_restart_marker(self):
        w = mk(["Hoy", "vamos", "a", "hab", "corte", "corte", 0.8, "Hoy", "vamos", "a", "hablar"])
        self.assertEqual(texts(w, found(w, "trigger")), ["Hoy vamos a hab corte corte"])


class PlanCutsIntegration(unittest.TestCase):
    CFG = {"noise_db": -32, "min_silence": 0.28, "pad": 0.06, "min_seg": 0.4, "max_hold": 50.0}

    def test_applied_cut_vs_proposal_and_confidence(self):
        w = mk(["Hola", "eh", "mira", "es", "caro,", "o", "sea,", "no", "alcanza"])
        plan = cuts.plan_cuts(w[-1]["end"] + 0.2, [], w, [], self.CFG, [])
        reasons = [c["reason"] for c in plan["cuts"]]
        self.assertTrue(any(r.startswith("filler") and "eh" in r for r in reasons), reasons)
        self.assertTrue(all("confidence" in c for c in plan["cuts"]))
        half = mk(["Hola", "amigos", "es", "caro", "o", "sea,", "no", "alcanza", "para", "nada"])
        plan2 = cuts.plan_cuts(half[-1]["end"] + 0.2, [], half, [], self.CFG, [])
        self.assertEqual(len(plan2["proposals"]), 1)
        self.assertLess(plan2["proposals"][0]["confidence"], fillers.APPLY_THRESHOLD)
        self.assertFalse(any("o sea" in c["reason"] for c in plan2["cuts"]))
        kept = [x["word"] for x in half if any(s <= x["start"] and x["end"] <= e + 1e-6 for s, e in plan2["keep"])]
        self.assertIn("sea,", kept)

    def test_no_cut_splits_a_word(self):
        w = mk(["Hoy", "vamos", "a", 0.8, "Hoy", "vamos", "a", "hablar", "de", "eh", "perfumes"])
        plan = cuts.plan_cuts(w[-1]["end"] + 0.2, [], w, [], self.CFG, [])
        for s, e in plan["keep"]:
            for x in w:
                self.assertFalse(x["start"] + 0.01 < s < x["end"] - 0.01)
                self.assertFalse(x["start"] + 0.01 < e < x["end"] - 0.01)

    def test_cue_level_fallback_without_words(self):
        cues = [{"start": 0, "end": 1, "text": "Hoy vamos a hablar de perfumes"}, {"start": 1.2, "end": 1.6, "text": "Eh..."}]
        plan = cuts.plan_cuts(5.0, [], [], cues, self.CFG, ["eh"])
        self.assertTrue(any("filler" in c["reason"] for c in plan["cuts"]))


if __name__ == "__main__":
    unittest.main()
