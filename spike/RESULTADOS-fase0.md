# Resultados Fase 0 (parte 0.A, sin instalar nada) · 2026-11-23

## Equipo y versiones
- CPU: AMD Ryzen 7 5800X, 8 núcleos / 16 hilos. RAM 64 GB. GPU: Radeon RX 6800 XT (AMD). Windows 11.
- ffmpeg 9.0.2 (gyan full). Python 3.11.9. faster-whisper 1.2.1, ctranslate2 4.8.5, modelo `Systran/faster-whisper-medium` (caché local), `HF_HUB_OFFLINE=1`, int8, CPU, 16 hilos (valor por defecto).
- Sin red, sin instalaciones, sin descargas. Scripts reutilizados sin cambios: `cache-gabriel-edit-style/scripts/jumpcut.py` y `subtitulos_ass.py` (+ `_comun.py`).

## Material de prueba (sintético, no se usó material de clientes)
`clientes/randomplayer/videos/` no contiene footage en bruto (solo segmentos de 2-4 s y un preview de 19 s ya editado), así que se usó el camino que prevé el plan: video `testsrc2` 1080x1920@30 + voz sintética en español (Windows SAPI, voz Microsoft Sabina es-MX). Nada del cliente fue copiado ni usado.
| Clip | Duración | Contenido |
|---|---|---|
| `spike/media/clip_a.mp4` | 74.2 s | guion corto repetido 2 veces |
| `spike/media/clip_b.mp4` | 296.7 s | guion repetido 8 veces |
Limitación: voz sintética limpia y regular. La calidad real (acentos, ruido, marcas) y el % de aceptación de cortes siguen sin medirse.

## Mediciones (tiempo de pared; 2 corridas cada una)
| # | Medición | Comando (resumen) | Corrida 1 | Corrida 2 | RAM pico |
|---|---|---|---|---|---|
| M1 | Whisper medium int8 CPU, clip A (74.2 s) | `python spike/scripts/bench_whisper.py media/clip_a.mp4 ...` (`language=es`, `word_timestamps=True`, sin VAD) | 56.0 s = 0.755x | 56.2 s = 0.758x | ~1.6-1.7 GB |
| M1 | idem, clip B (296.7 s) | igual | 250.6 s = 0.845x | 213.9 s = 0.721x | ~1.6-1.7 GB |
| M1 | carga del modelo | | 4.0 s / 2.8 s | 3.2 s / 3.0 s | |
| M3 (solo tiempo) | Detección de silencios + lista de cortes | `jumpcut.py in.mp4 x --solo-lista` | A: 0.22 s; B: 0.22 s | A: 0.22 s; B: 0.44 s | <40 MB |
| M5 | Proxy 540p H.264 GOP 15 | `ffmpeg -i in -vf scale=-2:540 -c:v libx264 -preset veryfast -crf 26 -g 15 -c:a aac -b:a 96k` | A 2.55 s; B 11.3 s | A 2.48 s; B 9.25 s | 229 MB |
| M4 | Corte 60 s (49.5 s de salida) 1080x1920, libx264 crf18 preset medium | `jumpcut.py src60.mp4 out.mp4` | 9.8 s | 11.6 s | 1.3 GB |
| M4 | idem con GPU h264_amf (cqp 18) | `jumpcut.py ... --gpu` | 10.5 s | 10.2 s | 0.5 GB |
| M4 | Quemar subtítulos palabra por palabra, libx264 | `subtitulos_ass.py words.json s.ass --width 1080 --height 1920 --burn in out` | 11.1 s | 11.5 s | 1.1 GB |
| M4 | idem, h264_amf | `... --burn ... --gpu` | 9.7 s | 9.9 s | 0.26 GB |
Exportación completa (cadena actual de 2 pasadas: corte + subtítulos): CPU ~21-23 s, GPU ~20 s para 49.5 s de video final (~0.4x tiempo real). Tamaños: CPU 61 MB, AMF 95 MB (el patrón `testsrc2` es muy difícil de comprimir; los tamaños reales serán mucho menores, comparar solo velocidad).

Notas:
- Los subtítulos se quemaron con tiempos del clip original sobre el video ya cortado (no se remapearon palabras a la línea de tiempo recortada): válido para costo de render, no para sincronía visual.
- Codificador GPU: `ffmpeg -encoders` lista `h264_amf`, `hevc_amf`, `av1_amf`, `h264_nvenc`, `h264_qsv`, `h264_vulkan`, `h264_d3d12va`; `h264_amf` funciona en esta PC (los scripts lo detectan y lo usaron). La ganancia es pequeña porque el cuello es la decodificación/filtros en CPU, no el codificador; sí baja la RAM y libera CPU.
- M7 (loudness): ambos finales midieron -14.8 LUFS integrados (objetivo -14 ± 0.5): NO pasa con `loudnorm` de una pasada sobre esta voz sintética. Pico verdadero no registrado. Habrá que usar loudnorm de dos pasadas o ajuste lineal en el motor (a confirmar con voz real).

## Transcripción: observaciones
- Marcas de tiempo por palabra: sí, 178 y 704 palabras, todas con start <= end y monótonas.
- Errores de texto vistos en el clip A: "Barketing" -> "Marketing", un tramo con caracteres corruptos ("K Super..." por "cómo") y "a copyright ese" por "Después". Con voz sintética no sirve para juzgar calidad; confirma que hace falta lista de marcas/corrección (REQ de panel de subtítulos).

## GPU para Whisper
- ctranslate2: `get_cuda_device_count() = 0`; tipos de cómputo CPU: int8, int8_float32, float32. No hay aceleración AMD en faster-whisper.
- `venv-dml`: torch 2.4.1 + torch-directml 0.2.5 ve 1 dispositivo ("AMD Radeon RX 6800 XT"), pero no tiene Whisper ni ctranslate2; no se instaló nada. La opción C del ADR-003 sigue sin probar.

## Sin medir y por qué
- M2 calidad en marcas (20 menciones) y M3 % de aceptación de 30 cortes: requieren verdad marcada por Job sobre voz real.
- M6 filtergraph único: no se prototipó en esta pasada (queda para Fase 1/continuación de Fase 0).
- Pico real de M7 (dBTP).
- M8, M9, M10: requieren descargas o navegador con HTML local de prueba (M9 se puede hacer sin descargar con Edge/Chrome; no se hizo aquí).
- Clips reales (hablado ~60 s, ~2 min, sin voz) y repetición x3 de M1 (se hicieron 2).

## Conclusión provisional
- M1: 0.72-0.85x tiempo real en CPU -> cumple RNF-04 (<= 1.0x) y está muy lejos del umbral de revisión de ADR-003 (2x). Un video de 5 min se transcribe en ~4 min. ADR-003 se confirma provisionalmente; whisper.cpp Vulkan (M8) solo valdría la pena si se busca el perfil "rápido".
- M4/M5: exportar 1 min cuesta ~20 s y el proxy ~2.5 s por minuto con CPU: suficientes para el MVP. h264_amf como opción "rápido" (menos RAM), libx264 por defecto por tamaño/calidad (a comparar con material real).

## M8 · whisper.cpp Vulkan (GPU) · 2026-11-24 · MEDIDO
- Compilado desde el codigo oficial `ggml-org/whisper.cpp` v1.9.6 (commit 96ec4d98), CMake 4.4.4 + VS Build Tools 2022 (MSVC 14.44) + Vulkan SDK 1.4.363.0, `-DGGML_VULKAN=1`, Release, solo `whisper-cli`. `auditar-repo.py`: sin hallazgos relevantes para el build. Modelo `ggml-medium.bin` (1.53 GB) con SHA-1 verificado contra el README oficial.
- Log confirma el dispositivo: `ggml_vulkan: 0 = AMD Radeon RX 6800 XT (AMD proprietary driver) ... fp16: 1` y `whisper_backend_init_gpu: using Vulkan0 backend` (modelo cargado en VRAM, 1533 MB).
- Entrada: audio 16 kHz mono extraido de clip_a/clip_b; `-l es`, sin VAD. Tiempo de pared del proceso completo (incluye carga del modelo 2-3 s).
| Config | Clip | Corrida 1 | Corrida 2 | Factor (corrida 2) | RAM pico |
|---|---|---|---|---|---|
| whisper.cpp Vulkan RX 6800 XT | A (74.2 s) | 13.0 s (1ª vez: compila cache de shaders) | 8.6 s | 0.12x | ~0.33 GB (+1.5 GB VRAM) |
| whisper.cpp Vulkan | B (296.7 s) | 28.5 s | 28.9 s | 0.097x | ~0.35 GB |
| whisper.cpp CPU (`-ng`) | A | 60.8 s | n/m | 0.82x | ~2.3 GB |
| faster-whisper int8 CPU (M1) | A / B | 56.0 s / 250.6 s | 56.2 s / 213.9 s | 0.76x / 0.72-0.85x | ~1.6 GB |
- Velocidad: la GPU es ~6.5x (A) a ~8x (B) mas rapida que la CPU; un minuto de audio tarda ~6-7 s. Un video de 5 min se transcribe en ~30 s. Ademas libera la CPU (~0.3 GB de RAM contra 1.6-2.3 GB). whisper.cpp en CPU rinde igual que faster-whisper (60.8 s vs 56 s en A).
- Marcas de tiempo: `-ojf` entrega tiempos por token (319 tokens en A, 1275 en B, `offsets` en ms y probabilidad `p`); tiempos por palabra con `-ml 1 -sow` o agrupando tokens. Suficiente para subtitulos palabra por palabra (a validar la precision en Fase 1).
- Calidad (texto vs faster-whisper, misma voz sintetica): similitud de palabras 0.93 en A y 0.93 en B (difflib). Los mismos fallos de siempre ("K Super..." por "como", "Marketing" por "Barketing"); varia en 4-24 palabras por puntuacion y uniones. Calidad en voz real y marcas sigue pendiente (M2). Sin llamadas de red del CLI (no se uso red durante las corridas; no se aislo con firewall).
- Conclusion: ADR-003/ADR-013 pueden usar whisper.cpp Vulkan como motor GPU. Quedan por decidir: distribuir el binario compilado por nosotros (ver ruta y SHA-256 en `spike/tools/INSTALADO.md`) y la primera ejecucion mas lenta (cache de shaders ~5 s).
- Pitfall de compilacion en Windows: la ruta larga del proyecto rompe el sub-build de shaders (limite 250 caracteres); se compilo con el directorio de build en `C:\wcb`.
