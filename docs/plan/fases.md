# Plan por fases: Editor de Video Offline

Versión 0.5 · 2026-11-25 (instalador y actualizador: ADR-017; editor y archivos de estilo: ADR-018) · Estado: Fase 1 hecha; Fase 2.0-2.3 hechas y firmadas; 2.4-2.6 hechas y firmadas con cambios (Q-1 cerrado); 2.7 construida; aceptación de administrador 24/24 sobre `6783d12`; hallazgos I-2..I-10 de su firma cerrados en `ae50bfc` (por usuario 24/24), pendiente la nueva corrida de Job como administrador, I-1 y Windows Sandbox · **Reusar antes que construir** (ADR-015): las herramientas existentes entran temprano, por spikes cortos de evaluación. Lo automático sigue primero. Cada fase se planifica con `app-plan-phase`, la construye `app-developer` (pruebas primero) y se prueba solo en local. Job aprobó las instalaciones de este proyecto (2026-11-24); cada una igual pasa la aduana de `security-guardian` (S-06, S-09) y queda fijada con hash. Commits y repo remoto: solo con orden de Job.

## Resumen

| Fase | Nombre | MVP | Reusa (ADR-015) | Entregable |
|---|---|---|---|---|
| 0 | Medición | Sí | — | `spike/RESULTADOS-fase0.md` (0.A hecha en parte) |
| 1 | **Primera pasada automática (sin pantallas)** — en curso en `motor/` | Sí | faster-whisper + **Silero VAD ya incluido**, lógica de repeticiones de ai-video-editor, DeepFilterNet, pysubs2, filtros de ffmpeg, sonidos Kenney/CC0 + Film-Luts | `Editar automatico.bat` → borrador corregido + informe → confirmar → `final/` |
| 1b | Spikes de reuso R1, R2, R3, R7 (en paralelo a la Fase 1) | Sí | modelos turbo/turbo-latam, DeepFilterNet, CrisperWhisper (permiso pendiente), biblioteca compartida | Decisiones medidas que la Fase 1 incorpora |
| 2 | App: flujo automático | Sí | **Spike R4 hecho (ADR-016): app nueva sobre el boceto**, sin fork de CutScript/dawn-cut; piezas MIT sueltas, wavesurfer.js y react-virtuoso | El flujo principal con pantallas, en ambos espacios |
| 2.7 | **Instalador único de Windows** (ADR-017 §1) — reemplaza al lanzador `.bat` | Sí | electron-builder NSIS, Python embebido oficial, Windows Sandbox para probar | `BMEdit-Setup-<versión>.exe` (+ componentes al lado): app, motor, ffmpeg, whisper.cpp Vulkan, modelos, DeepFilterNet, biblioteca, firewall, desinstalador |
| 3 | Editor para corregir (Asistido) **+ editor de estilos y archivos `.bmstyle`** (ADR-018) | Sí | Componentes de edición por texto de la base elegida; OpenTimelineIO para exportar; formulario generado del esquema | Transcripción editable, paneles, exportar a otros editores; crear/duplicar/ajustar estilos; importar/exportar estilos entre oficinas y PCs |
| 3.5 | **Actualizador y canal de versiones** (ADR-017 §2-3) | No (justo después del MVP) | Repo privado de versiones, firma Ed25519 con `crypto` de Node | `BMEdit-Actualizador.exe` (solo cuando Job lo abre), actualización desde USB, volver a la versión anterior, proceso mensual de versiones probadas |
| 4 | Más estilos y formatos con gráficos | No | Spike R6: MediaPipe + PyAutoFlip + PySceneDetect (reencuadre) | Gabriel B-I; clip de video largo; tarjetas |
| 5 | Estilo desde ejemplo | No | Spike R5: PySceneDetect, librosa, RapidOCR, scikit-learn, beat_this | Borrador de estilo desde una referencia |
| 6 | "Calidad máxima" | No | Spike R9: Real-ESRGAN / RIFE ncnn-vulkan | Escalado, interpolación, denoise fuerte |
| 7 | Sugerencias con IA local | No | Spike R10: llama.cpp Vulkan + Qwen3 | Clips y ganchos sugeridos |
| 8 | Mac (instalador `.dmg` + mismo actualizador) y firma de código opcional | No | — | Versión para la Mac M4 |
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
| **R4 Base de la interfaz** | **HECHO 2026-11-24** (`investigacion/R4-evaluacion-ui.md`, ADR-016: gana (c), app nueva sobre el boceto). Elegir entre (a) fork de CutScript, (b) fork de dawn-cut, (c) app nueva con react-timeline-editor + dnd-kit + wavesurfer.js. Criterios: llamadas de red y servicios en la nube, número de dependencias, calidad del código, facilidad de endurecer según S-08, encaje con el motor por stdio, cobertura de las pantallas del boceto | `git clone` a cuarentena: github.com/DataAnts-AI/CutScript y github.com/kwakseongjae/dawn-cut (commits fijados). Leer sin instalar; luego, en la cuarentena, `npm ci --ignore-scripts` con su lockfile para arrancarlos con la guardia de red activa. npm: `react-timeline-editor`, `@dnd-kit/core`, `wavesurfer.js` (versiones exactas, `save-exact`) | Hecho |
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

**Decisión de base (spike R4 hecho 2026-11-24, `decisions/ADR-016-base-de-la-app.md`, `investigacion/R4-evaluacion-ui.md`):** app nueva sobre el boceto aprobado; **sin fork** de CutScript ni dawn-cut (se copian piezas pequeñas MIT con aviso en `NOTICE-terceros.md`). Electron 45 + React 18 + TypeScript + Vite; el motor `bmedit` es la única fuente de verdad.
**Antes:** boceto aprobado por Job (turquesa/ámbar); revisión de seguridad del plan (hecha 2026-11-23); instalaciones de npm con OK de Job (versiones exactas, `npm ci --ignore-scripts`, S-06).
**Requisitos:** REQ-001, 002, 010, 012, 060, 080 (vista previa del borrador), 083, 122, 130-137 (pantalla); RNF-01, 02, 05; pantallas 1, 2, 3, 4, 5, 10 y 13 de `vision.md`. Paquetes `limpieza-yt-edit` y `reel-guionizado`.

### Versiones a fijar (verificadas en npm el 2026-11-24; la tarea 2.0 las reconfirma)
Node 24.14.0 (dev) · **electron 45.3.4** (Node 24.22.3, Chromium 156; parche más nuevo de 45.x con ≥ 7 días) · **react / react-dom 18.3.1** · **typescript 5.9.3** · **vite 7.3.8** · **@vitejs/plugin-react 5.2.0** · **electron-vite 6.0.0** (plan B 5.0.0 o Vite directo) · **zustand 5.1.0** · **react-virtuoso 4.18.21** · **wavesurfer.js 8.0.5** · **zod 4.6.7** · **vitest 3.2.7** · **@playwright/test 1.65.0**. `electron-builder 26.18.1` solo en Fase 8. Todo con `save-exact`, lockfile y `npm ci --ignore-scripts` (el binario de Electron se baja a mano, ver ADR-016).

### Tareas
Carpeta: `app/` dentro de este repo (`app/src/main`, `app/src/preload`, `app/src/renderer`, `app/tests`).

| # | Tarea | Aceptación |
|---|---|---|
| **2.0** | **Armazón endurecido, sin pantallas.** `npm init` con versiones exactas; ventana con `contextIsolation`, `sandbox: true`, `nodeIntegration: false`, `webSecurity: true`, `webviewTag: false`; esquema propio `bmedit-app://` para cargar la UI (no `file://`) y `bmedit-media://<id>` con `protocol.handle` y soporte de rangos (id → archivo dentro de la raíz activa, 403 al resto); CSP de S-08 sin `unsafe-inline`; banderas de S-05 (`--no-proxy-server`, `--host-resolver-rules="MAP * ~NOTFOUND"`, `--disable-background-networking`, etc.), WebRTC y permisos denegados, corrector ortográfico local, `crashReporter` sin iniciar, DevTools solo en desarrollo; `will-navigate`/`will-redirect`/`setWindowOpenHandler`/`will-attach-webview` denegados; fusibles de Electron; `NOTICE-terceros.md` | Prueba Playwright lee las `webPreferences` de la ventana creada y los fusibles; página de prueba intenta `fetch`, XHR, WebSocket, `<img>`, `sendBeacon`, `window.open`, fuente remota: servidor canario local en 0 y cada intento en el registro; `security-guardian` firma |
| **2.1** | **Contrato IPC y cliente del motor.** Cliente JSON Lines en el main (ver abajo); esquemas zod; preload con funciones concretas (nunca `ipcRenderer` suelto); `event.senderFrame.url` verificado en cada `handle`. Del lado del motor se necesita `bmedit serve` (no existe aún: `motor/bmedit/cli.py` solo tiene `auto`, `export`, `styles`, `system`); pedirlo a `app-developer` como tarea del motor, reusando las mismas funciones de la CLI | Prueba con un motor simulado (eco) y otra con `bmedit serve` real: `system.info` responde; mensaje mal formado, id desconocido y línea > 1 MB se rechazan; si el hijo muere se reinicia o se avisa |
| **2.2** | **Shell y navegación**: tokens CSS del boceto (turquesa/ámbar por espacio, escala de texto, 3 radios, foco), barra superior, estado "Sin internet", skip link, foco al h1 por pantalla, `document.title`; pantallas 1 Espacio y 2 Biblioteca con estados vacío/error del boceto | Playwright: elegir espacio → biblioteca; la biblioteca de un espacio nunca lista proyectos del otro (P4) |
| **2.3** | **Nuevo video + Procesando**: arrastrar clips (ruta con `webUtils.getPathForFile` solo en el preload → `project.import`), nombre validado, estilo, formato, botón primario "Editar automáticamente"; Procesando con `progressbar`, pausar, cancelar con confirmación, error y GPU → CPU dentro del bloque | Pasada automática real con un clip de prueba; evento `progress` visible; cancelar deja el proyecto consistente |
| **2.4** | **Revisión**: reproductor `<video>` con el proxy por `bmedit-media://`, línea de tiempo virtual que salta los cortes (ADR-005, `requestVideoFrameCallback`; referencia de cálculo: `sync.ts`/`timeline.ts` de dawn-cut), cortina antes/después, 3 ganchos, semáforo con veredicto y lista de decisiones, aprobar → exportar. Prueba de humo de rendimiento: transcripción de ~1 500 palabras (video de 10 min) sin saltos de reproducción ni bloqueo de la UI | Medido y anotado en `spike/RESULTADOS-fase2.md` (sin cifras inventadas); plan B de la línea de tiempo (react-timeline-editor) si falla |
| **2.5** | **Exportar y Estilos (solo lectura)**: perfil, fps, progreso, resultado con próximos pasos, disco lleno; lista de estilos del espacio | Exportar a `final/` con el motor real |
| **2.6** | **Ajustes → Rendimiento** igual al boceto: 4 modos, tabla por tarea desde `perf.table` (no escrita en la UI), columna "Medido en esta PC", videos a la vez 1-3, hardware detectado, fila "Falta modelo" | Cambiar de modo cambia la tabla y el dispositivo en el registro; forzar fallo del codificador GPU vuelve a CPU |
| **2.7** | **Instalador único de Windows (ADR-017 §1)**, en lugar del lanzador `.bat`: electron-builder NSIS por máquina en `C:\Program Files\BMEdit\`; Python embebido oficial (`python-3.11.9-embed-amd64.zip`, hash fijado) con el motor y sus dependencias del lockfile con hashes; ffmpeg/ffprobe, `whisper-cli.exe` Vulkan y `deep-filter.exe` verificados contra `tools.json`; modelos y biblioteca compartida como componentes en `C:\ProgramData\BMEdit\` (solo lectura); grupo de reglas "BMEdit (sin internet)" creado con elevación (cierra F-1); fusibles `OnlyLoadAppFromAsar` y `EnableEmbeddedAsarIntegrityValidation`; desinstalador que nunca toca los espacios; las rutas de `%LOCALAPPDATA%\bmedit\bin|models` se mantienen solo en desarrollo. Pruebas E2E completas sobre la versión instalada | En **Windows Sandbox sin red**: instalar con un solo archivo, editar un clip de prueba de punta a punta, comprobar las reglas de firewall y el canario sin red, desinstalar y verificar que no queda nada fuera de lo esperado; tamaño real medido (límite de NSIS por verificar); `security-guardian` firma el empaquetado (condición de la firma 2.1). Luego Job hace el flujo completo en ambos espacios sin internet |

Estado 2.1 (2026-11-24): HECHA en lo funcional. `bmedit serve` (protocolo `bmedit.ipc/1`) en `motor/bmedit/serve.py`; cliente, controlador, protocolo `bmedit-media://` real y panel de depuración en `app/`. Pendiente: nueva revisión de `security-guardian` (condición 5 de la firma 2.0) antes de fusionar a otra rama; la fase 2.3 agrega arrastrar un archivo real (la ruta solo entra por `source.path` de `job.start`, ya implementado y probado en el motor).

Estado 2.3 (2026-11-25): HECHA en lo funcional (flujo automatico completo: Nuevo video, Procesando, Revision, Exportar). Motor: `clip.check`, `project.decide`, `project.rerender` (rearma el borrador con las propuestas aceptadas o rechazadas sin transcribir de nuevo), miniatura `thumbnails/poster.jpg`, datos de revision en `project.get`, codigo `E_DISK_FULL`; S-4, S-5 y S-6 cerrados. App: el renderer nunca tiene una ruta (dialogo nativo o `webUtils` en el preload, el main valida con la lista blanca del motor y entrega un `clip_id`); S-3 cerrado (la aprobacion de exportar es un cuadro nativo del proceso principal, el esquema ya no admite `approve`); N-1 a N-4 de la firma 2.2. Pendiente para 2.5: perfil, resolucion y fps al exportar (hoy se exporta el borrador tal cual) y la lista de estilos; pausar un trabajo no existe en el motor y no se pidio. Evidencia: `docs/evidencia-2.3/`. Requiere nueva revision de `security-guardian` (la ruta del clip real ya entra por el canal).

Estado 2.4 (2026-11-25): HECHA. Vista previa de cortes sobre el proxy 540p del motor (`project.proxy`, `motor/bmedit/proxy.py`), línea de tiempo virtual que salta los cortes con `requestVideoFrameCallback` (`app/src/renderer/lib/timeline.ts`, `components/PreviewPlayer.tsx`), cortina antes/después contra el borrador, 3 ganchos para elegir (`project.hook`, rearmar con el elegido) y semáforo y decisiones de 2.3. Prueba de humo con 1 500 palabras y 10 min: 20 saltos en 5 corridas, peor aterrizaje 6,5 ms, de 2 a 6 cuadros perdidos de ~680, 0 tareas largas (`spike/RESULTADOS-fase2.md`). No hace falta el plan B. P-3 (exclusión por proyecto durante la exportación) y P-4 (avisos sin rutas) cerrados con pruebas. Evidencia: `docs/evidencia-2.4/`.

Estado 2.5 (2026-11-25): HECHA. Exportar con perfil (borrador/final), resolución (fuente/720p) y fps (24/30) con el motor real (E2E verifica 720x1280 a 24 fps con ffprobe). La escritura en `final/` se prepara aparte y se instala por renombrado, con vuelta atrás si falla. Estilos en solo lectura con origen y estado de revisión, más "Crear estilo desde un ejemplo" (R5): el video entra por el diálogo nativo, el proceso principal lo cambia por un `clip_id` opaco y el motor lo vuelve a comprobar con `check_clip_path` al encolar y al ejecutar. El borrador se guarda "sin revisar" y Nuevo video no lo ofrece. Tiempos de exportación en `spike/RESULTADOS-fase2.md`. Evidencia: `docs/evidencia-2.5/`.

Estado 2.6 (2026-11-25): HECHA. Ajustes → Rendimiento con 4 modos, tabla por tarea desde `perf.table` (medición local del motor; "falta medir" si no hay registro), videos a la vez 1-3, hardware detectado, modelos y herramientas con fila "Falta modelo", y Calidad máxima (escalar e interpolar) apagada por defecto con el tiempo estimado y la recomendación del spike G. El paso GPU → CPU del codificador viene de 2.3 (aviso dentro del bloque). Evidencia: `docs/evidencia-2.6/`.

Estado 2.7 (2026-11-25): CONSTRUIDA. Aceptación de Job como administrador sobre `6783d12`: 24/24 (`docs/evidencia-2.7/aceptacion-admin-261125/`). Windows Sandbox no está activado en esta PC. Firma `docs/seguridad/FIRMA-instalador-2.7-2026-11-25.md`: I-2, I-3 (manifiesto verificado antes de cualquier paso elevado, NSIS 3.12), I-4 (la app instalada sale con 2 ante switches de depuración), I-5, I-6 (app y motor probados sin elevar), I-8, I-9 e I-10 CERRADOS en `ae50bfc`. Nuevo instalador por máquina: 459 MB, SHA-256 `0e602e467baec99c9b5c4eda30b442903cfe6befcff1a94eeefb02897feb488f`. Componentes: 2 986 MB, en `componentes/`. Por usuario, sin elevar: 24/24 (`docs/evidencia-2.7/resultado-por-usuario.json`), incluido el primer arranque sin `workspaces.json`. PENDIENTE: la nueva corrida de Job como administrador (`-DejarInstalado`, orden en `docs/CONTINUIDAD.md`), I-1 (ACL y `PATH` de `C:\VulkanSDK`, decisión de Job), una nueva firma de `security-guardian` y Windows Sandbox. Abiertos sin bloquear: I-7, I-11, I-12, I-13, Q-15.

Pendiente de 2.4-2.6: prueba con material real de cámara (firmadas con cambios: `docs/seguridad/FIRMA-fase-2.4-2.6-y-empaquetado-2026-11-25.md`). Bitácora compartida entre sesiones: `docs/CONTINUIDAD.md`.

Reglas de la fase: ninguna pantalla se escribe antes de aprobar la 2.0; transcripciones, ganchos y nombres de archivo se muestran con nodos de React (nunca `dangerouslySetInnerHTML`; prueba con `<img src=x onerror=...>`); `data-testid` en todos los controles (`app-harmonize`).

### Contrato IPC UI ↔ motor (borrador v0, se cierra en la tarea 2.1)

Transporte: el main lanza `python -I -m bmedit serve` (venv de `%LOCALAPPDATA%/bmedit/venv`, lista de argumentos, `shell: false`, entorno mínimo: no se hereda `process.env` completo) y habla por stdin/stdout: **una línea JSON por mensaje**, UTF-8, tope 1 MB por línea; logs del motor por stderr a archivo, nunca por stdout. Sin puertos.

```
UI --window.bmedit.<fn>(args)--> preload --ipcRenderer.invoke("bm:<method>")--> main
main --valida esquema zod--> {"id":17,"method":"project.open","params":{"project_id":"..."}}      (stdin del motor)
motor --> {"id":17,"result":{...}}  |  {"id":17,"error":{"code":"E_NOT_FOUND","message":"...","detail":null}}
motor --> {"event":"progress","job":"j3","step":"transcribe","pct":42,"device":"cpu"}
motor --> {"event":"job.done","job":"j3","result":{...}}  |  {"event":"job.error","job":"j3","error":{...}}
```

Reglas: `id` entero creciente generado por el main (el renderer nunca lo ve); el main mantiene la tabla id → promesa y expira peticiones sin respuesta; los eventos llegan al renderer por un único canal `bm:event` con esquema; el renderer maneja **ids** (`workspace_id`, `project_id`, `source_id`, `word_id`, `cut_id`, `media_id`), nunca rutas, salvo la ruta de un archivo soltado, que va solo a `project.import`.

| Método (de `design.md` §5.1) | Parámetros | Resultado |
|---|---|---|
| `system.info` | — | hardware, codificadores, filtros, modelos presentes/faltantes, versión del motor |
| `settings.get` / `settings.set` | `{perf_mode?, parallel_videos?}` | ajustes actuales |
| `perf.table` | `{mode}` | filas `{task, device, measured}` |
| `workspace.list` / `workspace.open` | `{workspace_id}` | espacios; el abierto fija la raíz permitida |
| `project.list` | `{filter?}` | `[{id, slug, status, format, style, duration}]` |
| `project.create` | `{slug, format, style}` | `{project_id}` |
| `project.import` | `{project_id, file_path}` (única ruta que cruza) | `{source_id}` (valida S-01/S-03; deja el archivo dentro de `raw/`) |
| `project.open` / `project.save` | `{project_id}` | `project.json` validado (`bmedit.project/1`) |
| `auto.start` | `{project_id}` | `{job}`; eventos `progress`, luego `job.done` con el borrador |
| `edl.update` | `{project_id, base_rev, ops:[{op:"cut.set_status"/"cut.add"/"word.edit"/...}]}` | proyecto nuevo + `rev`; `E_CONFLICT` si `base_rev` no coincide |
| `edl.undo` / `edl.redo` | `{project_id}` | proyecto nuevo + `rev` |
| `hook.choose`, `quality.toggle` | `{project_id, ...}` | proyecto nuevo |
| `style.list` / `style.get` / `style.validate` | `{style_id}` | metadatos / paquete / errores |
| `render.preview_exact` / `render.draft` / `render.final` | `{project_id, range?}` | `{job}`; resultado con `media_id` para `bmedit-media://` |
| `review.run` | `{project_id}` | informe (semáforo, decisiones, hoja de contactos como `media_id`) |
| `package.export` | `{project_id, targets:["mp4","srt","json","otio"?]}` | `{job}` |
| `job.cancel` | `{job}` | `{ok}` |
| `media.peaks` / `media.thumbs` | `{source_id, range?}` | picos y miniaturas calculados por el motor y cacheados (clave: sha, mtime, tamaño) |

Códigos de error del motor: `E_BAD_REQUEST`, `E_NOT_FOUND`, `E_CONFLICT`, `E_PATH_DENIED` (S-01/S-03), `E_MODEL_MISSING`, `E_DEVICE_FALLBACK` (informativo), `E_CANCELLED`, `E_INTERNAL`. El motor es el dueño del estado: la UI mantiene un espejo (Zustand) que se reemplaza con cada resultado; no calcula cortes por su cuenta. `media.peaks`, `media.thumbs`, `edl.*`, `perf.table` y `serve` son nuevos respecto a lo que hoy hay en `motor/` (por pedir a `app-developer`).

Pruebas: Playwright para Electron con `data-testid`: soltar clip → procesar → revisar → cambiar gancho → apagar un arreglo → exportar; cambiar de modo y comprobar la tabla y el dispositivo usado en el registro; forzar un fallo del codificador GPU y comprobar la vuelta a CPU; prueba sin red (servidor canario); P4 entre espacios; XSS en transcripción.

**Aceptación:** Job hace el flujo completo en la app, en ambos espacios, sin internet.

---

## Fase 3: Editor para corregir (cierra el MVP)

**Requisitos:** REQ-034, 043 (solo Asistido), 050-052, 061, 080, 081, 121, 122; pantallas 6, 7, 8, 9, 11.

Tareas (sobre la app de la Fase 2, ADR-016: selección de palabras adaptada de CutScript, wavesurfer.js; react-timeline-editor y dnd-kit solo si se piden arrastrar y redimensionar con zoom; atajos J/K/L/I/O/M): reproductor con línea de tiempo virtual; transcripción editable; exportar el paquete de edición también como OpenTimelineIO (Premiere/Resolve); paneles de cortes, subtítulos/resaltados, sonidos (con estado de licencia) y arreglos por clip; "vista exacta"; deshacer/rehacer; autoguardado atómico; modo Asistido; pantalla Estilos (ver, duplicar, editar valores con validación).

Pruebas: borrar frase = corte; corregir "rasasi" sin cambiar tiempos; mover y quitar un SFX; apagar el denoise de un clip y verlo en el render; cierre a mitad de tarea y recuperación; 50 pasos de deshacer.

### Tareas del editor (orden de trabajo, definido 2026-11-25)
| # | Tarea | Aceptación |
|---|---|---|
| 3.1 | **Motor: modelo de edición.** `edit.get/apply/undo/redo` con `base_rev`; operaciones `words.cut`, `words.restore`, `word.text`; la vista previa (`keep`) cambia al instante; deshacer/rehacer 50 pasos en `work/edits-history.json`; guardado atómico; `project.rerender` rearma con cortes manuales, tramos restaurados y palabras corregidas | Borrar frase = corte; corregir «rasasi» sin cambiar tiempos; 50 pasos de deshacer; conflicto de `base_rev`; el borrador rearmado es más corto y lleva la palabra corregida |
| 3.2 | **App: pantalla Editor** (boceto 05): transcripción editable (clic corta o recupera, doble clic corrige), reproductor de vista rápida con la línea de tiempo virtual, deshacer/rehacer, autoguardado, atajos J/K/L/I/O/M, «Revisar y exportar» | E2E: borrar una frase y verla saltada en la vista previa; corregir una palabra; deshacer; rearmar |
| 3.3 | **Paneles** Cortes, Subtítulos/resaltados, Sonidos (con licencia) y Arreglos por clip (apagar una corrección) | Mover y quitar un SFX; apagar el denoise y verlo en el render |
| 3.4 | **Vista exacta** de hasta 5 s con el motor real | El tramo renderizado coincide con el borrador |
| 3.5 | **Exportar OpenTimelineIO** (Premiere/Resolve) junto al paquete | El `.otio` abre con la lista de cortes correcta (validado con la librería oficial) |
| 3.6 | **Recuperación** tras cierre a mitad de tarea y **modo Asistido** | Cerrar a mitad de un rearmado y volver sin perder ediciones |

Estado 3.1 (2026-11-25): HECHA. `motor/bmedit/edit.py` (ediciones en `project.json` → `edits`, historial aparte), `cuts.plan_cuts(protect=...)`, `auto.run_auto` rearma con las ediciones y guarda el plan automático (`base_keep`) para recomponer la vista previa; `serve`: `edit.get/apply/undo/redo` (`E_EDIT`, `E_CONFLICT`), `needs_render` incluye ediciones sin rearmar. Pruebas: `tests/test_edit.py` (12) y `tests/test_edit_serve.py` (pasada real, rearmado más corto, palabra corregida en `subs.ass`).

Estado 3.2 (2026-11-25): HECHA. Pantalla Editor (`app/src/renderer/screens/Editor.tsx`, ruta `#/proyecto/<id>/editar`, botón «Corregir en el editor» en la Revisión): transcripción con estados (se queda, cortada por el programa, cortada por ti, dudosa, recuperada, corregida), clic corta o recupera, Mayús+clic corta un tramo, inspector para corregir una palabra (una sola palabra; los tiempos no cambian), vista previa sobre el proxy que salta los cortes al instante, I/O + «Cortar tramo», J/K/L en el reproductor, Ctrl+Z / Ctrl+Y, guardado inmediato en el motor (cola en orden con la última revisión), «Rearmar el borrador» y «Revisar y exportar». IPC cerrado `edit.get/apply/undo/redo`. Pruebas: 5 unitarias nuevas, 6 E2E con el motor real (`tests/e2e/editor.spec.ts`). Evidencia: `docs/evidencia-3/3-2-editor.png`. Pendiente para 3.3: las pistas de la línea de tiempo del boceto (subtítulos, textos, sonidos) y las pestañas del inspector.

Estado 3.3 (2026-11-25): HECHA. Motor: operaciones `span.restore/span.cut` (recuperar un corte sin palabras, como un silencio), `sfx.remove/restore/move` (el proyecto guarda lo que colocan las reglas; el render usa la versión editada) y `quality.set` (apagar un arreglo en este clip; llega a `off` del rearmado); la vista de edición trae `panels` (cortes, sonidos con su origen, arreglos). App: pestañas del inspector Palabra, Cortes (recuperar, volver a cortar, decidir dudosos), Sonidos (quitar, recuperar, mover) y Arreglos (casilla por arreglo). Pruebas: motor 4 unitarias + 1 de `serve` con pasada real; app 3 E2E nuevas. Evidencia: `docs/evidencia-3/3-3-*.png`. Pendiente: las pistas gráficas de la línea de tiempo del boceto (hoy la barra de vista previa muestra lo que queda y lo cortado) y escuchar cada sonido.

Estado 3.4 (2026-11-25): HECHA. `project.exact` (petición en hilo, proyecto ocupado mientras tanto): `run_auto(exact=(inicio, duración))` arma el render con las ediciones actuales y codifica solo ese tramo de la SALIDA (`-ss`/`-t` del lado de la salida: cuadro exacto, subtítulos y sonidos en su tiempo real) en `work/exact/exact.mp4`; no toca `project.json`, el estado ni el borrador. App: «Ver exacto (5 s)» desde donde está la vista previa, con reproductor propio. Pruebas: `tests/test_exact.py` (motor real: 2 s exactos, palabra corregida en sus subtítulos, borrador y proyecto idénticos byte a byte) y 1 E2E. Evidencia: `docs/evidencia-3/3-4-vista-exacta.png`. Nota: el tramo se decodifica desde el inicio del video (costo proporcional a la posición); en clips de 1-2 min tarda segundos.

Estado 3.5 (2026-11-25): HECHA con una salvedad. `motor/bmedit/otio.py` escribe `edicion.otio` en el paquete de exportación: JSON de OpenTimelineIO escrito a mano (Timeline.1, Stack.1, pista de video y de audio con un Clip.2 por tramo que queda, cuadros a la tasa del clip, referencia `file:///` al clip de `raw/`, cortes como marcadores, gancho y palabras corregidas en los metadatos). El `.srt` del paquete usa las palabras corregidas. Salvedad: **no se validó con la librería oficial `opentimelineio` ni se abrió en Premiere o Resolve** (instalarla pasa por la aduana de `security-guardian`); las pruebas comprueban la estructura, los cuadros y los nombres de esquema. Pruebas: `tests/test_otio.py` (3, una con exportación real) y una aserción en la E2E del flujo.

Estado 3.6 (2026-11-25): HECHA. **Recuperación:** al abrir un espacio (nunca hay trabajos en curso en ese momento), un proyecto que quedó «processing» por un cierre a mitad vuelve a «draft» con el último borrador (`draft.prev.mp4` si el rearmado lo había apartado) o a «new» si nunca tuvo borrador, con un aviso; las ediciones y su historial siguen en `project.json`/`edits-history.json`. La Biblioteca avisa cuántos se recuperaron. **Modo Asistido** (boceto: «Tú decides los cortes leyendo la transcripción»): `job.start assist` crea el proyecto en modo `assisted`; muletillas y repeticiones quedan como cortes dudosos para decidir en el editor y los silencios sí se quitan; el rearmado respeta el modo. Nuevo video ofrece Automático / Asistido; Procesando ofrece «Corregir en el editor». Además: editar ya no espera a que termine la vista previa (el proxy y la vista exacta no escriben `project.json`); solo una exportación bloquea. Pruebas: `tests/test_recovery.py` (3) y `tests/e2e/assisted.spec.ts` (3). Evidencia: `docs/evidencia-3/3-6-*.png`.

Revisión de seguridad de la Fase 3 (2026-11-25, `security-guardian`, estática sobre `35b5061..79d5d05`): **aprobado con cambios**, sin Altos. Cerrados: **F3-01** (Medio: `edits` y el historial leídos del disco se sanean; rangos recortados a la transcripción, topes `MAX_RUNS`/`MAX_SPANS`, solo claves conocidas), **F3-02** (Medio, privacidad: `edicion.otio` referencia el clip de forma relativa, `../../raw/...`, sin ruta absoluta ni usuario; solo lleva las palabras que quedan en el video), **F3-03** (Medio: la recuperación usa siempre `draft.prev.mp4` si existe; un primer paso cortado vuelve a «new»), **F3-04** (`work/exact` no puede ser un enlace), **F3-05** (guardar un estilo no lo marca «revisado»: hace falta `mark_reviewed` explícito), **F3-06** (la vuelta atrás de un guardado de estilo restaura los bytes exactos; historial con enlace o enorme se rechaza). Pendientes Bajos: **F3-07** (costo de `edit.apply` con el candado global: pasar a candado por proyecto) y **F3-08** (recuperación en carpetas compartidas entre PCs: archivo de trabajo con latido). Pruebas: `tests/test_phase3_review.py` (7).

### Espacios de trabajo desde la app, dentro de la Fase 3
| # | Tarea | Aceptación |
|---|---|---|
| 3.W1 | Registrar, renombrar y quitar espacios (agencia u oficina) desde la pantalla de espacios: diálogo nativo de carpeta en el proceso principal, validación de la raíz en el motor (`check_local_root`, `clientes/` o `marcas/`), guardado atómico de `%LOCALAPPDATA%medit\workspaces.json` (`launcher.save_workspaces`). Hoy la app instalada arranca sin espacios y solo avisa (comprobado en la aceptación 2.7: abre y su motor corre); el registro se hace a mano o con el lanzador de desarrollo | En una PC sin `workspaces.json`, Job agrega su carpeta de la agencia y la de la oficina FCB sin editar archivos; una ruta de red, un enlace o una carpeta sin `clientes/`/`marcas/` se rechazan con un mensaje claro; quitar un espacio no borra nada del disco |

Estado 3.W1 (2026-11-25): HECHA. Motor: `motor/bmedit/workspaces.py` (registro con candado y escritura atómica; ruta con letra de unidad, sin red, sin enlaces en ningún tramo ni en `clientes/`/`marcas/`, nunca la raíz de una unidad ni la carpeta de datos del programa; una carpeta con `clientes/` y `marcas/` a la vez se rechaza; raíces iguales, anidadas o que contienen a otra se rechazan, también contra espacios con el disco desconectado; un archivo dañado se aparta, no se borra) y métodos `workspace.check/add/rename/remove` en `serve.py` (`E_WORKSPACE`). `workspace.list` agrega `available`. App: el diálogo nativo de carpeta y la confirmación de quitar viven en el proceso principal; la página solo recibe un `root_id` opaco (un uso, 10 min) y el nombre de la carpeta; esquemas IPC cerrados. Pantalla de espacios: formulario de primer arranque, «+ Agregar espacio», cambiar nombre y quitar (también un espacio sin disco). Revisión de `security-guardian` (estática): aprobado con cambios; W1-01 (Medio: un registro ilegible ya no se reescribe vacío), W1-02 (entradas descartadas se copian aparte), W1-03 (respaldos con nombre único), W1-04 (candado entre procesos `workspaces.lock`), W1-05 (al abrir se revalidan enlaces y carpetas marcador), W1-06 (`root_id` atado al tipo validado) y W1-07 (el lanzador no se queda en bucle) CERRADOS. Pruebas: motor 26 nuevas, app 14 unitarias + 9 E2E (diálogos simulados, carpetas temporales). Evidencia: `docs/evidencia-3/3w1-*.png`.

### Editor de estilos y archivos `.bmstyle` (ADR-018), dentro de la Fase 3
| # | Tarea | Aceptación |
|---|---|---|
| 3.E1 | Motor: `style.save` (con `base_rev`), `style.duplicate`, historial de versiones del paquete, conversión de versiones del esquema | Pruebas: guardar con valor fuera de rango → error por campo; conflicto de `base_rev`; volver a una versión anterior |
| 3.E2 | UI: formulario generado desde `style.schema.json` por secciones (Cortes, Subtítulos, Gancho, Resaltados, Sonidos, Luz/color/audio, Formatos); fuentes, sonidos y LUTs elegidos de la biblioteca compartida con su licencia; vista previa en vivo + "Ver exacto" de 5 s | Job crea un estilo nuevo duplicando `base-barketing`, cambia altura y color de subtítulos, lo ve en la vista previa y lo usa en una pasada automática, sin tocar archivos |
| 3.E3 | Exportar/importar `.bmstyle`: `style.export`, `style.import_preview`, `style.import`; huella corta visible; casilla "Quitar logos y datos de marca"; aviso al importar datos de marca de otro espacio; importado entra "sin revisar" | Exportar en la PC de Job e importar en otra PC (o Windows Sandbox) con la misma huella; las pruebas hostiles de ADR-018 (zip-slip, symlink, tamaño, `.cube` gigante, fuente corrupta, extensión falsa, regex maliciosa, id duplicado) se rechazan; `security-guardian` firma la importación |

Estado 3.E1 (2026-11-25): HECHA. `motor/bmedit/style_edit.py` + métodos `style.get`, `style.validate` (errores por campo `{path, message}`, sin guardar), `style.save` (con `base_version`; sube la versión de parche; la anterior queda en `historial/<versión>.json`; si el paquete no se puede usar con esos valores, por ejemplo una fuente que falta, vuelve atrás), `style.duplicate` (id nuevo, versión 1.0.0, origen en `provenance`; copia `fonts/`, `sfx/`, `luts/`, `assets/` sin enlaces y con topes), `style.history`, `style.restore` (la versión vieja se guarda como versión nueva). Los estilos incluidos en el programa no se editan: se duplican. En la oficina el estilo va dentro de una marca. Guardar un estilo «sin revisar» registra la revisión. Conversión de esquema: `migrate()` acepta `bmedit.style/1` (o sin nombre) y rechaza con mensaje claro cualquier otra versión; hoy no hay versiones viejas que convertir. Códigos: `E_STYLE_FIELDS`, `E_CONFLICT`, `E_STYLE`. Pruebas: `tests/test_style_edit.py` (8, una por `serve`).

---

## Fase 3.5: Actualizador y canal de versiones (ADR-017 §2-3), justo después del MVP

| # | Tarea | Aceptación |
|---|---|---|
| 3.5.1 | Proceso de versión: build desde commit etiquetado en máquina limpia o Windows Sandbox; `manifest.json` (componentes, SHA-256, notas en español) firmado con Ed25519; clave privada fuera del repo (USB + gestor de contraseñas de Job) | Un manifiesto con un byte cambiado o firmado con otra clave se rechaza |
| 3.5.2 | `BMEdit-Actualizador.exe`: programa aparte, solo corre cuando Job lo abre; descarga del repo privado de versiones (token de solo lectura cifrado con DPAPI) solo los componentes que cambiaron; verifica firma y hashes; instala en carpeta de versión paralela con elevación; conserva la anterior; "Volver a la versión anterior" | Actualizar 1.0 → 1.1 y volver a 1.0 en Windows Sandbox; con el token mal o sin red, mensaje claro y nada cambia; el editor sigue sin red (canario) |
| 3.5.3 | "Actualizar desde carpeta o USB" con la misma verificación (oficina FCB) | Misma versión instalada desde USB sin red |
| 3.5.4 | Rutina mensual del canal: vigilar orígenes (Electron, Python, dependencias, ffmpeg, whisper.cpp, DeepFilterNet, modelos), cuarentena + aduana, fijar hashes, pruebas completas con clips fijos (mismos cortes y subtítulos, loudness, tiempos), firma `FIRMA-version-<x>.md`, OK de Job, publicar en canal "prueba" y luego "estable" | Primera versión publicada siguiendo la lista completa, con evidencia |

Pendiente de Job para esta fase: crear el repo privado `editor-offline-releases`; generar y guardar la clave Ed25519.

**Aceptación del MVP:** 10 videos reales hechos con el flujo automático; se anotan % exportados sin cambios, % de ganchos n.º 1 elegidos y minutos por video; `security-guardian` firma (dependencias, secretos, `.gitignore`, repo privado si ya existe, prueba sin red).

---

## Después del MVP

- **Fase 4 — Más estilos y formatos:** Gabriel B, C, D, G, H, I (superposiciones, contador, marcas, cierre B/N; plantillas PNG, ADR-010); `clip-video-largo`; `cabeza-parlante-tarjetas` (HyperFrames local; fuentes por verificar, ADR-012). Recorte de fondo de frascos solo tras aduana.
- **Fase 5 — Estilo desde ejemplo (ADR-011):** analizador offline; primero se valida contra los 11 videos de Gabriel; luego crea `cache-ediciones-agencia` desde los finales aprobados de Caché. El borrador se abre en el editor de estilos (ADR-018) marcado "sin revisar", con la confianza de cada valor al lado del campo.
- **Fase 6 — "Calidad máxima" (ADR-014 Nivel 2):** solo si M13 da tiempos y calidad aceptables; botón opcional con tiempo estimado.
- **Fase 7 — Sugerencias con IA local (ADR-004):** medir (M10) y, si pasa, clips en videos largos y ganchos sugeridos.
- **Fase 8 — Mac:** Mac de Job Apple M4 16 GB (dato de la oficina); `h264_videotoolbox`; Python arm64 embebido; ffmpeg por ruta configurada; `.dmg` (notarización US$99/año o sin firmar) con el mismo actualizador y formato de versión (ADR-017). El instalador de Windows ya no está aquí: pasó a la tarea 2.7. Firma Authenticode de Windows opcional (costo NO DISPONIBLE).
- **Extras en línea (siempre opcionales, ADR-008):** el único es el Actualizador (ADR-017, Fase 3.5), un programa aparte que solo corre cuando Job lo abre; el editor sigue sin red.
- **CapCut:** posibilidad futura de exportar a CapCut. Por verificar. No se trabaja ahora.

## Lo que queda manual (por diseño)

Grabar; aprobar el borrador antes de exportar; corregir marcas mal reconocidas; elegir y licenciar música nueva; publicar; preparar descargas aprobadas cuando haya internet.
