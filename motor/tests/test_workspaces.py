"""Task 3.W1: registering, renaming and removing workspaces from the app (engine side).

The registry lives in BMEDIT_HOME/workspaces.json. Every root is validated by the engine (local, absolute, drive letter, no links
on the way, not a drive root, the right marker folder) and agency and office roots never overlap. Removing never touches a folder."""
import json
import os
import subprocess
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import launcher, workspaces as W
from bmedit.paths import PathError


def mk(base: Path, name: str, marker: str | None = "clientes", owners=("cliente-uno",)) -> Path:
    root = base / name
    root.mkdir(parents=True)
    if marker:
        (root / marker).mkdir()
        for o in owners:
            (root / marker / o).mkdir()
    return root


class Base(unittest.TestCase):
    def setUp(self):
        self.base = S.tmpdir(f"ws-{self._testMethodName}"[:60])
        self.home = self.base / "home"
        self.home.mkdir()
        self.p = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.home)})
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def file(self):
        return json.loads((self.home / "workspaces.json").read_text(encoding="utf-8"))


class Add(Base):
    def test_first_run_adds_agency_and_office_and_writes_the_file(self):
        self.assertFalse((self.home / "workspaces.json").exists())
        a = mk(self.base, "Agencia Barketing", "clientes", ("panaderia", "_plantilla"))
        o = mk(self.base, "oficina fcb", "marcas", ("cache", "zimaxx"))
        ra = W.add("agency", str(a), "Barketing Media")
        ro = W.add("office", str(o), "Oficina FCB")
        self.assertEqual(ra, {"workspace_id": "barketing-media", "kind": "agency", "label": "Barketing Media"})
        self.assertEqual(ro["workspace_id"], "oficina-fcb")
        data = self.file()["workspaces"]
        self.assertEqual([(w["id"], w["kind"]) for w in data], [("barketing-media", "agency"), ("oficina-fcb", "office")])
        self.assertEqual(os.path.normcase(data[0]["root"]), os.path.normcase(os.path.realpath(a)))
        # the launcher (and so workspace.open) reads what was written
        self.assertEqual([w["id"] for w in launcher.load_workspaces()], ["barketing-media", "oficina-fcb"])
        # no temp files left next to it
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.name != W.LOCK_FILE), ["workspaces.json"])

    def test_check_reports_the_folder_name_and_owner_count_only(self):
        a = mk(self.base, "Agencia", "clientes", ("uno", "dos", "_plantilla", "Mayus"))
        r = W.check("agency", str(a))
        self.assertEqual(r, {"name": "Agencia", "owners": 2, "suggested_label": "Agencia"})

    def test_wrong_or_missing_marker_folder_is_refused_with_a_clear_message(self):
        a = mk(self.base, "agencia", "clientes")
        o = mk(self.base, "oficina", "marcas")
        empty = mk(self.base, "vacia", None)
        both = mk(self.base, "ambas", "clientes")
        (both / "marcas").mkdir()
        with self.assertRaisesRegex(W.WorkspaceError, "marcas"):
            W.add("office", str(a), "X")
        with self.assertRaisesRegex(W.WorkspaceError, "clientes"):
            W.add("agency", str(o), "X")
        with self.assertRaisesRegex(W.WorkspaceError, "clientes"):
            W.check("agency", str(empty))
        with self.assertRaisesRegex(W.WorkspaceError, "las dos"):
            W.add("agency", str(both), "X")
        self.assertFalse((self.home / "workspaces.json").exists())

    def test_marker_that_is_a_file_is_refused(self):
        r = self.base / "falso"
        r.mkdir()
        (r / "clientes").write_text("no soy carpeta")
        with self.assertRaises(W.WorkspaceError):
            W.add("agency", str(r), "X")

    def test_same_folder_cannot_be_both_agency_and_office_nor_registered_twice(self):
        a = mk(self.base, "agencia", "clientes")
        W.add("agency", str(a), "Agencia")
        with self.assertRaisesRegex(W.WorkspaceError, "ya est"):
            W.add("agency", str(a), "Otra")
        with self.assertRaisesRegex(W.WorkspaceError, "ya est|marcas"):
            W.add("office", str(a), "Oficina")
        # case and trailing separators do not make it a different folder on Windows
        if os.name == "nt":
            with self.assertRaisesRegex(W.WorkspaceError, "ya est"):
                W.add("agency", str(a).upper() + "\\", "Otra mas")
        self.assertEqual(len(self.file()["workspaces"]), 1)

    def test_nested_or_overlapping_roots_are_refused_both_ways(self):
        outer = mk(self.base, "todo", "clientes")
        inner = mk(outer / "clientes" / "cliente-uno", "sub", "marcas")
        W.add("agency", str(outer), "Agencia")
        with self.assertRaisesRegex(W.WorkspaceError, "dentro"):
            W.add("office", str(inner), "Oficina")
        # the other direction: register the inner one first in a clean registry
        (self.home / "workspaces.json").unlink()
        W.add("office", str(inner), "Oficina")
        with self.assertRaisesRegex(W.WorkspaceError, "contiene"):
            W.add("agency", str(outer), "Agencia")

    def test_overlap_check_includes_registered_roots_that_are_offline(self):
        """A disconnected disk must not let a nested root in, and its entry must survive later writes."""
        a = mk(self.base, "agencia", "clientes")
        gone = str(self.base / "disco-desconectado")
        (self.home / "workspaces.json").write_text(json.dumps({"workspaces": [
            {"id": "externo", "kind": "office", "root": gone, "label": "Disco externo"}]}), encoding="utf-8")
        W.add("agency", str(a), "Agencia")
        ids = [w["id"] for w in self.file()["workspaces"]]
        self.assertEqual(ids, ["externo", "agencia"])
        listed = {w["workspace_id"]: w["available"] for w in W.list_public()}
        self.assertEqual(listed, {"externo": False, "agencia": True})

    def test_hostile_roots_are_refused(self):
        a = mk(self.base, "agencia", "clientes")
        bad = ["", "relativa\\x", "clientes", "\\\\servidor\\recurso", "//servidor/recurso", "\\\\?\\C:\\x", "\\\\.\\C:", str(a) + "\x00",
               str(a) + ":flujo", str(a / "no-existe"), "C:\\", "C:", "C:relativa", str(a) + "\\..\\agencia", "x" * 2000]
        for b in bad:
            with self.assertRaises((W.WorkspaceError, PathError, FileNotFoundError), msg=repr(b)):
                W.add("agency", b, "X")
        self.assertFalse((self.home / "workspaces.json").exists())

    @unittest.skipUnless(os.name == "nt", "uniones de Windows")
    def test_junction_as_root_or_on_the_way_is_refused(self):
        real = mk(self.base, "real", "clientes")
        j = self.base / "union"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(j), str(real)], check=True, capture_output=True)
        with self.assertRaisesRegex(PathError, "enlace"):
            W.add("agency", str(j), "X")
        # a junction ABOVE the chosen folder
        outer = self.base / "afuera"
        (outer / "dentro" / "clientes").mkdir(parents=True)
        j2 = self.base / "union2"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(j2), str(outer)], check=True, capture_output=True)
        with self.assertRaisesRegex(PathError, "enlace"):
            W.add("agency", str(j2 / "dentro"), "X")
        # a junction as the marker folder
        k = self.base / "k"
        k.mkdir()
        subprocess.run(["cmd", "/c", "mklink", "/J", str(k / "clientes"), str(real / "clientes")], check=True, capture_output=True)
        with self.assertRaisesRegex(W.WorkspaceError, "enlace"):
            W.add("agency", str(k), "X")

    def test_the_engine_data_folder_cannot_be_a_workspace(self):
        (self.home / "clientes").mkdir()
        with self.assertRaisesRegex(W.WorkspaceError, "datos del programa"):
            W.add("agency", str(self.home), "X")
        inner = mk(self.home, "dentro", "clientes")
        with self.assertRaisesRegex(W.WorkspaceError, "datos del programa"):
            W.add("agency", str(inner), "X")

    def test_labels_are_checked_and_unique(self):
        a = mk(self.base, "a", "clientes")
        b = mk(self.base, "b", "clientes")
        for bad in ["", "   ", "x" * 61, "a\nb", "a\x00", "\u202eabc", "a\ud800"]:
            with self.assertRaises(W.WorkspaceError, msg=repr(bad)):
                W.add("agency", str(a), bad)
        W.add("agency", str(a), "  Agencia  ")
        self.assertEqual(self.file()["workspaces"][0]["label"], "Agencia")
        with self.assertRaisesRegex(W.WorkspaceError, "nombre"):
            W.add("agency", str(b), "AGENCIA")

    def test_ids_are_slugs_and_unique(self):
        a = mk(self.base, "a", "clientes")
        b = mk(self.base, "b", "clientes")
        c = mk(self.base, "c", "clientes")
        self.assertEqual(W.add("agency", str(a), "Ñandú 2026!")["workspace_id"], "nandu-2026")
        self.assertEqual(W.add("agency", str(b), "Ñandú 2026?")["workspace_id"], "nandu-2026-2")
        self.assertEqual(W.add("agency", str(c), "!!!")["workspace_id"], "espacio")

    def test_limit_of_workspaces(self):
        with mock.patch.object(W, "MAX_WORKSPACES", 2):
            W.add("agency", str(mk(self.base, "a", "clientes")), "A")
            W.add("agency", str(mk(self.base, "b", "clientes")), "B")
            with self.assertRaisesRegex(W.WorkspaceError, "maximo"):
                W.add("agency", str(mk(self.base, "c", "clientes")), "C")

    def test_corrupt_registry_is_kept_aside_never_deleted(self):
        (self.home / "workspaces.json").write_text("{ no es json", encoding="utf-8")
        self.assertEqual(W.list_public(), [])
        W.add("agency", str(mk(self.base, "a", "clientes")), "A")
        aside = [p for p in self.home.iterdir() if p.name.startswith("workspaces.json.danado-")]
        self.assertEqual(len(aside), 1)
        self.assertEqual(aside[0].read_text(encoding="utf-8"), "{ no es json")
        self.assertEqual(len(self.file()["workspaces"]), 1)

    def test_failed_write_leaves_the_previous_file_intact(self):
        W.add("agency", str(mk(self.base, "a", "clientes")), "A")
        before = (self.home / "workspaces.json").read_bytes()
        with mock.patch.object(W.os, "replace", side_effect=OSError("disco lleno")):
            with self.assertRaises(OSError):
                W.add("agency", str(mk(self.base, "b", "clientes")), "B")
        self.assertEqual((self.home / "workspaces.json").read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.name != W.LOCK_FILE), ["workspaces.json"])

    def test_concurrent_adds_do_not_lose_entries(self):
        roots = [mk(self.base, f"r{i}", "clientes") for i in range(6)]
        errs = []

        def go(i):
            try:
                W.add("agency", str(roots[i]), f"Espacio {i}")
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        ts = [threading.Thread(target=go, args=(i,)) for i in range(6)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(errs, [])
        self.assertEqual(len(self.file()["workspaces"]), 6)


class ReviewFixes(Base):
    """Security review of 3.W1 (W1-01..W1-05): a write never wipes or silently drops the registry."""

    def test_w1_01_unreadable_registry_is_never_rewritten(self):
        W.add("agency", str(mk(self.base, "a", "clientes")), "A")
        before = (self.home / "workspaces.json").read_bytes()
        real = Path.read_text

        def deny(self_, *a, **k):
            if self_.name == "workspaces.json":
                raise PermissionError("bloqueado por otro programa")
            return real(self_, *a, **k)
        with mock.patch.object(Path, "read_text", deny):
            with self.assertRaisesRegex(W.WorkspaceError, "no se pudo leer"):
                W.add("agency", str(mk(self.base, "b", "clientes")), "B")
            with self.assertRaises(W.WorkspaceError):
                W.remove("a")
            self.assertEqual(W.list_public(), [])          # display reads as empty, but nothing is written
        self.assertEqual((self.home / "workspaces.json").read_bytes(), before)

    def test_w1_02_malformed_entries_are_kept_aside_before_a_rewrite(self):
        raw = {"workspaces": [{"id": "-viejo", "kind": "agency", "root": str(self.base / "x"), "label": "Viejo"},
                              {"id": "bueno", "kind": "office", "root": str(self.base / "y"), "label": "Bueno"}]}
        (self.home / "workspaces.json").write_text(json.dumps(raw), encoding="utf-8")
        W.add("agency", str(mk(self.base, "a", "clientes")), "A")
        aside = [p for p in self.home.iterdir() if p.name.startswith("workspaces.json.descartado-")]
        self.assertEqual(len(aside), 1)
        self.assertEqual(json.loads(aside[0].read_text(encoding="utf-8")), raw)
        self.assertEqual([w["id"] for w in self.file()["workspaces"]], ["bueno", "a"])

    def test_w1_03_two_corrupt_files_in_the_same_second_keep_both(self):
        with mock.patch.object(W.time, "strftime", return_value="20261125-120000"):
            for txt in ("{ uno", "{ dos"):
                (self.home / "workspaces.json").write_text(txt, encoding="utf-8")
                with self.assertRaises(FileNotFoundError):
                    W.remove("nadie")
        kept = sorted(p.read_text(encoding="utf-8") for p in self.home.iterdir() if p.name.startswith("workspaces.json.danado-"))
        self.assertEqual(kept, ["{ dos", "{ uno"])

    def test_w1_04_lock_file_is_used_and_released(self):
        W.add("agency", str(mk(self.base, "a", "clientes")), "A")
        self.assertTrue((self.home / W.LOCK_FILE).is_file())
        W.rename("a", "B")      # a second writer gets the lock again: it was released

    @unittest.skipUnless(os.name == "nt", "uniones de Windows")
    def test_w1_05_a_marker_turned_into_a_junction_later_makes_the_workspace_unavailable(self):
        a = mk(self.base, "a", "clientes")
        W.add("agency", str(a), "A")
        other = mk(self.base, "otro", "clientes")
        import shutil
        shutil.rmtree(a / "clientes")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(a / "clientes"), str(other / "clientes")], check=True, capture_output=True)
        self.assertEqual(W.list_public()[0]["available"], False)
        self.assertEqual(launcher.load_workspaces(), [])

    def test_w1_05_both_markers_appearing_later_makes_it_unavailable(self):
        a = mk(self.base, "a", "clientes")
        W.add("agency", str(a), "A")
        (a / "marcas").mkdir()
        self.assertEqual(W.list_public()[0]["available"], False)


class RemoveRename(Base):
    def test_remove_never_touches_the_folder(self):
        a = mk(self.base, "agencia", "clientes", ("uno",))
        (a / "clientes" / "uno" / "video.txt").write_text("contenido")
        W.add("agency", str(a), "Agencia")
        r = W.remove("agencia")
        self.assertEqual(r, {"workspace_id": "agencia", "kind": "agency", "label": "Agencia"})
        self.assertEqual(self.file()["workspaces"], [])
        self.assertEqual((a / "clientes" / "uno" / "video.txt").read_text(), "contenido")
        with self.assertRaises(FileNotFoundError):
            W.remove("agencia")

    def test_offline_workspace_can_be_removed(self):
        (self.home / "workspaces.json").write_text(json.dumps({"workspaces": [
            {"id": "externo", "kind": "office", "root": str(self.base / "no-esta"), "label": "Disco externo"}]}), encoding="utf-8")
        self.assertEqual(W.remove("externo")["label"], "Disco externo")
        self.assertEqual(self.file()["workspaces"], [])

    def test_rename_checks_the_label_and_keeps_id_and_root(self):
        a = mk(self.base, "a", "clientes")
        b = mk(self.base, "b", "clientes")
        W.add("agency", str(a), "Agencia")
        W.add("agency", str(b), "Otra")
        self.assertEqual(W.rename("agencia", "Barketing")["label"], "Barketing")
        with self.assertRaisesRegex(W.WorkspaceError, "nombre"):
            W.rename("agencia", "otra")
        W.rename("agencia", "BARKETING")      # its own name in other case is fine
        w = self.file()["workspaces"][0]
        self.assertEqual((w["id"], w["label"]), ("agencia", "BARKETING"))
        with self.assertRaises(FileNotFoundError):
            W.rename("nadie", "X")


if __name__ == "__main__":
    unittest.main()


class Serve(unittest.TestCase):
    """The same rules through `bmedit serve` (closed schemas, error codes, the open workspace closes when removed)."""

    def test_add_list_open_rename_remove_over_the_protocol(self):
        from tests.test_serve import Client
        base = S.tmpdir("ws-serve")
        home_dir = base / "home"
        home_dir.mkdir()
        a = mk(base, "Agencia", "clientes", ("cliente-demo",))
        o = mk(base, "Oficina", "marcas", ("cache",))
        c = Client(home_dir)
        try:
            self.assertEqual(c.ok("workspace.list")["workspaces"], [])
            for name in ("workspace.check", "workspace.add", "workspace.rename", "workspace.remove"):
                self.assertIn(name, c.ok("hello")["methods"])
            # closed schemas
            for method, params in [("workspace.add", {"kind": "agency", "root": str(a)}),
                                   ("workspace.add", {"kind": "both", "root": str(a), "label": "X"}),
                                   ("workspace.add", {"kind": "agency", "root": str(a), "label": "X", "id": "x"}),
                                   ("workspace.check", {"kind": "agency", "root": 5}),
                                   ("workspace.remove", {"workspace_id": "../x"}),
                                   ("workspace.rename", {"workspace_id": "a", "label": ""})]:
                self.assertEqual(c.call(method, params)["error"]["code"], "E_INVALID_PARAMS", (method, params))
            chk = c.ok("workspace.check", {"kind": "agency", "root": str(a)})
            self.assertEqual(chk, {"name": "Agencia", "owners": 1, "suggested_label": "Agencia"})
            # wrong kind, network path, overlap: clear codes, and no full path in the message
            r = c.call("workspace.add", {"kind": "office", "root": str(a), "label": "Oficina"})
            self.assertEqual(r["error"]["code"], "E_WORKSPACE")
            self.assertNotIn(str(base), r["error"]["message"])
            self.assertEqual(c.call("workspace.check", {"kind": "agency", "root": "\\servidor\recurso"})["error"]["code"], "E_PATH")
            self.assertEqual(c.ok("workspace.add", {"kind": "agency", "root": str(a), "label": "Barketing"})["workspace_id"], "barketing")
            self.assertEqual(c.ok("workspace.add", {"kind": "office", "root": str(o), "label": "Oficina FCB"})["workspace_id"], "oficina-fcb")
            r = c.call("workspace.add", {"kind": "office", "root": str(a / "clientes" / "cliente-demo"), "label": "Dentro"})
            self.assertEqual(r["error"]["code"], "E_WORKSPACE")
            lst = c.ok("workspace.list")["workspaces"]
            self.assertEqual([(w["workspace_id"], w["kind"], w["available"]) for w in lst],
                             [("barketing", "agency", True), ("oficina-fcb", "office", True)])
            opened = c.ok("workspace.open", {"workspace_id": "barketing"})
            self.assertEqual(opened["owners"], ["cliente-demo"])
            self.assertEqual(c.ok("workspace.rename", {"workspace_id": "barketing", "label": "Barketing Media"})["label"], "Barketing Media")
            r = c.ok("workspace.remove", {"workspace_id": "barketing"})
            self.assertEqual((r["label"], r["closed"]), ("Barketing Media", True))
            self.assertEqual(c.call("project.list")["error"]["code"], "E_NO_WORKSPACE")
            self.assertTrue((a / "clientes" / "cliente-demo").is_dir())
            self.assertEqual(c.call("workspace.remove", {"workspace_id": "barketing"})["error"]["code"], "E_NOT_FOUND")
            self.assertFalse(c.ok("workspace.remove", {"workspace_id": "oficina-fcb"})["closed"])
            self.assertEqual(c.bad_lines, [])
        finally:
            c.close()
