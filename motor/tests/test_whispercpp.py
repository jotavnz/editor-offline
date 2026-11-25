"""GPU transcription backend (whisper.cpp Vulkan): token->word grouping, pinned binary/model, command shape,
router wiring and the automatic CPU fallback. The real-binary test is skipped when the pinned build is not installed."""
import datetime
import hashlib
import json
import os
import unittest
import wave
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import auto, perf, project, proc, whispercpp

TODAY = datetime.date(2026, 11, 24)


def tok(text, a, b, p=0.9):
    return {"text": text, "offsets": {"from": a, "to": b}, "p": p}


ENTRIES = [{
    "offsets": {"from": 0, "to": 3200}, "text": " Hola, bienvenidos. ¿Qué tal? En 2025, 3,5 veces",
    "tokens": [tok("[_BEG_]", 0, 0), tok(" Hola", 80, 270), tok(",", 270, 350), tok(" bien", 660, 660), tok("venidos", 690, 1150),
               tok(".", 1150, 1200), tok(" ¿", 1300, 1300), tok("Qu", 1310, 1400), tok("é", 1400, 1500), tok(" tal", 1500, 1700),
               tok("?", 1700, 1750), tok(" En", 1800, 1900), tok(" 20", 1900, 2100), tok("25", 2100, 2300), tok(",", 2300, 2310),
               tok(" 3", 2400, 2500), tok(",", 2500, 2510), tok("5", 2510, 2700), tok(" veces", 2800, 3100), tok("[_TT_160]", 3200, 3200)]}]


class Grouping(unittest.TestCase):
    def test_tokens_merge_into_words_like_faster_whisper(self):
        segs, words = whispercpp.tokens_to_words(ENTRIES)
        self.assertEqual([w["word"] for w in words], ["Hola,", "bienvenidos.", "¿Qué", "tal?", "En", "2025,", "3,5", "veces"])
        self.assertEqual(segs[0]["start"], 0.0)
        self.assertEqual(segs[0]["end"], 3.2)
        w = {x["word"]: x for x in words}
        self.assertEqual((w["Hola,"]["start"], w["Hola,"]["end"]), (0.08, 0.27))       # trailing comma does not move the end
        self.assertEqual((w["bienvenidos."]["start"], w["bienvenidos."]["end"]), (0.66, 1.15))
        self.assertEqual(w["¿Qué"]["start"], 1.31)                                      # leading punctuation takes the next word's time
        self.assertEqual(w["3,5"]["end"], 2.7)

    def test_output_is_what_the_engine_expects(self):
        from bmedit import transcribe
        _, words = whispercpp.tokens_to_words(ENTRIES)
        clean = transcribe.clean_words(words)
        self.assertEqual(len(clean), len(words))
        self.assertTrue(all(set(x) == {"word", "start", "end"} and x["end"] >= x["start"] for x in clean))
        self.assertEqual([x["start"] for x in clean], sorted(x["start"] for x in clean))

    def test_zero_length_words_get_a_bounded_span_and_order_is_kept(self):
        ent = [{"offsets": {"from": 0, "to": 3000}, "text": "", "tokens": [tok(" a", 1000, 1000), tok(" casa", 1100, 1500), tok(" y", 2000, 2000),
                                                                           tok(" luz", 2600, 2900), tok(" ya", 2950, 2950)]}]
        _, w = whispercpp.tokens_to_words(ent)
        self.assertEqual([(x["word"], x["start"], x["end"]) for x in w],
                         [("a", 1.0, 1.1), ("casa", 1.1, 1.5), ("y", 2.0, 2.2), ("luz", 2.6, 2.9), ("ya", 2.95, 3.15)])
        self.assertTrue(all(x["end"] - x["start"] >= whispercpp.MIN_WORD for x in w))

    def test_empty_and_special_only(self):
        self.assertEqual(whispercpp.tokens_to_words([]), ([], []))
        _, w = whispercpp.tokens_to_words([{"offsets": {"from": 0, "to": 10}, "text": "", "tokens": [tok("[_BEG_]", 0, 0), tok("<|nospeech|>", 0, 0)]}])
        self.assertEqual(w, [])


class Pins(unittest.TestCase):
    def setUp(self):
        self.d = S.tmpdir("wcpp-pins")
        (self.d / "bin").mkdir()
        (self.d / "models").mkdir()
        (self.d / "bin" / "whisper-cli.exe").write_bytes(b"exe-bytes")
        (self.d / "bin" / "whisper.dll").write_bytes(b"dll-bytes")
        (self.d / "models" / "m.bin").write_bytes(b"model-bytes")
        sha = lambda b: hashlib.sha256(b).hexdigest()
        self.pins = {"dir": "bin", "exe": "whisper-cli.exe", "files": {"whisper-cli.exe": sha(b"exe-bytes"), "whisper.dll": sha(b"dll-bytes")},
                     "model": {"file": "m.bin", "sha256": sha(b"model-bytes")}}
        self.p = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.d), "BMEDIT_WHISPER_CPP": str(self.d / "bin"),
                                              "BMEDIT_WHISPER_MODEL": str(self.d / "models" / "m.bin")})
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_good_pins_pass_and_no_seal_file_is_written(self):
        loc = whispercpp.locate(self.pins)
        self.assertTrue(os.path.isabs(loc["exe"]) and os.path.isabs(loc["model"]))
        self.assertFalse((self.d / "models" / "m.bin.verified").exists())      # F-5: nothing forgeable on disk

    def test_wrong_exe_dll_or_model_is_refused(self):
        for name in ("bin/whisper-cli.exe", "bin/whisper.dll", "models/m.bin"):
            p = self.d / name
            old = p.read_bytes()
            p.write_bytes(b"tampered")
            with self.assertRaises(whispercpp.WhisperCppError, msg=name):
                whispercpp.locate(self.pins)
            p.write_bytes(old)

    def test_stale_stamp_does_not_trust_a_changed_model(self):
        whispercpp.locate(self.pins)
        (self.d / "models" / "m.bin").write_bytes(b"model-bytez")      # same size, new mtime
        with self.assertRaises(whispercpp.WhisperCppError):
            whispercpp.locate(self.pins)

    def test_extra_dll_or_exe_in_the_folder_is_refused_on_every_call(self):
        whispercpp.locate(self.pins)                                  # clean folder passes (and fills the cache)
        for name in ("version.dll", "Evil.EXE", "x.bat"):
            planted = self.d / "bin" / name
            planted.write_bytes(b"planted")
            with self.assertRaises(whispercpp.WhisperCppError, msg=name):
                whispercpp.locate(self.pins)                          # F-3a: not hidden by the cache
            planted.unlink()
        (self.d / "bin" / "LEEME.txt").write_text("notas", encoding="utf-8")   # harmless files are fine
        whispercpp.locate(self.pins)

    def test_replaced_exe_or_dll_after_the_first_locate_is_detected(self):
        whispercpp.locate(self.pins)
        for name in ("whisper-cli.exe", "whisper.dll"):
            p = self.d / "bin" / name
            old = p.read_bytes()
            p.write_bytes(b"swapped-bytes-after-first-locate")        # F-3b: size and mtime change -> hashed again
            with self.assertRaises(whispercpp.WhisperCppError, msg=name):
                whispercpp.locate(self.pins)
            p.write_bytes(old)
            whispercpp.locate(self.pins)

    def test_a_new_process_always_hashes_again(self):
        # Honest limit (review F-3/F-5, residual risk 5): a same-user attacker who keeps size AND mtime_ns could defeat the
        # in-process cache; a fresh process (cache empty) always hashes, which is what this asserts.
        whispercpp.locate(self.pins)
        whispercpp._OK.clear()
        (self.d / "bin" / "whisper.dll").write_bytes(b"dll-bytez")
        with self.assertRaises(whispercpp.WhisperCppError):
            whispercpp.locate(self.pins)

    def test_missing_pins_or_files(self):
        with self.assertRaises(whispercpp.WhisperCppError):
            whispercpp.locate({})
        (self.d / "bin" / "whisper.dll").unlink()
        with self.assertRaises(whispercpp.WhisperCppError):
            whispercpp.locate(self.pins)

    def test_command_is_an_argument_list_with_prompt_and_no_shell(self):
        prompt = 'Marcas y nombres propios: Barketing, "A&B" $(x).'
        cmd = whispercpp.build_command(r"C:\x\whisper-cli.exe", r"C:\x\m.bin", r"C:\w\a.wav", r"C:\w\out", "es", prompt, 4)
        self.assertTrue(all(isinstance(c, str) for c in cmd))
        self.assertEqual(cmd[cmd.index("--prompt") + 1], prompt)
        self.assertIn("-ojf", cmd)
        self.assertEqual(cmd[cmd.index("-t") + 1], "4")
        self.assertNotIn("--prompt", whispercpp.build_command("e", "m", "w", "o", "es", None))
        with self.assertRaises(whispercpp.WhisperCppError):
            whispercpp.build_command("e", "m", "w", "o", "es; calc", None)

    def test_transcribe_wav_runs_pinned_exe_in_a_scratch_cwd_and_parses_json(self):
        wav = self.d / "a.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\0\0" * 16000 * 2)
        seen = {}

        def fake_run(cmd, timeout=None, cwd=None, binary_stdout=False):
            seen.update(cmd=cmd, cwd=cwd, timeout=timeout)
            Path(cmd[cmd.index("-of") + 1] + ".json").write_text(json.dumps({"transcription": ENTRIES}), encoding="utf-8")
            return mock.Mock(returncode=0, stderr="", stdout="")
        with mock.patch.object(proc, "run", fake_run):
            res = whispercpp.transcribe_wav(wav, "es", "Marcas y nombres propios: Barketing.", pins=self.pins)
        self.assertEqual(seen["cmd"][0], str(self.d / "bin" / "whisper-cli.exe"))
        self.assertEqual(res["duration"], 2.0)
        self.assertEqual(len(res["words"]), 8)
        self.assertTrue(os.path.isabs(seen["cwd"]))
        self.assertFalse(os.path.exists(seen["cwd"]))          # scratch folder is removed

    def test_failures_raise_whispercpp_error(self):
        wav = self.d / "b.wav"
        wav.write_bytes(b"")
        bad = mock.Mock(returncode=3, stderr="boom", stdout="")
        with mock.patch.object(proc, "run", lambda *a, **k: bad):
            with self.assertRaises(whispercpp.WhisperCppError):
                whispercpp.transcribe_wav(wav, "es", None, pins=self.pins)
        ok_but_no_json = mock.Mock(returncode=0, stderr="", stdout="")
        with mock.patch.object(proc, "run", lambda *a, **k: ok_but_no_json):
            with self.assertRaises(whispercpp.WhisperCppError):
                whispercpp.transcribe_wav(wav, "es", None, pins=self.pins)
        with mock.patch.object(proc, "run", mock.Mock(side_effect=TimeoutError("t"))):
            with self.assertRaises(whispercpp.WhisperCppError):
                whispercpp.transcribe_wav(wav, "es", None, pins=self.pins)


HW = {"cpu": {"name": "c", "threads": 8}, "ram_gb": 64, "gpus": ["g"], "encoders": ["h264_amf"], "filters": [],
      "backends": {"faster-whisper-cpu": True, "whisper-cpp-vulkan": True, "deepfilternet": False}}


class Router(unittest.TestCase):
    def test_gpu_modes_use_gpu_transcription_and_cpu_only_does_not(self):
        for mode in ("auto", "split", "gpu_first"):
            r = perf.route("transcribe", mode, HW)
            self.assertEqual((r["device"], r["backend"]), ("gpu", "whisper-cpp-vulkan"), mode)
        self.assertEqual(perf.route("transcribe", "cpu_only", HW)["device"], "cpu")

    def test_detect_reflects_the_pinned_install(self):
        try:
            with mock.patch.object(whispercpp, "available", return_value=True):
                self.assertTrue(perf.detect(force=True)["backends"]["whisper-cpp-vulkan"])
            with mock.patch.object(whispercpp, "available", return_value=False):
                hw = perf.detect(force=True)
                self.assertFalse(hw["backends"]["whisper-cpp-vulkan"])
                self.assertEqual(perf.route("transcribe", "auto", hw)["device"], "cpu")
        finally:
            perf.detect(force=True)


class Fallback(unittest.TestCase):
    def setUp(self):
        self.home = S.tmpdir("wcpp-home")
        self.p = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.home), "BMEDIT_SPEED_LOG": str(self.home / "speed-log.jsonl")})
        self.p.start()
        self.hw = mock.patch.object(perf, "detect", return_value=HW)
        self.hw.start()

    def tearDown(self):
        self.hw.stop()
        self.p.stop()

    def _run(self, name, gpu_backend):
        clip = S.make_clip(S.tmpdir(f"wcpp-{name}") / "c.mp4", seconds=8)
        ws = S.make_workspace("agency", name=f"wcpp-ws-{name}")
        res = auto.run_auto(clip, ws, "cliente-demo", name, "hablado", "base-barketing", today=TODAY, mode="auto",
                            backend=S.fake_backend_for_bursts(8), gpu_backend=gpu_backend, report=False)
        return res, project.load(res["project_dir"])

    def test_gpu_failure_repeats_on_cpu_and_says_so(self):
        def boom(wav, lang, prompt):
            raise whispercpp.WhisperCppError("forzado por la prueba")
        res, p = self._run("fallo", boom)
        d = p.data
        self.assertEqual(res["timings"]["transcribe_device"], "cpu")
        self.assertTrue(any("la GPU fallo" in w for w in res["warnings"]))
        self.assertEqual(d["routing"]["tasks"]["transcribe"]["device"], "cpu")
        self.assertIn("la GPU fallo", d["routing"]["tasks"]["transcribe"]["note"])
        self.assertGreater(len(json.loads((p.work / "words.json").read_text(encoding="utf-8"))["words"]), 5)
        self.assertIn("transcribe/cpu", perf.speed_summary())
        self.assertNotIn("transcribe/gpu", perf.speed_summary())

    def test_gpu_success_is_used_and_logged(self):
        res, p = self._run("ok", S.fake_backend_for_bursts(8))
        self.assertEqual(res["timings"]["transcribe_device"], "gpu")
        self.assertEqual(p.data["routing"]["tasks"]["transcribe"]["backend"], "whisper-cpp-vulkan")
        self.assertEqual(p.data["transcript"]["model"], "whisper.cpp-medium-vulkan")
        recs = [json.loads(l) for l in (self.home / "speed-log.jsonl").read_text(encoding="utf-8").splitlines()]
        t = [r for r in recs if r["task"] == "transcribe"][0]
        self.assertEqual((t["device"], t["backend"]), ("gpu", "whisper-cpp-vulkan"))


@unittest.skipIf(os.environ.get("BMEDIT_SKIP_SLOW") == "1" or not whispercpp.available(), "lento o whisper.cpp no instalado")
class RealBinary(unittest.TestCase):
    def test_real_gpu_transcription_of_a_synthetic_voice(self):
        wav = S.MOTOR.parent / "spike" / "media" / "voz_a.wav"
        if not wav.is_file():
            self.skipTest("sin voz de prueba")
        res = whispercpp.transcribe_wav(wav, "es", "Marcas y nombres propios: Barketing, Media.")
        self.assertGreater(len(res["words"]), 20)
        self.assertTrue(any("barketing" in w["word"].lower() for w in res["words"]))
        self.assertTrue(all(w["end"] >= w["start"] for w in res["words"]))
