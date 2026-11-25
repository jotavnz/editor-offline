"""Task 3.E1: the style editor's engine side (ADR-018 §1): duplicate, save with base_version, history, restore, field errors,
schema conversion. The app's own packs are never edited; nothing is fixed silently."""
import json
import os
import subprocess
import unittest

from tests import support as S
from bmedit import style_edit as E, styles


def ws_of(name, kind="agency", owners=("cliente-uno",)):
    root = S.tmpdir(name) / "espacio"
    for o in owners:
        (root / ("clientes" if kind == "agency" else "marcas") / o).mkdir(parents=True)
    return styles.Workspace("w", kind, root)


class Edit(unittest.TestCase):
    def setUp(self):
        self.ws = ws_of(f"style-{self._testMethodName}"[:50])

    def dup(self):
        return E.duplicate(self.ws, "base-barketing", "mi-estilo", "Mi estilo")

    def test_app_pack_is_read_only_and_duplicates_into_the_workspace(self):
        g = E.get(self.ws, "base-barketing")
        self.assertEqual((g["editable"], g["origin"]), (False, "app"))
        with self.assertRaisesRegex(E.StyleEditError, "duplique"):
            E.save(self.ws, "base-barketing", g["version"], g["data"])
        r = self.dup()
        self.assertEqual(r, {"style_id": "mi-estilo", "name": "Mi estilo", "version": "1.0.0", "location": "estilos-video/mi-estilo"})
        pack = self.ws.root / "estilos-video" / "mi-estilo"
        self.assertTrue((pack / "fonts" / "Inter-Medium.ttf").is_file())
        d = json.loads((pack / "style.json").read_text(encoding="utf-8"))
        self.assertEqual(d["provenance"]["duplicated_from"], f"base-barketing@{g['version']}")
        g2 = E.get(self.ws, "mi-estilo")
        self.assertEqual((g2["editable"], g2["origin"]), (True, "workspace"))
        with self.assertRaises(FileExistsError):
            self.dup()
        with self.assertRaises(FileExistsError):                 # an id the app already uses is refused too
            E.duplicate(self.ws, "base-barketing", "base-barketing", "Otra")

    def test_save_bumps_version_keeps_history_and_restores(self):
        self.dup()
        g = E.get(self.ws, "mi-estilo")
        data = g["data"]
        data["subtitles"]["y"] = 0.75
        r = E.save(self.ws, "mi-estilo", "1.0.0", data)
        self.assertEqual((r["version"], r["previous"]), ("1.0.1", "1.0.0"))
        pack = self.ws.root / "estilos-video" / "mi-estilo"
        self.assertTrue((pack / "historial" / "1.0.0.json").is_file())
        self.assertEqual(E.get(self.ws, "mi-estilo")["data"]["subtitles"]["y"], 0.75)
        self.assertEqual([h["version"] for h in E.history(self.ws, "mi-estilo")], ["1.0.0"])
        with self.assertRaises(E.StyleConflict):
            E.save(self.ws, "mi-estilo", "1.0.0", data)
        r = E.restore(self.ws, "mi-estilo", "1.0.0", "1.0.1")
        self.assertEqual(r["version"], "1.0.2")
        self.assertEqual(E.get(self.ws, "mi-estilo")["data"]["subtitles"]["y"], 0.6)
        self.assertEqual([h["version"] for h in E.history(self.ws, "mi-estilo")], ["1.0.1", "1.0.0"])

    def test_out_of_range_values_are_refused_per_field_and_nothing_changes(self):
        self.dup()
        pack = self.ws.root / "estilos-video" / "mi-estilo"
        before = (pack / "style.json").read_bytes()
        data = E.get(self.ws, "mi-estilo")["data"]
        data["subtitles"]["size_pct_w"] = 40
        data["subtitles"]["max_words"] = 9
        with self.assertRaises(E.StyleFields) as cm:
            E.save(self.ws, "mi-estilo", "1.0.0", data)
        paths = [e["path"] for e in cm.exception.errors]
        self.assertIn("$.subtitles.size_pct_w", paths)
        self.assertIn("$.subtitles.max_words", paths)
        self.assertEqual((pack / "style.json").read_bytes(), before)
        self.assertFalse((pack / "historial").exists() and any((pack / "historial").iterdir()))
        data = E.get(self.ws, "mi-estilo")["data"]
        data["subtitles"]["font"] = "fonts/no-existe.ttf"          # schema-valid, but the pack cannot be used
        with self.assertRaisesRegex(E.StyleEditError, "no se pudo usar"):
            E.save(self.ws, "mi-estilo", "1.0.0", data)
        self.assertEqual(json.loads((pack / "style.json").read_text(encoding="utf-8"))["subtitles"]["font"], "fonts/Inter-Medium.ttf")
        data["subtitles"]["font"] = "fonts/Inter-Medium.ttf"
        data["id"] = "otro"
        with self.assertRaisesRegex(E.StyleEditError, "id"):
            E.save(self.ws, "mi-estilo", E.get(self.ws, "mi-estilo")["version"], data)
        data["id"] = "mi-estilo"
        data["extra"] = 1
        with self.assertRaises(E.StyleFields):
            E.save(self.ws, "mi-estilo", E.get(self.ws, "mi-estilo")["version"], data)

    def test_saving_an_unreviewed_style_records_the_review(self):
        self.dup()
        pack = self.ws.root / "estilos-video" / "mi-estilo"
        d = json.loads((pack / "style.json").read_text(encoding="utf-8"))
        d["provenance"]["review"] = "sin revisar"
        (pack / "style.json").write_text(json.dumps(d), encoding="utf-8")
        self.assertFalse(E.get(self.ws, "mi-estilo")["reviewed"])
        E.save(self.ws, "mi-estilo", "1.0.0", E.get(self.ws, "mi-estilo")["data"], mark_reviewed=True)
        self.assertTrue(E.get(self.ws, "mi-estilo")["reviewed"])

    def test_schema_versions(self):
        g = E.get(self.ws, "base-barketing")["data"]
        old = dict(g)
        old.pop("schema")
        self.assertEqual(E.migrate(old)["schema"], "bmedit.style/1")
        with self.assertRaisesRegex(E.StyleEditError, "no soportada"):
            E.migrate(dict(g, schema="bmedit.style/9"))

    def test_office_needs_a_brand_and_saves_inside_it(self):
        ws = ws_of("style-office", "office", ("cache",))
        with self.assertRaisesRegex(E.StyleEditError, "marca"):
            E.duplicate(ws, "base-barketing", "cache-estilo", "Caché")
        r = E.duplicate(ws, "base-barketing", "cache-estilo", "Caché", owner="cache")
        self.assertEqual(r["location"], "marcas/cache/estilo-video/cache-estilo")
        self.assertEqual(json.loads((ws.root / r["location"] / "style.json").read_text(encoding="utf-8"))["scope"], "office")

    @unittest.skipUnless(os.name == "nt", "uniones de Windows")
    def test_a_pack_with_a_junction_is_not_duplicated(self):
        self.dup()
        pack = self.ws.root / "estilos-video" / "mi-estilo"
        outside = S.tmpdir("style-junction-target")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(pack / "sfx" / "afuera"), str(outside)], check=True, capture_output=True)
        with self.assertRaisesRegex(E.StyleEditError, "enlace"):
            E.duplicate(self.ws, "mi-estilo", "copia", "Copia")
        self.assertFalse((self.ws.root / "estilos-video" / "copia").exists())


if __name__ == "__main__":
    unittest.main()


class OverServe(unittest.TestCase):
    def test_style_methods(self):
        from tests.test_serve import Client, make_home
        home, root = make_home("serve-style-edit")
        c = Client(home)
        try:
            c.ok("workspace.open", {"workspace_id": "agencia-test"})
            g = c.ok("style.get", {"style_id": "base-barketing"})
            self.assertFalse(g["editable"])
            self.assertEqual(c.call("style.save", {"style_id": "base-barketing", "base_version": g["version"], "data": g["data"]})["error"]["code"], "E_STYLE")
            self.assertEqual(c.call("style.duplicate", {"style_id": "base-barketing", "new_id": "../x", "name": "x"})["error"]["code"], "E_INVALID_PARAMS")
            r = c.ok("style.duplicate", {"style_id": "base-barketing", "new_id": "agencia-v2", "name": "Agencia v2"})
            self.assertEqual(r["location"], "estilos-video/agencia-v2")
            data = c.ok("style.get", {"style_id": "agencia-v2"})["data"]
            data["subtitles"]["y"] = 2
            v = c.ok("style.validate", {"data": data})
            self.assertFalse(v["ok"])
            self.assertEqual(v["errors"][0]["path"], "$.subtitles.y")
            self.assertEqual(c.call("style.save", {"style_id": "agencia-v2", "base_version": "1.0.0", "data": data})["error"]["code"], "E_STYLE_FIELDS")
            data["subtitles"]["y"] = 0.7
            self.assertTrue(c.ok("style.validate", {"data": data})["ok"])
            self.assertEqual(c.ok("style.save", {"style_id": "agencia-v2", "base_version": "1.0.0", "data": data})["version"], "1.0.1")
            self.assertEqual(c.call("style.save", {"style_id": "agencia-v2", "base_version": "1.0.0", "data": data})["error"]["code"], "E_CONFLICT")
            self.assertEqual(c.ok("style.history", {"style_id": "agencia-v2"})["versions"][0]["version"], "1.0.0")
            self.assertEqual(c.ok("style.restore", {"style_id": "agencia-v2", "version": "1.0.0", "base_version": "1.0.1"})["version"], "1.0.2")
            # the new style is usable in a pass right away
            lst = [s["style_id"] for s in c.ok("styles.list")["styles"]]
            self.assertIn("agencia-v2", lst)
            self.assertEqual(c.bad_lines, [])
        finally:
            c.close()
