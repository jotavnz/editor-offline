import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tests import support as S
from bmedit import launcher

REPO = Path(__file__).resolve().parents[2]
BAT = REPO / "Editar automatico.bat"
VENV_PY = Path(os.environ.get("LOCALAPPDATA", "")) / "bmedit" / "venv" / "Scripts" / "python.exe"

HOSTILE = ["a&b.mp4", "a%NOPE_VAR%b.mp4", "a^b.mp4", "a!b.mp4", "a'b.mp4", "a b.mp4", "ñ.mp4", "a;b,c.mp4",
           "x&type nul>CANARY_ONE&.mp4", "(a)(b).mp4", "a=b.mp4", "100%.mp4"]


class BatIsOneLine(unittest.TestCase):
    def test_bat_text_rules_s04(self):
        lines = [l for l in BAT.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(lines), 1)
        t = lines[0].lower()
        for banned in ("enabledelayedexpansion", "echo", "set /p", "call ", "for "):
            self.assertNotIn(banned, t)
        self.assertIn("-i ", t)
        self.assertIn("%*", t)

    @unittest.skipUnless(VENV_PY.is_file() and os.name == "nt", "requiere el venv y Windows")
    def test_hostile_names_arrive_unchanged_and_nothing_runs(self):
        d = S.tmpdir("launcher-hostile")
        out = d / "args.json"
        env = {**os.environ, "BMEDIT_LAUNCHER_DRY": str(out)}
        paths = [str(d / n) for n in HOSTILE]
        # Names go in double quotes, as a shell passes names that contain spaces. (cmd itself expands a %DEFINED_VAR% and splits an UNQUOTED & the command line in
        # cmd itself, before any script runs; that cannot be fixed inside a .bat. The launcher offers a file dialog instead.)
        cmdline = f'cmd.exe /d /s /c ""{BAT}" ' + " ".join(f'"{p}"' for p in paths) + '"'
        r = subprocess.run(cmdline, env=env, cwd=str(d), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8")), paths)
        self.assertEqual([p.name for p in d.iterdir() if "CANARY" in p.name], [])
        self.assertFalse((d / "CANARY_ONE").exists())


class Helpers(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(launcher._slug("Mi Video Nuevo 01"), "mi-video-nuevo-01")
        self.assertEqual(launcher._slug("ññ"), "clip")
        self.assertEqual(launcher._slug("a&b%PATH%^c"), "a-b-path-c")
        self.assertEqual(launcher._slug("-- ../x"), "x")

    def test_parse_args_strips_separator(self):
        self.assertEqual(launcher.parse_args(["--", "a", "b"]), ["a", "b"])
        self.assertEqual(launcher.parse_args(["--"]), [])

    def test_menu_parses_numbers_only(self):
        answers = iter(["hola", "9", "2"])
        msgs = []
        i = launcher.ask_choice("t", ["a", "b"], lambda _p: next(answers), msgs.append)
        self.assertEqual(i, 1)
        self.assertEqual(len(msgs) , 1 + 2 + 2)       # title, 2 options, 2 corrections
        self.assertEqual(launcher.ask_choice("t", ["a", "b"], lambda _p: "", lambda _m: None, default=2), 1)


class Flow(unittest.TestCase):
    def setUp(self):
        self.home = S.tmpdir("launcher-home")
        self.ws = S.make_workspace("agency", name="launcher-ws")
        self.p = mock.patch.dict(os.environ, {"BMEDIT_HOME": str(self.home), "BMEDIT_NO_OPEN": "1", "BMEDIT_NO_DIALOG": "1"})
        self.p.start()

    def tearDown(self):
        self.p.stop()
        from bmedit import guard
        guard.uninstall()

    def run_flow(self, clip, answers):
        it = iter(answers)
        log = []

        def inp(prompt):
            log.append(prompt)
            return next(it)
        code = launcher.main(["--", str(clip)], input_fn=inp, out=log.append)
        return code, log

    def test_drag_menu_process_report_and_export_choice(self):
        clip = S.make_clip(S.tmpdir("launcher-src") / "mi clip & prueba 100%.mp4", seconds=6)
        # first run: kind=agency, root, owner 1, style 1 (base-barketing), format 1, mode 4 (solo CPU), export no, Enter
        code, log = self.run_flow(clip, ["1", str(self.ws.root), "1", "1", "1", "4", "n", ""])
        text = "\n".join(map(str, log))
        self.assertEqual(code, 0, text)
        vids = list((self.ws.root / "clientes" / "cliente-demo" / "videos").iterdir())
        self.assertEqual(len(vids), 1)
        self.assertTrue(vids[0].name.endswith("-mi-clip-prueba-100"), vids[0].name)
        self.assertTrue((vids[0] / "informe.html").is_file())
        self.assertTrue((vids[0] / "work" / "draft.mp4").is_file())
        self.assertEqual(list((vids[0] / "final").glob("*.mp4")), [])
        self.assertIn("Queda como borrador", text)
        self.assertEqual(json.loads((self.home / "settings.json").read_text())["performance_mode"], "cpu_only")
        self.assertTrue((self.home / "workspaces.json").is_file())
        # second run: workspace remembered (no first-time questions); answer yes to export
        code, log = self.run_flow(clip, ["1", "1", "1", "4", "s", ""])
        self.assertEqual(code, 0, "\n".join(map(str, log)))
        vids = sorted((self.ws.root / "clientes" / "cliente-demo" / "videos").iterdir())
        self.assertEqual(len(vids), 2)                       # same name: unique slug, never overwrites
        self.assertEqual(len(list((vids[1] / "final").glob("*.mp4"))), 1)

    def test_no_clips_closes_politely(self):
        code, log = self.run_flow(self.home / "no-existe.mp4", [""])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
