# ADR-002: Motor de edición — ffmpeg + lógica propia en Python, EDL no destructivo

- Estado: Aceptada · 2026-11-23

## Contexto
Los scripts actuales (`jumpcut.py`, `subtitulos_ass.py`, `texto_gancho.py`, `recortes_frascos.py`, `mezclar_sfx.py`, `_comun.py`) ya resuelven cortes, zoom, subtítulos ASS, gancho, superposiciones, SFX, loudness, rutas de Windows, UTF-8 y GPU (h264_amf / videotoolbox), probados con ffmpeg 9.0.2. Pero cada uno renderiza un mp4 intermedio (pérdida de calidad y tiempo al encadenar pasos) y no guardan un estado editable.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Paquete Python `bmedit`: modelo EDL (`project.json`) + un único filtergraph de ffmpeg al exportar** | Reutiliza lo probado; un solo render; el mismo motor sirve a la app y a los agentes por CLI | Hay que refactorizar los scripts a funciones y escribir el generador de filtergraph |
| B. Llamar a los scripts tal cual, en cadena | Cero refactor | Re-codifica 3-4 veces; sin estado editable; lento |
| C. MLT / melt (motor de Kdenlive/Shotcut) | Motor NLE completo | Dependencia grande (LGPL), curva alta, no reutiliza nuestros scripts |
| D. HyperFrames como renderizador principal | Gráficos HTML ricos | Chrome headless por cuadro (lento en video largo); el estilo de la casa es cortes y texto, no motion graphics |
| E. OpenTimelineIO como formato | Estándar de intercambio | Sobra para el MVP; se puede exportar a OTIO después |

## Decisión
**A.** Los scripts se copian y refactorizan dentro del repo de la app (`motor/`), registrando el origen en `motor/ORIGEN.md`. HyperFrames queda como herramienta opcional para crear gráficos estáticos (ADR-010).

## Consecuencias
- Prueba de paridad en Fase 1: con los mismos parámetros, el motor nuevo produce la misma lista de cortes y el mismo .ass que los scripts originales.
- Las mejoras futuras del estilo se hacen en `bmedit` y se anotan en `skills-propias/README.md`.
- Fase 0.A (2026-11-23): la cadena actual de 2 pasadas exporta 1 min en ~20-23 s; `loudnorm` de una pasada dejó -14.8 LUFS (fuera de -14 ± 0.5) → el motor usa loudnorm de **dos pasadas** (medir y luego aplicar). El filtergraph único (M6) queda por prototipar al inicio de la Fase 1.

## Nota: CapCut
Posibilidad futura: exportar a CapCut. Por verificar. No se trabaja ahora.
Mientras tanto, el "paquete de edición" (cortes, .srt, textos con tiempos) sirve para terminar en cualquier otro editor a mano. El camino aprobado es este motor propio, automático y offline.
