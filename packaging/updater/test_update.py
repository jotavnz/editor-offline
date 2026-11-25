"""Tests of the updater against a LOCAL fake release folder (no network). Run: python -I packaging/updater/test_update.py
A throwaway Ed25519 key is generated in a temp folder for every run; no key is stored in the repo."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmedit_update as U  # noqa: E402

KG = U.SSH_KEYGEN


def zipdir(path: Path, files: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
    return path


class Env(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="bmedit-upd-"))
        key = cls.tmp / "k"
        subprocess.run([KG, "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(key)], check=True)
        cls.key = key
        pub = (cls.tmp / "k.pub").read_text().split()
        cls.signers = cls.tmp / "allowed_signers"
        cls.signers.write_text(f'{U.PRINCIPAL} namespaces="{U.NAMESPACE}" {pub[0]} {pub[1]}\n')
        # a second, untrusted key
        cls.evil = cls.tmp / "evil"
        subprocess.run([KG, "-q", "-t", "ed25519", "-N", "", "-C", "evil", "-f", str(cls.evil)], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def release(self, name, comps, key=None, tamper=None):
        d = self.tmp / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        entries = []
        for c in comps:
            z = zipdir(d / c["file"], c["files"]) if "files" in c else d / c["file"]
            entries.append({"name": c["name"], "version": c["version"], "dest": c["dest"], "file": c["file"],
                            "sha256": hashlib.sha256(z.read_bytes()).hexdigest(), "size": z.stat().st_size,
                            **({"healthcheck": c["healthcheck"]} if "healthcheck" in c else {})})
        (d / "release.json").write_text(json.dumps({"schema": 1, "channel": "test", "components": entries}), encoding="utf-8")
        sig = d / "release.json.sig"
        if sig.exists():
            sig.unlink()
        subprocess.run([KG, "-Y", "sign", "-q", "-f", str(key or self.key), "-n", U.NAMESPACE, str(d / "release.json")], check=True)
        if tamper:
            tamper(d)
        return d

    def install(self, name):
        i = self.tmp / name
        shutil.rmtree(i, ignore_errors=True)
        (i / "resources" / "motor").mkdir(parents=True)
        (i / "resources" / "motor" / "v.txt").write_text("1.0")
        (i / "installed.json").write_text(json.dumps({"components": {"engine": "1.0"}}))
        return i

    def v(self, i):
        return (i / "resources" / "motor" / "v.txt").read_text()


class T(Env):
    comp = {"name": "engine", "version": "2.0", "dest": "resources/motor", "file": "engine-2.0.zip", "files": {"v.txt": "2.0"}}

    def test_apply_ok_then_rollback_then_noop(self):
        i = self.install("i1"); r = self.release("r1", [self.comp])
        self.assertEqual(U.apply(i, r, self.signers), ["engine 2.0"])
        self.assertEqual(self.v(i), "2.0")
        self.assertEqual(U.installed_state(i)["components"]["engine"], "2.0")
        self.assertEqual(U.apply(i, r, self.signers), [])  # same version: nothing to do
        self.assertEqual(U.rollback(i), ["engine 1.0"])
        self.assertEqual(self.v(i), "1.0")

    def test_tampered_zip_refused_and_nothing_changes(self):
        i = self.install("i2")
        r = self.release("r2", [self.comp], tamper=lambda d: zipdir(d / "engine-2.0.zip", {"v.txt": "evil"}))
        with self.assertRaises(U.UpdateError) as e:
            U.apply(i, r, self.signers)
        self.assertEqual(e.exception.code, 3)
        self.assertEqual(self.v(i), "1.0")

    def test_manifest_tampered_after_signing_refused(self):
        i = self.install("i3")
        def t(d):
            m = json.loads((d / "release.json").read_text()); m["components"][0]["version"] = "9.9"
            (d / "release.json").write_text(json.dumps(m))
        r = self.release("r3", [self.comp], tamper=t)
        with self.assertRaises(U.UpdateError):
            U.apply(i, r, self.signers)
        self.assertEqual(self.v(i), "1.0")

    def test_wrong_key_refused(self):
        i = self.install("i4"); r = self.release("r4", [self.comp], key=self.evil)
        with self.assertRaises(U.UpdateError):
            U.apply(i, r, self.signers)
        self.assertEqual(self.v(i), "1.0")

    def test_zip_slip_refused(self):
        i = self.install("i5")
        c = {**self.comp, "files": {"../../escape.txt": "x"}}
        r = self.release("r5", [c])
        with self.assertRaises(U.UpdateError):
            U.apply(i, r, self.signers)
        self.assertFalse((i.parent / "escape.txt").exists())
        self.assertEqual(self.v(i), "1.0")

    def test_destination_outside_allow_list_refused(self):
        i = self.install("i6")
        r = self.release("r6", [{**self.comp, "dest": "resources/../../evil"}])
        with self.assertRaises(U.UpdateError):
            U.apply(i, r, self.signers)
        r = self.release("r6b", [{**self.comp, "dest": "Electron.exe"}])
        with self.assertRaises(U.UpdateError):
            U.apply(i, r, self.signers)

    def test_failed_health_check_rolls_back_every_component(self):
        i = self.install("i7")
        (i / "packs" / "library").mkdir(parents=True); (i / "packs" / "library" / "l.txt").write_text("L1")
        U_state = {"components": {"engine": "1.0", "pack-library": "1"}}
        (i / "installed.json").write_text(json.dumps(U_state))
        lib = {"name": "pack-library", "version": "2", "dest": "packs/library", "file": "lib-2.zip", "files": {"l.txt": "L2"}}
        bad = {**self.comp, "healthcheck": [sys.executable, "-c", "import sys; sys.exit(7)"]}
        r = self.release("r7", [lib, bad])
        with self.assertRaises(U.UpdateError) as e:
            U.apply(i, r, self.signers)
        self.assertEqual(e.exception.code, 4)
        self.assertEqual(self.v(i), "1.0")
        self.assertEqual((i / "packs" / "library" / "l.txt").read_text(), "L1")
        self.assertEqual(U.installed_state(i)["components"], {"engine": "1.0", "pack-library": "1"})

    def test_good_health_check_and_new_pack_component(self):
        i = self.install("i8")
        ok = {**self.comp, "healthcheck": [sys.executable, "-c", "print('ok')"]}
        pack = {"name": "pack-luts", "version": "1", "dest": "packs/luts", "file": "luts.zip", "files": {"a.cube": "LUT"}}
        r = self.release("r8", [ok, pack])
        self.assertEqual(U.apply(i, r, self.signers), ["engine 2.0", "pack-luts 1"])
        self.assertEqual((i / "packs" / "luts" / "a.cube").read_text(), "LUT")

    def test_cli_exit_codes_and_network_flag(self):
        i = self.install("i9"); r = self.release("r9", [self.comp])
        py = [sys.executable, str(Path(U.__file__))]
        ok = subprocess.run(py + ["check", "--install", str(i), "--source", f"folder:{r}", "--signers", str(self.signers)], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr); self.assertIn("engine 2.0", ok.stdout)
        net = subprocess.run(py + ["check", "--install", str(i), "--source", "gh:jotavnz/editor-offline", "--signers", str(self.signers)], capture_output=True, text=True)
        self.assertEqual(net.returncode, 2)  # never touches the network without --allow-network


if __name__ == "__main__":
    unittest.main()
