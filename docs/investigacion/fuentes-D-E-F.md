# Fuentes D, E, F: detección de momentos, análisis de estilo, IA local en AMD

Fecha: 2026-11-23. Solo investigación: no se clonó, descargó ni instaló nada. Consultas genéricas (sin nombres de clientes ni marcas).

## Criterios y método

- Uso **interno y privado** (Job, 2026-11-23): no se descarta nada por licencia. Columna "Licencia / acción": permisiva = OK; GPL/AGPL = "OK uso interno (no distribuir)"; sin licencia / no comercial / licencia de modelo restrictiva = "Usar · pedir permiso (Job enviará correo)" + canal de contacto.
- Se clasifica por calidad y encaje. Los riesgos de seguridad (telemetría, red, descargas de modelos en ejecución, binarios desconocidos) siempre se marcan.
- Licencia, fecha de último push y estrellas: API de GitHub (repo original) y API de Hugging Face (modelos), consultadas hoy. "Actividad" = último push a la rama, no última release.
- Tamaños de modelo "aprox." son estimaciones (cuantización Q4) y no se verificaron descargando nada.
- Win = Windows 11. AMD = RX 6800 XT (Vulkan / DirectML; sin CUDA).

## D. Detección de highlights / ganchos y recorte largo a corto

| # | Fuente | URL | Qué hace | Licencia / acción | Actividad | Win | AMD | Offline | Modelo | Uso | Riesgos |
|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | OpenShorts | github.com/mutonby/openshorts | Long a 9:16: transcribe, LLM elige 3-15 momentos con puntaje de viralidad, reencuadre por escena (MediaPipe + YOLOv8), subtítulos | MIT: OK. Depende de ultralytics (AGPL): OK uso interno (no distribuir) | 2026-11-23 | Docker | CPU ok; GPU no verificada | Sí si `LLM_BASE_URL` apunta a Ollama/LM Studio | faster-whisper + LLM local | Ideas: prompt del selector, estructura escena TRACK/GENERAL/SPLIT | Por defecto usa Gemini (red); ElevenLabs/fal.ai opcionales; descarga modelos; nube de pago aparte |
| D2 | AI-Youtube-Shorts-Generator | github.com/Anil-matcha/AI-Youtube-Shorts-Generator | Alternativa a Opus Clip: highlights con LLM, recorte con seguimiento de cara OpenCV | MIT: OK | 2026-11-21 | Sí (Python) | CPU | Parcial: modo `--mode local` pero el LLM es OpenAI/Gemini remoto | faster-whisper | Ideas (flujo y prompt de ranking) | Modo por defecto manda todo a MuAPI (tercero); claves API |
| D3 | ClipsAI/clipsai | github.com/ClipsAI/clipsai | Librería: transcripción (WhisperX) + TextTiling para clips + reencuadre con diarización | MIT: OK | 2024-01-17 (sin mantenimiento ~2 años) | Sin verificar | CPU probable | No del todo: pyannote exige token de Hugging Face | WhisperX + pyannote | Ideas: segmentación por temas del transcript | Token HF y descarga de modelos; dependencias pesadas; abandonada |
| D4 | ShortGPT | github.com/RayVentura/ShortGPT | Framework LLM para shorts (guion, voz, edición automatizada) | MIT: OK | 2025-02-10 | Docker | n/a | No: usa OpenAI | n/a | Solo ideas (EDL por LLM) | Red y claves; más generación que recorte |
| D5 | auto-editor | github.com/WyattBlue/auto-editor | Corta silencios y baja-movimiento por análisis de audio/movimiento; exporta a timelines | Unlicense (dominio público): OK | 2026-11-24 | Sí | CPU | Sí | Ninguno | **Llamar como herramienta** o replicar la lógica; encaja con el motor de reglas del MVP | Binario de terceros; flags de red no verificados |
| D6 | Moment-DETR + QVHighlights | github.com/jayleicn/moment_detr | Modelo de referencia de detección de momentos y highlights por consulta de texto + dataset | MIT: OK | 2026-03-09 | Sin verificar | PyTorch CPU; GPU AMD sin verificar | Sí (tras descargar pesos) | Pequeño (aprox.) | Ideas / puntaje de "saliencia" de clips | Entrenado en vlogs/noticias en inglés; el dataset tiene sus propias condiciones |
| D7 | Lighthouse | github.com/line/lighthouse | Biblioteca unificada de moment retrieval y highlight detection (varios modelos, demo) | Apache-2.0: OK | 2026-11-01 | Sin verificar | Sin verificar | Sí tras descargar pesos | Varios | Candidato a "puntuador" de highlights; comparar con LLM | Muchas dependencias de investigación; los pesos de cada modelo tienen su licencia |
| D8 | UniVTG | github.com/showlab/UniVTG | Grounding temporal unificado (momentos, highlights, resumen) | MIT: OK | 2024-05-08 | Sin verificar | Sin verificar | Sí | Medio (aprox.) | Ideas | Sin mantenimiento; features CLIP pesados |
| D9 | UMT | github.com/TencentARC/UMT | Detección de highlights multimodal (video + audio) | LICENSE tipo BSD de Tencent (la API reporta "Other"): OK, leer cláusulas antes de usar | 2024-04-15 | Sin verificar | Sin verificar | Sí | Medio (aprox.) | Ideas: audio como señal de highlight | Abandonada; repo de investigación |
| D10 | InternVideo | github.com/OpenGVLab/InternVideo | Modelos de fundación de video (embeddings, grounding) | Apache-2.0: OK (pesos: revisar tarjeta de cada modelo) | 2026-07-02 | Sin verificar | Sin verificar | Sí | Grande (GB) | Referencia; demasiado pesado para MVP | Pesos grandes; CUDA esperado |
| D11 | PySceneDetect (ver E1) | github.com/Breakthrough/PySceneDetect | Cortes de escena para alinear clips a límites naturales | BSD-3: OK | 2026-11-23 | Sí | CPU | Sí | Ninguno | **Reutilizar**: no cortar clips a mitad de escena | Ninguno relevante |
| D12 | WhisperX | github.com/m-bain/whisperX | Transcripción con tiempos por palabra y diarización | BSD-2: OK | 2026-11-21 | Sí | CPU; GPU AMD no | Sí tras descargar modelos | wav2vec2 + Whisper | Alternativa a faster-whisper si hace falta diarización | Diarización exige token HF; descarga de modelos |
| D13 | Qwen3-VL (como selector multimodal) | github.com/QwenLM/Qwen3-VL | VLM que puede puntuar fotogramas y proponer momentos | Apache-2.0: OK | 2026-01-30 | Vía llama.cpp | Vulkan vía llama.cpp (ver F) | Sí | 4B/8B (aprox. 2.5-5 GB Q4) | Fase LLM: puntuar contact sheet de candidatos | Latencia alta por fotograma |
| D14 | MoneyPrinter / MoneyPrinterTurbo | github.com/FujiwaraChoki/MoneyPrinter, github.com/harry0703/MoneyPrinterTurbo | Generan shorts desde un tema (stock + TTS + subtítulos) | MIT: OK | 2026-03-26 / 2026-11-24 | Sí | n/a | No (APIs de LLM y stock) | n/a | Solo referencia de UX; no recortan material propio | Red por diseño |

**Observación:** ningún proyecto abierto "tipo Opus Clip" corre 100% local de fábrica salvo OpenShorts apuntando a un LLM local. Todos delegan la elección de momentos a un LLM remoto; el patrón (transcript con tiempos + límites de escena a LLM a JSON de clips con puntaje) es fácil de reproducir con llama.cpp.

### Top 3 de D

1. **OpenShorts (D1)**: el único con ruta local documentada (Ollama/LM Studio), puntaje de viralidad y lógica de reencuadre por escena; activo hoy. Copiar ideas, no el código completo (Docker, Gemini por defecto).
2. **auto-editor (D5)**: se llama como ejecutable, hace el trabajo MVP de cortes por reglas, activo y de dominio público.
3. **Lighthouse (D7)** (con PySceneDetect como complemento): puntaje de highlights con modelos entrenados, Apache-2.0, activo; sirve para comparar contra el selector LLM antes de decidir.

## E. Análisis offline de un video de referencia (estilo)

| # | Fuente | URL | Qué hace | Licencia / acción | Actividad | Win | AMD | Offline | Modelo | Uso | Riesgos |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1 | PySceneDetect | github.com/Breakthrough/PySceneDetect | Detección de cortes (content, adaptive, threshold) con OpenCV; estadísticas de ritmo | BSD-3: OK | 2026-11-23 | Sí | CPU | Sí | Ninguno | **Reutilizar**: duración de planos, cortes por minuto | Ninguno |
| E2 | TransNetV2 | github.com/soCzech/TransNetV2 | Red neuronal de shot boundary (incluye inferencia PyTorch) | MIT: OK | 2023-12-04 | Sin verificar | CPU/PyTorch | Sí | Pequeño (aprox.) | Respaldo para transiciones graduales | Sin mantenimiento; el original es TensorFlow |
| E3 | librosa | github.com/librosa/librosa | Onsets, tempo, beats, espectrogramas, RMS | ISC: OK | 2026-11-23 | Sí | CPU | Sí | Ninguno | **Reutilizar**: onsets para sincronizar SFX; energía por segmento | Dependencias numéricas (numba) |
| E4 | beat_this | github.com/CPJKU/beat_this | Detector de beats/downbeats (red) | MIT: OK | 2026-05-28 | Sin verificar | PyTorch; sin CUDA cae a CPU | Sí | Checkpoints bajados al primer uso (descarga manual posible) | **Reutilizar** si la música manda el ritmo | Auto-descarga de checkpoint: pre-colocar el archivo |
| E5 | madmom | github.com/CPJKU/madmom | Beats, onsets, tempo, acordes clásicos | Código BSD; **modelos CC BY-NC-SA 4.0** (verificado en LICENSE): Usar · pedir permiso (Job enviará correo) vía issues de github.com/CPJKU/madmom / grupo CP de JKU Linz | 2026-03-20 | Compilación Cython en Windows: sin verificar | CPU | Sí | Modelos incluidos | Alternativa a librosa/beat_this | Compilación frágil; librosa + beat_this lo cubren |
| E6 | aubio | github.com/aubio/aubio | Onsets, tempo, pitch rápidos, en C | GPL-3.0: OK uso interno (no distribuir; o como ejecutable aparte) | 2026-04-10 | Sin verificar | CPU | Sí | Ninguno | Onsets rápidos | Wheels de Windows poco claros |
| E7 | Essentia | github.com/MTG/essentia | Descriptores de audio y música (RMS, onsets, géneros con modelos) | AGPL-3.0: OK uso interno (no distribuir); licencia comercial vía MTG-UPF (essentia.upf.edu) | 2026-11-18 | Wheels Windows: sin verificar | CPU | Sí | Modelos TF separados (descarga) | Clasificación música/voz/SFX | Pesado; no exponerlo como servicio |
| E8 | panns_inference | github.com/qiuqiangkong/panns_inference | Etiquetado de audio (527 clases AudioSet: música, voz, aplausos) | MIT: OK | 2024-03-05 | Sin verificar | CPU | Sí tras bajar pesos | ~300 MB (aprox.) | Separar música / voz / SFX en la referencia | Auto-descarga del checkpoint; poco mantenimiento |
| E9 | PaddleOCR | github.com/PaddlePaddle/PaddleOCR | OCR con detección de cajas de texto | Apache-2.0: OK | 2026-09-16 | Sí | CPU (Paddle); GPU AMD no | Sí tras bajar modelos | Decenas de MB | Cajas de texto = posición/tamaño de subtítulos | Descarga automática de modelos; dependencia grande |
| E10 | RapidOCR | github.com/RapidAI/RapidOCR | Modelos PaddleOCR vía ONNX Runtime, ligero | Apache-2.0: OK | 2026-11-23 | Sí | ONNX CPU; DirectML posible (sin verificar) | Sí (modelos en el paquete, sin verificar) | ~15 MB (aprox.) | **Reutilizar**: la opción más ligera para cajas y texto | Verificar que no descargue modelos al ejecutar |
| E11 | EasyOCR | github.com/JaidedAI/EasyOCR | OCR con 80+ idiomas sobre PyTorch | Apache-2.0: OK | 2026-11-13 | Sí | CPU | Sí tras bajar pesos | ~100 MB por idioma (aprox.) | Respaldo para español | Descarga automática de pesos (README); detector DBNet compila C++ |
| E12 | Tesseract | github.com/tesseract-ocr/tesseract | OCR clásico, fuerte en texto limpio | Apache-2.0: OK | 2026-11-23 | Sí (binario) | CPU | Sí | Datos de idioma (MB) | Texto de alto contraste (solo respaldo) | Débil con texto sobre video con efectos |
| E13 | colorgram.py / color-thief-py | github.com/obskyr/colorgram.py, github.com/fengsp/color-thief-py | Paleta dominante de una imagen | MIT / BSD (color-thief; API reporta "Other"): OK | 2021-08-13 / 2022-10-31 | Sí | CPU | Sí | Ninguno | Paleta de color del texto y fondo | Abandonadas; trivial con k-means |
| E14 | scikit-learn (KMeans) | github.com/scikit-learn/scikit-learn | K-means para paletas y estadísticas | BSD-3: OK | 2026-11-23 | Sí | CPU | Sí | Ninguno | **Reutilizar**: paleta propia | Ninguno |
| E15 | colour-science | github.com/colour-science/colour | Espacios de color, 3D LUT (.cube) | BSD-3: OK | 2026-11-23 | Sí | CPU | Sí | Ninguno | Estimar corrección/LUT desde estadísticas de color | No estima un "look" automáticamente |
| E16 | pyloudnorm | github.com/csteinmetz1/pyloudnorm | Loudness BS.1770 | MIT: OK | 2026-01-04 | Sí | CPU | Sí | Ninguno | Nivel música vs voz de la referencia (ffmpeg ebur128 ya lo cubre) | Redundante con ffmpeg |

**Hueco abierto:** no encontré una herramienta abierta madura que extraiga el "estilo de subtítulos" completo (fuente, contorno, animación). Ruta realista: OCR por fotograma (cajas + tamaño relativo) + k-means (color) + comparación con los estilos propios. La tipografía no es identificable de forma fiable (NO VERIFICADO: sin herramienta probada).

### Top 3 de E

1. **PySceneDetect (E1)**: base de las estadísticas de ritmo; BSD, activo, sin modelos.
2. **librosa (E3)** + **beat_this (E4)**: onsets y beats para SFX y cortes sobre ritmo; librosa como base, beat_this solo si la música manda.
3. **RapidOCR (E10)**: OCR ligero por ONNX con DirectML posible; cajas de texto para posición y tamaño (con k-means de E14 para el color).

## F. Runtimes locales y modelos pequeños en AMD (RX 6800 XT, 16 GB)

### F-1. Runtimes

| # | Fuente | URL | Qué hace | Licencia / acción | Actividad | Win | AMD | Offline | Uso | Riesgos |
|---|---|---|---|---|---|---|---|---|---|---|
| F1 | llama.cpp | github.com/ggml-org/llama.cpp | Inferencia GGUF en C/C++; servidor OpenAI-compatible; multimodal | MIT: OK | 2026-11-24 | Sí (binarios oficiales) | Vulkan (builds Windows Vulkan: confirmar en releases) | Sí | **Llamar como ejecutable** (`llama-server`), ya previsto en ADR-004 | Cuidar la opción `-hf` que descarga modelos |
| F2 | Ollama | github.com/ollama/ollama | Servidor local con catálogo de modelos | MIT: OK | 2026-11-24 | Sí | docs/gpu.mdx lista la RX 6800 XT (ROCm) y dice que Vulkan está habilitado por defecto | Sí tras descargar modelos | Alternativa cómoda para pruebas | Modelos en la nube y actualización automática (revisar); servicio residente |
| F3 | Jan | github.com/janhq/jan | App de escritorio, motor llama.cpp con variantes cpu, vulkan, hip | Apache-2.0 (verificado en LICENSE; la API dice "Other"): OK | 2026-11-23 | Sí | Vulkan, HIP | Sí ("100% offline") | Referencia/pruebas manuales | Telemetría no verificada; app completa |
| F4 | KoboldCpp | github.com/LostRuins/koboldcpp | Binario único de llama.cpp con UI y API | AGPL-3.0: OK uso interno (no distribuir) | 2026-11-23 | Sí | Vulkan | Sí | Respaldo con un solo .exe | Binario de terceros |
| F5 | Lemonade (AMD) | github.com/lemonade-sdk/lemonade | Servidor local OpenAI-compatible con llama.cpp y aceleración AMD | Apache-2.0: OK | 2026-11-24 | Sí (Windows 11 en README) | Pensado para AMD (sin verificar en 6800 XT) | Sí | Candidato si llama.cpp directo molesta | Proyecto joven |
| F6 | MLC-LLM | github.com/mlc-ai/mlc-llm | Compilación ML; backends Vulkan/ROCm/Metal | Apache-2.0: OK | 2026-11-21 | Sí | Vulkan | Sí | Opción futura Mac (Metal) | Compilar modelos es pesado; pocos modelos listos |
| F7 | ONNX Runtime + DirectML | github.com/microsoft/onnxruntime (404 desde esta red); PyPI `onnxruntime-directml` 1.24.4 (2026-03-17) | Inferencia ONNX en GPU vía DirectX 12 | MIT (verificado vía PyPI, no vía repo) | 2026-03 | Sí | DirectML | Sí | OCR (RapidOCR), SigLIP, modelos pequeños | DirectML en mantenimiento (README de microsoft/DirectML) |
| F8 | ONNX Runtime GenAI | PyPI `onnxruntime-genai-directml` 0.14.1 (2026-06-02) | LLM en ONNX con DirectML | Sin verificar (repo inaccesible) | 2026-06 | Sí | DirectML | Sí | Alternativa si Vulkan falla | Pocos modelos listos |
| F9 | whisper.cpp | github.com/ggml-org/whisper.cpp | Whisper en C++ con Vulkan | MIT: OK | 2026-11-23 | Sí | Vulkan (README) | Sí | **Transcribir en GPU AMD** (faster-whisper/CTranslate2 no usa Vulkan) | Distinta cuantización que ctranslate2; medir calidad |
| F10 | LM Studio | lmstudio.ai | App cerrada con servidor local | Propietaria, no evaluada (sin repo) | n/a | Sí | Sin verificar | Sí | No recomendado | Binario cerrado, telemetría desconocida |
| F11 | OpenVINO | github.com/openvinotoolkit/openvino | Inferencia CPU/GPU Intel | Apache-2.0: OK | 2026-11-24 | Sí | No aplica (Intel) | Sí | Solo CPU de respaldo | Sin ventaja en AMD |

### F-2. Modelos de lenguaje (licencia de la tarjeta en Hugging Face, hoy)

| # | Modelo | Licencia / acción | Tamaño aprox. (Q4) | Español | Uso | Riesgos |
|---|---|---|---|---|---|---|
| M1 | Qwen3-8B | apache-2.0: OK | ~5 GB | Bueno según la tarjeta (multilingüe); no medido por mí | Selector de momentos y sugerencias | Modo "thinking" alarga la respuesta |
| M2 | Qwen3-4B-Instruct-2507 | apache-2.0: OK | ~2.5 GB | Bueno | Opción rápida y ligera | Menos razonamiento |
| M3 | Qwen2.5-7B-Instruct | apache-2.0: OK | ~4.5 GB | Bueno | Respaldo estable | Generación anterior |
| M4 | Mistral-Nemo-Instruct-2407 (12B) | apache-2.0: OK | ~7 GB | Bueno en lenguas europeas | Redacción de ganchos | Más lento que Qwen 8B |
| M5 | Phi-4 / Phi-4-mini | mit: OK | 14B ~8 GB / mini ~2.5 GB | Medio | Razonamiento breve | Español menos fiable |
| M6 | Salamandra-7B-instruct (BSC) | apache-2.0: OK | ~4.5 GB | Foco en lenguas ibéricas; posible tono de España | Prueba para español | No probado |
| M7 | Granite-3.3-8B-instruct | apache-2.0: OK | ~5 GB | Soporta español | Alternativa corporativa | Sin ventaja clara |
| M8 | Gemma-3-4B/12B-it | licencia "gemma" (términos de Google): Usar · pedir permiso (Job enviará correo); contacto: página del modelo en huggingface.co/google | 4B ~2.5 GB / 12B ~7 GB | Muy bueno | Buena calidad en español; 4B con visión | Descarga con cuenta HF (gated manual) |
| M9 | Llama-3.1-8B-Instruct | licencia llama3.1 (comunitaria): Usar · pedir permiso (Job enviará correo); contacto: huggingface.co/meta-llama | ~5 GB | Bueno | Referencia | Gated; lista de usos prohibidos |
| M10 | DeepSeek-R1-Distill-Qwen-7B | mit: OK | ~4.5 GB | Regular | Razonamiento largo | Verboso |

### F-3. Visión (VLM) y embeddings

| # | Modelo | Licencia / acción | Tamaño aprox. | Uso | Riesgos |
|---|---|---|---|---|---|
| V1 | Qwen3-VL-4B / 8B-Instruct | apache-2.0: OK | 2.5-5 GB Q4 | Describir y puntuar fotogramas, contact sheet | Soporte en llama.cpp: confirmar en releases |
| V2 | Qwen2.5-VL-7B-Instruct | apache-2.0: OK | ~4.5 GB | Respaldo VLM | Superado por Qwen3-VL |
| V3 | Qwen2.5-VL-3B-Instruct | licencia `qwen-research` (no comercial): Usar · pedir permiso (Job enviará correo); contacto: huggingface.co/Qwen. Mejor V1 | ~2 GB | Evitable | Misma familia con mejor licencia disponible |
| V4 | MiniCPM-V 4 | apache-2.0 (repo OpenBMB, 2026-11-09): OK | ~3 GB | VLM pequeño, buen OCR | Leer la tarjeta de cada variante |
| V5 | SmolVLM2-2.2B-Instruct | apache-2.0: OK | ~1.5 GB | VLM muy ligero | Calidad menor; español limitado |
| V6 | Florence-2 base | mit: OK | ~0.5 GB | OCR, cajas, captioning en inglés | Pide `trust_remote_code`: revisar antes |
| V7 | Moondream | Repo Apache-2.0 (2026-04-20); `vikhyat/moondream2` sin licencia en HF: Usar · pedir permiso para los pesos vía issues del repo m87-labs/moondream | ~2 GB | VLM diminuto | Licencia de pesos poco clara |
| V8 | LFM2-VL-3B (Liquid AI) | licencia lfm1.0: Usar · pedir permiso (Job enviará correo) vía huggingface.co/LiquidAI | ~2 GB | VLM compacto | Términos propios |
| V9 | SigLIP base y open_clip | Apache-2.0 / MIT (open_clip verificado en LICENSE): OK | ~0.4 GB | Embeddings imagen-texto: "¿primer plano?", similitud | Preferir ONNX + DirectML para GPU |

**Encaje en 16 GB:** un LLM de 8B en Q4 (~5 GB) y un VLM de 4B (~2.5 GB) caben a la vez con margen. Estimación, no medida en esta GPU.

### Top 3 de F

1. **llama.cpp (F1)** con Qwen3-8B (M1): ejecutable aparte con Vulkan, MIT/Apache, activo hoy; ya previsto en el diseño.
2. **whisper.cpp (F9)**: abriría la transcripción en la GPU AMD (hoy faster-whisper va en CPU); medir antes de cambiar.
3. **Qwen3-VL-4B (V1)** sobre llama.cpp: VLM Apache para entender fotogramas; confirmar soporte. Suplente de runtime: Lemonade (F5).

## Advertencias de licencia (resumen)

- Sin exclusiones (uso interno privado). Con acción "Usar · pedir permiso": modelos de madmom (CC BY-NC-SA), Gemma, Llama 3.1, Qwen2.5-VL-3B (qwen-research), LFM2-VL (lfm1.0), pesos de Moondream (sin licencia en HF).
- GPL/AGPL, OK uso interno (no distribuir): aubio (GPL), Essentia, KoboldCpp, Ultralytics/YOLO (AGPL, dependencia de OpenShorts).
- Si algún día se distribuye la app: revisar de nuevo todo lo anterior.

## Riesgos de seguridad transversales

- **Descargas en ejecución:** EasyOCR, PaddleOCR, beat_this, panns_inference, pyannote/WhisperX, Ollama y `llama-server -hf` bajan modelos o checkpoints. Regla: pre-colocar pesos en la carpeta de modelos y probar con la red bloqueada.
- **Red por defecto:** OpenShorts (Gemini), AI-Youtube-Shorts-Generator (MuAPI/OpenAI), ShortGPT y MoneyPrinter usan APIs remotas. Solo lectura de ideas.
- **Telemetría:** no confirmada en Jan, Lemonade ni Ollama (no se leyó el código). Revisar con `security-guardian` antes de integrar.
- **Código remoto en modelos HF:** Florence-2 y otros piden `trust_remote_code`: no activar sin revisar.
- **Binarios de terceros** (KoboldCpp, builds de llama.cpp, wheels): pasar por la aduana (`scripts/auditar-repo.py`).

## No verificado / pendientes

- microsoft/onnxruntime devuelve 404 desde esta red; licencia confirmada solo vía PyPI.
- Vulkan real en la 6800 XT con llama.cpp, soporte de Qwen3-VL y velocidades: requieren prueba (instalar estaba prohibido).
- Compatibilidad Windows de madmom, aubio, Essentia, TransNetV2, Lighthouse y D6-D10.
- Calidad en español de cada modelo: solo lo que dicen las tarjetas.
- Telemetría de Jan/Lemonade/Ollama; flags de red de auto-editor; tamaños (estimados).
- "Actividad" es el último push; puede haber releases más antiguas.

## Preguntas abiertas

1. ¿Mover la transcripción a whisper.cpp + Vulkan o mantener faster-whisper en CPU? (medir).
2. ¿Selector de momentos con LLM en la v1 o después de las reglas?
3. Correos de permiso: ¿se piden ya para Gemma/Llama o se evita con Qwen (Apache)?
