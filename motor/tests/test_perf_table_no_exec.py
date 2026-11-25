"""Security sign-off Q-1: opening Rendimiento (perf.table) must not run any optional exe. Real-ESRGAN is only launched
(to learn the GPU name) when the person has switched Calidad maxima on."""
import io
import os
import unittest
from unittest import mock

from tests import support as S
from bmedit import enhance_ai as E, perf, proc, serve

LOC = {"exe": "C:/x/realesrgan-ncnn-vulkan.exe", "dir": "C:/x"}
HW = {"cpu": {"name": "cpu", "threads": 8}, "ram_gb": 64, "gpus": ["gpu"], "encoders": [], "filters": [],
      "backends": {"faster-whisper-cpu": True, "whisper-cpp-vulkan": False, "deepfilternet": True}}


class PerfTableDoesNotExecute(unittest.TestCase):
    def setUp(self):
        self.home = S.tmpdir("perf-noexec")
        self.env = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.home)})
        self.env.start()
        self.addCleanup(self.env.stop)
        E._GPU.clear()
        self.addCleanup(E._GPU.clear)
        self.runs = []
        patches = [mock.patch.object(proc, "run", side_effect=lambda *a, **k: self.runs.append(a) or mock.Mock(returncode=1, stderr="")),
                   mock.patch.object(E, "locate_esrgan", return_value=LOC), mock.patch.object(E, "locate_rife", return_value=LOC),
                   mock.patch.object(perf, "detect", return_value=HW)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.srv = serve.Server(io.BytesIO(), io.BytesIO())

    def test_table_with_quality_off_checks_files_only(self):
        t = self.srv.m_perf_table({"mode": "auto"})
        self.assertEqual(self.runs, [])
        self.assertTrue(t["quality"]["upscale"])          # installed and hash-verified (locate_* only reads files)
        self.assertTrue(t["quality"]["interpolate"])
        self.assertIsNone(t["quality"]["gpu"])            # unknown until the person switches it on

    def test_available_never_probes_by_default(self):
        E.available()
        self.assertEqual(self.runs, [])

    def test_table_probes_the_gpu_once_the_person_enabled_it(self):
        perf.save_settings(upscale=True)
        t = self.srv.m_perf_table({"mode": "auto"})
        self.assertEqual(len(self.runs), 1)               # the 32x32 probe
        self.assertFalse(t["quality"]["upscale"])         # the fake probe found no GPU


if __name__ == "__main__":
    unittest.main()
