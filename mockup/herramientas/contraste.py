"""WCAG contrast check for the mockup tokens (stdlib only).
Usage: python -B -I contraste.py [path/to/app.css]
Reads the :root and body[data-ws="fcb"] tokens from the CSS, so it always checks the real values.
Text pairs need 4.5:1 (3:1 for large text). Non-text (borders of controls, focus ring) need 3:1.
"""
import re, sys, pathlib

css = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent / "app.css").read_text(encoding="utf-8")

def tokens(block_re):
    m = re.search(block_re, css, re.S)
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{3,6})", m.group(1))) if m else {}

base = tokens(r":root\s*\{(.*?)\}")
fcb = dict(base); fcb.update(tokens(r'body\[data-ws="fcb"\]\s*\{(.*?)\}'))

def rgb(h):
    h = h.lstrip("#")
    if len(h) == 3: h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def mix(fg, a, bg):  # fg color with alpha a over bg color
    return tuple(round(f * a + b * (1 - a)) for f, b in zip(rgb(fg), rgb(bg)))

def lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(x) for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def ratio(a, b):
    la, lb = lum(a), lum(b)
    if la < lb: la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)

def hx(c): return "#%02x%02x%02x" % c

def pairs(t):
    T = lambda k: rgb(t[k])
    amber_tint = mix(t["warn"], .18, t["panel"])
    red_tint = mix(t["bad"], .12, t["panel"])
    P = []
    for fg in ("ink", "ink2", "ink3"):
        for bg in ("bg", "panel", "panel2"):
            P.append((f"texto {fg} sobre {bg}", T(fg), T(bg), 4.5))
    P += [
        ("acento (texto) sobre bg", T("acc"), T("bg"), 4.5),
        ("acento (texto) sobre panel", T("acc"), T("panel"), 4.5),
        ("acento (texto) sobre acc-soft", T("acc"), T("acc-soft"), 4.5),
        ("ink sobre acc-soft (seleccionado)", T("ink"), T("acc-soft"), 4.5),
        ("boton principal: acc-ink sobre acc", T("acc-ink"), T("acc"), 4.5),
        ("ok sobre panel", T("ok"), T("panel"), 4.5),
        ("ok sobre pastilla offline", T("ok"), T("ok-bg"), 4.5),
        ("warn sobre panel", T("warn"), T("panel"), 4.5),
        ("warn sobre bg", T("warn"), T("bg"), 4.5),
        ("bad sobre panel", T("bad"), T("panel"), 4.5),
        ("bad sobre bg", T("bad"), T("bg"), 4.5),
        ("palabra cortada (bad sobre tinte rojo)", T("bad"), red_tint, 4.5),
        ("muletilla (warn sobre tinte ambar)", T("warn"), amber_tint, 4.5),
        ("icono semaforo ok: oscuro sobre ok", T("on-status"), T("ok"), 4.5),
        ("icono semaforo atencion: oscuro sobre warn", T("on-status"), T("warn"), 4.5),
        ("icono semaforo error: oscuro sobre bad", T("on-status"), T("bad"), 4.5),
        ("clip video: texto sobre azul", T("on-clip"), T("clip-v"), 4.5),
        ("clip subtitulos: texto sobre verde", T("on-clip"), T("clip-s"), 4.5),
        ("clip texto: texto sobre ambar", T("on-clip"), T("clip-t"), 4.5),
        ("clip sonido: texto sobre violeta", T("on-clip"), T("clip-a"), 4.5),
        ("clip cortado: texto sobre rayas", T("clip-x-ink"), T("clip-x"), 4.5),
        # non-text 3:1
        ("anillo de foco sobre bg (no texto)", T("acc"), T("bg"), 3),
        ("anillo de foco sobre panel2 (no texto)", T("acc"), T("panel2"), 3),
        ("borde de control sobre bg (no texto)", T("ctl"), T("bg"), 3),
        ("borde de control sobre panel (no texto)", T("ctl"), T("panel"), 3),
        ("borde de control sobre panel2 (no texto)", T("ctl"), T("panel2"), 3),
    ]
    return P

if __name__ == "__main__":
    fails = 0
    for name, t in (("AGENCIA (turquesa)", base), ("FCB (ambar)", fcb)):
        print("\n== %s ==" % name)
        try:
            for label, fg, bg, need in pairs(t):
                r = ratio(fg, bg)
                ok = r >= need
                fails += (not ok)
                print("%-6s %5.2f:1 (min %.1f)  %s  [%s sobre %s]" % ("OK" if ok else "FALLA", r, need, label, hx(fg), hx(bg)))
        except KeyError as e:
            print("token que falta en el CSS:", e)
    print("\nFallas: %d" % fails)
