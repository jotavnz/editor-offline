"""firewall.ps1 (task 2.7, security sign-off Q-2 and Q-5). Runs without elevation: it checks the program list, that nothing
changes when not elevated, and that `verify` reports missing rules. The elevated branch is exercised by Job's admin script
(packaging/admin/) and the Windows Sandbox acceptance."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PS1 = Path(__file__).resolve().parents[1] / "installer" / "firewall.ps1"
EXPECTED = {
    "BMEdit": r"BMEdit.exe",
    "python": r"resources\python\python.exe",
    "pythonw": r"resources\python\pythonw.exe",
    "ffmpeg": r"resources\bin\ffmpeg.exe",
    "ffprobe": r"resources\bin\ffprobe.exe",
    "deep-filter": r"resources\bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe",
    "whisper-cli": r"resources\bin\whisper-vulkan\whisper-cli.exe",
    "realesrgan": r"resources\bin\realesrgan\realesrgan-ncnn-vulkan.exe",
    "rife": r"resources\bin\rife\rife-ncnn-vulkan.exe",
}


def ps(*args):
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(PS1), *args],
                          capture_output=True, text=True, timeout=120)


def is_admin() -> bool:
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')"],
                       capture_output=True, text=True)
    return r.stdout.strip() == "True"


@unittest.skipUnless(os.name == "nt", "Windows")
class Firewall(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="bmedit-fw-"))
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_list_covers_every_shipped_program_including_max_quality_tools(self):
        r = ps("-Action", "list", "-InstallDir", str(self.d), "-Group", "BMEdit-TEST (sin internet)")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual({k: os.path.relpath(v, self.d) for k, v in got.items()}, EXPECTED)

    def test_only_the_two_known_groups_are_accepted(self):
        r = ps("-Action", "list", "-InstallDir", str(self.d), "-Group", "Remote Desktop")
        self.assertNotEqual(r.returncode, 0)

    @unittest.skipIf(is_admin(), "esta prueba necesita una sesion SIN administrador")
    def test_add_and_remove_without_elevation_change_nothing_and_exit_3(self):
        for action in ("add", "remove"):
            r = ps("-Action", action, "-InstallDir", str(self.d), "-Group", "BMEdit-TEST (sin internet)")
            self.assertEqual(r.returncode, 3, action + r.stdout + r.stderr)

    def test_verify_reports_missing_rules_with_exit_5(self):
        r = ps("-Action", "verify", "-InstallDir", str(self.d), "-Group", "BMEdit-TEST (sin internet)")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("falta", r.stdout)


if __name__ == "__main__":
    unittest.main()
