"""Security sign-off Q-10: exporting again moves the previous edit package to final/_anteriores (nothing is deleted),
stale .export-* staging folders from a crashed engine are removed at the next export, and a failed export restores
every step it can."""
import datetime
import os
import unittest
from unittest import mock

from tests import support as S
from bmedit import auto, export, project

TODAY = datetime.date(2026, 11, 24)


class ExportArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        clip = S.make_clip(S.tmpdir("export-archive") / "a.mp4", seconds=6)
        ws = S.make_workspace("agency", name="export-archive-ws")
        cls.res = auto.run_auto(clip, ws, "cliente-demo", "archivo", "hablado", "base-barketing", today=TODAY,
                                backend=S.fake_backend_for_bursts(6), report=False)

    def _again(self, when):
        p = project.load(self.res["project_dir"])
        p.data["status"] = "draft"
        project.save(p)
        return export.export_project(p.dir, approved=True, now=when)

    def test_previous_package_goes_to_anteriores_and_stale_staging_is_cleaned(self):
        r1 = self._again(datetime.datetime(2026, 11, 24, 10, 0, 0))
        final = project.load(self.res["project_dir"]).dir / "final"
        (final / f"archivo-paquete" / "nota-del-editor.txt").write_text("mia", encoding="utf-8")
        stale = final / ".export-crash123"
        stale.mkdir()
        (stale / "new.mp4").write_bytes(b"0" * 1024)
        keep = final / "otra-carpeta"
        keep.mkdir(exist_ok=True)
        self._again(datetime.datetime(2026, 11, 24, 11, 0, 0))
        old_pkgs = [p for p in (final / "_anteriores").iterdir() if p.is_dir() and p.name.endswith("-paquete")]
        with_note = [p for p in old_pkgs if (p / "nota-del-editor.txt").is_file()]
        self.assertEqual(len(with_note), 1)
        self.assertEqual((with_note[0] / "nota-del-editor.txt").read_text(encoding="utf-8"), "mia")
        self.assertTrue(with_note[0].name.startswith("archivo-261124-110000"))
        self.assertTrue((final / "archivo-paquete" / "cortes.json").is_file())
        self.assertFalse(stale.exists())
        self.assertTrue(keep.is_dir())
        self.assertEqual([p.name for p in final.iterdir() if p.name.startswith(".export-")], [])
        self.assertTrue(os.path.isfile(r1["final"]))

    def test_failed_export_restores_movie_and_package(self):
        self._again(datetime.datetime(2026, 11, 24, 12, 0, 0))
        final = project.load(self.res["project_dir"]).dir / "final"
        movie = (final / "archivo.mp4").read_bytes()
        with mock.patch.object(project, "save", side_effect=OSError("disco")):
            with self.assertRaises(OSError):
                self._again_no_save(datetime.datetime(2026, 11, 24, 13, 0, 0))
        self.assertEqual((final / "archivo.mp4").read_bytes(), movie)
        self.assertTrue((final / "archivo-paquete" / "cortes.json").is_file())
        self.assertEqual([p.name for p in final.iterdir() if p.name.startswith(".export-")], [])

    def _again_no_save(self, when):
        p = project.load(self.res["project_dir"])
        p.data["status"] = "draft"
        with open(p.dir / "project.json", "w", encoding="utf-8") as f:   # status draft without project.save (patched)
            import json
            json.dump(p.data, f)
        return export.export_project(p.dir, approved=True, now=when)


if __name__ == "__main__":
    unittest.main()
