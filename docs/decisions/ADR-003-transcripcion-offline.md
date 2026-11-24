# ADR-003: Transcripción offline — faster-whisper `medium` en CPU por defecto; whisper.cpp Vulkan como candidato de GPU

- Estado: Aceptada, confirmada provisionalmente por la Fase 0.A (2026-11-23)

## Contexto
Instalado: faster-whisper 1.2.1 + ctranslate2 4.8.5 en el Python del sistema y el modelo `faster-whisper-medium` en la caché de Hugging Face. ctranslate2 solo acelera con NVIDIA (CUDA); la RX 6800 XT es AMD (`get_cuda_device_count() = 0`, medido). El venv `venv-dml` ve la RX 6800 XT con torch-directml pero no tiene Whisper.

**Medido en Fase 0.A** (`spike/RESULTADOS-fase0.md`, voz sintética, 2 corridas): `medium` int8 en CPU (16 hilos) = 0.72-0.85x tiempo real; ~1.6-1.7 GB de RAM; carga del modelo 3-4 s. Tiempos por palabra presentes y monótonos. Calidad con voz real y marcas: **sin medir** (M2).

Datos de la oficina (`RECURSOS.md`, 2026-11-11): `small` confundió "Caché Match" con "Cachemacho" → usar `medium` con `initial_prompt` de marcas; en la Mac, faster-whisper no abrió el video directo (PyAV) → extraer WAV 16 kHz primero.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. faster-whisper `medium` int8 en CPU** | Instalado; medido 0.72-0.85x tiempo real; igual en Mac (CPU arm64) | Ocupa la CPU, que también hace proxy, filtros y subtítulos |
| **B. whisper.cpp con Vulkan en la RX 6800 XT (Metal en Mac)** | Pasa la transcripción a la tarjeta y libera la CPU para el resto de la cola; binario único (MIT) | Descargar binario oficial y modelo GGML (OK de Job + aduana); aceleración real **NO DISPONIBLE** (medir en M8); calidad de tiempos por palabra a verificar |
| C. openai-whisper sobre torch-directml | El venv existe y ve la GPU | Compatibilidad de operaciones no comprobada; riesgo alto |
| D. Servicio en la nube | — | Viola offline |

## Decisión
- **A** por defecto (perfil "preciso"), con audio extraído a WAV 16 kHz e `initial_prompt` con las marcas del estilo.
- **B es el candidato principal para usar la GPU** en la transcripción (ver ADR-013, perfil "Automático"). Se mide en M8 con las mismas pruebas que M1-M2. Se adopta si mantiene la calidad en marcas y en tiempos por palabra; el criterio es "libera la CPU sin perder calidad", porque A ya cumple RNF-04. Cualquier aceleración se reporta solo con medición.
- C descartada salvo que B falle.
- Idioma siempre fijado por el estilo; nunca modelos `.en`.

## Consecuencias
- Interfaz `Transcriber` con implementaciones intercambiables (`FasterWhisperCPU`, `WhisperCppVulkan`, `WhisperCppMetal`).
- Se transcribe una vez la fuente completa; los cortes se mapean sobre esos tiempos.
