"""Component packs (.bmpkg) for models and the shared library (task 2.7, ADR-017 + R8 section 2).
Run from packaging/:  python -I -m unittest discover -s tests -t .
Everything happens in temp folders; nothing touches ProgramData, %LOCALAPPDATA%\\bmedit or the network."""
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "installer"))
import packs as P  # noqa: E402

PACKS_PY = HERE.parent / "installer" / "packs.py"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="bmedit-packs-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.src = self.d / "src"
        (self.src / "faster-whisper-medium").mkdir(parents=True)
        (self.src / "ggml-medium.bin").write_bytes(b"G" * 5000)
        (self.src / "faster-whisper-medium" / "model.bin").write_bytes(b"M" * 3000)
        (self.src / "faster-whisper-medium" / "config.json").write_text("{}", encoding="utf-8")
        self.lib = self.d / "lib"
        (self.lib / "sounds" / "kenney").mkdir(parents=True)
        (self.lib / "sounds" / "kenney" / "click_001.ogg").write_bytes(b"OGG1")
        (self.lib / "sounds" / "kenney" / "License.txt").write_text("CC0", encoding="utf-8")
        self.kit = self.d / "kit"          # what Job copies: setup.exe + componentes/
        (self.kit / "componentes").mkdir(parents=True)
        self.data = self.d / "data"        # stands for C:\ProgramData\BMEdit
        self.index_path = self.d / "packs.json"
        entries = [
            P.build_pack("whisper-gpu", "1", "models", {"ggml-medium.bin": self.src / "ggml-medium.bin"},
                         self.kit / "componentes" / "bmedit-whisper-gpu-1.bmpkg",
                         expected={"ggml-medium.bin": sha(b"G" * 5000)}),
            P.build_pack("whisper-cpu", "1", "models",
                         {"faster-whisper-medium/model.bin": self.src / "faster-whisper-medium" / "model.bin",
                          "faster-whisper-medium/config.json": self.src / "faster-whisper-medium" / "config.json"},
                         self.kit / "componentes" / "bmedit-whisper-cpu-1.bmpkg"),
            P.build_pack("biblioteca", "1", "library",
                         {"sounds/kenney/click_001.ogg": self.lib / "sounds" / "kenney" / "click_001.ogg",
                          "sounds/kenney/License.txt": self.lib / "sounds" / "kenney" / "License.txt"},
                         self.kit / "componentes" / "bmedit-biblioteca-1.bmpkg"),
        ]
        P.write_index(entries, self.index_path)

    def install(self, **kw):
        return P.install(self.index_path, self.kit, self.data, lock_acl=False, log=lambda m: None, **kw)


class Build(Base):
    def test_build_is_deterministic_and_index_pins_the_file(self):
        idx = json.loads(self.index_path.read_text(encoding="utf-8"))
        self.assertEqual(idx["schema"], "bmedit.packs/1")
        e = {p["name"]: p for p in idx["packs"]}["whisper-gpu"]
        f = self.kit / "componentes" / e["file"]
        self.assertEqual(e["sha256"], sha(f.read_bytes()))
        self.assertEqual(e["size"], f.stat().st_size)
        again = P.build_pack("whisper-gpu", "1", "models", {"ggml-medium.bin": self.src / "ggml-medium.bin"}, self.d / "again.bmpkg")
        self.assertEqual(again["sha256"], e["sha256"])     # same inputs, same bytes
        with zipfile.ZipFile(f) as z:
            self.assertEqual(z.namelist()[0], "pack.json")
            self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))

    def test_build_refuses_a_source_that_does_not_match_its_pin(self):
        with self.assertRaises(P.PackError):
            P.build_pack("whisper-gpu", "1", "models", {"ggml-medium.bin": self.src / "ggml-medium.bin"}, self.d / "x.bmpkg",
                         expected={"ggml-medium.bin": "0" * 64})

    def test_build_refuses_unsafe_names(self):
        for bad in ("../x.bin", "C:/x.bin", "a\\b.bin", "a/../b", "", "con.txt:alt"):
            with self.assertRaises(P.PackError, msg=bad):
                P.build_pack("x", "1", "models", {bad: self.src / "ggml-medium.bin"}, self.d / "x.bmpkg")


class Install(Base):
    def test_installs_every_pack_and_records_what_it_wrote(self):
        self.assertEqual(self.install(), 0)
        self.assertEqual((self.data / "models" / "ggml-medium.bin").read_bytes(), b"G" * 5000)
        self.assertTrue((self.data / "models" / "faster-whisper-medium" / "model.bin").is_file())
        self.assertTrue((self.data / "library" / "sounds" / "kenney" / "click_001.ogg").is_file())
        rec = json.loads((self.data / "installed-packs.json").read_text(encoding="utf-8"))
        self.assertEqual(set(rec["packs"]), {"whisper-gpu", "whisper-cpu", "biblioteca"})
        self.assertEqual(P.verify(self.index_path, self.data, log=lambda m: None), 0)
        self.assertEqual([p.name for p in self.data.iterdir() if p.name.startswith(".")], [])   # no staging left

    def test_missing_pack_is_reported_and_the_rest_installs(self):
        (self.kit / "componentes" / "bmedit-whisper-cpu-1.bmpkg").unlink()
        self.assertEqual(self.install(), P.EXIT_MISSING)
        self.assertTrue((self.data / "models" / "ggml-medium.bin").is_file())
        self.assertFalse((self.data / "models" / "faster-whisper-medium").exists())

    def test_tampered_pack_installs_nothing_of_that_pack(self):
        f = self.kit / "componentes" / "bmedit-whisper-gpu-1.bmpkg"
        b = bytearray(f.read_bytes())
        b[-200] ^= 1
        f.write_bytes(bytes(b))
        self.assertEqual(self.install(), P.EXIT_BAD)
        self.assertFalse((self.data / "models" / "ggml-medium.bin").exists())
        self.assertTrue((self.data / "library" / "sounds" / "kenney" / "click_001.ogg").is_file())

    def test_pack_rebuilt_with_other_content_is_refused_even_with_a_valid_zip(self):
        (self.src / "ggml-medium.bin").write_bytes(b"EVIL")
        P.build_pack("whisper-gpu", "1", "models", {"ggml-medium.bin": self.src / "ggml-medium.bin"},
                     self.kit / "componentes" / "bmedit-whisper-gpu-1.bmpkg")       # the index next to it is NOT trusted
        self.assertEqual(self.install(), P.EXIT_BAD)
        self.assertFalse((self.data / "models" / "ggml-medium.bin").exists())

    def test_zip_slip_and_extra_members_are_refused(self):
        evil = self.kit / "componentes" / "bmedit-biblioteca-1.bmpkg"
        man = {"schema": "bmedit.pack/1", "name": "biblioteca", "version": "1", "dest": "library",
               "files": {"../../fuera.txt": {"sha256": sha(b"x"), "size": 1}}}
        with zipfile.ZipFile(evil, "w") as z:
            z.writestr("pack.json", json.dumps(man))
            z.writestr("../../fuera.txt", b"x")
        idx = json.loads(self.index_path.read_text(encoding="utf-8"))
        for p in idx["packs"]:
            if p["name"] == "biblioteca":
                p["sha256"], p["size"] = sha(evil.read_bytes()), evil.stat().st_size
        self.index_path.write_text(json.dumps(idx), encoding="utf-8")
        self.assertEqual(self.install(), P.EXIT_BAD)
        self.assertFalse((self.d / "fuera.txt").exists())
        self.assertFalse((self.data / "fuera.txt").exists())

    @unittest.skipUnless(os.name == "nt", "uniones solo en Windows")
    def test_a_junction_planted_in_the_data_folder_stops_the_install(self):
        target = self.d / "otra-parte"
        target.mkdir()
        self.data.mkdir()
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(self.data / "models"), str(target)], capture_output=True)
        if r.returncode != 0:
            self.skipTest("no se pudo crear la union")
        self.assertEqual(self.install(), P.EXIT_BAD)
        self.assertEqual(list(target.iterdir()), [])

    def test_reinstall_replaces_files_and_removes_ones_the_new_version_dropped(self):
        self.assertEqual(self.install(), 0)
        (self.lib / "sounds" / "kenney" / "click_002.ogg").write_bytes(b"OGG2")
        e = P.build_pack("biblioteca", "2", "library", {"sounds/kenney/click_002.ogg": self.lib / "sounds" / "kenney" / "click_002.ogg"},
                         self.kit / "componentes" / "bmedit-biblioteca-2.bmpkg")
        idx = json.loads(self.index_path.read_text(encoding="utf-8"))
        idx["packs"] = [p for p in idx["packs"] if p["name"] != "biblioteca"] + [e]
        self.index_path.write_text(json.dumps(idx), encoding="utf-8")
        self.assertEqual(self.install(), 0)
        self.assertTrue((self.data / "library" / "sounds" / "kenney" / "click_002.ogg").is_file())
        self.assertFalse((self.data / "library" / "sounds" / "kenney" / "click_001.ogg").exists())


class Uninstall(Base):
    def test_removes_only_what_it_installed_and_never_a_folder_with_other_files(self):
        self.assertEqual(self.install(), 0)
        mine = self.data / "library" / "sounds" / "kenney" / "proyecto-del-usuario.mp4"
        mine.write_bytes(b"no tocar")
        ws = self.data / "espacio"
        (ws / "clientes" / "c1").mkdir(parents=True)
        (ws / "clientes" / "c1" / "project.json").write_text("{}", encoding="utf-8")
        self.assertEqual(P.uninstall(self.data, log=lambda m: None), 0)
        self.assertTrue(mine.is_file())
        self.assertTrue((ws / "clientes" / "c1" / "project.json").is_file())
        self.assertFalse((self.data / "models").exists())
        self.assertFalse((self.data / "installed-packs.json").exists())

    def test_clean_uninstall_leaves_no_data_folder(self):
        self.assertEqual(self.install(), 0)
        self.assertEqual(P.uninstall(self.data, log=lambda m: None), 0)
        self.assertFalse(self.data.exists())

    def test_uninstall_without_record_does_nothing(self):
        self.data.mkdir()
        (self.data / "algo.txt").write_text("x", encoding="utf-8")
        self.assertEqual(P.uninstall(self.data, log=lambda m: None), 0)
        self.assertTrue((self.data / "algo.txt").is_file())


class Layout(Base):
    def test_data_root_from_layout(self):
        lay = self.d / "layout.json"
        lay.write_text(json.dumps({"schema": "bmedit.layout/1", "data": "programdata"}), encoding="utf-8")
        self.assertEqual(P.data_root(lay, self.d / "inst", str(self.d / "PD")), self.d / "PD" / "BMEdit")
        lay.write_text(json.dumps({"schema": "bmedit.layout/1", "data": "install"}), encoding="utf-8")
        self.assertEqual(P.data_root(lay, self.d / "inst"), self.d / "inst" / "data")
        for bad in ({"schema": "bmedit.layout/1", "data": "C:/x"}, {"data": "install"}):
            lay.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(P.PackError):
                P.data_root(lay, self.d / "inst", str(self.d / "PD"))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_system_paths_come_from_the_api_not_from_the_environment(self):
        """I-2 (sign-off 2.7): the elevated installer inherits HKCU\Environment, which the user can write. ProgramData and the
        System32 folder (icacls.exe) must not follow ProgramData, PROGRAMDATA, SystemRoot or windir."""
        real_pd = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('CommonApplicationData')"],
                                 capture_output=True, text=True).stdout.strip()
        real_sys = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::SystemDirectory"],
                                  capture_output=True, text=True).stdout.strip()
        fake = str(self.d / "falso")
        saved = {k: os.environ.get(k) for k in ("ProgramData", "PROGRAMDATA", "SystemRoot", "SYSTEMROOT", "windir", "WINDIR")}
        try:
            for k in saved:
                os.environ[k] = fake
            self.assertEqual(os.path.normcase(P.program_data_dir()), os.path.normcase(real_pd))
            self.assertEqual(os.path.normcase(P.system_dir()), os.path.normcase(real_sys))
            self.assertEqual(os.path.normcase(str(P.icacls_path())), os.path.normcase(os.path.join(real_sys, "icacls.exe")))
            lay = self.d / "layout.json"
            lay.write_text(json.dumps({"schema": "bmedit.layout/1", "data": "programdata"}), encoding="utf-8")
            self.assertEqual(os.path.normcase(str(P.data_root(lay, self.d / "inst"))), os.path.normcase(os.path.join(real_pd, "BMEdit")))
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_cli_ignores_a_fake_programdata_in_the_environment(self):
        lay = self.d / "layout.json"
        lay.write_text(json.dumps({"schema": "bmedit.layout/1", "data": "programdata"}), encoding="utf-8")
        fake = self.d / "falso"
        env = {**os.environ, "ProgramData": str(fake), "PROGRAMDATA": str(fake)}
        # verify only reads; with the real (absent or present) ProgramData\BMEdit it must not look inside the fake folder
        (fake / "BMEdit").mkdir(parents=True)
        P._write_json(fake / "BMEdit" / P.RECORD, {"schema": "bmedit.installed-packs/1", "packs": {"plantado": {}}})
        r = subprocess.run([sys.executable, "-I", "-B", str(PACKS_PY), "verify", "--index", str(self.index_path), "--layout", str(lay),
                            "--install-dir", str(self.d / "inst")], capture_output=True, text=True, env=env)
        self.assertNotIn(str(fake), r.stdout + r.stderr)
        self.assertIn("[raiz] " + os.path.join(P.program_data_dir(), "BMEdit"), r.stdout)

    def test_cli_install_verify_uninstall(self):
        lay = self.d / "layout.json"
        lay.write_text(json.dumps({"schema": "bmedit.layout/1", "data": "install"}), encoding="utf-8")
        inst = self.d / "inst"
        inst.mkdir()
        run = lambda *a: subprocess.run([sys.executable, "-I", "-B", str(PACKS_PY), *a], capture_output=True, text=True)
        r = run("install", "--index", str(self.index_path), "--layout", str(lay), "--install-dir", str(inst), "--source", str(self.kit))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((inst / "data" / "models" / "ggml-medium.bin").is_file())
        r = run("verify", "--index", str(self.index_path), "--layout", str(lay), "--install-dir", str(inst))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (inst / "data" / "models" / "ggml-medium.bin").write_bytes(b"cambiado")
        r = run("verify", "--index", str(self.index_path), "--layout", str(lay), "--install-dir", str(inst))
        self.assertEqual(r.returncode, P.EXIT_BAD)
        r = run("uninstall", "--layout", str(lay), "--install-dir", str(inst))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((inst / "data").exists())


if __name__ == "__main__":
    unittest.main()


class ReviewFixes(Base):
    """Review of 2026-11-25 (packs.py): trusted per-file hashes, verify the copy that is extracted, idempotent re-install,
    prune an empty data folder, and the secure data-root decision in per-machine mode."""

    def test_index_carries_the_trusted_per_file_hashes_and_version(self):
        idx = {p["name"]: p for p in json.loads(self.index_path.read_text(encoding="utf-8"))["packs"]}
        self.assertEqual(idx["whisper-gpu"]["files"], {"ggml-medium.bin": sha(b"G" * 5000)})
        self.assertEqual(idx["whisper-gpu"]["version"], "1")

    def test_a_pack_whose_manifest_disagrees_with_the_trusted_index_is_refused(self):
        idx = json.loads(self.index_path.read_text(encoding="utf-8"))
        for p in idx["packs"]:
            if p["name"] == "whisper-gpu":
                p["files"] = {"ggml-medium.bin": "0" * 64}      # what the installer expects differs from what the pack says
        self.index_path.write_text(json.dumps(idx), encoding="utf-8")
        self.assertEqual(self.install(), P.EXIT_BAD)
        self.assertFalse((self.data / "models" / "ggml-medium.bin").exists())

    def test_the_extracted_bytes_come_from_the_verified_copy_not_from_the_source_path(self):
        real_extract = P._extract_verified
        src = self.kit / "componentes" / "bmedit-whisper-gpu-1.bmpkg"
        seen = []

        def spy(pack_file, entry, stage):
            seen.append(Path(pack_file))
            if entry["name"] == "whisper-gpu":
                src.write_bytes(b"cambiado despues de verificar")   # the swap the review describes
            return real_extract(pack_file, entry, stage)
        from unittest import mock
        with mock.patch.object(P, "_extract_verified", side_effect=spy):
            self.assertEqual(self.install(), 0)
        self.assertTrue(all(self.data in p.parents for p in seen))
        self.assertEqual((self.data / "models" / "ggml-medium.bin").read_bytes(), b"G" * 5000)

    def test_reinstall_with_the_same_packs_skips_and_without_componentes_is_not_missing(self):
        self.assertEqual(self.install(), 0)
        mtime = (self.data / "models" / "ggml-medium.bin").stat().st_mtime_ns
        shutil.rmtree(self.kit / "componentes")
        logs = []
        self.assertEqual(P.install(self.index_path, self.kit, self.data, log=logs.append), 0)
        self.assertEqual((self.data / "models" / "ggml-medium.bin").stat().st_mtime_ns, mtime)
        self.assertTrue(any("ya instalado" in m for m in logs))

    def test_uninstall_removes_an_empty_data_folder_even_without_record(self):
        self.data.mkdir()
        (self.data / "models").mkdir()
        self.assertEqual(P.uninstall(self.data, log=lambda m: None), 0)
        self.assertFalse(self.data.exists())

    def test_encrypted_member_is_refused_without_traceback(self):
        f = self.kit / "componentes" / "bmedit-biblioteca-1.bmpkg"
        b = bytearray(f.read_bytes())
        # set the "encrypted" flag bit of the second local header and of its central directory entry
        i = b.find(b"PK\x03\x04", 10)
        b[i + 6] |= 1
        j = b.find(b"PK\x01\x02", b.find(b"PK\x01\x02") + 4)
        b[j + 8] |= 1
        f.write_bytes(bytes(b))
        idx = json.loads(self.index_path.read_text(encoding="utf-8"))
        for p in idx["packs"]:
            if p["name"] == "biblioteca":
                p["sha256"], p["size"] = sha(bytes(b)), len(b)
        self.index_path.write_text(json.dumps(idx), encoding="utf-8")
        self.assertEqual(self.install(), P.EXIT_BAD)
        self.assertTrue((self.data / "models" / "ggml-medium.bin").is_file())   # the other packs still install


class SecureRoot(unittest.TestCase):
    """Per-machine data root decisions (the real ACL calls need an administrator; they run in the admin acceptance)."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="bmedit-root-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.calls = []
        self.ops = {"owner": lambda p: self.owner, "create": lambda p: (self.calls.append(("create", p)), p.mkdir())[0],
                    "lock": lambda p: self.calls.append(("lock", p))}

    def test_missing_root_is_created_with_the_secure_descriptor(self):
        self.owner = None
        r = self.d / "BMEdit"
        P.secure_root(r, log=lambda m: None, ops=self.ops)
        self.assertEqual(self.calls, [("create", r)])

    def test_root_owned_by_a_user_is_moved_aside_and_recreated(self):
        r = self.d / "BMEdit"
        (r / "models").mkdir(parents=True)
        (r / "models" / "plantado.bin").write_bytes(b"x")
        self.owner = "S-1-5-21-1-2-3-1001"
        P.secure_root(r, log=lambda m: None, ops=self.ops)
        self.assertEqual(self.calls, [("create", r)])
        aside = [p for p in self.d.iterdir() if p.name.startswith("BMEdit.apartado-")]
        self.assertEqual(len(aside), 1)
        self.assertTrue((aside[0] / "models" / "plantado.bin").is_file())
        self.assertEqual(list(r.iterdir()), [])

    def test_root_owned_by_administrators_is_relocked_not_moved(self):
        r = self.d / "BMEdit"
        r.mkdir()
        self.owner = "S-1-5-32-544"
        P.secure_root(r, log=lambda m: None, ops=self.ops)
        self.assertEqual(self.calls, [("lock", r)])
        self.assertTrue(r.is_dir())

    @unittest.skipUnless(os.name == "nt", "uniones solo en Windows")
    def test_root_that_is_a_junction_is_moved_aside_without_touching_its_target(self):
        target = self.d / "sistema"
        target.mkdir()
        (target / "importante.txt").write_text("x", encoding="utf-8")
        r = self.d / "BMEdit"
        if subprocess.run(["cmd", "/c", "mklink", "/J", str(r), str(target)], capture_output=True).returncode:
            self.skipTest("no se pudo crear la union")
        self.owner = "S-1-5-32-544"
        P.secure_root(r, log=lambda m: None, ops=self.ops)
        self.assertEqual(self.calls, [("create", r)])
        self.assertTrue((target / "importante.txt").is_file())
        self.assertFalse(P.is_reparse(r))
