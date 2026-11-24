# Fuentes A/B/C: edición automática, transcripción/alineación, subtítulos

Fecha: 2026-11-23. Investigación solamente: nada clonado, descargado ni instalado. Metadatos (licencia, estrellas, último push, última release) leídos de la API de GitHub / Hugging Face el mismo día. Búsquedas genéricas, sin nombres de clientes.

Criterio de licencia (instrucción de Job: uso interno, no se distribuye ni se vende):
- Permisiva (MIT, BSD, Apache, ISC, Unlicense, MPL) = **OK**.
- GPL/AGPL/LGPL = **OK uso interno (no distribuir)**.
- Sin licencia / no comercial / restrictiva = **Usar · pedir permiso (Job enviará correo)** + canal de contacto.
- Riesgos de seguridad (telemetría, red, auto-update, binarios) se marcan igual; todo pasa por security-guardian antes de entrar.
- Entorno: Windows 11, RX 6800 XT (sin CUDA), Mac después. "AMD" = Vulkan/DirectML/ROCm utilizable. "N/V" = no verificado.

---

## A. Edición automática (silencios, muletillas, tomas repetidas, jump cuts, reencuadre 9:16)

| # | Nombre / URL | Qué hace | Licencia / acción | Última actividad · estrellas | Windows | AMD/Vulkan | Offline | Cómo lo usaríamos | Riesgos |
|---|---|---|---|---|---|---|---|---|---|
| A1 | auto-editor · github.com/WyattBlue/auto-editor | Corta silencio/movimiento por audio o video; exporta MP4 o XML para Premiere/Resolve/Shotcut. Motor Nim | Unlicense · OK | push 2026-11-24, release 31.10.0 (2026-11-23) · 6067 | Sí | n/a (CPU/ffmpeg) | Sí | Llamar como herramienta; copiar ideas de umbrales/márgenes y expresiones `audio:` + `motion:` | Release muy frecuente: fijar versión, sin auto-update |
| A2 | unsilence · github.com/lagmoellertim/unsilence | Quita o acelera partes silenciosas; CLI + librería Python | MIT · OK | push 2023-03-28, release 1.0.9 (2022-11) · 595 | Sí (ffmpeg) | n/a | Sí | Solo ideas: acelerar pausas en vez de cortarlas | Abandonado |
| A3 | jumpcutter (carykh) · github.com/carykh/jumpcutter | Script original de jump cut por volumen | MIT · OK | push 2024-02-28 · 3147 | Sí | n/a | Sí | Solo ideas (histórico); auto-editor lo supera | Sin releases |
| A4 | jumpcutter (emkademy) · github.com/emkademy/jumpcutter | Jump cut en Python con ffmpeg, estructura más limpia | MIT · OK | push 2024-09-10 · 157 | Sí | n/a | Sí | Leer código como referencia de pipeline | Poco mantenido |
| A5 | jumpcutter (WofWca) · github.com/WofWca/jumpcutter | Extensión de navegador que acelera pausas en reproducción | AGPL-3.0 · OK uso interno (no distribuir) | push 2026-10-02, v1.32.2 · 701 | Navegador | n/a | Sí | Solo ideas de detección en tiempo real | No aplica a render |
| A6 | LosslessCut · github.com/mifi/lossless-cut | Corte sin recodificar (stream copy), UI Electron | GPL-2.0 · OK uso interno (no distribuir) | push 2026-11-22, v3.70.2 · 46362 | Sí | n/a | Sí | Ideas de UI Electron+ffmpeg y cortes sin recodificar (keyframes). Mejor ejecutable aparte, no mezclar código | Auto-update y reportes propios: revisar antes |
| A7 | PySceneDetect · github.com/Breakthrough/PySceneDetect | Detecta cortes de escena/transiciones | BSD-3-Clause · OK | push 2026-11-23, v0.7.3 · 5633 | Sí | n/a (OpenCV CPU) | Sí | Reusar como librería: detectar cambios de plano y separar tomas | Dependencia OpenCV |
| A8 | OpenTimelineIO · github.com/AcademySoftwareFoundation/OpenTimelineIO | Formato de intercambio de timelines | Apache-2.0 · OK | push 2026-11-23 · 2114 | Sí | n/a | Sí | Formato de `project.json` exportable a Premiere/Resolve | Sin releases en GitHub (publica en PyPI) |
| A9 | MediaPipe (AutoFlip + detección de rostro) · github.com/google-ai-edge/mediapipe | Detección de rostro/pose; AutoFlip hacía reencuadre | Apache-2.0 · OK | push 2026-11-24, v1.2.3 · 37809 | Sí (Python) | CPU; GPU en Windows N/V | Sí | Reusar detector de rostro para reencuadre 9:16. AutoFlip sin soporte activo (según pyautoflip) | Descarga de modelos al primer uso: pre-descargar y bloquear red |
| A10 | PyAutoFlip · github.com/AhmedHisham1/pyautoflip | Reencuadre guiado por saliencia (rostros/objetos/movimiento), split-screen si hay dos personas | MIT · OK | push 2026-11-15 · 24 | N/V | N/V | Sí | Leer: lógica de ventana de recorte suave | Proyecto joven |
| A11 | ai-video-editor · github.com/timkulbaev/ai-video-editor | CLI: quita silencios (Silero VAD), muletillas EN/RU, tomas fallidas ("cut cut"), frases repetidas | MIT · OK | push 2026-02-24 · 14 | N/V | N/V | Núcleo sí; hook/capítulos usan OpenRouter (red) | **Muy relevante**: copiar lógica de frases repetidas y reinicios | Llamadas opcionales a OpenRouter: desactivar |
| A12 | autocut · github.com/cobanov/autocut | App Tauri: quita silencios, exporta MP4 o FCPXML | Sin licencia · Usar · pedir permiso (Job enviará correo; contacto: perfil github.com/cobanov) | push 2026-08-31, v0.5.0 · 76 | Sí (release) | N/V | Sí | Ideas de UX de línea de tiempo con regiones silenciosas | Binarios de release no auditados |
| A13 | Video-Silence-Remover · github.com/lucaslattari/Video-Silence-Remover | Script Python de remoción de silencio | Sin licencia · Usar · pedir permiso (contacto: github.com/lucaslattari) | push 2023-04-11 · 45 | N/V | n/a | Sí | Solo ideas | Abandonado |
| A14 | final-cut-it-out · github.com/geerlingguy/final-cut-it-out | Silencio → cortes para Final Cut (ffmpeg silencedetect) | Sin licencia · Usar · pedir permiso (contacto: github.com/geerlingguy) | push 2026-06-02 · 60 | No (macOS/FCPX) | n/a | Sí | Solo ideas | Ninguno |
| A15 | Redact · github.com/madebysan/redact | Edita video recortando la transcripción (WhisperKit, macOS) | MIT · OK | push 2026-10-21, v2.1.0 · 14 | No (macOS 14+, Apple Silicon) | n/a | Sí | Ideas de UX "editar por texto" para la fase Mac | Solo Mac |
| A16 | Cutawan · github.com/JeremySNR/cutawan | App de escritorio: clips con subtítulos animados, zoom auto, reencuadre por hablante; faster-whisper local | MIT · OK | push 2026-11-23, v0.16.0 · 94 | Sí (.exe) | N/V | Parcial: transcripción local; análisis IA usa API (red) | Referencia directa de producto parecido; leer reencuadre y subtítulos | Opciones ChatGPT/OpenRouter envían transcripción y frames; instalador baja modelos |
| A17 | yt-short-clipper · github.com/jipraks/yt-short-clipper | App Windows: largo → clips 9:16 con subtítulos palabra a palabra, reencuadre MediaPipe | MIT · OK | push 2026-09-20, v2.0.7-beta · 1108 | Sí (solo Windows) | N/V | Parcial: IA y subida a Repliz usan red | Leer pipeline corte → reencuadre → subtítulos → render | Sube a servicio externo: no usar esa parte |
| A18 | OpenClipper · github.com/GrepCut/OpenClipper | Alternativa local a Opus Clip (desktop) | MIT · OK | push 2026-11-20 · 24 | N/V | N/V | "Local-first" (qué llama a red: N/V) | Ideas de selección de momentos | Proyecto de empresa con servicio comercial |
| A19 | ffmpeg-skill · github.com/kajisho5/ffmpeg-skill | 42 herramientas ffmpeg con contrato legible por máquina para agentes | MIT · OK | push 2026-11-23, v4.7.1 · 10270 | N/V | n/a | Sí | Ideas para exponer ffmpeg a agentes (CLI del motor) | Pasa por aduana como skill |
| A20 | ffmpeg filtros `silencedetect`/`silenceremove`/`crop` · ffmpeg.org/ffmpeg-filters.html | Filtros nativos de silencio, recorte, loudness | LGPL/GPL según build · OK (ya instalado) | FFmpeg/FFmpeg push 2026-11-24 · 68008 | Sí | AMF para encode | Sí | Base ya en uso | Ninguno |
| A21 | ffmpeg-normalize · github.com/slhck/ffmpeg-normalize | Normaliza loudness EBU R128 | LICENSE.md a nombre de Werner Robitza; GitHub no lo clasifica (NOASSERTION), texto completo no leído · confirmar antes de usar | push 2026-11-17, v1.45.2 · 1544 | Sí | n/a | Sí | Revisar su lógica de dos pasadas loudnorm | Verificar licencia |
| A22 | MoviePy · github.com/Zulko/moviepy | Edición de video en Python sobre ffmpeg | MIT · OK | push 2026-08-26, v2.2.1 · 15196 | Sí | n/a | Sí | Solo ideas (preferimos filtergraph directo) | Lento en render largo |
| A23 | Editly · github.com/mifi/editly | Edición declarativa (JSON) con ffmpeg | MIT · OK | push 2025-05-12, v0.15.0-rc.1 · 5650 | Sí | n/a | Sí | Ideas de especificación declarativa de timeline | Node, poco activo |
| A24 | OpenCut · github.com/OpenCut-app/OpenCut | Editor open source tipo CapCut | MIT · OK | push 2026-09-24, v0.3.0 · 99262 | N/V | n/a | N/V | Ideas de UI de línea de tiempo React | Código grande, sin auditar |
| A25 | ChatCut agent-plugin · github.com/ChatCut-Inc/agent-plugin | Plugin/MCP de edición para agentes | Apache-2.0 · OK | push 2026-11-18, v1.11.1 · 1090 | N/V | N/V | Probablemente nube (N/V) | Solo ideas de comandos | Plugin de servicio comercial: no instalar |
| A26 | Ultralytics YOLO · github.com/ultralytics/ultralytics | Detección de objetos/pose para reencuadre | AGPL-3.0 · OK uso interno (no distribuir) | push 2026-11-24, v8.4.218 · 63692 | Sí | DirectML/ONNX N/V | Sí (tras bajar pesos) | Alternativa a MediaPipe si hay que seguir cuerpos | Telemetría activada por defecto: desactivar |
| A27 | InsightFace · github.com/deepinsight/insightface | Detección/reconocimiento de rostros | Sin licencia declarada en GitHub; modelos suelen ser no comerciales · Usar · pedir permiso (contacto: README del repo) | push 2026-10-19 · 30289 | Sí | ONNX Runtime | Sí | Solo si MediaPipe no basta | Licencia de modelos poco clara |

## B. Transcripción y alineación (palabras con tiempos, español, CPU/AMD)

| # | Nombre / URL | Qué hace | Licencia / acción | Última actividad · estrellas | Windows | AMD/Vulkan | Offline | Cómo lo usaríamos | Riesgos |
|---|---|---|---|---|---|---|---|---|---|
| B1 | whisper.cpp · github.com/ggml-org/whisper.cpp | Whisper en C/C++; Vulkan, OpenVINO, Core ML (Mac) | MIT · OK | push 2026-11-23, v1.9.6 · 55458 | Sí (MSVC) | **Vulkan, multi-fabricante (README)**; rendimiento real en RX 6800 XT: N/V | Sí | Llamar `whisper-cli` Vulkan como motor opcional "GPU AMD"; probar salida palabra por palabra | Compilar con cmake; modelos ggml aparte |
| B2 | faster-whisper · github.com/SYSTRAN/faster-whisper | Whisper con CTranslate2; `word_timestamps`, `vad_filter` | MIT · OK | push 2026-11-23, v1.2.1 (2025-10-31) · 26965 | Sí | Solo CPU en AMD (GPU = CUDA) | Sí | **Ya en uso** (medium, CPU). Mantener como base | Descarga de modelos de HF si no están en caché |
| B3 | WhisperX · github.com/m-bain/whisperX | ASR + alineación forzada wav2vec2 + diarización | BSD-2-Clause · OK | push 2026-11-21, v3.8.6 · 25632 | Sí | CPU; lento sin CUDA (N/V) | Sí tras bajar modelos | Reusar el paso de alineación para afinar tiempos | Diarización exige token HF y pyannote; PyTorch pesado |
| B4 | stable-ts · github.com/jianfch/stable-ts | Tiempos estables, alineación de texto conocido, regrupar palabras | MIT · OK | push 2026-05-30, **repo archivado**, última release 2.0.0 (2023) · 2290 | Sí | CPU | Sí | Leer ideas de regrupación y suavizado; no depender | Archivado |
| B5 | whisper-timestamped · github.com/linto-ai/whisper-timestamped | Tiempos por palabra vía DTW, confianza | AGPL-3.0 · OK uso interno (no distribuir) | push 2026-09-28, v1.15.9 · 2859 | Sí | CPU | Sí | Ideas / comparar | AGPL |
| B6 | CrisperWhisper · github.com/nyrahealth/CrisperWhisper | Transcripción literal con muletillas, tartamudeos y pausas; v2.1.0 | Código MIT; **pesos HF `nyralabs/CrisperWhisper`: CC-BY-NC-4.0** · Usar · pedir permiso por los pesos (contacto: nyra-labs.com / HF `nyralabs`) | push 2026-11-11, v2.1.0 (2026-11-10) · 1500 | Sí (CTranslate2) | CPU | Sí | **Clave para muletillas** (Whisper normal las omite). Probar en español (ver idiomas en README) | Pesos no comerciales; paper arXiv 2506.04076 |
| B7 | distil-whisper · github.com/huggingface/distil-whisper | Whisper destilado (distil-large-v3 / v3.5) | MIT · OK | push 2025-01-08 · 4116; HF distil-large-v3 modificado 2026-04 | Sí | CPU | Sí | **Solo inglés** en los oficiales: no sirve para español | No confundir |
| B8 | large-v3-turbo · HF openai/whisper-large-v3-turbo; CT2: deepdml/faster-whisper-large-v3-turbo-ct2 | large-v3 con decodificador de 4 capas, mucho más rápido | MIT · OK | HF 2024-10 / CT2 2026-02 | Sí | CPU | Sí | Candidato a sustituir `medium` si mejora español a costo CPU similar (medir) | Sin cifras de WER español en CPU verificadas |
| B9 | whisper-large-v3-turbo-latam · huggingface.co/marianbasti/whisper-large-v3-turbo-latam | Ajuste fino a español latinoamericano; WER Common Voice 17: 7,80% vs 15,44% del turbo base (ficha del autor) | MIT (HF) · OK | HF 2025-05-20 | Sí (convertir a CT2) | CPU | Sí | **Probar para español Venezuela/LatAm**; hay que convertir a CTranslate2 | Cifras autoinformadas |
| B10 | Silero VAD · github.com/snakers4/silero-vad | Detección de voz rápida en CPU (ONNX) | MIT (API de GitHub; el badge del README dice CC BY-NC pero enlaza a LICENSE: leer el archivo antes de congelar) · OK | push 2026-11-23, v6.3 · 10752 | Sí | CPU (ONNX) | Sí | Reusar: recorte de silencios más fiable que `silencedetect` | Verificar LICENSE |
| B11 | CTranslate2 · github.com/OpenNMT/CTranslate2 | Motor de inferencia de faster-whisper | MIT · OK | push 2026-11-22, v4.9.1 · 4762 | Sí | CPU (GPU solo CUDA) | Sí | Dependencia ya presente | Ninguno |
| B12 | ctc-forced-aligner · github.com/MahmoudAshraf97/ctc-forced-aligner | Alineación texto-audio con wav2vec2/MMS, 1130+ idiomas, 5x menos memoria | BSD-2-Clause · OK | push 2026-11-17, v0.2 (2024-06) · 577 | Sí | CPU | Sí tras bajar modelo MMS | Alinear guion o texto corregido con el audio | Licencia del modelo MMS en HF: revisar |
| B13 | Montreal Forced Aligner · github.com/MontrealCorpusTools/Montreal-Forced-Aligner | Alineador Kaldi por fonemas | MIT · OK | push 2026-11-16, v3.4.4 · 1919 | Sí (conda) | CPU | Sí | Referencia de calidad; pesado de instalar | Entorno conda/Kaldi |
| B14 | pyannote-audio · github.com/pyannote/pyannote-audio | Diarización y VAD | MIT (código) · OK | push 2026-11-19, 4.1.1 · 10837 | Sí | CPU | Sí tras bajar modelos | Solo si hay varios hablantes | Modelos "gated": términos y token HF |
| B15 | sherpa-onnx · github.com/k2-fsa/sherpa-onnx | ASR, VAD, diarización con ONNX multi-plataforma | Apache-2.0 · OK | push 2026-11-24, v2.0.3 · 16177 | Sí | DirectML posible (N/V) | Sí | Alternativa ONNX para GPU AMD vía DirectML | Verificar proveedores |
| B16 | Const-me/Whisper · github.com/Const-me/Whisper | Whisper sobre DirectCompute (cualquier GPU en Windows) | MPL-2.0 · OK | push 2026-09-22, 1.12.0 (2023-07) · 10715 | Sí | **DirectCompute (AMD OK)** | Sí | Opción "GPU AMD" alternativa a Vulkan; tiempos por palabra limitados | Desarrollo lento |
| B17 | whisper-ctranslate2 · github.com/Softcatala/whisper-ctranslate2 | CLI compatible con Whisper sobre CT2 | MIT · OK | push 2026-11-22 · 1375 | Sí | CPU | Sí | Referencia de CLI y opciones | Ninguno |
| B18 | pywhispercpp · github.com/absadiki/pywhispercpp | Bindings Python de whisper.cpp | MIT · OK | push 2026-08-22, v1.5.1 · 350 | Sí | Vulkan solo si se compila así (N/V) | Sí | Integrar whisper.cpp sin subproceso | Compilar con Vulkan |
| B19 | whisper-standalone-win · github.com/Purfview/whisper-standalone-win | Ejecutables Windows de faster-whisper | Sin licencia · Usar · pedir permiso (contacto: github.com/Purfview) | push 2025-11-07 · 3248 | Sí | CUDA | Sí | Solo ideas de parámetros | **Binarios sin auditar**: no usar |
| B20 | openai/whisper · github.com/openai/whisper | Modelo y código de referencia | MIT · OK | push 2026-08-31, v20250625 · 113351 | Sí | CPU | Sí | Referencia | Lento en CPU |
| B21 | whisply · github.com/tsmdt/whisply | CLI/GUI por lotes con diarización | MIT · OK | push 2026-09-23, v0.15.0 · 168 | Sí | N/V | Sí | Ideas de lotes | Poco usado |
| B22 | faster-whisper-GUI · github.com/CheshireCC/faster-whisper-GUI | GUI PySide6 sobre faster-whisper | AGPL-3.0 · OK uso interno (no distribuir) | push 2026-08-25 · 2999 | Sí | CPU | Sí | Ideas de UI de parámetros | AGPL |
| B23 | lingua-py · github.com/pemistahl/lingua-py | Detección de idioma de texto corto | Apache-2.0 · OK | push 2026-07-20, v2.2.0 · 1821 | Sí | n/a | Sí | Elegir diccionario de muletillas por idioma | Ninguno |
| B24 | Benchmark turbo · github.com/SYSTRAN/faster-whisper/issues/1030 | Mediciones de velocidad/WER (GPU RTX 3060, subtítulos en francés) | n/a (hilo) | N/V | n/a | n/a | n/a | Solo referencia; no es español ni CPU | No extrapolar |
| B25 | WhisperKit / argmax-oss-swift · github.com/argmaxinc/argmax-oss-swift | Whisper en Apple Silicon | MIT · OK | push 2026-10-27, v1.1.1 · 6472 | No | n/a (Mac) | Sí | Fase Mac | Solo Mac |
| B26 | DirectML · github.com/microsoft/DirectML | Aceleración ML sobre DirectX 12 | MIT · OK | push 2026-04-27 · 2591 | Sí | Sí, pero **modo mantenimiento** | Sí | Solo si sherpa-onnx/ONNX lo exige | En mantenimiento |

Nota: no hay evidencia verificada de WER en español de turbo vs distil en CPU; los distil oficiales son solo inglés (B7). Hay que medir con audio propio.

## C. Subtítulos y motores de estilo (palabra a palabra, resaltado, zonas seguras)

| # | Nombre / URL | Qué hace | Licencia / acción | Última actividad · estrellas | Windows | AMD | Offline | Cómo lo usaríamos | Riesgos |
|---|---|---|---|---|---|---|---|---|---|
| C1 | pycaps · github.com/francozanardi/pycaps | Subtítulos animados con CSS, plantillas, etiquetado de palabras (regex/IA), emojis y SFX, faster-whisper | MIT · OK | push 2026-09-30, v0.3.0 · 235 | Sí (Playwright/Chromium) | n/a | Sí (IA opcional usa red) | **Leer a fondo**: plantillas, clase `.word-being-narrated`, etiquetado de palabras clave | Chromium vía Playwright; etiquetado IA = red (desactivar). Su hermano tscaps y su API de pago: no usar |
| C2 | pysubs2 · github.com/tkarabela/pysubs2 | Lee/escribe ASS/SRT; estilos y eventos en Python | MIT · OK | push 2026-11-10 · 454 | Sí | n/a | Sí | **Reusar**: generar ASS sin concatenar texto a mano | Ninguno |
| C3 | libass · github.com/libass/libass | Renderizador de ASS (el de ffmpeg) | ISC · OK | push 2026-11-21, 0.17.5 · 1203 | Sí | n/a | Sí | Documentación de etiquetas `\k`, `\kf`, `\t`, `\fad` | Ninguno |
| C4 | Captacity · github.com/unconv/captacity | Subtítulos estilo Shorts con MoviePy + Whisper | MIT · OK | push 2024-06-07 · 141 | Sí | n/a | Parcial (por defecto API de OpenAI, N/V) | Ideas de resaltado de palabra activa | Posible API en nube |
| C5 | PyonFX · github.com/CoffeeStraw/PyonFX | Efectos de karaoke y tipografía ASS programables | LGPL-3.0 · OK uso interno (no distribuir) | push 2025-08-31 · 189 | Sí | n/a | Sí | Ideas de efectos por sílaba/palabra | Curva de aprendizaje |
| C6 | Aegisub (fork arch1t3cht) · github.com/arch1t3cht/Aegisub | Editor ASS de referencia, scripts Lua | BSD (archivo LICENCE; GitHub = NOASSERTION; partes GPL N/V) · OK interno; confirmar | push 2026-11-01 · 994 (original 3382, push 2025-01) | Sí | n/a | Sí | Prototipar estilos a mano y copiar el ASS | Licencias por componente |
| C7 | Subtitle Edit · github.com/SubtitleEdit/subtitleedit | Editor de subtítulos multiformato | MIT · OK | push 2026-11-23, v5.4.0 · 15114 | Sí | n/a | Sí (OCR/TTS opcionales) | Revisión manual de transcripciones | Plugins que descargan |
| C8 | Remotion · github.com/remotion-dev/remotion | Video programático con React; ejemplos de subtítulos animados | Licencia propia (LICENSE.md): gratis para individuos y empresas pequeñas, de pago para empresas de cierto tamaño · Usar · pedir permiso/confirmar (contacto: remotion.dev) | push 2026-11-23, v4.0.546 · 75229 | Sí | n/a | Sí (Chromium local) | Solo ideas de plantillas; nuestro render es ffmpeg+ASS | Licencia ambigua |
| C9 | ffmpeg filtro `subtitles`/`ass` · ffmpeg.org/ffmpeg-filters.html#subtitles | Quema ASS con libass | LGPL/GPL según build · OK | activa | Sí | n/a | Sí | Ya en uso | Rutas con espacios y `fontsdir` |
| C10 | Zonas seguras Reels/TikTok: houseofmarketers.com, reelsafezone.com, cadenus.io, vidova.ai/blog/instagram-reels-tiktok-youtube-shorts-safe-zones | Márgenes donde la interfaz tapa el texto. Meta: ~14% arriba, ~35% abajo, ~6% lados (≈269/672/65 px en 1080×1920) | n/a (guías; cifras difieren entre fuentes) | 2026 | n/a | n/a | n/a | Zona común conservadora ≈870×1360 px centrada; última línea ≥400 px sobre el borde; 120–180 px libres a la derecha | Fuentes no oficiales y discrepantes: validar con capturas propias |
| C11 | yt-short-clipper (subtítulos palabra a palabra) · ver A17 | Quema subtítulos palabra por palabra en 9:16 | MIT · OK | ver A17 | Sí | n/a | Parcial | Referencia de render con fuentes de `C:\Windows\Fonts` | Ver A17 |
| C12 | Cutawan (subtítulos animados + zoom) · ver A16 | Plantillas y zoom automático | MIT · OK | ver A16 | Sí | n/a | Parcial | Referencia de plantillas y zoom | Ver A16 |
| C13 | Editly · ver A23 | Capas de texto y transiciones declarativas | MIT · OK | ver A23 | Sí | n/a | Sí | Ideas | Ver A23 |
| C14 | lingua-py · ver B23 | Idioma por clip para diccionarios de resaltado | Apache-2.0 · OK | ver B23 | Sí | n/a | Sí | Elegir diccionario por idioma | Ninguno |

Pendiente no verificado: tscaps (hermano de pycaps, en navegador) y otros generadores de nicho no se revisaron.

---

## Top 3 recomendados por tema

### A. Edición automática
1. **ai-video-editor (A11)**: lo más parecido a nuestro objetivo (silencios con Silero, muletillas, tomas fallidas, frases repetidas). Copiar lógica de repeticiones; apagar OpenRouter.
2. **auto-editor (A1)**: referencia sólida y activa (Unlicense) de umbrales de audio/movimiento y exportación de timelines; úsese como herramienta o para contrastar nuestros cortes.
3. **MediaPipe + PyAutoFlip (A9/A10)** con PySceneDetect (A7): reencuadre 9:16 por rostro, Apache/MIT, corre en CPU.
Mención: Cutawan y yt-short-clipper (A16/A17) como referencia de pipeline completo en Windows.

### B. Transcripción y alineación
1. **faster-whisper + large-v3-turbo / turbo-latam (B2, B8, B9)**: mantener faster-whisper en CPU y medir turbo y la versión LatAm (WER 7,80% vs 15,44% en Common Voice 17 según su ficha; no verificado por nosotros).
2. **Silero VAD + WhisperX / ctc-forced-aligner (B10, B3, B12)**: VAD fiable para silencios y alineación forzada para afinar tiempos por palabra.
3. **whisper.cpp Vulkan (B1)**: único camino documentado a la RX 6800 XT sin CUDA; medir velocidad real. Para muletillas evaluar **CrisperWhisper (B6)** pidiendo permiso por los pesos NC.

### C. Subtítulos y estilos
1. **pycaps (C1)**: mejor referencia de plantillas, etiquetado de palabras clave y animación de la palabra activa; MIT, offline.
2. **pysubs2 + libass (C2, C3)**: generar ASS robusto y entender `\k`/`\t`; es lo que ya renderiza ffmpeg.
3. **Zonas seguras (C10) + Aegisub (C6)**: validar márgenes con overlays reales y prototipar estilos a mano antes de pasarlos a plantillas.

---

## Advertencias de licencia y seguridad
- **Pedir permiso**: pesos de CrisperWhisper (CC-BY-NC-4.0); cobanov/autocut, Video-Silence-Remover, final-cut-it-out, whisper-standalone-win (sin licencia); InsightFace (modelos poco claros); Remotion (licencia propia por tamaño de empresa).
- **Solo uso interno (GPL/AGPL/LGPL)**: LosslessCut, jumpcutter WofWca, whisper-timestamped, faster-whisper-GUI, Ultralytics, PyonFX.
- **Seguridad**: Ultralytics (telemetría), pycaps (IA opcional por red, Chromium), ai-video-editor (OpenRouter), Cutawan y yt-short-clipper (servicios externos), modelos HF con token (pyannote), binarios de Purfview. Pre-descargar modelos y bloquear red; nada entra sin security-guardian.

## No verificado
- Velocidad real de whisper.cpp Vulkan y Const-me/Whisper en la RX 6800 XT.
- WER en español de turbo/distil/Crisper en CPU (sin cifra confiable).
- Soporte Windows de PyAutoFlip, OpenClipper, ffmpeg-skill; GPU de MediaPipe en Windows.
- Licencia textual de ffmpeg-normalize y de partes de Aegisub; LICENSE de Silero (API de GitHub dice MIT).
- Contactos de autores: solo perfil de GitHub o sitio de la empresa; no se leyeron correos.
