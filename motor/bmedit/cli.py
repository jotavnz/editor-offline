"""bmedit command line. Same engine the app will use. No free ffmpeg arguments, no --exec, no network."""
from __future__ import annotations

import argparse
import json
import sys

from . import guard, proc
from .paths import PathError


def _ws(a):
    from .styles import Workspace
    return Workspace(a.workspace_id, a.kind, a.root)


def _common(p):
    p.add_argument("--root", required=True, help="carpeta raiz del espacio de trabajo (local)")
    p.add_argument("--kind", choices=["agency", "office"], required=True, help="agency (turquesa) u office (ambar)")
    p.add_argument("--workspace-id", default="espacio", help="id corto del espacio (a-z, 0-9, -)")


def main(argv=None) -> int:
    guard.install()  # S-05: the engine never opens network connections
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="bmedit")
    ap.add_argument("--ffmpeg", help="ruta absoluta de ffmpeg (si no, BMEDIT_FFMPEG)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("auto", help="pasada automatica de un clip")
    a.add_argument("clip")
    _common(a)
    a.add_argument("--owner", required=True, help="cliente o marca (carpeta existente)")
    a.add_argument("--name", required=True, help="nombre corto del video (slug)")
    a.add_argument("--style", required=True)
    a.add_argument("--format", required=True)
    a.add_argument("--hook-text", default=None, help="texto de gancho en pantalla (si el formato lo lleva); sin esto se usa el mejor de 3 candidatos sacados del habla")
    a.add_argument("--gpu", action="store_true", help="codificar con GPU si existe (vuelve a CPU si falla)")
    a.add_argument("--model-path", default=None, help="carpeta local del modelo faster-whisper")

    e = sub.add_parser("export", help="exportar el borrador aprobado a final/")
    e.add_argument("project_dir")
    e.add_argument("--yes", action="store_true", help="la persona aprueba el borrador")

    s = sub.add_parser("styles", help="listar estilos del espacio")
    _common(s)
    s.add_argument("--owner", default=None)

    sub.add_parser("system", help="mostrar herramientas detectadas")

    sf = sub.add_parser("style-from", help="borrador de estilo desde un video de referencia (ADR-011; no se usa hasta revisarlo)")
    sf.add_argument("video")
    sf.add_argument("--out", required=True, help="carpeta de borradores (absoluta); se crea <out>/<id>/")
    sf.add_argument("--no-ocr", action="store_true", help="no leer textos en pantalla (mas rapido)")
    sf.add_argument("--no-lut", action="store_true", help="no sugerir un LUT")

    sv = sub.add_parser("serve", help="demonio JSON Lines por stdin/stdout para la app de escritorio (bmedit.ipc/1)")
    sv.add_argument("--dev", action="store_true", help="solo desarrollo y pruebas: habilita el clip de prueba")

    args = ap.parse_args(argv)
    if args.ffmpeg:
        proc.set_ffmpeg(args.ffmpeg)
    try:
        if args.cmd == "serve":
            from . import serve
            return serve.serve(dev=args.dev)
        if args.cmd == "auto":
            from . import auto
            res = auto.run_auto(args.clip, _ws(args), args.owner, args.name, args.format, args.style,
                                hook_text=args.hook_text, gpu=args.gpu, model_path=args.model_path, log=print)
            print(json.dumps({k: res[k] for k in ("project_dir", "draft", "checks", "timings", "warnings")}, indent=2, ensure_ascii=False))
        elif args.cmd == "export":
            from . import export
            print(json.dumps(export.export_project(args.project_dir, approved=args.yes), indent=2, ensure_ascii=False))
        elif args.cmd == "styles":
            from . import styles
            for st in styles.list_packs(_ws(args), args.owner):
                print(f"{st.id}  v{st.version}  [{st.data['scope']}]  formatos: {', '.join(st.data['formats'])}")
        elif args.cmd == "style-from":
            import os
            if not os.path.isabs(args.out):
                raise ValueError("--out debe ser una ruta absoluta")
            from .reference import style_from_reference   # imported here: librosa/onnxruntime only load for this command
            r = style_from_reference(args.video, args.out, ocr=not args.no_ocr, suggest_lut=not args.no_lut)
            print(json.dumps({"style_id": r["style_id"], "paths": r["paths"], "warnings": r["warnings"]}, indent=2, ensure_ascii=False))
        elif args.cmd == "system":
            from . import transcribe
            print("ffmpeg:", proc.ffmpeg_path())
            try:
                print("modelo whisper medium:", transcribe.find_local_model("medium"))
            except FileNotFoundError as ex:
                print("modelo whisper medium: NO ENCONTRADO", ex)
    except (PathError, proc.ToolError, proc.MediaRejected, FileExistsError, FileNotFoundError, ValueError, RuntimeError) as ex:
        print(f"Error: {ex}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
