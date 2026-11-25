# Fase 2: mediciones de 2.4 (Revisión), 2.5 (Exportar) y 2.6 (Rendimiento) (2026-11-25)

Medido por `app-developer` (Claude) en la PC de la oficina: AMD Ryzen 7 5800X (16 hilos), 64 GB, AMD Radeon RX 6800 XT. Material **sintético** (`testsrc2` + tono). Ninguna cifra viene de material real de clientes. Cada número sale de un comando que se puede repetir (abajo).

## 2.4 Vista previa de cortes (ADR-005 opción A)

Prueba de humo pedida en `docs/plan/fases.md`: transcripción de 1 500 palabras, video de 10 min. E2E `app/tests/e2e/preview-performance.spec.ts`. Proyecto sintético de 600 s (304x540, 30 fps, GOP 15) con 1 500 palabras y 500 tramos conservados. El reproductor del proxy recorre 20 saltos de corte con `requestVideoFrameCallback`.

| Medida | Corrida 1 | Corrida 2 | Corridas 3-5 (`--repeat-each 3`) |
|---|---|---|---|
| Saltos de corte | 20 | 20 | 20 · 20 · 20 |
| Peor tiempo de aterrizaje de un salto | 6,2 ms | 6,4 ms | 5,9 · 5,6 · 6,5 ms |
| Cuadros decodificados / perdidos (`getVideoPlaybackQuality`) | 677 / 2 | 688 / 2 | 681 / 2 · 687 / 2 · 688 / 6 |
| Tareas largas del hilo de la interfaz (> 50 ms, `PerformanceObserver longtask`) | 0 | 0 | 0 · 0 · 0 |
| Tiempo de reproducción para los 20 saltos | 15,3 s | 15,3 s | 15,4 · 15,3 · 15,3 s |

Lectura: sin bloqueo de la UI ni saltos visibles con 500 tramos. Se perdieron de 2 a 6 cuadros de ~680 (0,3 % a 0,9 %) en cinco corridas. **No hace falta el plan B** (react-timeline-editor o proxy ya concatenado). Pendiente con material real: un clip de cámara (GOP y bitrate reales), con el proxy que genera el motor.

Proxy de vista previa (`motor/bmedit/proxy.py`, 540 en el lado corto, libx264 veryfast CRF 28, GOP 15, sin B-frames). Fuente sintética de 10 min, 1080x1920, 30 fps:

| Medida | Valor |
|---|---|
| Tiempo de generación (CPU) | 24,4 s (2,4 s por minuto de video) |
| Resultado | 540x960, 31,4 MB |
| Segunda petición | reutiliza el archivo (0 s) |

Coincide con M5 de la Fase 0 (`RESULTADOS-fase0.md`, ~2,5 s por minuto).

## 2.5 Exportar con perfil, resolución y fps

`export.export_project` sobre un borrador sintético de 60 s, 1080x1920, 30 fps. Se usa libx264 veryfast: CRF 17 en "final" y 26 en "borrador".

| Opción | Tiempo | Tamaño |
|---|---|---|
| Sin opciones (copia del borrador, como en 2.3) | 0,08 s | 111,8 MB (el sintético es `ultrafast`) |
| Final, resolución de la fuente, 30 fps | 6,1 s | 69,3 MB |
| Final, 720p, 30 fps | 3,9 s | 24,8 MB |
| Borrador, 720p, 24 fps | 3,3 s | 6,7 MB |

La pantalla Exportar siempre envía perfil, resolución y fps, así que la exportación desde la app vuelve a codificar. Un minuto en "final" cuesta unos 6 s en esta CPU. El E2E `flow.spec.ts` comprueba el archivo final con ffprobe: 720x1280 a 24/1 fps.

## 2.6 Rendimiento

- La columna "Medido en esta PC" sale de `perf.table`, es decir, de la mediana del registro local de velocidades del motor (`perf.speed_summary`). Una tarea sin registros muestra "⚠ falta medir". La interfaz no escribe cifras propias.
- Calidad máxima: apagada por defecto (`perf.DEFAULT_SETTINGS`, prueba `test_perf`). Las estimaciones vienen de `enhance_ai.estimate` (spike G en esta misma RX 6800 XT): por minuto de video a 30 fps, unos 4 min para escalar, 2 min para interpolar y 10 min para las dos.

## Cómo repetir

- Vista previa: desde `app/`, `npm test`. Buscar la línea `BMEDIT_PREVIEW_MEASUREMENT` en la salida de Playwright.
- Proxy y exportación: script de medición de esta sesión (no versionado). Hace `proxy.ensure_proxy` sobre una fuente `testsrc2` de 600 s a 1080x1920 y llama `export.export_project` con cada perfil sobre un borrador de 60 s en un espacio temporal. Para repetirlo, generar los dos clips con ffmpeg y llamar esas dos funciones con el Python del venv (`-I`).

## No verificado

- Material real de cámara o celular: GOP largos, VFR, HEVC de iPhone. Puede cambiar el tiempo del proxy y la precisión de los saltos.
- Un video de 10 min real de punta a punta en la app (transcripción incluida).
- Calidad máxima integrada en una pasada real (la ruta `_enhance_draft` está probada con un simulado).
