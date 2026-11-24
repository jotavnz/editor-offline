import copy
import json
import shutil
import unittest
from pathlib import Path

from tests import support as S
from bmedit import schema, styles
from bmedit.styles import StyleError, Workspace

BASE = styles.APP_STYLES / "base-barketing"
GABRIEL = styles.APP_STYLES / "oficina-fcb" / "gabriel-cache"


def clone_pack(name, mutate):
    d = S.tmpdir("pack-" + name) / name
    shutil.copytree(BASE, d, ignore=shutil.ignore_patterns("sfx"))
    data = json.loads((d / "style.json").read_text(encoding="utf-8"))
    data["id"] = name
    mutate(data)
    (d / "style.json").write_text(json.dumps(data), encoding="utf-8")
    return d


class Packs(unittest.TestCase):
    def test_shipped_packs_validate(self):
        a = styles.load_pack(BASE)
        g = styles.load_pack(GABRIEL)
        self.assertEqual(sorted(g.data["formats"]), ["A", "E", "F"])
        self.assertIn("hablado", a.data["formats"])

    def test_filter_injection_rejected(self):
        d = clone_pack("inj", lambda s: s["quality"]["denoise"].update(filter="hqdn3d,movie=C:/secret.mp4"))
        with self.assertRaises(StyleError):
            styles.load_pack(d)

    def test_font_family_injection_rejected(self):
        d = clone_pack("fam", lambda s: s["subtitles"].update(font_family="Inter,{" + chr(92) + "an9}"))
        with self.assertRaises(StyleError):
            styles.load_pack(d)

    def test_unknown_field_and_bad_values_rejected(self):
        for name, mut in (("unk", lambda s: s.update(evil=1)),
                          ("rng", lambda s: s["silence"].update(noise_db=5)),
                          ("sch", lambda s: s.update(schema="bmedit.style/2")),
                          ("fnt", lambda s: s["subtitles"].update(font="../../../Windows/Fonts/arial.ttf"))):
            with self.subTest(name), self.assertRaises(StyleError):
                styles.load_pack(clone_pack(name, mut))

    def test_id_must_match_folder(self):
        d = clone_pack("idm", lambda s: None)
        data = json.loads((d / "style.json").read_text(encoding="utf-8"))
        data["id"] = "otro"
        (d / "style.json").write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(StyleError):
            styles.load_pack(d)

    def test_p4_office_pack_only_in_office_workspace(self):
        agency = S.make_workspace("agency", name="a1")
        office = S.make_workspace("office", owner="cache", name="o1")
        with self.assertRaises(StyleError):
            styles.resolve_pack("gabriel-cache", agency)
        self.assertEqual(styles.resolve_pack("gabriel-cache", office, "cache").id, "gabriel-cache")
        self.assertEqual(styles.resolve_pack("base-barketing", agency).id, "base-barketing")
        self.assertNotIn("gabriel-cache", [p.id for p in styles.list_packs(agency)])

    def test_hostile_pack_ids(self):
        ws = S.make_workspace("agency", name="a2")
        BS = chr(92)
        for bad in ("../x", f"..{BS}..{BS}y", "a/b", f"C:{BS}x", "BASE"):
            with self.subTest(bad=bad), self.assertRaises(Exception):
                styles.resolve_pack(bad, ws)

    def test_workspace_root_must_be_local_dir(self):
        with self.assertRaises(Exception):
            Workspace("x", "agency", chr(92) * 2 + "server" + chr(92) + "share")

    def test_schema_validator_basics(self):
        sch = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer", "minimum": 1}}, "additionalProperties": False}
        self.assertEqual(schema.errors_for({"a": 2}, sch), [])
        self.assertTrue(schema.errors_for({"a": 0}, sch))
        self.assertTrue(schema.errors_for({}, sch))
        self.assertTrue(schema.errors_for({"a": 1, "b": 1}, sch))
        self.assertTrue(schema.errors_for({"a": True}, sch))


if __name__ == "__main__":
    unittest.main()
