"""Security sign-off Q-11: the reference analysis keeps its extracted audio (ref.wav) inside the workspace
(referencias/borradores/<temp>), never in %TEMP%, so a crash cannot leave client audio outside the workspace."""
import io
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import reference, serve


class ReferenceWorkRoot(unittest.TestCase):
    def test_run_reference_passes_the_confined_stage_as_work_root(self):
        root = S.tmpdir("ref-workroot")
        seen = {}

        def fake(video, stage, **kw):
            seen.update(stage=stage, kw=kw)
            raise RuntimeError("alto")
        srv = serve.Server(io.BytesIO(), io.BytesIO())
        job = mock.Mock(ws=mock.Mock(root=root), params={"_clip": "x"})
        with mock.patch.object(reference, "style_from_reference", side_effect=fake), \
                mock.patch.object(srv, "_workspace_clip", return_value=str(root / "r.mp4")):
            with self.assertRaises(RuntimeError):
                srv._run_reference(job, lambda *a: None)
        self.assertEqual(seen["kw"].get("work_root"), seen["stage"])
        drafts = (root / serve.DRAFTS_DIR).resolve()
        self.assertEqual(Path(seen["stage"]).resolve().parent, drafts)


if __name__ == "__main__":
    unittest.main()
