# Plan por fases: Editor de Video Offline

Versión 0.3 · 2026-11-24 · **Reusar antes que construir** (ADR-015): las herramientas existentes entran temprano, por spikes cortos de evaluación. Lo automático sigue primero. Cada fase se planifica con `app-plan-phase`, la construye `app-developer` (pruebas primero) y se prueba solo en local. Job aprobó las instalaciones de este proyecto (2026-11-24); cada una igual pasa la aduana de `security-guardian` (S-06, S-09) y queda fijada con hash. Commits y repo remoto: solo con orden de Job.

## Resumen

| Fase | Nombre | MVP | Reusa (ADR-015) | Entregable |
|---|---|---|---|---|
| 0 | Medición | Sí | — | `spike/RESULTADOS-fase0.md` (0.A hecha en parte) |
| 1 | **Primera pasada automática (sin pantallas)** — en curso en `motor/` | Sí | faster-whisper + **Silero VAD ya incluido**, lógica de repeticiones de ai-video-editor, DeepFilterNet, pysubs2, filtros de ffmpeg, sonidos Kenney/CC0 + Film-Luts | `Editar automatico.bat` → borrador corregido + informe → confirmar → `final/` |
| 1b | Spikes de reuso R1, R2, R3, R7 (en paralelo a la Fase 1) | Sí | modelos turbo/turbo-latam, DeepFilterNet, CrisperWhisper (permiso pendiente), biblioteca compartida | Decisiones medidas que la Fase 1 incorpora |
| 2 | App: flujo automático | Sí | **Spike R4 al inicio**: base CutScript o dawn-cut vs librerías (react-timeline-editor, dnd-kit, wavesurfer.js) | El flujo principal con pantallas, en ambos espacios |
| 3 | Editor para corregir (Asistido) | Sí | Componentes de edición por texto de la base elegida; OpenTimelineIO para exportar | Transcripción editable, paneles, exportar a otros editores |
| 4 | Más estilos y formatos con gráficos | No | Spike R6: MediaPipe + PyAutoFlip + PySceneDetect (reencuadre) | Gabriel B-I; clip de video largo; tarjetas |
| 5 | Estilo desde ejemplo | No | Spike R5: PySceneDetect, librosa, RapidOCR, scikit-learn, beat_this | Borrador de estilo desde una referencia |
| 6 | "Calidad máxima" | No | Spike R9: Real-ESRGAN / RIFE ncnn-vulkan | Escalado, interpolación, denoise fuerte |
| 7 | Sugerencias con IA local | No | Spike R10: llama.cpp Vulkan + Qwen3 | Clips y ganchos sugeridos |
| 8 | Mac e instalador | No | — | Versión para la Mac M4 y otras PCs |
| — | Transcripción en GPU (opcional) | No | Spike R8: Const-me/Whisper (rápido) o whisper.cpp Vulkan (compilar) | Solo si Job quiere liberar la CPU |

**MVP = Fases 0 a 3.** La primera pasada automática completa existe al final de la Fase 1. Cambios de orden respecto a v0.2: la evaluación de herramientas reusables entra **antes** de cada fase que las usa (1b, inicio de 2, antes de 4-7); la biblioteca de sonidos y LUTs es **compartida** por la agencia y la oficina FCB (decisión de Job); lo restrictivo va a `docs/licencias-permiso-pendiente.md` y entra apagado y reemplazable.

---

## Spikes de reuso (evaluación corta antes de integrar)

Formato de cada spike: copiar o descargar a una carpeta de cuarentena (`%TEMP%/bmedit-cuarentena/<spike>/`), escanear con `python -I scripts/auditar-repo.py` (del repo de la agencia), revisión de `security-guardian`, ejecutar con la guardia de red (S-05) y sin conexión cuando sea posible, medir, anotar en `spike/RESULTADOS-reuso.md`, y solo entonces integrar con hash fijado. Versiones: las exactas se fijan **el día de la descarga** desde la página oficial y se anotan con su SHA-256 en `motor/tools.json` / `models.json` y en `VENDORED.md`; nunca "latest". Las versiones citadas abajo son las que vio el catálogo el 2026-11-23.

| Spike | Objetivo y criterio de decisión | Instalaciones / descargas (fuente oficial) | Cuándo |
|---|---|---|---|
| **R1 Modelos de español** | WER en 3 clips reales (Job marca la verdad: marcas, muletillas, nombres) y velocidad CPU de `medium` vs `large-v3-turbo` vs `turbo-latam`. Se adopta el que gane en calidad con velocidad ≤ 1.0x tiempo real | Pesos: Hugging Face `openai/whisper-large-v3-turbo` y `marianbasti/whisper-large-v3-turbo-latam` (commit fijado). Venv de cuarentena para convertir: `ctranslate2` (ya instalado 4.8.5), `transformers`, `torch` CPU (PyPI, versiones fijadas con hash). Respaldo si la conversión falla: `deepdml/faster-whisper-large-v3-turbo-ct2` (tercero: fijar commit y hash, aduana) | Ya (1b) |
| **R2 Limpieza de voz** | DeepFilterNet vs `afftdn` en 3 clips con ruido real (escucha a ciegas de Job + tiempo por minuto) | `deep-filter-0.5.6-x86_64-pc-windows-msvc.exe` de github.com/Rikorose/DeepFilterNet/releases (v0.5.6). Comparar el SHA-256 con el digest que publique la página de la release, si lo publica | Ya (1b) |
| **R3 Muletillas y tomas** | % de muletillas y tomas repetidas detectadas en los 3 clips: (a) reglas actuales + lógica copiada de ai-video-editor; (b) CrisperWhisper si Job recibe el permiso (P1) o, mientras tanto, solo para medir sin usar el resultado en entregas | `git clone` de github.com/timkulbaev/ai-video-editor (commit fijado) a cuarentena, solo para copiar código. CrisperWhisper: código de github.com/nyrahealth/CrisperWhisper (release v2.1.0) + pesos `nyralabs/CrisperWhisper` (Hugging Face) | Ya (1b); uso en entregas solo con permiso |
| **R7 Biblioteca compartida** | Armar `<app>/recursos/` con `assets.json` (hash, origen, autor, licencia, estado) y escuchar/ver cada archivo | Kenney: packs de audio CC0 desde kenney.nl (Interface Sounds, Impact Sounds, UI Audio, Digital Audio). Freesound: fichas CC0 elegidas una por una (Job descarga con su cuenta; p. ej. obturador id 170229). OpenGameArt: fichas con CC0 único. LUTs: github.com/YahiaAngelo/Film-Luts (commit fijado, MIT) y LUTs CC0 de editor-hub.com (confirmar licencia en la página) | Ya (1b) |
| **R4 Base de la interfaz** | Elegir entre (a) fork de CutScript, (b) fork de dawn-cut, (c) app nueva con react-timeline-editor + dnd-kit + wavesurfer.js. Criterios: llamadas de red y servicios en la nube, número de dependencias, calidad del código, facilidad de endurecer según S-08, encaje con el motor por stdio, cobertura de las pantallas del boceto | `git clone` a cuarentena: github.com/DataAnts-AI/CutScript y github.com/kwakseongjae/dawn-cut (commits fijados). Leer sin instalar; luego, en la cuarentena, `npm ci --ignore-scripts` con su lockfile para arrancarlos con la guardia de red activa. npm: `react-timeline-editor`, `@dnd-kit/core`, `wavesurfer.js` (versiones exactas, `save-exact`) | Inicio de la Fase 2 |
| **R5 Análisis de referencia** | Medir las 11 referencias de Gabriel y comparar con `formatos.md` (ritmo, alturas, BPM) | PyPI con hash: `scenedetect` (PySceneDetect 0.7.x) + `opencv-python-headless`, `librosa`, `rapidocr-onnxruntime` (comprobar que trae los modelos y no descarga), `scikit-learn`. Opcional: `beat_this` con checkpoint colocado a mano | Antes de la Fase 5 |
| **R6 Reencuadre** | Seguir la cara en 3 clips horizontales y producir 9:16 sin saltos | PyPI con hash: `mediapipe`; modelo `blaze_face_short_range.tflite` del almacenamiento oficial de modelos de MediaPipe (Google), hash fijado. Código de PyAutoFlip (github.com/AhmedHisham1/pyautoflip, commit fijado) solo para copiar | Antes de la Fase 4 |
| **R8 Transcripción en GPU** (opcional) | ¿Libera la CPU sin perder calidad? (a) Const-me/Whisper (release 1.12.0, DirectCompute, sin compilar) como prueba rápida; (b) whisper.cpp con Vulkan compilado | (a) release de github.com/Const-me/Whisper + modelo GGML `medium` de Hugging Face `ggerganov/whisper.cpp`. (b) código de github.com/ggml-org/whisper.cpp (tag fijado) + CMake + Visual Studio Build Tools + Vulkan SDK (LunarG) | Cuando Job lo pida |
| **R9 Calidad máxima** | Segundos por minuto y calidad visible de escalado e interpolación en la RX 6800 XT | Release `windows.zip` de github.com/xinntao/Real-ESRGAN-ncnn-vulkan (v0.2.0) y de github.com/nihui/rife-ncnn-vulkan (última release oficial); fork TNTwise solo si falla | Antes de la Fase 6 |
| **R10 LLM local** | Tokens/s y calidad en 10 transcripciones (selección de clips y ganchos, comparación a ciegas con Job) | Release `win-vulkan-x64` de github.com/ggml-org/llama.cpp (build fijado; confirmar que la release publica el binario Vulkan); GGUF de Qwen3-4B-Instruct-2507 y Qwen3-8B desde los repos oficiales de Qwen o `ggml-org` en Hugging Face | Antes de la Fase 7 |

Herramientas de cadena de suministro para todos los spikes (ya instalado o de PyPI con hash): `uv` (ya en la PC) para `uv pip compile --generate-hashes`; `pip-audit` y `bandit` (PyPI) antes de la firma de seguridad.

---

## Fase 0: Medición

### 0.A Sin instalar nada — HECHA EN PARTE (2026-11-23, voz sintética; ver `spike/RESULTADOS-fase0.md`)
| # | Resultado |
|---|---|
| M1 | Whisper `medium` int8 CPU: **0.72-0.85x tiempo real**, ~1.6-1.7 GB RAM |
| M3 | Detección de silencios: < 0.5 s (tiempo). % de aceptación: **pendiente** (voz real + Job) |
| M4 | Exportar 1 min (corte + subtítulos, 2 pasadas): CPU ~21-23 s, `h264_amf` ~20 s; cuello en decodificar/filtros/libass en CPU |
| M5 | Proxy 540p: ~2.5 s por minuto |
| M7 | loudnorm de una pasada: -14.8 LUFS → **no pasa**; usar dos pasadas |

**Pendiente de 0.A** (sin descargas): M2 calidad en marcas y M3 aceptación con 3 clips reales (Job marca la verdad); M6 filtergraph único; pico real de M7; M9 saltos de corte con Chrome/Edge ya instalados y un HTML local; **M11** costo de cada filtro de calidad Nivel 1 (`signalstats`, `grayworld`, `hqdn3d`, `nlmeans`, `nlmeans_vulkan`, `cas`, `vidstabdetect/transform`, `afftdn`, `deesser`, loudnorm 2 pasadas) sobre 60 s de 1080x1920; **M12** decodificación `-hwaccel d3d11va` + `h264_amf` vs CPU.

### 0.B Requiere OK de Job (descarga cuando haya internet + aduana)
| # | Medición | Descarga |
|---|---|---|
| M8 | **whisper.cpp con Vulkan en la RX 6800 XT** (candidato principal de GPU para transcribir): velocidad, CPU libre, calidad de marcas y tiempos por palabra frente a M1-M2 | Binario oficial de whisper.cpp con Vulkan + modelo GGML `medium`. **MEDIDO 2026-11-24**: compilado de v1.9.6; GPU ≈ 0,10-0,12× tiempo real (≈ 6-7 s por minuto) vs CPU ≈ 0,8×; texto equivalente a faster-whisper; calidad en marcas reales sigue en M2. Ver `spike/RESULTADOS-fase0.md`. |
| M10 | (Si se adelanta la Fase 7) llama.cpp Vulkan con modelo 7-8B Q4: tokens/s y calidad | Binario oficial + GGUF |
| M13 | (Antes de la Fase 6) Real-ESRGAN y RIFE ncnn-vulkan: segundos por minuto y calidad | Binarios oficiales + modelos |
| — | Verificar licencias: página de origen de los 19 SFX (Pixabay) y de la música Mixkit/YouTube Audio Library (ADR-012) | Nada se descarga: solo se consultan y guardan las páginas |

Aceleraciones: ninguna se anuncia sin estas mediciones.

---

## Fase 1: Primera pasada automática de punta a punta (sin pantallas)

**Objetivo:** que Job arrastre un clip sobre un ícono y reciba un borrador editado y corregido con el estilo, con informe de revisión, y lo apruebe para `final/`.
**Requisitos:** REQ-003 a 007, 010 a 014, 020 a 023, 030 a 033, 040 a 042, 050 a 052, 060 a 064, 070, 071 (paquetes `base-barketing` y `gabriel-cache` formatos A, E, F), 082 a 085, 120, 121, 123, 130 a 137 (sin pantalla); P1-P7.

Tareas:
1. Repo local en esta carpeta con `git init` (sin remoto), `.gitignore` de seguridad, `motor/`, `styles/`.
2. Venv propio (`%LOCALAPPDATA%/bmedit/venv`) con versiones fijadas (faster-whisper 1.2.1, ctranslate2 4.8.5, jsonschema, numpy, pytest; lista final con OK de Job).
3. Motor `bmedit`: copiar y refactorizar `jumpcut.py`, `subtitulos_ass.py`, `texto_gancho.py`, `mezclar_sfx.py`, `_comun.py`, `deadair.py` y `hookscore.py` (adaptado al español); `motor/ORIGEN.md`.
4. Esquemas `bmedit.project/1` y `bmedit.style/1`; paquetes `base-barketing` y `gabriel-cache` (A, E, F) — este último guardado en `marcas/cache/estilo-video/` de la oficina (S-07: Job decide si se crea desde la carpeta de la oficina o autoriza escribir ahí; mientras tanto, estilo sintético para pruebas).
5. Pasada automática `bmedit auto`: WAV 16 kHz → transcripción con `initial_prompt` de marcas → cortes → gancho (3 opciones) → subtítulos con resaltados → SFX por reglas → medición y corrección Nivel 1 → filtergraph único → loudnorm 2 pasadas → borrador → revisión (hoja de contactos, semáforo, antes/después en imágenes lado a lado, lista de decisiones).
6. Rendimiento (ADR-013, REQ-130 a 137): detección de hardware al arrancar (CPU, GPU, codificadores con prueba corta, filtros, backends); capa `device_router` por tarea con los 4 modos (Automático, Repartir CPU + GPU, Priorizar GPU, Solo CPU) y vuelta automática a CPU si falla la GPU; cola "videos a la vez" 1-3; `settings.json` local; registro de velocidades medidas por tarea (alimenta la columna "Medido en esta PC"). En Fase 1 el modo se elige en el menú del lanzador.
7. Lanzador `Editar automatico.bat`: arrastrar clip(s) → menú simple (espacio, cliente/marca, estilo, formato) → procesa → abre el informe (HTML local) y el borrador → pregunta "¿exportar a final? (s/n)".
8. Biblioteca compartida `<app>/recursos/` con `assets.json` (sonidos, LUTs, fuentes; ADR-012 + ADR-015 #16-17) llenada por el spike R7.
9. **Reuso (ADR-015), sin cambiar lo ya hecho en `motor/` salvo decisión de `app-developer`:** detección de voz con Silero VAD que ya trae faster-whisper (`faster_whisper.vad`), combinada con `silencedetect`; lógica de tomas repetidas y reinicios copiada de ai-video-editor (con aviso en `motor/ORIGEN.md`); interfaz `VoiceCleaner` con DeepFilterNet (si R2 lo aprueba) y respaldo `afftdn`; interfaz `Transcriber` lista para el modelo que gane R1 y para CrisperWhisper como opción apagada; evaluar pasar `ass.py` a pysubs2.
10. Seguridad imprescindible de la Fase 1 (revisión S-01 a S-06, S-11, S-12, S-15): ya está en curso en `motor/` (`guard.py`, `paths.py`, `proc.py`, `tools.json`); los binarios reusados (DeepFilterNet y los que vengan) se registran en `tools.json` con hash igual que ffmpeg.

Pruebas (pytest; clips sintéticos generados por ffmpeg dentro de la prueba): silencios, muletillas y tomas repetidas con casos conocidos; puntuación de gancho con frases de prueba; resaltados; reglas de SFX (Gabriel A → ninguno); cada corrección se activa solo con el problema inyectado (oscuro, dominante azul, ruido, zumbido de 60 Hz, temblor) y P7 en un clip limpio; paridad con los scripts originales; P1-P6; loudness -14 ± 0.5 LUFS y pico ≤ -1 dBTP; prueba con la red desactivada; cola de 3 videos (tiempo total vs uno por uno, solo se reporta lo medido).

**Criterios de aceptación:** 3 clips reales (uno de la agencia con `base-barketing`, un Caché formato A y uno E o F con `gabriel-cache`) salen por el lanzador sin tocar comandos; Job revisa los informes y exporta; tiempo total por clip medido y anotado.

---

## Fase 2: App con el flujo automático

**Antes:** boceto aprobado por Job (colores turquesa/ámbar ya aprobados); revisión de seguridad del plan por `security-guardian` (hecha 2026-11-23); instalaciones aprobadas por Job (versiones exactas, `npm ci --ignore-scripts`, S-06).
**Primer paso: spike R4 (2-3 días).** Elegir la base: fork de CutScript, fork de dawn-cut o app nueva con react-timeline-editor + dnd-kit + wavesurfer.js. Si gana un fork, se quita su backend (WhisperX/Python propio) y se conecta a nuestro motor por stdio; se eliminan llamadas a la nube y auto-update; se aplica el endurecimiento de S-08 antes de agregar pantallas. Si ninguno pasa la revisión, se copian solo sus componentes de edición por texto (MIT, con aviso) a una app nueva.
**Requisitos:** REQ-001, 002, 010, 012, 060, 080 (vista previa del borrador), 083, 122, 130-137 (pantalla); RNF-01, 02, 05; pantallas 1, 2, 3, 4, 5, 10 y 13 de `vision.md`. Paquetes `limpieza-yt-edit` y `reel-guionizado`.

Tareas: Electron endurecido (ADR-008) + cliente JSON-RPC (ADR-007); pantallas Elegir espacio, Inicio/Soltar material, Biblioteca, Procesando, Revisión (con cortina antes/después y 3 ganchos), Exportar, Ajustes con la sección **Rendimiento** igual al boceto (4 modos, tabla de dispositivo por tarea que cambia con el modo, columna "Medido en esta PC", videos a la vez 1-3, hardware detectado); lanzador `Abrir Editor.bat`.

Pruebas: Playwright para Electron con `data-testid`: soltar clip → procesar → revisar → cambiar gancho → apagar un arreglo → exportar; cambiar de modo y comprobar la tabla y el dispositivo usado en el registro; forzar un fallo del codificador GPU y comprobar la vuelta a CPU; prueba sin red; P4 entre espacios.

**Aceptación:** Job hace el flujo completo en la app, en ambos espacios, sin internet.

---

## Fase 3: Editor para corregir (cierra el MVP)

**Requisitos:** REQ-034, 043 (solo Asistido), 050-052, 061, 080, 081, 121, 122; pantallas 6, 7, 8, 9, 11.

Tareas (reusando la base de R4, react-timeline-editor, dnd-kit y wavesurfer.js; atajos J/K/L/I/O/M): reproductor con línea de tiempo virtual; transcripción editable; exportar el paquete de edición también como OpenTimelineIO (Premiere/Resolve); paneles de cortes, subtítulos/resaltados, sonidos (con estado de licencia) y arreglos por clip; "vista exacta"; deshacer/rehacer; autoguardado atómico; modo Asistido; pantalla Estilos (ver, duplicar, editar valores con validación).

Pruebas: borrar frase = corte; corregir "rasasi" sin cambiar tiempos; mover y quitar un SFX; apagar el denoise de un clip y verlo en el render; cierre a mitad de tarea y recuperación; 50 pasos de deshacer.

**Aceptación del MVP:** 10 videos reales hechos con el flujo automático; se anotan % exportados sin cambios, % de ganchos n.º 1 elegidos y minutos por video; `security-guardian` firma (dependencias, secretos, `.gitignore`, repo privado si ya existe, prueba sin red).

---

## Después del MVP

- **Fase 4 — Más estilos y formatos:** Gabriel B, C, D, G, H, I (superposiciones, contador, marcas, cierre B/N; plantillas PNG, ADR-010); `clip-video-largo`; `cabeza-parlante-tarjetas` (HyperFrames local; fuentes por verificar, ADR-012). Recorte de fondo de frascos solo tras aduana.
- **Fase 5 — Estilo desde ejemplo (ADR-011):** analizador offline; primero se valida contra los 11 videos de Gabriel; luego crea `cache-ediciones-agencia` desde los finales aprobados de Caché.
- **Fase 6 — "Calidad máxima" (ADR-014 Nivel 2):** solo si M13 da tiempos y calidad aceptables; botón opcional con tiempo estimado.
- **Fase 7 — Sugerencias con IA local (ADR-004):** medir (M10) y, si pasa, clips en videos largos y ganchos sugeridos.
- **Fase 8 — Mac e instalador:** Mac de Job Apple M4 16 GB (dato de la oficina); `h264_videotoolbox`; venv arm64; ffmpeg por ruta configurada; instaladores Windows y Mac (firma opcional US$99/año en Mac).
- **Extras en línea (siempre opcionales, ADR-008):** ninguno planificado.
- **CapCut:** posibilidad futura de exportar a CapCut. Por verificar. No se trabaja ahora.

## Lo que queda manual (por diseño)

Grabar; aprobar el borrador antes de exportar; corregir marcas mal reconocidas; elegir y licenciar música nueva; publicar; preparar descargas aprobadas cuando haya internet.
