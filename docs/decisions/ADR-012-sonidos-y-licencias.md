# ADR-012: Sonidos, música y fuentes incluidos — inventario y licencias

- Estado: Aceptada · 2026-11-23 · **Actualizada por ADR-015 (2026-11-24):** un solo paquete de recursos (sonidos, LUTs, fuentes) compartido por la agencia y la oficina FCB en `<app>/recursos/`; lo que tiene permiso pendiente va a `<app>/recursos/pendientes/`, desactivado (ver `docs/licencias-permiso-pendiente.md`). Uso interno: la licencia no excluye; los datos de clientes siguen separados.

## Regla
Todo recurso incluido en un paquete tiene una entrada en `sounds.json` / `assets.json` con: archivo, SHA-256, origen, autor, licencia, URL de origen y estado:
- `verified`: licencia y origen comprobados (archivo de licencia o página de origen guardada).
- `declared`: licencia declarada por quien nos dio el archivo, sin página de origen por archivo.
- `unknown`: sin licencia conocida → **no se incluye** en ningún paquete; se muestra marcado.

Uso interno (PCs de Job y de la oficina): `verified` y `declared`. Antes de dar el programa o un paquete a otra persona u organización: solo `verified`.

## Inventario (2026-11-23)

### Efectos de sonido
| Archivos | Dónde | Origen / licencia | Estado | Decisión |
|---|---|---|---|---|
| 19 SFX: chime, click, click-soft, error, glitch-1/2/3, impact-bass-1/2, key-press, notification, ping, pop, riser, sparkle, typing, whoosh, whoosh-short, whoosh-cinematic | `.claude/skills/media-use/audio/assets/sfx/` (con `manifest.json` y `CREDITS.md`) | `CREDITS.md` declara Pixabay Content License (uso comercial, sin atribución). Vienen de `video-production-skills`, repo **sin archivo de licencia propio** (acceso dado por el autor). No hay URL de Pixabay por archivo | `declared` | Se incluyen en `base-barketing` para uso interno. Tarea de verificación: encontrar la página de Pixabay de cada uno cuando haya internet y guardar URL y autor |
| pop, whoosh, whoosh-short usados en Caché | `marcas/cache/videos/261107-dime-quien-eres/work/assets/sfx/` | **Idénticos byte a byte** a los de arriba (comprobado con `cmp` el 2026-11-23) | `declared` | Mismo trato; no se duplican |
| SFX propios de Gabriel | — | Nunca se compartieron | NO DISPONIBLE | Se usan aproximaciones; reemplazar si Gabriel o Víctor los comparten |

### Música
| Archivo | Dónde | Origen / licencia | Estado | Decisión |
|---|---|---|---|---|
| `bed.wav` (96 BPM, ~91.5 s) | `marcas/cache/videos/261107-dime-quien-eres/work/assets/music/` | Generada por nosotros con numpy (`gen_bed.py`); `LICENSE.txt`: CC0 1.0 | `verified` | Se incluye (no contiene datos de clientes: puede ir en ambos espacios) |
| Mixkit 1140 y ~20 pistas/muestras Mixkit | `marcas/cache/videos/261108-tu-nariz-no-sirve/music/` | Nombre de origen Mixkit; no se guardó el texto de la licencia ni la página de cada pista | `unknown` hasta guardar la licencia | No se incluyen; se quedan en su proyecto |
| "Classique" (Francis Preve) | mismo proyecto | YouTube Audio Library; las condiciones (atribución o no) dependen de la pista y no están guardadas | `unknown` | No se incluye |

### Fuentes
| Fuente | Dónde | Licencia | Estado |
|---|---|---|---|
| Inter (Regular, Medium, SemiBold, Bold .ttf) | `cache-gabriel-edit-style/assets/fonts/` | OFL, con `LICENSE-Inter-OFL.txt` | `verified` |
| Caveat, Virgil, LXGW WenKai, Inter (.woff2) | `talking-head-recut/assets/fonts/` | Según `CREDITS.md`, textos OFL en el repo de origen; no hay archivo de licencia junto a cada fuente | `declared` (Virgil: confirmar licencia exacta) |

### Excluido siempre
`clientes/randomplayer/videos/referencias-personas/victor-voz-fuente-2026-11-08.wav`: es la voz de una persona (dato personal), no un recurso de sonido.

## Consecuencias
- Prueba automática P6: ningún recurso `unknown` en un paquete.
- La pantalla de Sonidos muestra el estado con color.
- Verificar los 19 SFX y las pistas de música es tarea de la Fase 0/1 cuando haya internet (búsqueda manual en las páginas de origen; no se descarga nada nuevo).
