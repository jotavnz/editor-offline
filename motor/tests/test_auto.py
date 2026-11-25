import datetime
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from tests import support as S
from bmedit import auto, export, guard, media, project, review

BS = chr(92)
TODAY = datetime.date(2026, 11, 24)


def no_word_split(keep, words):
    for s, e in keep:
        for w in words:
            if w["start"] + 0.01 < s < w["end"] - 0.01 or w["start"] + 0.01 < e < w["end"] - 0.01:
                return False
    return True


class AutoPass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = S.tmpdir("auto-src")
        cls.src = S.make_clip(d / "a'b,c;[0]=100%.mp4", seconds=12)
        cls.sha = media.sha256_file(cls.src)
        cls.ws = S.make_workspace("agency", name="auto-ws")
        guard.events.clear()
        guard.install()
        try:
            cls.res = auto.run_auto(cls.src, cls.ws, "cliente-demo", "prueba", "hablado", "base-barketing",
                                    today=TODAY, backend=S.fake_backend_for_bursts(), hook_text="Hola " + BS + "N{" + BS + "an9}mundo")
        finally:
            cls.events = list(guard.events)
            guard.uninstall()
        cls.proj = project.load(cls.res["project_dir"])

    def test_no_network_attempts(self):
        self.assertEqual(self.events, [])

    def test_p1_raw_unchanged_and_source_untouched(self):
        entry = self.proj.data["sources"][0]
        self.assertEqual(media.sha256_file(self.proj.dir / entry["path"]), entry["sha256"])
        self.assertEqual(entry["sha256"], self.sha)
        self.assertEqual(media.sha256_file(self.src), self.sha)

    def test_p2_duration_equals_kept_spans(self):
        keep = self.res["keep"]
        expected = sum(e - s for s, e in keep)
        self.assertAlmostEqual(self.res["duration_out"], expected, places=3)
        m = review.measure_output(self.proj.work / "draft.mp4")
        self.assertAlmostEqual(m["duration"], expected, delta=0.1)

    def test_loudness_and_peak(self):
        m = self.proj.data["review"]["measured"]
        self.assertAlmostEqual(m["lufs"], -14.0, delta=0.5)
        self.assertLessEqual(m["true_peak"], -1.0 + 0.05)

    def test_p3_subtitles_inside_kept_spans_in_order(self):
        words = json.loads((self.proj.work / "words.json").read_text(encoding="utf-8"))["words"]
        keep = [(k["start"], k["end"]) for k in self.proj.data["keep"]]
        self.assertTrue(no_word_split(keep, words))
        events = [l for l in (self.proj.work / "subs.ass").read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue") and ",Sub," in l]
        starts = []
        for l in events:
            h, m, s = l.split(",")[1].split(":")
            starts.append(int(h) * 3600 + int(m) * 60 + float(s))
        self.assertEqual(starts, sorted(starts))
        self.assertLessEqual(starts[-1], self.res["duration_out"] + 0.05)

    def test_hostile_hook_escaped_and_project_valid(self):
        text = (self.proj.work / "subs.ass").read_text(encoding="utf-8")
        self.assertNotIn("an9", text.replace("/an9", ""))
        self.assertEqual(self.proj.data["status"], "draft")
        self.assertTrue(self.proj.data["cuts"])
        self.assertTrue(all("reason" in c for c in self.proj.data["cuts"]))
        self.assertIn("transcribe_s", self.res["timings"])

    def test_graph_only_allowed_filters(self):
        from bmedit import render
        self.assertLessEqual(set(self.proj.data["review"]["render"]["graph_filters"]), render.ALLOWED_FILTERS)

    def test_existing_project_is_not_reprocessed(self):
        with self.assertRaises(FileExistsError):
            auto.run_auto(self.src, self.ws, "cliente-demo", "prueba", "hablado", "base-barketing", today=TODAY,
                          backend=S.fake_backend_for_bursts())

    def test_export_versions_and_requires_approval(self):
        with self.assertRaises(export.ExportError):
            export.export_project(self.proj.dir, approved=False)
        r1 = export.export_project(self.proj.dir, approved=True, now=datetime.datetime(2026, 11, 24, 10, 0, 0))
        self.assertTrue(Path(r1["final"]).is_file())
        self.assertTrue((Path(r1["package"]) / "cortes.json").is_file())
        p = project.load(self.proj.dir)
        p.data["status"] = "draft"
        project.save(p)
        export.export_project(self.proj.dir, approved=True, now=datetime.datetime(2026, 11, 24, 10, 5, 0),
                              profile="draft", resolution="720", fps=24)
        from bmedit.media import probe_summary
        info = probe_summary(r1["final"])
        self.assertEqual(min(info["w"], info["h"]), 720)
        self.assertEqual(info["fps"], 24)
        self.assertEqual(len(list((self.proj.dir / "final" / "_anteriores").glob("*.mp4"))), 1)


class OtherCases(unittest.TestCase):
    def test_retake_is_removed_with_reason(self):
        d = S.tmpdir("auto-retake")
        clip = S.make_clip(d / "c.mp4", seconds=12)
        ws = S.make_workspace("agency", name="retake-ws")
        res = auto.run_auto(clip, ws, "cliente-demo", "toma", "hablado", "base-barketing", today=TODAY,
                            backend=S.fake_backend_for_bursts(repeat_first=True))
        p = project.load(res["project_dir"])
        self.assertTrue(any("retake" in c["reason"] for c in p.data["cuts"]))

    def test_office_format_f_without_voice_uses_hook_and_no_transcription(self):
        d = S.tmpdir("auto-f")
        clip = S.make_clip(d / "f.mp4", seconds=5, audio=False)
        ws = S.make_workspace("office", owner="cache", name="off-ws")
        called = []

        def backend(*a):
            called.append(1)
            return {"segments": [], "words": []}
        res = auto.run_auto(clip, ws, "cache", "producto", "F", "gabriel-cache", today=TODAY, backend=backend, hook_text="No compliments today")
        self.assertEqual(called, [])
        p = project.load(res["project_dir"])
        self.assertEqual(p.data["status"], "draft")
        self.assertAlmostEqual(res["duration_out"], 5.0, delta=0.1)
        self.assertIn("No compliments today", (p.work / "subs.ass").read_text(encoding="utf-8"))

    def test_agency_workspace_cannot_use_office_style(self):
        d = S.tmpdir("auto-p4")
        clip = S.make_clip(d / "c.mp4", seconds=3)
        ws = S.make_workspace("agency", name="p4-ws")
        with self.assertRaises(Exception):
            auto.run_auto(clip, ws, "cliente-demo", "x", "A", "gabriel-cache", today=TODAY, backend=S.fake_backend_for_bursts())
        base = ws.root / "clientes" / "cliente-demo" / "videos"
        self.assertFalse(base.exists() and any(base.iterdir()))


if __name__ == "__main__":
    unittest.main()
