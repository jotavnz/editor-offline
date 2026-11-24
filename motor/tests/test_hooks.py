"""Spanish hook scorer and candidates from the transcript, plus the `auto` integration."""
import datetime
import unittest

from tests import support as S
from bmedit import auto, hooks, project

TODAY = datetime.date(2026, 11, 24)
BS = chr(92)


def sentence_words(sentences, gap=1.0):
    """Words of several sentences, 0.3 s each, a pause `gap` between sentences."""
    words, t = [], 0.0
    for s in sentences:
        for tok in s.split():
            words.append({"word": tok, "start": round(t, 3), "end": round(t + 0.3, 3)})
            t += 0.35
        t += gap
    return words


class Scorer(unittest.TestCase):
    def sc(self, text):
        return hooks.score_hook(text)["score"]

    def test_ranking_good_over_weak(self):
        strong = "¿Sabías que pierdes 3 horas al día por este error?"
        pov = "POV: te regalan un perfume que no querías"
        weak = "Los perfumes son una cosa que a mucha gente le gusta"
        greeting = "Hola amigos, hoy les voy a hablar de perfumes"
        filler = "Y bueno pues eso es todo"
        order = sorted([strong, pov, weak, greeting, filler], key=self.sc, reverse=True)
        self.assertEqual(order[:2], [strong, pov])
        self.assertLess(self.sc(greeting), self.sc(weak))
        self.assertGreater(self.sc(strong) - self.sc(weak), 40)

    def test_kinds_detected(self):
        k = lambda t: hooks.score_hook(t)["kinds"]
        self.assertIn("pregunta", k("¿Cuanto cuesta un perfume bueno?"))
        self.assertIn("numero", k("Gaste 20 dolares en este frasco"))
        self.assertIn("numero", k("Pague veinte dolares por este frasco"))
        self.assertIn("contraste", k("Es barato pero huele a caro"))
        self.assertIn("POV", k("POV: llegas tarde a la fiesta"))
        self.assertIn("habla al espectador", k("Tu perfume te esta delatando"))
        self.assertIn("curiosidad", k("Lo que nadie te dice de los perfumes arabes"))

    def test_dealbreakers_flagged(self):
        r = hooks.score_hook("Hola amigos, en este video les voy a mostrar un perfume")
        self.assertEqual(len(r["flags"]), 2)
        self.assertLess(r["score"], 30)
        self.assertTrue(hooks.score_hook("Dale like y suscribete ya")["flags"])

    def test_every_score_has_reason_and_bounds(self):
        for t in ["", "a", "x " * 80, "¿?", "POV", "Eh", "100% gratis"]:
            r = hooks.score_hook(t)
            self.assertTrue(0 <= r["score"] <= 100)
            self.assertTrue(r["reason"])


class Candidates(unittest.TestCase):
    SENTS = ["Hola amigos bienvenidos a mi canal.",
             "Los perfumes son una cosa que a mucha gente le gusta.",
             "¿Sabías que pierdes 3 horas al día por este error?",
             "Nadie te dice esto sobre los perfumes árabes.",
             "POV: te regalan un perfume que no querías.",
             "Y bueno eso es todo por hoy."]

    def test_three_ranked_candidates_with_reasons(self):
        c = hooks.hook_candidates(sentence_words(self.SENTS))
        self.assertEqual(len(c), 3)
        self.assertEqual([x["score"] for x in c], sorted([x["score"] for x in c], reverse=True))
        self.assertTrue(c[0]["text"].startswith("¿Sabías que pierdes"))
        for x in c:
            self.assertTrue(x["reason"])
            self.assertTrue(x["lines"])
            self.assertLess(x["start"], x["end"])
        self.assertFalse(any("Hola" in x["text"] for x in c))

    def test_greeting_head_is_dropped_from_a_long_line(self):
        w = sentence_words(["Hola amigos, nadie te dice cuanto cuesta de verdad un perfume arabe original."])
        c = hooks.hook_candidates(w)
        self.assertTrue(c and not c[0]["text"].lower().startswith("hola"))

    def test_question_without_inverted_mark_gets_one(self):
        c = hooks.hook_candidates(sentence_words(["Sabes cuanto pierdes por este error?"]))
        self.assertTrue(c[0]["text"].startswith("¿"))

    def test_choose_hook_skips_flagged_and_low(self):
        c = hooks.hook_candidates(sentence_words(["Hola amigos bienvenidos a mi canal.", "Y bueno eso es todo."]))
        self.assertIsNone(hooks.choose_hook(c))
        self.assertIsNotNone(hooks.choose_hook(hooks.hook_candidates(sentence_words(self.SENTS))))

    def test_removed_spans_are_excluded(self):
        w = sentence_words(self.SENTS)
        best = hooks.hook_candidates(w)[0]
        c = hooks.hook_candidates(w, exclude=[{"start": best["start"] - 0.1, "end": best["end"] + 0.1}])
        self.assertNotEqual(c[0]["text"], best["text"])

    def test_hostile_transcript_text_is_sanitized(self):
        w = sentence_words(["Nadie te dice " + BS + "N{" + BS + "an9}esto " + "x" * 400 + " 3 errores"])
        for x in hooks.hook_candidates(w):
            for bad in (BS, "{", "}"):
                self.assertNotIn(bad, x["text"])
            self.assertLessEqual(len(x["text"]), hooks.MAX_CHARS)
            self.assertTrue(all(len(l) <= 30 for l in x["lines"]) or len(x["lines"]) <= 3)

    def test_empty_and_tiny(self):
        self.assertEqual(hooks.hook_candidates([]), [])
        self.assertEqual(hooks.hook_candidates(sentence_words(["Hola"])), [])


def backend_with(sentences, seconds=14):
    return S.fake_backend_for_bursts(seconds=seconds, period=3.0, on=2.0, sentences=sentences)


GOOD = [("hola", "amigos", "bienvenidos"), ("¿sabias", "que", "pierdes", "3", "horas", "al", "dia?"),
        ("nadie", "te", "dice", "esto", "de", "los", "perfumes"), ("y", "eso", "es", "todo", "amigos")]


class AutoHook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = S.tmpdir("hook-src")
        cls.clip = S.make_clip(d / "h.mp4", seconds=12)

    def run_auto(self, name, **kw):
        ws = S.make_workspace("agency", name=f"hook-{name}")
        res = auto.run_auto(self.clip, ws, "cliente-demo", name, "hablado", "base-barketing", today=TODAY,
                            backend=backend_with(GOOD, 12), **kw)
        p = project.load(res["project_dir"])
        return p, (p.work / "subs.ass").read_text(encoding="utf-8")

    def test_top_candidate_is_used_when_no_hook_text(self):
        p, ass_text = self.run_auto("auto")
        h = p.data["hook"]
        self.assertEqual(h["source"], "auto")
        self.assertEqual(len(h["candidates"]), 3)
        self.assertIn("sabias", h["text"].lower().replace("í", "i"))
        hook_lines = [l for l in ass_text.splitlines() if l.startswith("Dialogue") and ",Hook," in l]
        self.assertEqual(len(hook_lines), 1)
        self.assertIn(h["candidates"][0]["lines"][0].lower(), hook_lines[0].lower())

    def test_hook_text_overrides_automatic(self):
        p, ass_text = self.run_auto("manual", hook_text="Mi gancho propio")
        self.assertEqual(p.data["hook"]["source"], "manual")
        self.assertIn("Mi gancho propio", ass_text)
        hook_lines = [l for l in ass_text.splitlines() if ",hook," in l.lower()]
        self.assertEqual(len(hook_lines), 1)
        self.assertNotIn("sabias", hook_lines[0].lower())

    def test_proposals_recorded_not_applied(self):
        ws = S.make_workspace("agency", name="hook-prop")
        sents = [("hola", "amigos", "bienvenidos"), ("es", "caro", "o", "sea,", "no", "alcanza", "para", "nada"),
                 ("eh", "mira", "esto", "es", "bueno"), ("listo", "amigos", "gracias")]
        res = auto.run_auto(self.clip, ws, "cliente-demo", "prop", "hablado", "base-barketing", today=TODAY,
                            backend=backend_with(sents, 12))
        p = project.load(res["project_dir"])
        self.assertTrue(any("filler" in c["reason"] and c["confidence"] >= 0.75 for c in p.data["cuts"]))
        self.assertTrue(all(x["status"] == "proposed" and x["confidence"] < 0.75 for x in p.data["proposals"]))
        self.assertTrue(all("confidence" in d and d["status"] in ("applied", "proposed") for d in p.data["decisions"] if d.get("stage") == "cuts"))


if __name__ == "__main__":
    unittest.main()
