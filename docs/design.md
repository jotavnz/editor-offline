# Diseño: Editor de Video Offline

Versión 0.3 · 2026-11-24 (reusar antes que construir, recursos compartidos entre oficinas) · Ver decisiones en `decisions/ADR-001..015` y fases en `plan/fases.md`.

## 1. Resumen de arquitectura

Aplicación de escritorio en dos procesos:

1. **Interfaz** (Electron + React + TypeScript): pantallas, vista previa, línea de tiempo. No toca archivos de video directamente ni ejecuta ffmpeg.
2. **Motor** (`bmedit`, paquete Python 3.11): todo el trabajo pesado. Se lanza como proceso hijo y habla con la interfaz por **JSON-RPC sobre stdin/stdout** (sin puertos de red). El mismo motor tiene una **CLI** para los agentes de Claude.

El motor envuelve herramientas que ya existen en la PC: ffmpeg/ffprobe 9.0.2 (con AMF), faster-whisper 1.2.1 + ctranslate2 4.8.5 con el modelo `medium` en caché, y la lógica de los scripts del estilo Gabriel y de `deadair.py` (refactorizada a funciones puras + un renderizador).

```mermaid
flowchart LR
  subgraph UI["Interfaz (Electron, proceso renderer aislado)"]
    S[Pantallas React] --> P[Reproductor proxy + capa de textos DOM]
    S --> TL[Línea de tiempo y transcripción]
  end
  subgraph MAIN["Electron main"]
    IPC[Puente IPC validado] --> RPC[Cliente JSON-RPC stdio]
  end
  subgraph ENG["Motor bmedit (Python)"]
    API[Servidor JSON-RPC] --> JOBS[Cola de tareas]
    JOBS --> TR[transcribe: faster-whisper]
    JOBS --> PR[propose: silencios, muletillas, repeticiones]
    JOBS --> ST[style: subtítulos ASS, gancho, zoom]
    JOBS --> RD[render: ffmpeg filtergraph]
    JOBS --> RV[review: loudness, silencios, contact sheet]
    JOBS -. fase posterior .-> LLM[suggest: llama.cpp local]
    CLI[CLI bmedit] --> JOBS
  end
  S -- preload contextBridge --> IPC
  RPC <--> API
  ENG --> FS[(Carpeta del proyecto: raw / work / final / project.json)]
  ENG --> PK[(Paquetes de estilo del espacio activo)]
  ENG --> MD[(Modelos locales: whisper, gguf)]
```

## 2. Flujo principal (modo Automático)

```mermaid
sequenceDiagram
  actor J as Job
  participant UI as Interfaz
  participant E as Motor
  participant FF as ffmpeg
  participant W as Whisper local
  J->>UI: Nuevo video (marca, formato, estilo, clip, Automático)
  UI->>E: project.create + project.import
  E->>FF: ffprobe + copiar a raw/ + proxy 540p en work/
  E->>W: transcribir con tiempos por palabra (idioma del estilo)
  W-->>E: words.json
  E->>E: proponer cortes (reglas del estilo) y aceptarlos
  E->>E: generar subtítulos y gancho en el EDL
  E->>FF: render borrador (work/draft.mp4)
  E-->>UI: estado draft + eventos de progreso
  J->>UI: corrige palabras, recupera un tramo
  UI->>E: edl.update (cambios incrementales)
  J->>UI: Revisar
  UI->>E: review.run
  E->>FF: ebur128 + silencedetect + contact sheet
  E-->>UI: semáforo de reglas
  J->>UI: Exportar
  E->>FF: render final con GPU (respaldo libx264)
  E-->>UI: final/<slug>.mp4
```

## 3. Estados del proyecto

```mermaid
stateDiagram-v2
  [*] --> new
  new --> processing: importar clips
  processing --> draft: transcripción + propuestas listas
  processing --> new: error o cancelación (raw intacto)
  draft --> draft: edición
  draft --> reviewed: revisión aprobada
  reviewed --> draft: nueva edición
  reviewed --> exported: exportar
  exported --> draft: nueva versión (la anterior va a final/_anteriores)
```

## 4. Datos

### 4.1 Carpeta de un proyecto

```
<raíz del espacio>/clientes/<cliente>/videos/<AAMMDD>-<slug>/     (agencia)
<raíz del espacio>/marcas/<marca>/videos/<AAMMDD>-<slug>/          (oficina FCB)
  project.json          # fuente de verdad de la edición (EDL no destructivo)
  raw/                  # originales copiados, solo lectura
  work/                 # proxy.mp4, audio.wav, words.json, draft.mp4, cachés (se puede borrar y regenerar)
  final/                # entregable actual; _anteriores/ con versiones viejas
  thumbnails/           # portadas
```

Ya coincide con la regla de CLAUDE.md para videos. Los videos están fuera de git en ambos repos.

### 4.2 `project.json` (esquema v1, resumido)

```json
{
  "schema": "bmedit.project/1",
  "id": "uuid",
  "workspace_id": "fcb-office",
  "owner": {"kind": "brand", "slug": "cache"},
  "slug": "resena-rasasi", "created": "2026-11-23",
  "format": "A", "style": {"pack": "gabriel-cache", "version": "1.0.0"},
  "mode": "auto", "status": "draft",
  "sources": [{"id": "s1", "path": "raw/clip1.mp4", "sha256": "…", "duration": 121.4, "w": 720, "h": 1280, "fps": 30}],
  "transcript": {"source": "s1", "model": "faster-whisper-medium", "lang": "es", "words_path": "work/words.json", "edits": [{"i": 57, "text": "Rasasi"}]},
  "cuts": [{"id": "c1", "source": "s1", "start": 3.42, "end": 4.10, "reason": "silence", "status": "accepted"}],
  "zoom_pattern": [1.0, 1.15, 1.0, 1.25],
  "tracks": {
    "subtitles": {"y": 0.72, "overrides": [{"from": 40.0, "to": 43.0, "y": 0.62}]},
    "texts": [{"text": "POV: …", "start": 0, "end": null, "y": 0.24, "upper": true}],
    "overlays": [], "sfx": [], "music": null
  },
  "audio": {"lufs": -14.0, "true_peak": -1.0},
  "exports": [{"path": "final/resena-rasasi.mp4", "at": "…", "engine": "bmedit 0.1.0", "encoder": "h264_amf"}]
}
```

Reglas: tiempos en segundos de la fuente; los cortes se guardan como tramos **eliminados** (el tramo conservado se calcula); nada en `project.json` apunta fuera de la carpeta del proyecto, salvo el paquete de estilo por id.

### 4.3 Paquete de estilo (`style.json`, esquema v1, resumido)

```json
{
  "schema": "bmedit.style/1",
  "id": "gabriel-cache", "name": "Estilo Gabriel · Caché", "version": "1.0.0",
  "scope": "office", "lang": "es",
  "canvas": {"w": 720, "h": 1280, "fps": 30},
  "audio": {"lufs": -14.0, "true_peak": -1.0},
  "silence": {"noise_db": -32, "min_silence": 0.28, "pad": 0.06, "min_seg": 0.4, "max_hold": 5.0},
  "fillers": ["eh", "este", "o sea", "bueno pues"],
  "keep_case": ["Caché", "Rasasi", "Afnan", "Lattafa", "Hawas"],
  "subtitles": {"font": "fonts/Inter-Medium.ttf", "size_pct_w": 6.1, "y": 0.72, "lower": true, "max_words": 2, "short_len": 3, "shadow": 1.0},
  "hook_text": {"font": "fonts/Inter-Medium.ttf", "size_pct_w": 5.6, "y": 0.24, "shadow": 3.0},
  "formats": {
    "A": {"label": "Reseña hablada", "zoom_pattern": [1.0, 1.15, 1.0, 1.25], "subtitles": true, "auto": true},
    "E": {"label": "POV", "subtitles": false, "hook_text": {"upper": true, "y": 0.24}, "music": "optional", "auto": true},
    "F": {"label": "Producto con gancho", "subtitles": false, "hook_text": {"y": 0.26}, "auto": true}
  },
  "rules": {"no_transitions": true, "max_silence_spoken": 0.25},
  "hook": {"candidates": 3, "on_screen_s": 2.0, "scorer": "hookscore_es", "only_spoken_words": true},
  "highlights": {"enabled": false, "keywords": [], "numbers": true, "brands": true, "max_per_sentence": 1, "color": "#FFE600"},
  "sfx_rules": {"A": "none", "E": "none", "F": {"every": 1.3, "first": 1.4, "sound": "click-soft", "gain_db": -6}},
  "safe_zone": {"top": 0.14, "bottom": 0.35, "sides": 0.06, "enforce": "warn"},
  "quality": {
    "exposure": {"enabled": true, "max_ev": 0.5}, "white_balance": {"enabled": true, "method": "grayworld", "max_strength": 0.5},
    "lut": null, "denoise": {"enabled": true, "threshold": "measured", "filter": "hqdn3d"}, "sharpen": {"enabled": true, "filter": "cas", "max": 0.3},
    "stabilize": {"enabled": false},
    "audio": {"denoise": true, "dehum_hz": 60, "highpass_hz": 80, "match_takes": true, "deesser": true, "loudnorm_passes": 2}
  },
  "assets": {"sfx": "sfx/", "overlays": "overlays/", "logo": "overlays/logo.png", "manifest": "assets.json"},
  "provenance": {"source": "cache-gabriel-edit-style formatos.md", "confidence": "por formato"}
}
```

Los valores por defecto del estilo Gabriel salen de los scripts actuales y de `references/formatos.md`; se mantienen las mismas medidas y los mismos niveles de confianza. Los umbrales de `quality` son valores de partida a calibrar en Fase 1 (NO DISPONIBLE hasta medir con material real). `stabilize` apagado en Gabriel porque "el movimiento de la mano se deja". `assets.json` registra licencia y estado de cada recurso (ADR-012). Inventario completo de paquetes: ADR-006.

### 4.4 Dónde viven los estilos (separación de oficinas)

| Origen | Ruta | Contenido |
|---|---|---|
| Incluido en la app | `<app>/styles/base-barketing/` | Solo reglas genéricas (cortes, subtítulos, gancho). **Sin datos de clientes** |
| **Recursos compartidos** (agencia y oficina FCB, decisión de Job 2026-11-24) | `<app>/recursos/` (`sonidos/`, `luts/`, `fuentes/`, `assets.json`) y `<app>/recursos/pendientes/` (permiso pendiente, desactivado) | Un solo paquete de sonidos, LUTs y fuentes para ambas oficinas; cada archivo con hash, origen, licencia y estado (ADR-012, ADR-015) |
| Espacio agencia, compartido | `Agenc.IA - v1/estilos-video/<pack>/` | Estilos de la casa Barketing |
| Cliente de la agencia | `Agenc.IA - v1/clientes/<cliente>/estilo-video/<pack>/` | Estilo de ese cliente |
| Espacio oficina FCB | `agenc-ia-main/marcas/<marca>/estilo-video/<pack>/` | `gabriel-cache`, `zimaxx` |

El motor solo resuelve estilos dentro de la raíz del espacio activo + los incluidos en la app. La configuración de espacios vive en el perfil del usuario (`%APPDATA%/bmedit/workspaces.json`, en Mac `~/Library/Application Support/bmedit/`), nunca dentro de un repo. Ver ADR-006.

## 5. Motor `bmedit`

Módulos (Python, sin interfaz):

| Módulo | Hace | Base existente |
|---|---|---|
| `probe` | metadatos con ffprobe | `jumpcut.probe` |
| `proxy` | proxy 540p H.264 GOP corto para buscar rápido | nuevo (receta ffmpeg) |
| `transcribe` | faster-whisper con `word_timestamps=True`, `HF_HUB_OFFLINE=1`, `local_files_only` | receta de `recetas-ffmpeg.md` |
| `propose` | silencios (silencedetect), muletillas, repeticiones | `jumpcut.speech_segments`, `deadair.py` |
| `edl` | modelo de datos, validación, cortes ↔ palabras, deshacer | nuevo |
| `style` | carga y valida paquetes; genera ASS (subtítulos, gancho) | `subtitulos_ass.py`, `texto_gancho.py` |
| `render` | arma un filtergraph único (trim/concat, zoom, ass, overlays, loudnorm) y codifica | `jumpcut.py`, `_comun.py` (GPU, rutas Windows, UTF-8) |
| `review` | ebur128, silencedetect sobre el resultado, contact sheet, zona segura | receta de hoja de contactos |
| `package` | lista de cortes, .srt/.ass, tabla de textos | `jumpcut --solo-lista`, `subtitulos_ass` |
| `auto` | orquesta la pasada automática completa (REQ-011) y guarda el motivo de cada decisión | nuevo |
| `hook` | puntúa frases y propone 3 ganchos | `hookscore.py` adaptado al español |
| `highlight` | elige palabras a resaltar según el estilo | nuevo |
| `sfx` | coloca sonidos según `sfx_rules`; valida licencias (`assets.json`) | `mezclar_sfx.py` |
| `quality` | mide (`signalstats`, `astats`, `ebur128`, `vidstabdetect`) y arma la cadena de corrección Nivel 1 solo con lo que supera umbrales; antes/después | nuevo (ADR-014) |
| `capabilities` | detección de hardware al arrancar: CPU, GPU, codificadores (prueba corta real), filtros de ffmpeg, backends instalados; ruta de ffmpeg configurable (no se asume el PATH) | `_comun._detectar_gpu` |
| `device_router` | asigna CPU/GPU a cada tarea según el modo de rendimiento; si el camino GPU no existe o falla, repite en CPU y lo anota | nuevo (ADR-013) |
| `jobs` | cola con "videos a la vez" (1-3), límites por recurso, progreso, cancelación (matar ffmpeg), reintentos | nuevo |
| `settings` | modo de rendimiento, videos a la vez, velocidades medidas, en el perfil local | nuevo |
| `rpc` / `cli` | JSON-RPC stdio y CLI con los mismos comandos | nuevo |
| `analyze_ref` (L) | estilo desde ejemplo (ADR-011) | `reference-edit-teardown.md` |
| `enhance_ai` (L) | Calidad máxima: Real-ESRGAN / RIFE ncnn-vulkan | nuevo, tras aprobación |
| `suggest` (L) | clips y ganchos con LLM local, validados contra la transcripción | `yt-shorts`, `hookscore.py` |

### Componentes reusados (ADR-015)

Cada pieza externa vive detrás de una interfaz del motor para poder cambiarla sin tocar el resto. Lo marcado "permiso pendiente" está apagado por defecto (`docs/licencias-permiso-pendiente.md`).

| Interfaz del motor | Implementación por defecto | Alternativas / opcionales | Entrega |
|---|---|---|---|
| `Transcriber` | faster-whisper `medium` CPU | `large-v3-turbo` o `turbo-latam` convertidos a CT2 (según R1); CrisperWhisper (permiso pendiente); whisper.cpp Vulkan / Const-me (R8) | Librería; modelos con hash |
| `VoiceActivity` | Silero VAD v6 incluido en faster-whisper + `silencedetect` | — | Ya instalado |
| `TakeDetector` | Reglas de `deadair.py` + lógica copiada de ai-video-editor (MIT) | CrisperWhisper para muletillas literales | Código copiado (`motor/ORIGEN.md`) |
| `CaptionWriter` | pysubs2 → ASS → libass en ffmpeg | — | Librería |
| `VoiceCleaner` | DeepFilterNet `deep-filter.exe` | `afftdn` de ffmpeg; `arnndn` + rnnoise-models (permiso pendiente) | Ejecutable con hash |
| `Enhancer` (Nivel 1) | Filtros de ffmpeg | `nlmeans_vulkan` | ffmpeg fijado |
| `Upscaler` / `Interpolator` (Nivel 2) | Real-ESRGAN-ncnn-vulkan / rife-ncnn-vulkan | Modelos RIFE: permiso pendiente | Ejecutables con hash |
| `Reframer` | MediaPipe face detection + suavizado de PyAutoFlip + PySceneDetect | — | Librerías + modelo `.tflite` con hash |
| `RefAnalyzer` | PySceneDetect + librosa + RapidOCR + KMeans | beat_this | Librerías |
| `Suggester` | llama.cpp `llama-server` Vulkan + Qwen3 GGUF | Qwen3-VL-4B para hoja de contactos | Ejecutable + modelo con hash |
| `TimelineExport` | JSON + .srt + .ass | OpenTimelineIO | Librería |
| UI | Base elegida en R4 (CutScript, dawn-cut o nueva) | react-timeline-editor, dnd-kit, wavesurfer.js | npm con lockfile |

### 5.0 Pasada automática y enrutamiento por dispositivo

```mermaid
flowchart LR
  IN[Clip en raw/] --> P[probe + proxy<br/>CPU o GPU]
  P --> A[WAV 16 kHz]
  A --> T[transcribir<br/>GPU si whisper.cpp aprobado, si no CPU]
  A --> S[silencios<br/>CPU]
  T --> C[cortes: silencio, muletilla, toma repetida]
  S --> C
  C --> H[gancho: 3 candidatos]
  H --> SUB[subtítulos + resaltados]
  SUB --> FX[sonidos por reglas]
  P --> Q[medir imagen y audio<br/>corrección Nivel 1 solo si hay problema]
  FX --> R[filtergraph único + loudnorm 2 pasadas<br/>codificar GPU o CPU]
  Q --> R
  R --> REV[Revisión: semáforo, antes/después, decisiones]
  REV -->|persona aprueba| OUT[final/]
  DR{{device_router<br/>modo: Automático · Repartir · Priorizar GPU · Solo CPU}} -.asigna.-> P
  DR -.-> T
  DR -.-> Q
  DR -.-> R
```

Con "videos a la vez" ≥ 2, la cola solapa etapas de videos distintos (p. ej. transcribir el video N+1 mientras se exporta el N), respetando 1 transcripción en GPU y 1 exportación simultáneas. Toda tarea registra dispositivo usado, tiempo y si hubo vuelta a CPU; esas mediciones llenan la columna "Medido en esta PC" de Ajustes.

Relación con las skills: el motor **copia** la lógica de los scripts (no los importa desde `.claude/`), anotando en `motor/ORIGEN.md` de qué versión vino cada función. Cuando el motor esté estable, la skill `cache-gabriel-edit-style` podrá llamar a `bmedit` por CLI en vez de a sus scripts (cambio que se propone a Job aparte, no forma parte del MVP).

### 5.1 Protocolo JSON-RPC (stdio)

- Una línea JSON por mensaje (JSON Lines), UTF-8. Peticiones `{"id", "method", "params"}`; respuestas `{"id", "result"|"error"}`; eventos `{"event": "progress", "job", "pct", "step"}`.
- Métodos: `workspace.list/open`, `project.list/create/open/import/save`, `auto.start`, `transcribe.start`, `propose.start`, `edl.update/undo/redo`, `hook.choose`, `quality.toggle`, `style.list/get/validate`, `render.preview_exact/draft/final`, `review.run`, `package.export`, `job.cancel`, `system.info` (hardware detectado, codificadores, filtros, modelos), `settings.get/set` (modo de rendimiento, videos a la vez), `perf.table` (dispositivo por tarea según el modo + medido).
- El proceso main de Electron valida cada mensaje contra un esquema antes de pasarlo al renderer, y el renderer nunca recibe rutas fuera del espacio activo.

## 6. Interfaz

- Pantallas: ver `vision.md` (13 pantallas) y el boceto `mockup/index.html`. Colores aprobados: turquesa (agencia), ámbar (oficina FCB). Pantalla principal: Inicio/Soltar material con "Editar automáticamente".
- Revisión: cortina antes/después para la corrección de imagen; reproducción A/B del audio; 3 ganchos; lista de decisiones automáticas con su motivo.
- Ajustes → Rendimiento: 4 modos, hardware detectado, tabla "Tarea · Lo hace · Medido en esta PC" calculada por `perf.table` (no hardcodeada en la UI), selector de videos a la vez 1-3.
- Stack UI: React 18 + TypeScript + Vite; estado con un store simple (Zustand) que refleja `project.json`; todo cambio pasa por `edl.update` del motor (una sola fuente de verdad).
- **Vista previa** (ADR-005): `<video>` HTML5 con el proxy; una "línea de tiempo virtual" salta los tramos eliminados usando `requestVideoFrameCallback`; subtítulos y textos se dibujan como capa DOM con la misma fuente Inter y las mismas posiciones en %. Diferencias de unos píxeles con el render final son esperadas; por eso existe "vista exacta" (render ≤ 5 s con el motor real).
- Transcripción editable: lista virtualizada de palabras; seleccionar y borrar = crear corte; Ctrl+Z.
- `data-testid` en todos los controles (exigido por `app-harmonize`).

## 7. Seguridad y política sin red (ADR-008)

- Electron: `contextIsolation: true`, `sandbox: true`, `nodeIntegration: false`, `webSecurity: true`; preload con `contextBridge` y lista cerrada de canales; CSP `default-src 'self'; media-src 'self' file: blob:; connect-src 'none'`; `session.webRequest` bloquea todo esquema `http(s)`/`ws(s)`; sin `shell.openExternal` salvo abrir carpetas locales; navegación y ventanas nuevas denegadas.
- Motor: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, modelos cargados por ruta con `local_files_only=True`; ffmpeg llamado con lista de argumentos (nunca shell); todas las rutas se resuelven y se comprueba que estén dentro de la raíz del proyecto o de la app; nombres de archivo saneados.
- Sin autoactualización ni telemetría. Las dependencias se fijan a versiones exactas con lockfile y pasan la aduana (`security-guardian`, `auditar-repo.py`) antes de entrar.
- Prueba de humo "sin red": correr la suite E2E con el adaptador de red desactivado y con un proxy que registre cualquier intento de conexión (debe quedar vacío).

## 8. Rendimiento (a medir, no supuesto)

PC de Job: Ryzen 7 5800X (8 núcleos/16 hilos), 64 GB RAM, RX 6800 XT 16 GB, NVMe en C:.

Medido en Fase 0.A (`spike/RESULTADOS-fase0.md`, voz sintética): transcripción `medium` CPU 0.72-0.85x tiempo real; proxy ~2.5 s/min; exportar 1 min ~20-23 s (2 pasadas; `h264_amf` gana poco porque el cuello es decodificar/filtrar/libass en CPU, pero baja RAM); loudnorm de una pasada insuficiente.

Sin medir (NO DISPONIBLE): whisper.cpp Vulkan (M8), filtros de calidad Nivel 1 (M11), decodificación por hardware (M12), Real-ESRGAN/RIFE (M13), cola paralela, filtergraph único (M6). Ver ADR-013 y `plan/fases.md`.

## 9. Mac (diseño portable)

- Mac de Job: Apple M4, 16 GB (anotado en `RECURSOS.md` de la oficina, 2026-11-11), con entorno de video en `~/Library/Application Support/AgencIA/herramientas-video/venv` (Python 3.12, ffmpeg de `imageio-ffmpeg`). Otras Mac de la oficina: sin confirmar.
- En la Mac faster-whisper no abrió el video directo (PyAV): el motor siempre extrae WAV 16 kHz primero.

- Electron y Python 3.11 corren en macOS arm64. ffmpeg: compilación arm64 con VideoToolbox. faster-whisper corre en CPU (sin GPU en Mac); whisper.cpp y llama.cpp tienen backend Metal.
- El motor usa `pathlib`, nunca rutas con `\` fijas; las fuentes van dentro del paquete de estilo.
- Distribuir en Mac exige firmar y notarizar con Apple Developer Program (US$99/año) o abrir el programa con clic derecho → Abrir en cada equipo; se decide en la fase de Mac.

## 10. Red team (the-fool, resumido)

| Ataque al plan | Respuesta |
|---|---|
| "Electron pesa 150+ MB y es lento" | El peso no importa en una PC de 64 GB; la carga pesada está en el motor. Si la Fase 0 muestra problemas de reproducción, Tauri sigue disponible porque la UI es web (ADR-001). |
| "La vista previa DOM no coincide con el render" | Aceptado; mitigado con "vista exacta" y con la Revisión, que mira el render real. |
| "Las reglas de corte cortan cosas buenas (reacciones)" | Automático es el modo por defecto (decisión de Job), con Revisión obligatoria, motivo visible por corte y métrica de % de borradores exportados sin cambios; si un estilo nuevo falla mucho, se ajustan sus umbrales. |
| "Whisper confunde marcas" | Lista `keep_case` del estilo + resaltado de parecidos (REQ-012). |
| "Dos copias de la lógica (skill y motor) divergen" | `motor/ORIGEN.md` + plan de que la skill llame a `bmedit`. |
| "Se mezclan datos entre oficinas" | Un espacio abierto a la vez, resolución de rutas confinada, propiedad P4 con prueba automática. |
| "Sin internet no se pueden instalar modelos nuevos" | Paquete de modelos copiado por USB/carpeta con suma SHA-256; se preparan cuando hay internet. |
| "Un LLM de 7-8B no razona bien en español venezolano" | Por eso no está en el MVP: primero reglas; LLM solo como sugerencia y tras medirlo. |
| "El modo Automático exporta errores sin que nadie mire" | Revisión obligatoria antes de `final/`; decisiones con motivo y reversibles. |
| "La corrección automática de color arruina escenas de un solo color" | Solo corrige si la medición supera el umbral, con tope de intensidad, antes/después y apagado por clip. |
| "El gancho por reglas elige mal" | `hookscore` está calibrado en inglés y distingue mal entre ganchos decentes; por eso 3 opciones y métrica de elección. |
| "El estilo desde ejemplo copia contenido ajeno" | Solo mide la gramática; referencia fuera de los paquetes; no copia guion, música ni sonidos. |
| "Se incluyen sonidos sin licencia" | `assets.json` con estado; P6 bloquea `unknown`. |
| "La GPU falla a mitad de un render" | `device_router` repite en CPU y lo anota. |
