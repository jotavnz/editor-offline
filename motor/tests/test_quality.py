"""Level-1 correction: each correction fires only with its injected problem; a clean clip gets none (P7)."""
import copy
import datetime
import json
import math
import unittest
import wave
from pathlib import Path

from tests import support as S
from bmedit import auto, library, media, perf, project, proc, quality, styles, voice

REPO = Path(__file__).resolve().parents[2]
BASE = json.loads((REPO / "styles" / "base-barketing" / "style.json").read_text(encoding="utf-8"))
QCFG = copy.deepcopy(BASE["quality"])
QCFG["stabilize"] = {"enabled": True}
VOZ = REPO / "spike" / "media" / "voz_a.wav"
TODAY = datetime.date(2026, 11, 24)


def applied(items):
    return sorted(i["id"] for i in items if i["applied"])


class VideoCorrections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = S.tmpdir("quality-video")
        cls.m = {}
        cls.info = {}
        for kind in ("clean", "dark", "blue", "noisy", "soft", "shaky"):
            p = S.make_textured(cls.d / f"{kind}.mp4", seconds=6, kind=kind, audio=False)
            cls.info[kind] = media.probe_summary(p)
            cls.m[kind] = quality.measure_video(p, cls.info[kind])

    def plan(self, kind, off=(), qcfg=None):
        return quality.plan_video(self.m[kind], qcfg or QCFG, frozenset(off))

    def test_p7_clean_clip_gets_no_corrections(self):
        items = self.plan("clean")
        self.assertEqual(applied(items), [])
        fx = quality.assemble_video_fx(items)
        self.assertEqual(fx, {"video_pre": None, "video_post": None})

    def test_dark_only_exposure(self):
        items = self.plan("dark")
        self.assertEqual(applied(items), ["exposure"])
        ex = next(i for i in items if i["id"] == "exposure")
        self.assertGreater(ex["params"]["gamma"], 1.0)
        self.assertLessEqual(ex["params"]["gamma"], 2 ** QCFG["exposure"]["max_ev"] + 1e-6)     # gentle: capped by the style

    def test_blue_cast_only_white_balance(self):
        items = self.plan("blue")
        self.assertEqual(applied(items), ["white_balance"])
        wb = next(i for i in items if i["id"] == "white_balance")
        self.assertLess(wb["params"]["gain_b"], 1.0)
        self.assertGreater(wb["params"]["gain_r"], 1.0)

    def test_noise_only_denoise_and_never_sharpen_noise(self):
        items = self.plan("noisy")
        self.assertEqual(applied(items), ["denoise"])

    def test_soft_only_sharpen(self):
        self.assertEqual(applied(self.plan("soft")), ["sharpen"])

    def test_shake_only_stabilize_and_style_can_forbid_it(self):
        self.assertEqual(applied(self.plan("shaky")), ["stabilize"])
        off_style = copy.deepcopy(QCFG)
        off_style["stabilize"] = {"enabled": False}                      # Gabriel: "la mano se deja"
        items = self.plan("shaky", qcfg=off_style)
        self.assertEqual(applied(items), [])
        self.assertFalse(next(i for i in items if i["id"] == "stabilize")["enabled"])

    def test_each_correction_can_be_switched_off_per_clip(self):
        for kind, cid in (("dark", "exposure"), ("blue", "white_balance"), ("noisy", "denoise"), ("soft", "sharpen"),
                          ("shaky", "stabilize")):
            items = self.plan(kind, off=(cid,))
            self.assertEqual(applied(items), [], kind)
            it = next(i for i in items if i["id"] == cid)
            self.assertFalse(it["enabled"])

    def test_style_disables_correction(self):
        q = copy.deepcopy(QCFG)
        q["denoise"] = {"enabled": False}
        self.assertEqual(applied(self.plan("noisy", qcfg=q)), [])

    def test_after_measurements_improve(self):
        for kind, cid, key, better in (("dark", "exposure", "yavg", lambda a, b: a > b),
                                       ("blue", "white_balance", "cast", lambda a, b: a < b),
                                       ("noisy", "denoise", "noise_sigma", lambda a, b: a < b)):
            p = self.d / f"{kind}.mp4"
            items = self.plan(kind)
            fx = quality.assemble_video_fx(items)
            after = quality.measure_after(p, self.info[kind], self.d, fx)
            quality.attach_after(items, self.m[kind], after)
            it = next(i for i in items if i["id"] == cid)
            before = it["before"][key]
            self.assertTrue(better(it["after"][key], before), (kind, before, it["after"]))

    def test_stabilizer_reduces_jitter(self):
        p = self.d / "shaky.mp4"
        res = quality.analyze_and_plan(p, self.d, self.info["shaky"], QCFG)
        self.assertEqual(applied(res["items"]), ["stabilize"])
        after = quality.measure_after(p, self.info["shaky"], self.d, res["fx"])
        self.assertLess(after["jitter_pct"], self.m["shaky"]["jitter_pct"] * 0.7, (after, self.m["shaky"]))

    def test_filters_in_graph_are_allowed(self):
        from bmedit import render
        fx = quality.assemble_video_fx(self.plan("noisy") + self.plan("dark") + self.plan("soft"))
        for chain in (fx["video_pre"], fx["video_post"]):
            if chain:
                self.assertLessEqual(set(render.graph_filters(chain)), render.ALLOWED_FILTERS)


@unittest.skipUnless((library.storage_dir() / "luts").is_dir(), "LUTs de la biblioteca no instalados")
class Lut(unittest.TestCase):
    def test_lut_is_staged_with_fixed_name_and_hash_checked(self):
        d = S.tmpdir("quality-lut")
        p = S.make_textured(d / "c.mp4", audio=False)
        info = media.probe_summary(p)
        item = library.luts().items[0]
        q = copy.deepcopy(QCFG)
        q["lut"] = item["id"] + ".cube"
        res = quality.analyze_and_plan(p, d, info, q)
        self.assertEqual(applied(res["items"]), ["lut"])
        self.assertEqual(list(res["fx"]["stage"]), ["look.cube"])
        self.assertIn("lut3d=file=look.cube", res["fx"]["video_pre"])
        q["lut"] = "no/existe.cube"
        self.assertEqual(applied(quality.analyze_and_plan(p, d, info, q)["items"]), [])


# ------------------------------------------------------------------ audio
def synth_voice(seconds=8, sr=48000, seed=1):
    """Voice stand-in with pauses: modulated 150/300/450 Hz (no sibilance, no hum, no rumble)."""
    import numpy as np
    t = np.arange(int(seconds * sr)) / sr
    env = (np.sin(2 * np.pi * 0.4 * t) > -0.2).astype(np.float32)
    env = np.convolve(env, np.ones(480) / 480, mode="same")
    v = 0.15 * (np.sin(2 * np.pi * 150 * t) + 0.6 * np.sin(2 * np.pi * 300 * t) + 0.3 * np.sin(2 * np.pi * 450 * t)) * env
    return v.astype(np.float32), t


class AudioMeasuring(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.np = np
        self.x, self.t = synth_voice()
        self.rng = np.random.default_rng(3)

    def plan(self, x, **kw):
        m = voice.analyze_audio(x)
        return m, voice.plan_audio(m, BASE["quality"]["audio"], **kw)

    def test_p7_clean_voice_gets_no_audio_corrections(self):
        m, pa = self.plan(self.x, deepfilter_ok=True)
        self.assertEqual(applied(pa["items"]), [])
        self.assertIsNone(pa["audio_pre"])
        self.assertFalse(pa["use_deepfilter"])

    def test_noise_triggers_voice_cleanup(self):
        noisy = self.x + (0.02 * self.rng.standard_normal(len(self.x))).astype(self.np.float32)
        m, pa = self.plan(noisy, deepfilter_ok=True)
        self.assertGreater(m["noise_floor_db"], -50)
        self.assertEqual(applied(pa["items"]), ["voice_denoise"])
        self.assertTrue(pa["use_deepfilter"])
        m2, pb = self.plan(noisy, deepfilter_ok=False)
        self.assertIn("afftdn", pb["audio_pre"])
        self.assertFalse(pb["use_deepfilter"])

    def test_60hz_hum_detected_and_notched(self):
        hum = self.x + (0.003 * self.np.sin(2 * math.pi * 60 * self.t) + 0.0015 * self.np.sin(2 * math.pi * 120 * self.t)).astype(self.np.float32)
        m, pa = self.plan(hum)
        self.assertEqual(m["hum"]["hz"], 60.0)
        self.assertEqual(applied(pa["items"]), ["dehum"])
        self.assertIn("bandreject=f=60", pa["audio_pre"])
        self.assertIn("bandreject=f=120", pa["audio_pre"])

    def test_rumble_gets_highpass(self):
        rumble = self.x + (0.2 * self.np.sin(2 * math.pi * 35 * self.t)).astype(self.np.float32)
        m, pa = self.plan(rumble)
        self.assertIn("highpass", applied(pa["items"]))      # (a constant rumble also raises the pause level)
        self.assertIn("highpass=f=80", pa["audio_pre"])

    def test_sibilance_gets_deesser(self):
        spec = self.np.fft.rfft(self.rng.standard_normal(len(self.x)))
        fr = self.np.fft.rfftfreq(len(self.x), 1 / 48000)
        spec[(fr < 5000) | (fr > 9000)] = 0
        hiss = self.np.fft.irfft(spec, len(self.x))
        sib = self.x + (hiss / hiss.std() * 0.12).astype(self.np.float32)
        m, pa = self.plan(sib)
        self.assertGreater(m["sibilance"], 0.35)
        self.assertIn("deesser", applied(pa["items"]))

    def test_level_matching_between_takes_with_cap(self):
        x, _ = synth_voice(10)
        sr = 48000
        x[3 * sr:6 * sr] *= 0.25            # a take 12 dB quieter
        keep = [(0, 3), (3, 6), (6, 10)]
        levels = voice.take_levels(x, keep)
        gains, spread = voice.level_gains(levels)
        self.assertGreater(spread, 3.0)
        self.assertGreater(gains[1], 5.0)
        self.assertLessEqual(max(abs(g) for g in gains), 6.0)             # cap
        m, pa = self.plan(x, keep=keep, takes=levels)
        self.assertEqual(applied(pa["items"]), ["level_match"])
        self.assertEqual(len(pa["seg_gain_db"]), 3)
        same, _ = voice.level_gains(voice.take_levels(synth_voice(10)[0], keep))
        self.assertTrue(all(g == 0.0 for g in same))

    def test_each_audio_correction_can_be_switched_off(self):
        noisy = self.x + (0.02 * self.rng.standard_normal(len(self.x))).astype(self.np.float32)
        m, pa = self.plan(noisy, off=frozenset({"voice_denoise"}), deepfilter_ok=True)
        self.assertEqual(applied(pa["items"]), [])


@unittest.skipUnless(VOZ.is_file() and proc.deepfilter_path(), "falta voz de prueba o DeepFilterNet fijado")
class DeepFilter(unittest.TestCase):
    def test_deepfilternet_raises_voice_snr(self):
        import numpy as np
        d = S.tmpdir("quality-dfn")
        r = proc.run_ffmpeg(["-y", "-loglevel", "error"], [VOZ], ["-t", "20", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(d / "v.wav")])
        self.assertEqual(r.returncode, 0, r.stderr)
        x, sr = voice.load_wav(d / "v.wav")
        rms = float(np.sqrt((x ** 2).mean()))
        noisy = np.clip(x + 0.4 * rms * np.random.default_rng(5).standard_normal(len(x)).astype(np.float32), -1, 1)
        with wave.open(str(d / "n.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((noisy * 32767).astype("<i2").tobytes())
        before = voice.analyze_audio(noisy)
        out = voice.deepfilter_clean(d / "n.wav", d)
        self.assertIsNotNone(out)
        after = voice.analyze_audio(voice.load_wav(out)[0])
        self.assertGreater(after["snr_db"], before["snr_db"] + 3.0, (before, after))


# ------------------------------------------------------------------ end to end through the engine
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = S.tmpdir("quality-e2e")

    def run_clip(self, name, kind, **kw):
        clip = S.make_textured(self.d / f"{name}.mp4", seconds=12, kind=kind, **kw)
        ws = S.make_workspace("agency", name=f"q-{name}")
        res = auto.run_auto(clip, ws, "cliente-demo", name, "hablado", "base-barketing", today=TODAY, mode="cpu_only",
                            backend=S.fake_backend_for_bursts(), report=False)
        return res, project.load(res["project_dir"])

    def test_p7_clean_clip_untouched_end_to_end(self):
        res, proj = self.run_clip("limpio", "clean")
        self.assertEqual(res["corrections_applied"], [])
        render_info = proj.data["review"]["render"]
        self.assertFalse({"eq", "hqdn3d", "cas", "colorchannelmixer", "vidstabtransform", "lut3d", "highpass", "bandreject",
                          "deesser", "afftdn"} & set(render_info["graph_filters"]))
        c = proj.data["corrections"]["s1"]
        self.assertTrue(all(not i["applied"] for i in c["video"] + c["audio"]))

    def test_dark_and_noisy_clip_corrected_and_recorded_with_before_after(self):
        res, proj = self.run_clip("oscuro", "dark")
        self.assertEqual(res["corrections_applied"], ["Exposicion y contraste"])
        it = next(i for i in proj.data["corrections"]["s1"]["video"] if i["id"] == "exposure")
        self.assertGreater(it["after"]["yavg"], it["before"]["yavg"])
        self.assertIn("eq", proj.data["review"]["render"]["graph_filters"])

    def test_hum_clip_is_dehummed_and_correction_can_be_switched_off(self):
        hum = ("sine=frequency=60:duration=12:sample_rate=48000,volume=0.01",)
        clip = S.make_textured(self.d / "zumbido.mp4", seconds=12, kind="clean", audio_inputs=hum)
        ws = S.make_workspace("agency", name="q-hum")
        res = auto.run_auto(clip, ws, "cliente-demo", "zumbido", "hablado", "base-barketing", today=TODAY, mode="cpu_only",
                            backend=S.fake_backend_for_bursts(), report=False)
        proj = project.load(res["project_dir"])
        aud = proj.data["corrections"]["s1"]["audio"]
        hum_item = next(i for i in aud if i["id"] == "dehum")
        self.assertTrue(hum_item["applied"], aud)
        self.assertLess(hum_item["after"]["ratio_db"], hum_item["before"]["ratio_db"] - 6)
        ws2 = S.make_workspace("agency", name="q-hum2")
        res2 = auto.run_auto(clip, ws2, "cliente-demo", "zumbido", "hablado", "base-barketing", today=TODAY, mode="cpu_only",
                             backend=S.fake_backend_for_bursts(), report=False, off={"dehum"})
        aud2 = project.load(res2["project_dir"]).data["corrections"]["s1"]["audio"]
        self.assertFalse(next(i for i in aud2 if i["id"] == "dehum")["applied"])

    def test_sfx_rules_end_to_end(self):
        # base-barketing: hook pop + number ping + keyword click; the fake backend says no digits, so only the hook sound
        res, proj = self.run_clip("sfx", "clean")
        sfx_d = proj.data["sfx"]
        self.assertEqual(sfx_d["rules"], 3)
        self.assertTrue(all("file" not in p for p in sfx_d["placements"]))
        self.assertTrue(all(p["reason"] for p in sfx_d["placements"]))
        self.assertEqual(proj.data["review"]["render"]["sfx_mixed"], len(sfx_d["placements"]))


if __name__ == "__main__":
    unittest.main()
