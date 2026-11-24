import os
import subprocess
import unittest

from tests import support as S
from bmedit import paths
from bmedit.paths import PathError

BS = chr(92)  # backslash, built explicitly so no tool/escape layer can alter it


class HostilePaths(unittest.TestCase):
    HOSTILE = [f"..{BS}..{BS}x", "../x", "a/../../x", f"C:{BS}Windows{BS}x", "C:x", f"{BS}{BS}127.0.0.1{BS}c${BS}x",
               "//server/share/x", "/etc/passwd", "x.mp4:stream", "CON", "nul.txt", "com1", "LPT9.mp4", "a.mp4.", "a.mp4 ",
               "a|b", "a?b", "a*b", 'a"b', "a\x00b", "", f"{BS}{BS}?{BS}C:{BS}x", f"{BS}{BS}.{BS}pipe{BS}x"]

    def test_safe_join_rejects_hostile(self):
        root = S.tmpdir("paths1")
        for h in self.HOSTILE:
            with self.subTest(h=h), self.assertRaises(PathError):
                paths.safe_join(root, h)

    def test_safe_join_accepts_normal(self):
        root = S.tmpdir("paths2")
        p = paths.safe_join(root, "raw/clip 1 (final).mp4")
        self.assertTrue(paths.is_inside(root, p))

    def test_confine_rejects_unc_and_outside(self):
        root = S.tmpdir("paths3")
        for bad in (f"{BS}{BS}127.0.0.1{BS}c${BS}x", f"C:{BS}Windows{BS}win.ini"):
            with self.subTest(bad=bad), self.assertRaises(PathError):
                paths.confine(root, bad)

    def test_symlink_and_junction_rejected(self):
        root = S.tmpdir("paths4")
        outside = S.tmpdir("paths4-outside")
        (outside / "secret.txt").write_text("x")
        (root / "raw").mkdir()
        link = root / "raw" / "junc"
        made = False
        if os.name == "nt":
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, shell=False)
            made = r.returncode == 0
        else:
            os.symlink(outside, link)
            made = True
        if not made:
            self.skipTest("no se pudo crear el enlace en este entorno")
        self.assertTrue(paths.is_reparse(link))
        with self.assertRaises(PathError):
            paths.safe_join(root, "raw/junc/secret.txt")
        with self.assertRaises(PathError):
            paths.confine(root, str(link / "secret.txt"))
        os.rmdir(link)  # removes the junction only, never the target

    def test_local_root_rules(self):
        with self.assertRaises(PathError):
            paths.check_local_root(f"{BS}{BS}server{BS}share")
        with self.assertRaises(PathError):
            paths.check_local_root("relative/dir")
        with self.assertRaises(PathError):
            paths.check_local_root(str(S.TMP_ROOT / "no-existe-xyz"))
        self.assertTrue(paths.check_local_root(str(S.tmpdir("paths5"))).is_dir())

    def test_sanitize_filename(self):
        self.assertEqual(paths.sanitize_filename("a'b,c;[0]=%.mp4"), "a-b-c-0-.mp4")
        self.assertTrue(paths.sanitize_filename("CON.mp4").startswith("_"))
        self.assertEqual(paths.sanitize_filename(f"..{BS}..{BS}x.mp4"), "x.mp4")
        self.assertEqual(paths.sanitize_filename("***"), "clip")
        self.assertLessEqual(len(paths.sanitize_filename("a" * 400 + ".mp4")), 120)

    def test_slug(self):
        for bad in ("Cliente", "a b", "../x", "-a", "con", "a" * 80, "a/b"):
            with self.subTest(bad=bad), self.assertRaises(PathError):
                paths.check_slug(bad)
        self.assertEqual(paths.check_slug("panaderia-la-espiga"), "panaderia-la-espiga")


if __name__ == "__main__":
    unittest.main()
