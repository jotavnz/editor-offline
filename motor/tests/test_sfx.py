import json
import shutil
import unittest
from pathlib import Path

from tests import support as S
from bmedit import highlights, library, proc, render, sfx, styles, voice

REPO = Path(__file__).resolve().parents[2]
BASE_PACK = REPO / "styles" / "base-barketing"
GABRIEL = REPO / "styles" / "oficina-fcb" / "gabriel-cache"
LIB_OK = (library.storage_dir() / "sounds").is_dir()


def W(i, word, t):
    return {"word": word, "start": t, "end": t + 0.3}


class Highlights(unittest.TestCase):
    CFG = {"enabled": True, "keywords": ["gratis"], "numbers": True, "brands": True, "max_per_sentence": 1, "color": "#FFE600"}

    def test_numbers_brands_keywords(self):
        ws = [W(0, "tengo", 0), W(1, "300", 0.5), W(2, "clientes", 1.0), W(3, "en", 1.5), W(4, "Instagram.", 2.0),
              W(5, "es", 4.0), W(6, "gratis", 4.4)]
        h = highlights.find_highlights(ws, self.CFG, ["Instagram"])
        self.assertEqual([x["word"] for x in h], ["300", "gratis"])      # one per sentence, number first
        self.assertEqual([x["kind"] for x in h], ["number", "keyword"])

    def test_spanish_number_words_and_disabled(self):
        ws = [W(0, "cinco", 0), W(1, "razones", 0.5)]
        self.assertEqual(len(highlights.find_highlights(ws, self.CFG)), 1)
        self.assertEqual(highlights.find_highlights(ws, {**self.CFG, "enabled": False}), [])
        self.assertEqual(highlights.find_highlights(ws, {}), [])


class Rules(unittest.TestCase):
    def test_gabriel_a_and_e_place_nothing(self):
        st = styles.load_pack(GABRIEL)
        for fmt in ("A", "E"):
            p = sfx.plan_sfx(st.data["sfx_rules"][fmt], pack_dir=st.dir, style_id=st.id, keep=[(0, 5), (6, 9)], out_dur=8,
                             hook_visible=True, highlights=[{"start": 1, "end": 1.3, "word": "5", "kind": "number"}])
            self.assertEqual(p["placements"], [])

    def test_hook_number_keyword_rules_have_reasons(self):
        rules = [{"on": "hook", "sound": "pop", "gain_db": -12}, {"on": "number", "sound": "ping"},
                 {"on": "keyword", "sound": "click-soft"}]
        hls = [{"start": 2.0, "end": 2.3, "word": "300", "kind": "number"}, {"start": 5.0, "end": 5.3, "word": "gratis", "kind": "keyword"}]
        p = sfx.plan_sfx(rules, pack_dir=BASE_PACK, style_id="base-barketing", keep=[(0, 10)], out_dur=10, hook_visible=True,
                         highlights=hls)
        self.assertEqual([x["on"] for x in p["placements"]], ["hook", "number", "keyword"])
        self.assertEqual([x["t"] for x in p["placements"]], [0.1, 2.0, 5.0])
        self.assertTrue(all(x["reason"] and x["sound"] for x in p["placements"]))
        self.assertTrue(all(x["source"].startswith("pack:") for x in p["placements"]))

    def test_no_hook_sfx_if_hook_not_visible(self):
        p = sfx.plan_sfx([{"on": "hook", "sound": "pop"}], pack_dir=BASE_PACK, style_id="x", keep=[(0, 5)], out_dur=5,
                         hook_visible=False, highlights=[])
        self.assertEqual(p["placements"], [])

    def test_legacy_periodic_form_gabriel_f(self):
        st = styles.load_pack(GABRIEL)
        legacy = {"first": 1.4, "every": 1.3, "sound": "click-soft", "gain_db": -6}
        shutil.rmtree(S.tmpdir("pack-f"), ignore_errors=True)
        d = S.tmpdir("pack-f")
        shutil.copytree(BASE_PACK, d / "p")
        p = sfx.plan_sfx(legacy, pack_dir=d / "p", style_id="x", keep=[(0, 6)], out_dur=6, hook_visible=True, highlights=[])
        self.assertEqual([x["t"] for x in p["placements"]], [1.4, 2.7, 4.0, 5.3])
        self.assertTrue(all(x["gain_db"] == -6 for x in p["placements"]))

    def test_min_gap_and_density(self):
        rules = [{"on": "number", "sound": "ping"}]
        hls = [{"start": t, "end": t + 0.2, "word": "1", "kind": "number"} for t in (1.0, 1.2, 1.4, 9.0)]
        p = sfx.plan_sfx(rules, pack_dir=BASE_PACK, style_id="x", keep=[(0, 12)], out_dur=12, hook_visible=False, highlights=hls)
        self.assertEqual([x["t"] for x in p["placements"]], [1.0, 9.0])
        self.assertEqual(len(p["skipped"]), 2)

    def test_cut_rule_puts_sound_on_joints_only(self):
        rules = [{"on": "cut", "sound": "whoosh-short"}]
        p = sfx.plan_sfx(rules, pack_dir=BASE_PACK, style_id="x", keep=[(0, 2), (5, 8), (9, 12)], out_dur=8, hook_visible=False,
                         highlights=[])
        self.assertEqual([x["t"] for x in p["placements"]], [2.0, 5.0])

    @unittest.skipUnless(LIB_OK, "biblioteca compartida no instalada")
    def test_library_category_is_deterministic_and_licensed(self):
        rules = [{"on": "cut", "category": "whoosh"}]
        a = sfx.plan_sfx(rules, pack_dir=BASE_PACK, style_id="s", keep=[(0, 2), (3, 5)], out_dur=4, hook_visible=False, highlights=[])
        b = sfx.plan_sfx(rules, pack_dir=BASE_PACK, style_id="s", keep=[(0, 2), (3, 5)], out_dur=4, hook_visible=False, highlights=[])
        self.assertEqual(a["placements"][0]["sound"], b["placements"][0]["sound"])
        item = library.sounds().get(a["placements"][0]["sound"])
        self.assertIn(item["license_status"], ("verified", "declared"))

    def test_p6_unknown_license_and_bad_hash_never_used(self):
        d = S.tmpdir("lib-p6")
        (d / "sounds").mkdir()
        (d / "sounds" / "a.wav").write_bytes(b"RIFFxxxx")
        (d / "sounds" / "b.wav").write_bytes(b"RIFFyyyy")
        cat = {"items": [
            {"id": "t/unknown", "file": "sounds/a.wav", "category": "pop", "license_status": "unknown", "sha256": "0" * 64},
            {"id": "t/badhash", "file": "sounds/b.wav", "category": "pop", "license_status": "verified", "sha256": "1" * 64}]}
        (d / "sounds.json").write_text(json.dumps(cat), encoding="utf-8")
        c = library.Catalog(d / "sounds.json", storage=d)
        self.assertIsNone(c.get("t/unknown"))
        self.assertIsNone(c.file_for(c.get("t/badhash")))
        p = sfx.plan_sfx([{"on": "hook", "category": "pop"}], pack_dir=BASE_PACK, style_id="x", keep=[(0, 5)], out_dur=5,
                         hook_visible=True, highlights=[], catalog=c)
        self.assertEqual(p["placements"], [])
        self.assertEqual(len(p["skipped"]), 1)

    def test_style_schema_accepts_rule_list(self):
        st = styles.load_pack(BASE_PACK)
        self.assertIsInstance(st.data["sfx_rules"]["hablado"], list)


class Mix(unittest.TestCase):
    """The effect is mixed under the voice (ducked) and the loudness target still holds."""

    @classmethod
    def setUpClass(cls):
        cls.d = S.tmpdir("sfx-mix")
        cls.clip = S.make_clip(cls.d / "c.mp4", seconds=6)             # voice 300 Hz on 0-2 s and 3-5 s
        r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [("lavfi", "sine=frequency=1000:duration=1:sample_rate=48000")],
                            ["-ac", "2", str(cls.d / "beep.wav")])
        assert r.returncode == 0, r.stderr
        cls.keep = [(0.0, 6.0)]

    def _render(self, name, sfx_list):
        work = self.d / name
        work.mkdir()
        fx = {"sfx": sfx_list} if sfx_list else {}
        info = render.render_draft(self.clip, work, self.keep, [1.0], 360, 640, 30, True, -14.0, -1.0, fx=fx)
        x, sr = voice.load_wav(self._to_wav(work / "draft.mp4", work / "o.wav"))
        return info, x, sr

    def _to_wav(self, mp4, wav):
        r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [mp4], ["-vn", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(wav)])
        assert r.returncode == 0, r.stderr
        return wav

    @staticmethod
    def _tone_power(x, sr, t0, t1, f0=1000.0):
        import numpy as np
        seg = x[int(t0 * sr):int(t1 * sr)]
        n = np.arange(len(seg))
        c = np.exp(-2j * np.pi * f0 * n / sr)
        return float(np.abs((seg * np.hanning(len(seg)) * c).sum()) ** 2) + 1e-18

    def test_sfx_ducked_under_voice_and_loudness_holds(self):
        import math
        beep = str(self.d / "beep.wav")
        both = [{"t": 0.5, "file": beep, "gain_db": 0.0, "max_len": 1.0, "sound": "beep", "on": "number", "reason": "t"},
                {"t": 2.1, "file": beep, "gain_db": 0.0, "max_len": 0.8, "sound": "beep", "on": "number", "reason": "t"}]
        info, x, sr = self._render("with", both)
        self.assertEqual(info["sfx_mixed"], 2)
        self.assertIn("sidechaincompress", info["graph_filters"])
        self.assertLessEqual(set(info["graph_filters"]), render.ALLOWED_FILTERS)
        over_voice = self._tone_power(x, sr, 0.55, 1.45)      # 1 kHz while the 300 Hz voice is speaking
        in_pause = self._tone_power(x, sr, 2.15, 2.85)        # 1 kHz in the pause (0.7 s window vs 0.9 s)
        over_voice_db = 10 * math.log10(over_voice / 0.9 ** 2)
        in_pause_db = 10 * math.log10(in_pause / 0.7 ** 2)
        self.assertLess(over_voice_db, in_pause_db - 6.0, (over_voice_db, in_pause_db))   # ducked by at least 6 dB
        m = __import__("bmedit.review", fromlist=["x"]).measure_output(self.d / "with" / "draft.mp4")
        self.assertAlmostEqual(m["lufs"], -14.0, delta=0.5)
        self.assertLessEqual(m["true_peak"], -1.0 + 0.05)

    def test_no_sfx_means_no_sidechain(self):
        info, _x, _sr = self._render("without", [])
        self.assertNotIn("sidechaincompress", info["graph_filters"])
        self.assertEqual(info["sfx_mixed"], 0)


if __name__ == "__main__":
    unittest.main()
