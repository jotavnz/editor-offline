"""Phase 2 task 2.4, engine side: the 540p proxy with a short GOP for the review player (ADR-005), the 3 hook candidates and
choosing one (project.hook), and needs_render when the chosen hook is not in the draft yet."""
import io
import json
import os
import unittest
from unittest import mock

from tests import support as S
from tests.test_serve import AUTO, make_home
from bmedit import proc, project, proxy, serve


def _keyframe_gaps(path):
    r = proc.run([proc.ffprobe_path(), "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=key_frame",
                  "-of", "csv=p=0", "file:" + os.path.abspath(path)], timeout=120)
    flags = [ln.strip().startswith("1") for ln in r.stdout.splitlines() if ln.strip()]
    keys = [i for i, k in enumerate(flags) if k]
    return len(flags), [b - a for a, b in zip(keys, keys[1:])]


class ProxyUnit(unittest.TestCase):
    def test_proxy_is_540_short_side_short_gop_and_cached(self):
        d = S.tmpdir("proxy-unit")
        src = S.make_clip(d / "src.mp4", seconds=6, size="720x1280")
        out = d / "work" / "proxy.mp4"
        out.parent.mkdir()
        info = proxy.ensure_proxy(src, out, fps=30)
        self.assertTrue(out.is_file())
        self.assertFalse(info["reused"])
        self.assertEqual((info["w"], info["h"]), (540, 960))
        frames, gaps = _keyframe_gaps(out)
        self.assertGreater(frames, 100)
        self.assertLessEqual(max(gaps), proxy.GOP)                      # a seek lands on a key frame within 0.5 s
        again = proxy.ensure_proxy(src, out, fps=30)
        self.assertTrue(again["reused"])
        self.assertFalse(list(out.parent.glob("*.tmp*")))              # no half-written file left

    def test_small_sources_are_not_upscaled_and_horizontal_keeps_its_shape(self):
        d = S.tmpdir("proxy-unit-small")
        small = S.make_clip(d / "s.mp4", seconds=2, size="360x640")
        info = proxy.ensure_proxy(small, d / "p1.mp4", fps=30)
        self.assertEqual((info["w"], info["h"]), (360, 640))
        wide = S.make_clip(d / "w.mp4", seconds=2, size="1280x720")
        info = proxy.ensure_proxy(wide, d / "p2.mp4", fps=30)
        self.assertEqual((info["w"], info["h"]), (960, 540))


class ServeReview(unittest.TestCase):
    """A real pass (test clip + deterministic transcription) through the daemon object, then proxy and hook."""

    @classmethod
    def setUpClass(cls):
        cls.home, cls.root = make_home("serve-review-24")
        cls.env = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(cls.home), "BMEDIT_IPC_FAKE_ASR": "1"})
        cls.env.start()
        cls.srv = serve.Server(io.BytesIO(), io.BytesIO(), dev=True)
        cls.srv.m_ws_open({"workspace_id": "agencia-test"})
        j = cls.srv.m_job_start(dict(AUTO, name="revision"))
        cls.srv.jobs[j["job_id"]].thread.join(timeout=600)
        cls.pid = next(p["project_id"] for p in cls.srv.m_project_list({})["projects"] if p["slug"] == "revision")

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def test_project_proxy(self):
        r = self.srv.m_project_proxy({"project_id": self.pid})
        self.assertTrue(r["proxy"]["rel"].endswith("work/proxy.mp4"))
        self.assertTrue(os.path.isfile(r["proxy"]["abs"]))
        self.assertAlmostEqual(r["duration"], 8.0, delta=0.2)
        self.assertEqual((r["w"], r["h"]), (360, 640))
        self.assertIn("keep", r)
        self.assertTrue(self.srv.m_project_proxy({"project_id": self.pid})["reused"])
        g = self.srv.m_project_get({"project_id": self.pid})
        self.assertEqual(g["files"]["proxy"]["rel"], r["proxy"]["rel"])
        with self.assertRaises(serve.RpcError):
            self.srv.m_project_proxy({"project_id": "00000000-0000-4000-8000-000000000000"})

    def test_hook_candidates_and_choice(self):
        g = self.srv.m_project_get({"project_id": self.pid})
        self.assertTrue(g["hook_on_screen"])
        cands = g["hook"]["candidates"]
        self.assertGreaterEqual(len(cands), 2)
        self.assertLessEqual(len(cands), 3)
        for c in cands:
            self.assertTrue({"text", "score", "reason", "start", "end"} <= set(c))
        self.assertFalse(g["needs_render"])
        pick = len(cands) - 1
        r = self.srv.m_project_hook({"project_id": self.pid, "choice": pick})
        self.assertEqual(r["hook"]["source"], "chosen")
        self.assertEqual(r["hook"]["text"], cands[pick]["text"])
        self.assertTrue(r["needs_render"])
        self.assertTrue(self.srv.m_project_get({"project_id": self.pid})["needs_render"])
        with self.assertRaises(serve.RpcError) as cm:
            self.srv.m_project_hook({"project_id": self.pid, "choice": 7})
        self.assertEqual(cm.exception.code, "E_NOT_FOUND")
        # the re-render puts the chosen hook in the draft and clears the pending flag
        j = self.srv.m_project_rerender({"project_id": self.pid})
        self.srv.jobs[j["job_id"]].thread.join(timeout=600)
        g = self.srv.m_project_get({"project_id": self.pid})
        self.assertEqual(g["hook"]["source"], "chosen")
        self.assertEqual(g["hook"]["text"].replace("\n", " "), cands[pick]["text"])
        self.assertFalse(g["needs_render"])
        self.assertEqual(g["status"], "draft")

    def test_hook_schema_is_closed(self):
        self.assertTrue(serve.schema.errors_for({"project_id": self.pid, "choice": 0, "text": "x"}, serve.SCHEMAS["project.hook"]))
        self.assertTrue(serve.schema.errors_for({"project_id": self.pid, "choice": -1}, serve.SCHEMAS["project.hook"]))
        self.assertTrue(serve.schema.errors_for({"project_id": "x", "choice": 0}, serve.SCHEMAS["project.hook"]))
        self.assertFalse(serve.schema.errors_for({"project_id": self.pid, "choice": 2}, serve.SCHEMAS["project.hook"]))


if __name__ == "__main__":
    unittest.main()
