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


def ps(*args, env=None):
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(PS1), *args],
                          capture_output=True, text=True, timeout=120, env=env)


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


    # ---- I-2: the elevated script must not load modules from the user's PSModulePath
    def test_a_fake_netsecurity_module_in_psmodulepath_is_never_loaded(self):
        mods = self.d / "Modules" / "NetSecurity"
        mods.mkdir(parents=True)
        marker = self.d / "CARGADO.txt"
        body = "function Get-NetFirewallRule { Set-Content -LiteralPath '%s' 'si' }\nExport-ModuleMember -Function *\n" % marker
        (mods / "NetSecurity.psm1").write_text(body, encoding="utf-8")
        (mods / "NetSecurity.psd1").write_text("@{ ModuleVersion = '9.9'; RootModule = 'NetSecurity.psm1'; FunctionsToExport = '*' }",
                                               encoding="utf-8")
        env = {**os.environ, "PSModulePath": str(self.d / "Modules") + ";" + os.environ.get("PSModulePath", "")}
        r = ps("-Action", "verify", "-InstallDir", str(self.d), "-Group", "BMEdit-TEST (sin internet)", env=env)
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertFalse(marker.exists(), "firewall.ps1 cargo el modulo NetSecurity del usuario")

    def test_the_script_pins_psmodulepath_and_imports_netsecurity_by_full_path(self):
        text = PS1.read_text(encoding="utf-8")
        head = text[text.index("param("):]
        self.assertIn("$env:PSModulePath = Join-Path $PSHOME 'Modules'", head)
        self.assertIn(r"Import-Module (Join-Path $PSHOME 'Modules\NetSecurity\NetSecurity.psd1')", head)
        self.assertNotIn("$env:ProgramFiles", text)

    # ---- I-9: verify checks the profile and refuses extra rules (rules from a snapshot: no admin needed)
    def rules(self, **change):
        group = "BMEdit-TEST (sin internet)"
        out = []
        for k, rel in EXPECTED.items():
            r = {"DisplayName": f"{group} - {k}", "Enabled": "True", "Direction": "Outbound", "Action": "Block", "Profile": "Any",
                 "Program": str(self.d / rel)}
            r.update(change.get(k, {}))
            out.append(r)
        out.extend(change.get("_extra", []))
        f = self.d / "reglas.json"
        f.write_text(json.dumps(out), encoding="utf-8")
        return ps("-Action", "verify", "-InstallDir", str(self.d), "-Group", group, "-RulesFile", str(f))

    def test_verify_accepts_the_nine_correct_rules(self):
        r = self.rules()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_verify_refuses_a_rule_limited_to_one_profile(self):
        r = self.rules(python={"Profile": "Domain"})
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("[mal]", r.stdout)

    def test_verify_refuses_extra_rules_in_the_group(self):
        r = self.rules(_extra=[{"DisplayName": "BMEdit-TEST (sin internet) - otro", "Enabled": "True", "Direction": "Outbound",
                                "Action": "Allow", "Profile": "Any", "Program": r"C:\x.exe"}])
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("[sobra]", r.stdout)

    def test_verify_refuses_a_disabled_or_allowing_rule(self):
        self.assertEqual(self.rules(ffmpeg={"Enabled": "False"}).returncode, 5)
        self.assertEqual(self.rules(rife={"Action": "Allow"}).returncode, 5)

    def test_rules_file_is_only_accepted_by_verify(self):
        f = self.d / "reglas.json"
        f.write_text("[]", encoding="utf-8")
        r = ps("-Action", "add", "-InstallDir", str(self.d), "-Group", "BMEdit-TEST (sin internet)", "-RulesFile", str(f))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
