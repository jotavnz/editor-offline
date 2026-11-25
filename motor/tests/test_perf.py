import datetime
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import auto, jobqueue, perf, project, render

TODAY = datetime.date(2026, 11, 24)

HW_GPU = {"cpu": {"name": "cpu", "threads": 8}, "ram_gb": 64, "gpus": ["gpu"], "encoders": ["h264_amf"], "filters": [],
          "backends": {"faster-whisper-cpu": True, "whisper-cpp-vulkan": False, "deepfilternet": True}}
HW_NONE = {**HW_GPU, "gpus": [], "encoders": []}
HW_FULL = {**HW_GPU, "backends": {**HW_GPU["backends"], "whisper-cpp-vulkan": True}}


class Home(unittest.TestCase):
    def setUp(self):
        self.home = S.tmpdir("perf-home")
        # this class checks the default location (<home>/speed-log.jsonl), still inside the temp home
        self.p = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.home), "BMEDIT_SPEED_LOG": str(self.home / "speed-log.jsonl")})
        self.p.start()

    def tearDown(self):
        self.p.stop()


class Settings(Home):
    def test_defaults_roundtrip_and_validation(self):
        self.assertEqual(perf.load_settings(), {"performance_mode": "auto", "parallel_videos": 1, "upscale": False, "interpolate": False})
        perf.save_settings("split", 3)
        self.assertEqual(perf.load_settings(), {"performance_mode": "split", "parallel_videos": 3, "upscale": False, "interpolate": False})
        for bad in (("turbo", None), (None, 0), (None, 4), (None, True), (None, "2")):
            with self.assertRaises(perf.SettingsError):
                perf.save_settings(*bad)
        self.assertEqual(perf.load_settings()["parallel_videos"], 3)

    def test_quality_choices_persist_independently(self):
        perf.save_settings(upscale=True)
        self.assertTrue(perf.save_settings(interpolate=True)["upscale"])
        self.assertTrue(perf.save_settings(upscale=False)["interpolate"])
        with self.assertRaises(perf.SettingsError):
            perf.save_settings(interpolate=1)

    def test_performance_table_uses_logged_speeds_and_measured_estimates(self):
        from bmedit import enhance_ai, serve
        import io
        srv = serve.Server(io.BytesIO(), io.BytesIO())
        perf.log_speed("transcribe", "cpu", 5.0, 10.0)
        with mock.patch.object(perf, "detect", return_value=HW_FULL), mock.patch.object(
                enhance_ai, "available", return_value={"upscale": True, "interpolate": True, "gpu": "GPU"}):
            table = srv.m_perf_table({"mode": "cpu_only"})
        rows = {r["task"]: r for r in table["rows"]}
        self.assertEqual(set(rows), set(perf.TASKS))
        self.assertEqual(rows["max_quality"]["device"], "off")
        self.assertEqual(rows["transcribe"]["measured"], "0.5 s/s")
        self.assertEqual(rows["transcribe"]["measured_rtf"], 0.5)
        self.assertEqual(table["quality"]["estimate_both_s"], enhance_ai.estimate(60, 30, interpolate=True))

    def test_opt_in_quality_runs_before_review_and_cpu_mode_skips_it(self):
        from bmedit import enhance_ai
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            draft = work / "draft.mp4"
            draft.write_bytes(b"draft")
            proj = mock.Mock(work=work)
            proj.path.return_value = draft
            def enhance(src, dst, **options):
                self.assertEqual(src, draft)
                self.assertFalse(options["upscale"])
                self.assertTrue(options["interpolate"])
                dst.write_bytes(b"enhanced")
                return enhance_ai.EnhanceResult(str(dst), seconds=0.5, steps=["interpolate:x2"])
            warnings, decisions = [], []
            args = ({"upscale": False, "interpolate": True}, {"w": 360, "h": 640}, warnings, decisions, 2.0)
            with mock.patch.object(enhance_ai, "enhance", side_effect=enhance) as run:
                auto._enhance_draft(proj, "cpu_only", *args)
                self.assertEqual(draft.read_bytes(), b"draft")
                auto._enhance_draft(proj, "auto", *args)
                run.assert_called_once()
            self.assertEqual(draft.read_bytes(), b"enhanced")
            self.assertEqual(decisions[0]["kind"], "max_quality")

    def test_corrupt_settings_fall_back_to_defaults(self):
        (self.home / "settings.json").write_text('{"performance_mode": "x", "parallel_videos": 99}', encoding="utf-8")
        self.assertEqual(perf.load_settings(), {"performance_mode": "auto", "parallel_videos": 1, "upscale": False, "interpolate": False})
        (self.home / "settings.json").write_text("no es json", encoding="utf-8")
        self.assertEqual(perf.load_settings()["performance_mode"], "auto")


class Router(unittest.TestCase):
    def test_table_matches_adr013(self):
        want = {  # task: device wanted in auto / split / gpu_first / cpu_only
            "transcribe": ["gpu", "gpu", "gpu", "cpu"], "silences": ["cpu"] * 4, "proxy": ["cpu", "cpu", "gpu", "cpu"],
            "quality": ["cpu", "cpu", "gpu", "cpu"], "export": ["gpu", "cpu+gpu", "gpu", "cpu"],
            "max_quality": ["gpu", "gpu", "gpu", "cpu"]}
        for task, row in want.items():
            self.assertEqual([perf.route(task, m, HW_FULL)["wanted"] for m in perf.MODES], row, task)

    def test_cpu_only_never_uses_gpu(self):
        for task in perf.TASKS:
            self.assertEqual(perf.route(task, "cpu_only", HW_FULL)["device"], "cpu")

    def test_export_goes_to_gpu_when_an_encoder_works(self):
        self.assertEqual(perf.route("export", "auto", HW_GPU)["device"], "gpu")
        self.assertEqual(perf.route("export", "auto", HW_GPU)["backend"], "h264_amf")
        self.assertEqual(perf.route("export", "split", HW_GPU)["device"], "cpu+gpu")
        r = perf.route("export", "gpu_first", HW_NONE)
        self.assertEqual((r["device"], r["backend"]), ("cpu", "cpu"))
        self.assertIn("codificador", r["note"])

    def test_gpu_transcription_falls_back_to_cpu_with_reason_until_it_exists(self):
        r = perf.route("transcribe", "gpu_first", HW_GPU)
        self.assertEqual(r["device"], "cpu")
        self.assertIn("whisper.cpp", r["note"])
        r = perf.route("transcribe", "auto", HW_FULL)         # plugs in as soon as the backend is detected
        self.assertEqual((r["device"], r["backend"]), ("gpu", "whisper-cpp-vulkan"))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            perf.route("nope", "auto", HW_GPU)
        with self.assertRaises(ValueError):
            perf.route("export", "nope", HW_GPU)

    def test_execute_falls_back_to_cpu_when_gpu_fails(self):
        msgs = []
        rt = perf.route("export", "auto", HW_GPU)

        def boom():
            raise RuntimeError("amf")
        res, dev, note = perf.execute("export", rt, boom, lambda: "cpu-result", msgs.append)
        self.assertEqual((res, dev), ("cpu-result", "cpu"))
        self.assertIn("se repitio en CPU", note)
        res, dev, note = perf.execute("export", rt, lambda: "gpu-result", lambda: "cpu-result")
        self.assertEqual((res, dev, note), ("gpu-result", "gpu", ""))
        res, dev, _ = perf.execute("export", perf.route("export", "cpu_only", HW_GPU), boom, lambda: "c")
        self.assertEqual((res, dev), ("c", "cpu"))

    def test_real_detection_reports_what_this_pc_has(self):
        hw = perf.detect()
        for k in ("cpu", "ram_gb", "gpus", "encoders", "filters", "backends"):
            self.assertIn(k, hw)
        self.assertIn("signalstats", hw["filters"])
        from bmedit import whispercpp
        self.assertEqual(hw["backends"]["whisper-cpp-vulkan"], whispercpp.available())
        rs = perf.routes("auto", hw)
        self.assertEqual(set(rs), set(perf.TASKS))


class SpeedLog(Home):
    def test_log_and_summary(self):
        self.assertEqual(perf.speed_summary(), {})
        perf.log_speed("export", "gpu", 10.0, 60.0, backend="h264_amf")
        perf.log_speed("export", "gpu", 14.0, 60.0)
        perf.log_speed("export", "cpu", 20.0, 60.0)
        perf.log_speed("export", "cpu", 99.0, 60.0, ok=False)
        s = perf.speed_summary()
        self.assertEqual(s["export/gpu"]["runs"], 2)
        self.assertEqual(s["export/cpu"]["runs"], 1)          # failures are not counted as speeds
        self.assertAlmostEqual(s["export/cpu"]["median_rtf"], 0.333, places=3)
        first = json.loads((self.home / "speed-log.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(first["task"], "export")

    def test_engine_run_writes_speeds_per_task_and_records_routing(self):
        clip = S.make_clip(S.tmpdir("perf-run") / "c.mp4", seconds=8)
        ws = S.make_workspace("agency", name="perf-ws")
        res = auto.run_auto(clip, ws, "cliente-demo", "velocidad", "hablado", "base-barketing", today=TODAY, mode="cpu_only",
                            backend=S.fake_backend_for_bursts(8), report=False)
        s = perf.speed_summary()
        for k in ("transcribe/cpu", "silences/cpu", "export/cpu", "quality/cpu"):
            self.assertIn(k, s)
        d = project.load(res["project_dir"]).data
        self.assertEqual(d["routing"]["mode"], "cpu_only")
        self.assertEqual(d["routing"]["tasks"]["export"]["device"], "cpu")
        self.assertIn("libx264", json.dumps(d["review"]["render"]["encoder"]))

    def test_mode_comes_from_settings_when_not_given(self):
        perf.save_settings("cpu_only", 1)
        clip = S.make_clip(S.tmpdir("perf-run2") / "c.mp4", seconds=6)
        ws = S.make_workspace("agency", name="perf-ws2")
        res = auto.run_auto(clip, ws, "cliente-demo", "ajustes", "hablado", "base-barketing", today=TODAY,
                            backend=S.fake_backend_for_bursts(6), report=False)
        self.assertEqual(res["mode"], "cpu_only")

    @unittest.skipUnless(perf.detect()["encoders"], "esta PC no tiene codificador GPU")
    def test_gpu_encoder_failure_goes_back_to_cpu_and_is_noted(self):
        clip = S.make_clip(S.tmpdir("perf-run3") / "c.mp4", seconds=6)
        ws = S.make_workspace("agency", name="perf-ws3")
        real = render.encoder_args

        def broken(gpu, crf=18):
            if gpu:   # an encoder name that exists but cannot encode: ffmpeg fails, the engine repeats on CPU
                return "h264_amf", ["-c:v", "h264_amf", "-rc", "nonsense-mode"]
            return real(gpu, crf)
        with mock.patch.object(render, "encoder_args", broken):
            res = auto.run_auto(clip, ws, "cliente-demo", "fallo", "hablado", "base-barketing", today=TODAY, mode="gpu_first",
                                backend=S.fake_backend_for_bursts(6), report=False)
        d = project.load(res["project_dir"]).data
        self.assertEqual(d["review"]["render"]["encoder"], "libx264")
        self.assertIn("fallo", d["review"]["render"]["encoder_fallback"])
        self.assertEqual(d["routing"]["tasks"]["export"]["device"], "cpu")
        self.assertTrue((Path(res["draft"])).is_file())


class Queue(Home):
    def test_limits_one_transcription_and_one_export_at_a_time(self):
        seen = {"t": 0, "max_t": 0}
        lock = threading.Lock()

        def job(limits):
            with limits.slot("transcribe"):
                with lock:
                    seen["t"] += 1
                    seen["max_t"] = max(seen["max_t"], seen["t"])
                time.sleep(0.15)
                with lock:
                    seen["t"] -= 1
            with limits.slot("export"):
                time.sleep(0.05)
            return "ok"
        r = jobqueue.run_queue([job, job, job], parallel=3)
        self.assertEqual(r["results"], ["ok"] * 3)
        self.assertEqual(seen["max_t"], 1)
        self.assertEqual(r["peak"]["transcribe"], 1)
        self.assertEqual(r["peak"]["export"], 1)

    def test_overlap_beats_sequential_when_stages_differ(self):
        def job(limits):
            with limits.slot("transcribe"):
                time.sleep(0.2)
            with limits.slot("export"):
                time.sleep(0.2)
        seq = jobqueue.run_queue([job] * 3, parallel=1)["seconds"]
        par = jobqueue.run_queue([job] * 3, parallel=2)["seconds"]
        self.assertLess(par, seq * 0.85, (par, seq))

    def test_failure_of_one_does_not_stop_the_others_and_order_is_kept(self):
        def good(i):
            return lambda limits: i

        def bad(limits):
            raise RuntimeError("fallo")
        r = jobqueue.run_queue([good(1), bad, good(3)], parallel=2)
        self.assertEqual(r["results"], [1, None, 3])
        self.assertIn("RuntimeError", r["errors"][1])
        self.assertIsNone(r["errors"][0])

    def test_parallel_is_clamped_to_1_3(self):
        self.assertEqual(jobqueue.run_queue([], parallel=9)["parallel"], 3)
        self.assertEqual(jobqueue.run_queue([], parallel=0)["parallel"], 1)

    def test_three_real_videos_in_the_queue(self):
        d = S.tmpdir("perf-queue")
        ws = S.make_workspace("agency", name="perf-q")
        clips = [S.make_clip(d / f"c{i}.mp4", seconds=8) for i in range(3)]

        def job(i):
            return lambda limits: auto.run_auto(clips[i], ws, "cliente-demo", f"cola-{i}", "hablado", "base-barketing", today=TODAY,
                                                mode="cpu_only", backend=S.fake_backend_for_bursts(8), limits=limits, report=False)
        r = jobqueue.run_queue([job(0), job(1), job(2)], parallel=3)
        self.assertEqual(r["errors"], [None, None, None])
        for res in r["results"]:
            self.assertTrue(Path(res["draft"]).is_file())
        self.assertLessEqual(r["peak"]["export"], 1)


if __name__ == "__main__":
    unittest.main()
