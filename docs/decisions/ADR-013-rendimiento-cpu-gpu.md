# ADR-013: Rendimiento — perfil "Automático" (CPU + GPU en paralelo) y "Solo CPU"

- Estado: Aceptada · 2026-11-23 · Pedido de Job: "¿combinar CPU y GPU sería más rápido?"

## Contexto (medido en Fase 0.A, `spike/RESULTADOS-fase0.md`)
- Transcripción `medium` en CPU: 0.72-0.85x tiempo real.
- Exportar 1 min (corte + subtítulos, 2 pasadas): CPU ~21-23 s; con `h264_amf` ~20 s. La ganancia del codificador GPU es pequeña porque el cuello está en decodificar, filtrar y dibujar subtítulos (libass) en CPU; AMF sí baja la RAM (1.1-1.3 GB → 0.26-0.5 GB) y libera CPU.
- Proxy 540p: ~2.5 s por minuto en CPU. Detección de silencios: < 0.5 s.

Conclusión: hoy casi todo el trabajo cae en la CPU. La forma realista de "sumar" la GPU es darle tareas enteras (transcribir, codificar) y que la CPU haga lo demás **en paralelo**, sobre todo con varios videos en cola. Cuánto se gana: **NO DISPONIBLE, medir**.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Perfil "Automático" (por defecto) + "Solo CPU" (respaldo)** | Usa lo que haya; no rompe si la GPU falla; se puede medir y ajustar | Cola y paralelismo agregan complejidad |
| B. Siempre CPU | Simple, ya medido | Desaprovecha la tarjeta |
| C. Todo en GPU (decodificar, filtrar, codificar) | Máximo uso de la tarjeta | libass y los filtros de zoom/recorte siguen en CPU; filtros por GPU (d3d11/vulkan) complican el motor y cambian por plataforma |

## Decisión: A

Actualización (pedido de Job, ya en el boceto, pantalla 13 "Rendimiento"): el reparto es **seleccionable** con 4 modos.

| Modo | Qué hace |
|---|---|
| **Automático** (por defecto) | Usa la GPU donde rinde más y reparte el resto |
| **Repartir CPU + GPU** | Tubería en paralelo: la GPU transcribe mientras la CPU prepara y exporta |
| **Priorizar GPU** | Todo lo posible a la tarjeta; deja la PC libre para otra cosa |
| **Solo CPU** | Sin tarjeta: PCs sin GPU compatible o si algo falla (faster-whisper CPU + `libx264`) |

Dispositivo por tarea (idéntico al boceto; detalle y condiciones en REQ-131): Transcribir GPU/GPU/GPU/CPU · Silencios y cortes CPU en todos · Proxy CPU/CPU/GPU/CPU · Luz, color y ruido CPU/CPU/GPU/CPU · Exportar GPU/CPU+GPU/GPU/CPU · Calidad máxima GPU/GPU/GPU/CPU (en el orden Automático / Repartir / Priorizar GPU / Solo CPU).

- **Detección al arrancar:** CPU, GPU, codificadores (`ffmpeg -encoders` + prueba corta real), filtros, backends de transcripción instalados.
- **Enrutamiento por tarea (`device_router`):** cada tarea pide su dispositivo al modo; si el camino GPU no existe aún (p. ej. whisper.cpp no aprobado) se usa CPU y la tabla lo dice; si falla en ejecución, se repite en CPU y se anota.
- **Cola "videos a la vez" (1-3):** con 2 o más, mientras uno se transcribe otro se exporta; límite por recurso (1 transcripción en GPU, 1 exportación, 1-2 tareas CPU ligeras). Beneficio real NO DISPONIBLE hasta medir la cola en Fase 1.
- **Ajustes guardados** en el perfil local del usuario.

**Mac:** camino propio: `h264_videotoolbox` para codificar; transcripción en CPU (faster-whisper) o whisper.cpp con Metal si se mide y aprueba. Sin Vulkan.

**Opción menor:** decodificación por hardware (`-hwaccel d3d11va` en Windows, `videotoolbox` en Mac) + codificación AMF. Se mide en Fase 0 continuación; se activa solo si acelera sin errores en el material real (los filtros CPU obligan a copiar cuadros de la GPU a memoria, lo que puede anular la ganancia).

**Mejora independiente de la GPU:** un solo filtergraph (corte + zoom + subtítulos + loudness) en vez de 2 pasadas (ADR-002, M6) evita decodificar y codificar dos veces. Ganancia: **NO DISPONIBLE, medir**.

## Consecuencias
- `system.info` reporta el perfil activo y lo que se detectó; la pantalla Ajustes lo muestra con las velocidades medidas en esa máquina.
- No se anuncia ninguna mejora de velocidad sin medición en la máquina del usuario.
- La medición de la cola paralela (2-3 videos seguidos, tiempo total vs uno por uno) entra en la Fase 1.
