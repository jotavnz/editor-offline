"""Launcher logic behind `Editar automatico.bat` (security review S-04).

The .bat does one thing: start this module with the dragged paths. Everything else (menus, questions, names) is
done here, reading input as DATA: file names are never echoed through cmd, never interpolated into a command and
never evaluated. Flow: dragged clip(s) -> workspace -> client/brand -> style -> format -> performance mode ->
runs (queue of 1-3 videos at once) -> opens report and draft -> asks "export to final/? (s/n)" per video.

Testing hooks: BMEDIT_LAUNCHER_DRY=<file> writes the received arguments as JSON and exits; BMEDIT_NO_OPEN=1 does
not open the report/draft."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from . import guard, home, perf, proc
from .paths import PathError, check_local_root, is_reparse

WS_FILE = "workspaces.json"


def _slug(stem: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", stem.lower().encode("ascii", "ignore").decode()).strip("-")[:40].strip("-")
    return s if re.match(r"^[a-z0-9]", s or "") else "clip"


def load_workspaces() -> list:
    try:
        data = json.loads((home.home_dir() / WS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for w in data.get("workspaces", []) if isinstance(data, dict) else []:
        try:
            if w["kind"] in ("agency", "office") and re.match(r"^[a-z0-9-]{1,40}$", w["id"]):
                out.append({"id": w["id"], "kind": w["kind"], "root": str(check_local_root(w["root"])), "label": str(w.get("label", w["id"]))[:60]})
        except (KeyError, PathError, TypeError, ValueError):
            continue
    return out


def save_workspaces(ws_list) -> None:
    p = home.home_dir() / WS_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"workspaces": ws_list}, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def ask_choice(title, options, input_fn, out, default=1):
    """Numbered menu. Returns the index chosen. The answer is parsed as a number only."""
    out(f"\n{title}")
    for i, o in enumerate(options, 1):
        out(f"  {i}) {o}" + ("  [por defecto]" if i == default else ""))
    while True:
        a = input_fn(f"Elija 1-{len(options)} (Enter = {default}): ").strip()
        if a == "":
            return default - 1
        if a.isdigit() and 1 <= int(a) <= len(options):
            return int(a) - 1
        out("No entendi esa respuesta; escriba solo el numero.")


def ask_yes_no(question, input_fn, out) -> bool:
    while True:
        a = input_fn(f"{question} (s/n): ").strip().lower()
        if a in ("s", "si", "y", "yes"):
            return True
        if a in ("n", "no", ""):
            return False
        out("Responda s o n.")


def parse_args(argv) -> list:
    args = list(argv)
    if args and args[0] == "--":
        args = args[1:]
    return args


def _owners(ws) -> list:
    d = ws.root / ws.owners_dir
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_dir() and not is_reparse(p) and re.match(r"^[a-z0-9][a-z0-9-]{0,62}$", p.name)
                  and not p.name.startswith("_"))


def pick_files() -> list:
    """Standard file dialog (tkinter, bundled with Python). Returns [] if cancelled or unavailable."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        files = filedialog.askopenfilenames(title="Elija el o los videos a editar",
                                            filetypes=[("Video", "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"), ("Todos", "*.*")])
        root.destroy()
        return list(files)
    except Exception:  # noqa: BLE001
        return []


def main(argv=None, input_fn=input, out=print) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    dry = os.environ.get("BMEDIT_LAUNCHER_DRY")
    if dry:
        Path(dry).write_text(json.dumps(args, ensure_ascii=False), encoding="utf-8")
        return 0
    guard.install()
    ff = os.environ.get("BMEDIT_FFMPEG") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "bmedit" / "bin" / "ffmpeg.exe")
    proc.set_ffmpeg(ff)
    from . import auto, export, jobqueue, project
    from .styles import Workspace, list_packs

    if not args and not os.environ.get("BMEDIT_NO_DIALOG"):
        args = pick_files()   # no paths received (or cmd split them): choose with a normal file dialog
    clips = []
    for a in args:
        p = Path(a)
        if p.is_file() and not is_reparse(p):
            clips.append(p.resolve())
        else:
            out(f"Se omite (no es un archivo normal): {p.name}")
    if not clips:
        out("Arrastre uno o mas videos sobre 'Editar automatico.bat'.")
        input_fn("Enter para cerrar...")
        return 1
    out(f"Editor automatico - {len(clips)} video(s)")

    wl = load_workspaces()
    if not wl:
        out("\nPrimera vez: indique el espacio de trabajo.")
        kind = "agency" if ask_choice("Tipo de espacio", ["Agencia (turquesa)", "Oficina (ambar)"], input_fn, out) == 0 else "office"
        while True:
            root = input_fn("Carpeta raiz del espacio (ruta completa): ").strip().strip('"')
            try:
                root = str(check_local_root(root))
                break
            except (PathError, ValueError, OSError) as e:
                out(f"Ruta no valida: {e}")
        wl = [{"id": "principal" if kind == "agency" else "oficina", "kind": kind, "root": root, "label": "Agencia" if kind == "agency" else "Oficina"}]
        save_workspaces(wl)
    w = wl[ask_choice("Espacio de trabajo", [f"{x['label']} ({'turquesa' if x['kind'] == 'agency' else 'ambar'})" for x in wl], input_fn, out)] if len(wl) > 1 else wl[0]
    ws = Workspace(w["id"], w["kind"], Path(w["root"]))
    owners = _owners(ws)
    if not owners:
        out(f"No hay carpetas en {ws.owners_dir}/. Creela primero con los datos reales del {'cliente' if ws.kind == 'agency' else 'marca'}.")
        input_fn("Enter para cerrar...")
        return 1
    owner = owners[ask_choice("Cliente" if ws.kind == "agency" else "Marca", owners, input_fn, out)]
    packs = list_packs(ws, owner)
    if not packs:
        out("No hay estilos disponibles.")
        return 1
    style = packs[ask_choice("Estilo", [f"{s.data.get('name', s.id)} (v{s.version})" for s in packs], input_fn, out)]
    fmts = list(style.data["formats"].items())
    fmt = fmts[ask_choice("Formato", [f"{k}: {v.get('label', k)}" for k, v in fmts], input_fn, out)][0]
    st = perf.load_settings()
    mode = perf.MODES[ask_choice("Rendimiento", [perf.MODE_LABELS[m] for m in perf.MODES], input_fn, out, perf.MODES.index(st["performance_mode"]) + 1)]
    parallel = st["parallel_videos"]
    if len(clips) > 1:
        parallel = ask_choice("Videos a la vez", ["1", "2", "3"], input_fn, out, parallel) + 1
    perf.save_settings(mode, parallel)

    taken = set()

    def unique(stem):
        base = _slug(stem)
        vids = ws.root / ws.owners_dir / owner / "videos"
        s, n = base, 2
        while s in taken or any(vids.glob(f"??????-{s}")):
            s = f"{base}-{n}"
            n += 1
        taken.add(s)
        return s
    names = [unique(c.stem) for c in clips]

    def job(i):
        return lambda limits: auto.run_auto(clips[i], ws, owner, names[i], fmt, style.id, mode=mode, limits=limits,
                                            log=lambda m: out(f"[{names[i]}] {m}"))
    out("\nProcesando (puede tardar; no cierre esta ventana)...")
    res = jobqueue.run_queue([job(i) for i in range(len(clips))], parallel)
    out(f"\nListo en {res['seconds']} s.")
    for i, (r, err) in enumerate(zip(res["results"], res["errors"])):
        out(f"\n=== {names[i]} ===")
        if err:
            out(f"No se pudo procesar: {err}")
            continue
        for c in r["checks"]:
            out(f"  [{c['status'].upper():4}] {c['check']}: {c['detail']}")
        out(f"  Informe: {r['report']}")
        out(f"  Borrador: {r['draft']}")
        if not os.environ.get("BMEDIT_NO_OPEN") and hasattr(os, "startfile"):
            for f in (r["report"], r["draft"]):
                if f:
                    try:
                        os.startfile(f)  # noqa: S606 - opens the user's own files with the default app
                    except OSError:
                        pass
        if ask_yes_no(f"Exportar '{names[i]}' a final/", input_fn, out):
            try:
                e = export.export_project(r["project_dir"], approved=True)
                out(f"  Exportado: {e.get('final') or e}")
            except Exception as ex:  # noqa: BLE001
                out(f"  No se pudo exportar: {ex}")
        else:
            out("  Queda como borrador; no se copio nada a final/.")
    input_fn("\nEnter para cerrar...")
    return 0 if not any(res["errors"]) else 2


if __name__ == "__main__":
    sys.exit(main())
