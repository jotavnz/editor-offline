"""Task 3.5: the edit package carries an OpenTimelineIO timeline (edicion.otio) with the kept spans of the source, and the
subtitles of the package use the person's corrected words."""
import json
import unittest

from tests.test_edit import make_project
from tests.test_serve import Client, make_home
from bmedit import edit, otio


def walk(node):
    yield node
    for k in ("tracks", "children"):
        v = node.get(k) if isinstance(node, dict) else None
        if isinstance(v, dict):
            yield from walk(v)
        elif isinstance(v, list):
            for c in v:
                yield from walk(c)


class Build(unittest.TestCase):
    def test_timeline_structure_and_frames(self):
        pr = make_project("otio-build")
        tl = otio.build(pr, edit.corrected_words(pr))
        self.assertEqual(tl["OTIO_SCHEMA"], "Timeline.1")
        stack = tl["tracks"]
        self.assertEqual(stack["OTIO_SCHEMA"], "Stack.1")
        v, a = stack["children"]
        self.assertEqual((v["OTIO_SCHEMA"], v["kind"], a["kind"]), ("Track.1", "Video", "Audio"))
        self.assertEqual(len(v["children"]), 2)                          # keep: [0, 1.4] and [1.9, 6.0]
        r = v["children"][1]["source_range"]
        self.assertEqual((r["start_time"]["value"], r["duration"]["value"], r["start_time"]["rate"]), (57.0, 123.0, 30.0))
        total = sum(c["source_range"]["duration"]["value"] for c in v["children"])
        self.assertEqual(total, round(1.4 * 30) + round(6.0 * 30) - round(1.9 * 30))
        ref = v["children"][0]["media_references"]["DEFAULT_MEDIA"]
        self.assertEqual(ref["OTIO_SCHEMA"], "ExternalReference.1")
        self.assertTrue(ref["target_url"].startswith("file:///") and ref["target_url"].endswith("/raw/clip.mp4"), ref["target_url"])
        self.assertEqual(ref["available_range"]["duration"]["value"], 180.0)
        self.assertEqual([m["OTIO_SCHEMA"] for m in v["markers"]], ["Marker.2"])
        self.assertEqual(v["markers"][0]["marked_range"]["start_time"]["value"], 42.0)   # the cut at 1.4 s of the source
        # every node names a known OTIO schema, and the file is plain JSON
        known = {"Timeline.1", "Stack.1", "Track.1", "Clip.2"}
        self.assertTrue(all(n["OTIO_SCHEMA"] in known for n in walk(tl)))
        json.loads(json.dumps(tl))

    def test_corrected_words_travel_in_the_metadata(self):
        pr = make_project("otio-words")
        edit.apply(pr, 0, [{"op": "word.text", "i": 6, "text": "Rasasi"}])
        tl = otio.build(pr, edit.corrected_words(pr))
        self.assertEqual(tl["metadata"]["bmedit"]["words"][6]["word"], "Rasasi")


class ExportPackage(unittest.TestCase):
    def test_export_writes_otio_and_srt_with_corrections(self):
        home, root = make_home("serve-otio")
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            jid = c.ok("job.start", {"kind": "auto", "source": {"kind": "test_clip"}, "owner": "cliente-demo", "name": "paquete",
                                     "style": "base-barketing", "format": "hablado"})["job_id"]
            pid = c.until_event("job.done", jid, timeout=240)["result"]["project_id"]
            c.ok("edit.apply", {"project_id": pid, "base_rev": 0, "ops": [{"op": "word.text", "i": 1, "text": "Amigazos"}]})
            j2 = c.ok("project.rerender", {"project_id": pid})["job_id"]
            c.until_event("job.done", j2, timeout=240)
            c.ok("project.export", {"project_id": pid, "approve": True}, timeout=120)
            pkg = next((root / "clientes" / "cliente-demo" / "videos").glob("*-paquete")) / "final" / "paquete-paquete"
            tl = json.loads((pkg / "edicion.otio").read_text(encoding="utf-8"))
            self.assertEqual(tl["OTIO_SCHEMA"], "Timeline.1")
            self.assertGreaterEqual(len(tl["tracks"]["children"][0]["children"]), 1)
            self.assertIn("AMIGAZOS", (pkg / "subtitulos.srt").read_text(encoding="utf-8").upper())
            self.assertEqual(c.bad_lines, [])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
