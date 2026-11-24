# Plan por fases: Editor de Video Offline

Versión 0.2 · 2026-11-23 · Repriorizado: **lo automático primero** (comentarios de Job). Cada fase se planifica en detalle con `app-plan-phase`, la construye `app-developer` (pruebas primero) y se prueba solo en local. Commits, repo remoto, instalaciones y descargas: solo con orden u OK de Job.

## Resumen

| Fase | Nombre | MVP | Instala/descarga | Entregable |
|---|---|---|---|---|
| 0 | Medición | Sí | 0.A nada (**hecha en parte**); 0.B con OK | `spike/RESULTADOS-fase0.md` |
| 1 | **Primera pasada automática de punta a punta (sin pantallas)** | Sí | Venv propio con versiones fijadas | Arrastrar un clip sobre `Editar automatico.bat` → borrador corregido + informe → confirmar → `final/` |
| 2 | App: flujo automático (soltar → procesar → revisar → exportar) | Sí | Electron, React, Vite | El flujo principal con pantallas, en ambos espacios |
| 3 | Editor para corregir (Asistido) | Sí | No | Transcripción editable, paneles de cortes, subtítulos, sonidos y arreglos |
| 4 | Más estilos y formatos con gráficos | No | Posible (HyperFrames local, rembg) | Gabriel B, C, D, G, H, I; clip de video largo; cabeza parlante con tarjetas |
| 5 | Estilo desde ejemplo | No | No (opción OCR con OK) | Borrador de estilo a partir de un video de referencia |
| 6 | "Calidad máxima" (IA de imagen) | No | Real-ESRGAN / RIFE ncnn-vulkan con OK | Botón opcional de escalado, interpolación y denoise fuerte |
| 7 | Sugerencias con IA local | No | llama.cpp + modelo GGUF con OK | Clips y ganchos sugeridos |
| 8 | Mac e instalador | No | Sí | Versión para la Mac M4 y otras PCs |

**MVP = Fases 0 a 3.** La primera pasada automática completa existe al final de la Fase 1.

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
| M8 | **whisper.cpp con Vulkan en la RX 6800 XT** (candidato principal de GPU para transcribir): velocidad, CPU libre, calidad de marcas y tiempos por palabra frente a M1-M2 | Binario oficial de whisper.cpp con Vulkan + modelo GGML `medium` |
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
4. Esquemas `bmedit.project/1` y `bmedit.style/1`; paquetes `base-barketing` y `gabriel-cache` (A, E, F) — este último guardado en `marcas/cache/estilo-video/` de la oficina.
5. Pasada automática `bmedit auto`: WAV 16 kHz → transcripción con `initial_prompt` de marcas → cortes → gancho (3 opciones) → subtítulos con resaltados → SFX por reglas → medición y corrección Nivel 1 → filtergraph único → loudnorm 2 pasadas → borrador → revisión (hoja de contactos, semáforo, antes/después en imágenes lado a lado, lista de decisiones).
6. Rendimiento (ADR-013, REQ-130 a 137): detección de hardware al arrancar (CPU, GPU, codificadores con prueba corta, filtros, backends); capa `device_router` por tarea con los 4 modos (Automático, Repartir CPU + GPU, Priorizar GPU, Solo CPU) y vuelta automática a CPU si falla la GPU; cola "videos a la vez" 1-3; `settings.json` local; registro de velocidades medidas por tarea (alimenta la columna "Medido en esta PC"). En Fase 1 el modo se elige en el menú del lanzador.
7. Lanzador `Editar automatico.bat`: arrastrar clip(s) → menú simple (espacio, cliente/marca, estilo, formato) → procesa → abre el informe (HTML local) y el borrador → pregunta "¿exportar a final? (s/n)".
8. `sounds.json` con el inventario de ADR-012.

Pruebas (pytest; clips sintéticos generados por ffmpeg dentro de la prueba): silencios, muletillas y tomas repetidas con casos conocidos; puntuación de gancho con frases de prueba; resaltados; reglas de SFX (Gabriel A → ninguno); cada corrección se activa solo con el problema inyectado (oscuro, dominante azul, ruido, zumbido de 60 Hz, temblor) y P7 en un clip limpio; paridad con los scripts originales; P1-P6; loudness -14 ± 0.5 LUFS y pico ≤ -1 dBTP; prueba con la red desactivada; cola de 3 videos (tiempo total vs uno por uno, solo se reporta lo medido).

**Criterios de aceptación:** 3 clips reales (uno de la agencia con `base-barketing`, un Caché formato A y uno E o F con `gabriel-cache`) salen por el lanzador sin tocar comandos; Job revisa los informes y exporta; tiempo total por clip medido y anotado.

---

## Fase 2: App con el flujo automático

**Antes:** boceto aprobado por Job (colores turquesa/ámbar ya aprobados); revisión de seguridad del plan por `security-guardian`; OK para Electron/React/Vite (versiones exactas).
**Requisitos:** REQ-001, 002, 010, 012, 060, 080 (vista previa del borrador), 083, 122, 130-137 (pantalla); RNF-01, 02, 05; pantallas 1, 2, 3, 4, 5, 10 y 13 de `vision.md`. Paquetes `limpieza-yt-edit` y `reel-guionizado`.

Tareas: Electron endurecido (ADR-008) + cliente JSON-RPC (ADR-007); pantallas Elegir espacio, Inicio/Soltar material, Biblioteca, Procesando, Revisión (con cortina antes/después y 3 ganchos), Exportar, Ajustes con la sección **Rendimiento** igual al boceto (4 modos, tabla de dispositivo por tarea que cambia con el modo, columna "Medido en esta PC", videos a la vez 1-3, hardware detectado); lanzador `Abrir Editor.bat`.

Pruebas: Playwright para Electron con `data-testid`: soltar clip → procesar → revisar → cambiar gancho → apagar un arreglo → exportar; cambiar de modo y comprobar la tabla y el dispositivo usado en el registro; forzar un fallo del codificador GPU y comprobar la vuelta a CPU; prueba sin red; P4 entre espacios.

**Aceptación:** Job hace el flujo completo en la app, en ambos espacios, sin internet.

---

## Fase 3: Editor para corregir (cierra el MVP)

**Requisitos:** REQ-034, 043 (solo Asistido), 050-052, 061, 080, 081, 121, 122; pantallas 6, 7, 8, 9, 11.

Tareas: reproductor con línea de tiempo virtual; transcripción editable; paneles de cortes, subtítulos/resaltados, sonidos (con estado de licencia) y arreglos por clip; "vista exacta"; deshacer/rehacer; autoguardado atómico; modo Asistido; pantalla Estilos (ver, duplicar, editar valores con validación).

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
