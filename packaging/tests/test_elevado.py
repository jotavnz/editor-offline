"""I-3 (security sign-off 2.7): the installer verifies everything it runs elevated (resources\\installer and resources\\python)
against a manifest whose SHA-256 is compiled into the NSIS script, after the copy to the admin-only folder and before the first
elevated step. Here: the verifier script (installer/verificar-elevado.ps1) and the build helpers (elevado.mjs), without elevation."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
VERIFIER = PKG / "installer" / "verificar-elevado.ps1"
HELPER = PKG / "elevado.mjs"


def node(code: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", "--input-type=module", "-e", code, "--", *args], capture_output=True, text=True, cwd=PKG, timeout=60)


def manifest_of(res: Path) -> Path:
    r = node("import { writeElevatedManifest } from './elevado.mjs'; console.log(writeElevatedManifest(process.argv[1]))", str(res))
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return Path(r.stdout.strip())


@unittest.skipUnless(os.name == "nt", "Windows")
class Verifier(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="bmedit-elev-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.res = self.d / "resources"
        (self.res / "installer").mkdir(parents=True)
        (self.res / "python" / "Lib" / "site-packages" / "pkg").mkdir(parents=True)
        (self.res / "installer" / "firewall.ps1").write_text("# fw\n", encoding="utf-8")
        (self.res / "installer" / "packs.py").write_text("print('x')\n", encoding="utf-8")
        (self.res / "installer" / "layout.json").write_text("{}", encoding="utf-8")
        (self.res / "python" / "python.exe").write_bytes(b"MZ" + b"\0" * 100)
        (self.res / "python" / "python311.zip").write_bytes(b"PK" + b"z" * 300)
        (self.res / "python" / "Lib" / "site-packages" / "pkg" / "m.py").write_text("y = 1\n", encoding="utf-8")
        (self.res / "motor").mkdir()
        (self.res / "motor" / "no-se-ejecuta-elevado.py").write_text("", encoding="utf-8")

    def run_verifier(self, expected: str):
        return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(VERIFIER),
                               "-Resources", str(self.res), "-ManifestSha256", expected], capture_output=True, text=True, timeout=120)

    def good(self) -> str:
        m = manifest_of(self.res)
        self.assertEqual(m, self.res / "installer" / "elevado.sha256")
        return hashlib.sha256(m.read_bytes()).hexdigest()

    def test_manifest_lists_installer_and_python_only(self):
        self.good()
        lines = (self.res / "installer" / "elevado.sha256").read_text(encoding="ascii").splitlines()
        rels = sorted(line.split("  ", 1)[1] for line in lines)
        self.assertEqual(rels, ["installer\\firewall.ps1", "installer\\layout.json", "installer\\packs.py",
                                "python\\Lib\\site-packages\\pkg\\m.py", "python\\python.exe", "python\\python311.zip"])

    def test_untouched_tree_passes(self):
        r = self.run_verifier(self.good())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_one_changed_byte_in_an_elevated_script_fails(self):
        h = self.good()
        (self.res / "installer" / "firewall.ps1").write_text("# fW\n", encoding="utf-8")
        r = self.run_verifier(h)
        self.assertEqual(r.returncode, 7, r.stdout + r.stderr)
        self.assertIn("firewall.ps1", r.stdout)

    def test_a_planted_dll_next_to_python_fails(self):
        h = self.good()
        (self.res / "python" / "version.dll").write_bytes(b"MZ")
        self.assertEqual(self.run_verifier(h).returncode, 7)

    def test_a_missing_file_fails(self):
        h = self.good()
        (self.res / "python" / "python311.zip").unlink()
        self.assertEqual(self.run_verifier(h).returncode, 7)

    def test_a_rewritten_manifest_fails_against_the_compiled_hash(self):
        h = self.good()
        (self.res / "installer" / "packs.py").write_text("print('otro')\n", encoding="utf-8")
        manifest_of(self.res)   # attacker rewrites the manifest too
        self.assertEqual(self.run_verifier(h).returncode, 7)

    def test_the_generated_verifier_copy_is_not_counted(self):
        h = self.good()
        shutil.copy2(VERIFIER, self.res / "installer" / "verificar-elevado.ps1")
        self.assertEqual(self.run_verifier(h).returncode, 0)

    def test_files_outside_installer_and_python_do_not_matter(self):
        h = self.good()
        (self.res / "motor" / "otro.py").write_text("", encoding="utf-8")
        self.assertEqual(self.run_verifier(h).returncode, 0)

    def test_a_junction_inside_python_fails(self):
        target = self.d / "fuera"
        target.mkdir()
        h = self.good()
        if subprocess.run(["cmd", "/c", "mklink", "/J", str(self.res / "python" / "Lib" / "j"), str(target)], capture_output=True).returncode:
            self.skipTest("no se pudo crear la union")
        self.assertEqual(self.run_verifier(h).returncode, 7)

    def test_the_verifier_pins_psmodulepath_and_uses_no_cmdlets_that_autoload(self):
        text = VERIFIER.read_text(encoding="utf-8")
        self.assertIn("$env:PSModulePath = Join-Path $PSHOME 'Modules'", text)
        for c in ("Get-FileHash", "Get-ChildItem", "Get-Content", "Test-Path"):
            self.assertNotIn(c, text)
        self.assertTrue(all(ord(ch) < 128 for ch in text), "ASCII only: NSIS writes it line by line")


class NsisLines(unittest.TestCase):
    def test_round_trip_of_the_nsis_file_writer(self):
        """The macro writes the verifier from strings compiled into the installer; unescaping them gives the file back."""
        r = node("import { nsisWriteFileMacro } from './elevado.mjs'; import { readFileSync } from 'node:fs';"
                 "console.log(nsisWriteFileMacro('bmeditWriteVerifier', '$INSTDIR\\\\x.ps1', readFileSync(process.argv[1], 'utf8')))",
                 str(VERIFIER))
        self.assertEqual(r.returncode, 0, r.stderr)
        macro = r.stdout
        self.assertTrue(macro.startswith("!macro bmeditWriteVerifier"))
        out = []
        for line in macro.splitlines():
            line = line.strip()
            if line.startswith("FileWrite $R8 \""):
                body = line[len("FileWrite $R8 \""):-1]
                self.assertLess(len(line), 1000)
                body = body.replace("$\\r$\\n", "\n").replace("$\\t", "\t").replace("$\\\"", "\"").replace("$$", "$")
                out.append(body)
        want = VERIFIER.read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual("".join(out), want if want.endswith("\n") else want + "\n")


if __name__ == "__main__":
    unittest.main()
