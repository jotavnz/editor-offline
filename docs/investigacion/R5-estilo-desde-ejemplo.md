# R5 · Estilo desde ejemplo: analizador de referencia (2026-11-25)

Implementa ADR-011 con las librerias elegidas en ADR-015 #12. Codigo: `motor/bmedit/reference/`. Pruebas: `motor/tests/test_reference.py` (+ `test_reference_synth.py`, generador de videos sinteticos). Estado: **motor listo y probado con videos sinteticos; falta conectarlo al CLI y a la app (nota de integracion abajo) y medirlo con las 11 referencias reales de Gabriel (pendiente de Job).**

## Que hace
`style_from_reference(video, drafts_dir)` mide un video de referencia sin internet y escribe en `drafts_dir/<id>/`:
- `style.json`: borrador valido contra `bmedit.style/1` (el cargador del motor lo acepta). Cada valor lleva en `provenance` su confianza y su evidencia.
- `analysis.json`: todas las medidas crudas + el registro de campos (`valor`, `confidence` high/medium/low/none, `score` 0-1, `evidence`).
- `01-analisis-referencia.md`: resumen y tabla "Valores y confianza" (para la persona que revisa).
- `fonts/Inter-Medium.ttf` (copia de base-barketing) para que la carpeta sea un pack cargable.
El borrador **no se usa hasta que una persona lo revisa y lo guarda** (REQ-093). Lo que no se puede medir queda `NO DISPONIBLE` (valor vacio, motivo escrito); los campos que el esquema exige y no se miden (fuente, silencios) llevan el valor por defecto de `base-barketing` marcado `none` / "default: no medido".

## Que mide, con que, y a que campo va
| Dimension | Metodo | Campo del estilo | Confianza |
|---|---|---|---|
| Resolucion, fps, aspecto | ffprobe (con giro aplicado) | `canvas.*` (aspecto 9:16, 1:1, 4:5, 16:9 en `analysis`) | alta |
| Ritmo de cortes, largo de plano medio/mediana, cortes/min, curva por tercios | PySceneDetect `ContentDetector` alimentado con cuadros que decodificamos nosotros | `rules.avg_shot_s`, `median_shot_s`, `cuts_per_min`, `pacing...` | alta (cortes secos), media (muchos movimientos o >2.5 cortes/s) |
| Corte seco vs transicion | pico de la diferencia HSV en un cuadro vs rampa | `rules.hard_cut_ratio`, `rules.no_transitions` | media-alta |
| Gancho: primer texto, duracion, altura, tamano, mayusculas | RapidOCR (ONNX) cada 1/6 s (menos en videos largos) + seguimiento de cajas | `hook.on_screen_s`, `hook_text.y`, `hook_text.size_pct_w`, `formats.referencia.hook_text.{duration,y,upper}` | media (altura, duracion), baja (tamano) |
| Subtitulos: banda, tamano, mayusculas, palabras por tarjeta | OCR + agrupar cajas en la misma banda | `subtitles.y`, `size_pct_w`, `lower`, `max_words`, `formats.referencia.subtitle_y` | media; palabras por tarjeta baja (el OCR a veces pierde espacios) |
| Color del texto y del resaltado | k-means (scikit-learn) sobre los pixeles de la caja, relleno = grupo mas vivido lejos del color del anillo | `highlights.color/enabled`; color base en `analysis` | media; baja con fondos muy cargados |
| Golpes de sonido (SFX) y su tiempo respecto a los cortes | inicios de energia (librosa `onset_strength` + `onset_detect`) | `sfx_rules.referencia` (`on: cut` + `offset`, `on: hook`) | media sin musica; baja con musica |
| Cama de musica, nivel, tempo | energia sostenida (percentil 10 del RMS) + autocorrelacion | `formats.referencia.music`; nivel y BPM en `analysis` | baja-media |
| Loudness y pico real | ffmpeg `ebur128` | `audio.lufs`, `audio.true_peak` (recortados al rango del esquema, dicho en la evidencia) | alta |
| Color: paleta, balance calido/frio, saturacion, contraste | k-means de 5 colores + estadisticas de luma/HSV sobre cuadros muestreados | `analysis.grade.*` | media |
| LUT cercano | firma de cada .cube de `library/luts` (efecto sobre una rampa gris y 12 colores) frente a la desviacion de la referencia respecto a una linea base neutra supuesta; parser de .cube propio y estricto | `quality.lut` (sugerencia) | baja |
| Margenes de texto / zona segura | extremos de las cajas de gancho y subtitulos, limitados al margen estandar 9:16 (0.14 / 0.35 / 0.06) | `safe_zone.*` | baja |
| Tipografia exacta, zoom/punch-in, sombra/contorno, palabras del texto, sonidos y musica originales, intencion | no medible | `NO DISPONIBLE` | n/a |

Nota de unidades: el OCR da el alto de caja; se convierte a tamano "em" con un factor calibrado (mayusculas 0.85, minusculas 1.2) y el estilo guarda el tamano ASS = em x 1.2 (en ASS `FontSize` es la altura de linea). Comprobado contra el borrador del propio motor (`out/borrador-sintetico`, subtitulos al 6.1 % del ancho y y=0.60): mide y=0.603 y 5.4 % (error -11 %).

## Exactitud medida (video sintetico de 12 s, 540x960, 30 fps, verdad conocida)
| Dimension | Verdad | Medido | Error | Tolerancia en la prueba |
|---|---|---|---|---|
| 11 cortes | 1.0, 1.6, 2.8 ... 10.2 s | los 11, sin falsos | 0 ms | 70 ms (2 cuadros) |
| Plano medio / mediana / cortes por min | 1.0 / 0.95 / 55 | 1.0 / 0.95 / 55 | 0 | 0.05 / 0.08 / 3 |
| Cortes secos | 100 % | 100 % | 0 | >= 90 % |
| Inicio del gancho / duracion | 0.20 s / 2.4 s | 0.17 s / 2.5 s | -0.03 / +0.1 s | 0.35 / 0.5 s |
| Altura del gancho / de los subtitulos | 0.24 / 0.62 | 0.240 / 0.619 | < 0.002 | 0.03 |
| Tamano gancho / subtitulos (em, % del ancho) | 10.0 / 8.9 | 9.8 / 9.1 | -2 % / +2 % | 25 % |
| Mayusculas, palabras por tarjeta | MAYUS / minus, 2 | igual | 0 | exacto |
| Color de relleno / resaltado | blanco / #FFE600 | #F9F9F9 / #F3DE11 | 8 de 255 en rojo | tono +-15 grados |
| 9 golpes de sonido | 0.2, 1.0, 2.8 ... | los 9 | +4 a +9 ms | 40 ms |
| Cortes con golpe (8 de 11) | 0.727 | 0.727 | 0 | 0.02 |
| Cama de musica (-18 dB) | si / nivel -18 | si / -18.1 | 0.1 dB | 3 dB |
| Sin musica (solo golpes) | no | no | ok | exacto |
| Calido / frio | +/- | +0.34 / -0.37 en R-B | signo correcto | signo y > 0.2 |
| Tono de la paleta (frio / calido) | ~210 / ~33 grados | 207.7 / 33.0 | < 3 grados | rangos |
Limites honestos: es un video limpio. Con material real el OCR se equivoca mas, los golpes se confunden con la musica (por eso baja la confianza cuando hay cama), el color del texto sobre fondos muy cargados es poco fiable (la confianza baja sola cuando la desviacion del fondo pasa de 45) y la sugerencia de LUT depende de una linea base neutra supuesta. En `out/borrador-sintetico` (fondo de barras de color, 2 cortes) el analizador dio cortes `NO DISPONIBLE` (correcto: no hay ritmo), banda de subtitulos correcta y colores dudosos marcados.
**La exactitud con las 11 referencias reales de Gabriel (`formatos.md`) esta sin medir**: el ADR pide compararlas antes de darlo por bueno.

## Rendimiento
Video sintetico de 12 s: ~17 s (OCR ~9 s). Video de 180 s (tope de analisis): ~2 min (OCR limitado a 240 cuadros, a 6 cuadros/s en videos cortos y menos en largos; se reutiliza el resultado si el cuadro casi no cambio). Se puede pasar un `progress(stage, fraccion)`; respeta la cancelacion de `proc` (`check_cancel`) entre etapas.

## Seguridad
- La referencia es una entrada no confiable: ffmpeg la abre por `proc` (lista blanca de protocolos, contenedor validado, tope de 4 GB y de 180 s). PySceneDetect, OpenCV y librosa reciben arreglos de numpy, nunca la ruta del archivo.
- Sin red: modelos OCR dentro del wheel con SHA-256 fijado y verificado antes de cargar; librosa no usa `pooch`. Prueba con la guardia de sockets instalada: cero eventos.
- El texto leido de la referencia es dato: se recorta, se limpian los caracteres de control y solo se guardan longitud, mayusculas y numero de palabras; **ninguna palabra de la referencia entra a `style.json`, `analysis.json` ni al informe** (pruebas `test_reference_words_never_enter_the_outputs` y `test_hostile_on_screen_text_is_only_data`). `highlights.keywords` queda vacio.
- Solo se escriben 3 archivos con nombre fijo + la fuente, dentro de `drafts_dir/<id>/`; la ruta de salida debe ser absoluta.
- Dependencias nuevas, licencias y proceso de instalacion con hash: `motor/ENTORNO.md`, seccion "Analizador de estilo desde ejemplo". `opencv-python-headless` trae FFmpeg LGPL propio que no se usa; `soxr` es LGPL-2.1+ (uso interno). Nada de esto sale de la oficina.

## Nota de integracion (para despues de la tarea 2.3; no se edito ningun archivo existente)
1. **CLI** (`motor/bmedit/cli.py`): subcomando `style-from`:
   ```python
   sf = sub.add_parser("style-from", help="borrador de estilo desde un video de referencia")
   sf.add_argument("video")
   sf.add_argument("--out", required=True, help="carpeta de borradores (absoluta); se crea <out>/<id>/")
   sf.add_argument("--no-ocr", action="store_true"); sf.add_argument("--no-lut", action="store_true")
   # handler (importar dentro, para no cargar librosa/onnxruntime en los demas comandos):
   #   from .reference import style_from_reference
   #   r = style_from_reference(args.video, args.out, ocr=not args.no_ocr, suggest_lut=not args.no_lut)
   #   print(json.dumps({"style_id": r["style_id"], "paths": r["paths"], "warnings": r["warnings"]}))
   ```
   `guard.install()` ya corre al inicio del CLI; no hace falta nada mas. Salida recomendada: `<workspace>/referencias/borradores/<id>/` (la referencia vive en `referencias/`, fuera de git). Para que `styles.list` lo vea y se pueda revisar, la app copia la carpeta a `<workspace>/estilos-video/<id>/` (agencia) o `<workspace>/marcas/<owner>/estilo-video/<id>/` (oficina) (carpetas de `Workspace.style_dirs`) solo cuando la persona pulsa "Guardar" (el borrador no se carga solo).
2. **IPC** (`motor/bmedit/serve.py`, `app/src/shared/ipc.ts`, `validate.ts`): metodo `style.fromReference` con params `{path: <ruta absoluta de un video elegido con el dialogo>, owner?: slug}`. Debe ser un trabajo de la cola (como `job.start`: tarda de 15 s a 2 min), con progreso por etapa (`probe, shots, audio, text, grade`) via `progress=` y cancelable (el token de `proc` ya lo respeta). Resultado: `{style_id, draft_dir, fields: [{path, value, confidence, score, evidence}], warnings}`; la pantalla "Estilos" muestra la tabla de confianza y los `NO DISPONIBLE` para completarlos a mano. Validar `path` con `_check_clip`. Segundo metodo (sin trabajo): `style.saveDraft {style_id, owner}` que copia el borrador al espacio tras la revision (REQ-093).
3. Esquemas: no cambia `style.schema.json` (el borrador usa solo campos existentes; los extra viven en `analysis.json`). Si se quiere guardar color del texto o del gancho, hay que agregar `subtitles.color` y `hook_text.color` al esquema y a `ass.py`.
4. Primer uso previsto (ADR-011): medir los finales aprobados de Caché para crear `cache-ediciones-agencia`, y las 11 referencias de Gabriel para fijar el error aceptado por dimension.

## Decisiones tomadas aqui
- RapidOCR 1.4.4 (modelos PP-OCRv4 incluidos) en vez de Tesseract: ya estaba elegido en ADR-015 y no descarga nada. Solo los modelos de deteccion y reconocimiento; el clasificador de angulo se desactiva.
- ContentDetector (umbral 24, plano minimo de 0.1 s) y una puntuacion HSV propia solo para distinguir corte seco de transicion.
- `beat_this` no se instalo: librosa cubre el tempo orientativo; solo se justifica si una referencia con musica fuerte lo necesita (ADR-015 #12).
- No se uso `scenedetect.open_video` ni `cv2.VideoCapture`: abririan el archivo fuera de `proc` (S-01).
