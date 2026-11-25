"""The test run never writes to the real speed log (%LOCALAPPDATA%/bmedit/speed-log.jsonl).
Named test_zz_* so unittest discover (sorted) runs it after every other module of the suite."""
import os
import subprocess
import sys
import unittest
from unittest import mock

import tests
from tests import support as S
from bmedit import perf


class SpeedLogIsolation(unittest.TestCase):
    def test_tests_write_to_a_temp_log(self):
        self.assertEqual(perf.speed_log_path(), tests.TEST_SPEED_LOG)
        self.assertNotEqual(perf.speed_log_path().resolve(), tests.REAL_SPEED_LOG.resolve())
        perf.log_speed("silences", "cpu", 1.0, 2.0)
        self.assertTrue(tests.TEST_SPEED_LOG.is_file())

    def test_env_override_wins_over_home_and_must_be_absolute(self):
        d = S.tmpdir("speedlog-env")
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(d / "home"), "BMEDIT_SPEED_LOG": str(d / "x.jsonl")}):
            self.assertEqual(perf.speed_log_path(), d / "x.jsonl")
        with mock.patch.dict(os.environ, {"BMEDIT_HOME": str(d / "home")}):
            os.environ.pop("BMEDIT_SPEED_LOG", None)
            self.assertEqual(perf.speed_log_path(), d / "home" / "speed-log.jsonl")
        with mock.patch.dict(os.environ, {"BMEDIT_SPEED_LOG": "relativo.jsonl"}):
            with self.assertRaises(ValueError):
                perf.speed_log_path()

    def test_engine_subprocess_inherits_the_temp_log(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); from bmedit import perf; print(perf.speed_log_path())"
        out = subprocess.run([sys.executable, "-I", "-c", code, str(S.MOTOR)], env=os.environ.copy(), capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), str(tests.TEST_SPEED_LOG))

    def test_real_speed_log_untouched_by_the_whole_run(self):
        self.assertEqual(tests._fingerprint(tests.REAL_SPEED_LOG), tests.REAL_SPEED_LOG_FINGERPRINT,
                         "la suite escribio en el registro real de velocidades")


if __name__ == "__main__":
    unittest.main()
