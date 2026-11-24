# ADR-005: Vista previa — proxy + línea de tiempo virtual + capa de textos DOM

- Estado: Aceptada, a validar en Fase 0 · 2026-11-23

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Proxy 540p H.264 con GOP corto en `<video>`; saltar tramos cortados con `requestVideoFrameCallback`; subtítulos y textos como capa DOM** | Interacción inmediata; sin render por cada cambio | Posible micro-pausa en cada salto; textos DOM aproximan al ASS, no son idénticos |
| B. Re-render de borrador con ffmpeg en cada cambio | Exacto | Segundos o minutos por cambio; mata la edición por texto |
| C. Decodificar con ffmpeg y pintar cuadros en canvas | Control total | Complejo; mucho CPU; reinventar un reproductor |
| D. Reproductor nativo embebido (mpv) | Muy robusto | Integración nativa distinta por plataforma; otra dependencia |

## Decisión
**A**, más el botón "vista exacta" que renderiza hasta 5 s alrededor del cursor con el motor real. La Revisión siempre trabaja sobre el render real.

## Medición en Fase 0
Cuadros perdidos o duplicados en 20 saltos de corte; tiempo para generar el proxy de un clip de 2 min. Si los saltos fallan de forma visible, plan B: generar en segundo plano un proxy ya concatenado (sin tramos cortados) tras cada lote de cambios.
