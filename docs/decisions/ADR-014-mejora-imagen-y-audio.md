# ADR-014: Corrección y mejora automática de imagen y audio

- Estado: Aceptada · 2026-11-23 · Pedido de Job: "la mejor calidad posible, automáticamente"

## Contexto
`ffmpeg -filters` en la PC de Job (ffmpeg 9.0.2, compilación gyan full; comprobado 2026-11-23) incluye: `signalstats`, `grayworld`, `greyedge`, `colorbalance`, `colorlevels`, `colorcorrect`, `colortemperature`, `exposure`, `eq`, `curves`, `lut3d`, `haldclut`, `hqdn3d`, `nlmeans`, `nlmeans_vulkan`, `atadenoise`, `bm3d`, `unsharp`, `cas`, `vidstabdetect`, `vidstabtransform`, `deshake`, `libplacebo`, `zscale`; audio: `afftdn`, `anlmdn`, `arnndn` (necesita archivo de modelo), `highpass`, `bandreject`, `equalizer`, `deesser`, `dialoguenhance`, `speechnorm`, `dynaudnorm`, `acompressor`, `agate`, `adeclick`, `loudnorm`, `ebur128`, `astats`. La ffmpeg de la oficina (de `imageio-ffmpeg`) puede tener otra lista: el motor comprueba los filtros al arrancar y apaga lo que falte.

## Principios
1. **Corregir solo lo que se mide como problema.** Cada corrección tiene una medición que la dispara y un umbral en el estilo. Si no hay problema, no se toca.
2. **Nunca sobreprocesar.** Intensidades suaves por defecto y topes en el estilo; el estilo Gabriel pide color natural sin LUT fuerte.
3. **Antes/después en la Revisión** (cortina deslizable sobre el mismo cuadro) y **cada corrección se puede apagar por clip**.
4. Se guarda la medición y el ajuste en `project.json` (motivo, como las demás decisiones automáticas).

## Nivel 1: automático, CPU/ffmpeg ya instalado (entra con el MVP automático)

| Problema medido | Medición | Corrección | Notas |
|---|---|---|---|
| Subexpuesto / sobreexpuesto / poco contraste | `signalstats` (YAVG, YMIN, YMAX, percentiles) por clip | `exposure` / `eq` / `colorlevels` con límites | Suave; por clip, no por cuadro (evita parpadeo) |
| Dominante de color | `signalstats` (UAVG/VAVG) frente a neutro | `grayworld` o `greyedge`, o `colorbalance` con intensidad limitada | Riesgo con escenas de un solo color (p. ej. pared amarilla): tope de corrección y apagable |
| Look de marca | — (lo pide el estilo) | `lut3d` con `.cube` del paquete de estilo | Ningún LUT por defecto; Gabriel: sin LUT |
| Ruido de imagen | Estimación de ruido en zonas planas (varianza temporal, `signalstats`) | `hqdn3d` (ligero) o `nlmeans` (fuerte, lento); `nlmeans_vulkan` como opción GPU a medir | Solo si supera el umbral |
| Falta de nitidez | — | `cas` o `unsharp` suave, después del denoise | Tope bajo; nunca sobre material ya nítido |
| Movimiento de cámara en mano | `vidstabdetect` (amplitud de movimiento) | `vidstabtransform` (dos pasadas) o `deshake` | Recorta bordes: solo si el movimiento supera el umbral y el estilo no lo prohíbe ("el movimiento de la mano se deja" en Gabriel → apagado en ese estilo) |
| Ruido de fondo en la voz | `astats` (piso de ruido), tramos sin voz | `afftdn` | `arnndn` necesita un modelo descargado → OK de Job + aduana |
| Zumbido eléctrico 50/60 Hz | `aspectralstats` / pico estrecho | `bandreject` en 60 Hz y armónicos (Venezuela usa 60 Hz) | Solo si se detecta |
| Ruido grave (golpes, aire acondicionado) | Energía < 80 Hz | `highpass` suave | |
| Volumen distinto entre tomas | Loudness por tramo (`ebur128`) | Ganancia por tramo antes del loudnorm final | Mantiene una voz pareja tras los cortes |
| Eses fuertes | Energía 5-8 kHz | `deesser` | Suave |
| Volumen final | — | `loudnorm` **de dos pasadas** al objetivo del estilo (Fase 0.A: una pasada dejó -14.8 LUFS) | Siempre |

## Nivel 2: "Calidad máxima" (opcional, IA local, AMD vía Vulkan; después del MVP)
| Función | Herramienta candidata | Estado |
|---|---|---|
| Escalado (p. ej. 720x1280 → 1080x1920) | Real-ESRGAN ncnn-vulkan (binario oficial) | Descarga con OK de Job + aduana; velocidad y calidad **NO DISPONIBLES** |
| Interpolación de cuadros | RIFE ncnn-vulkan | Igual; el estilo de la casa es 30 fps: solo para cámara lenta o material a menos fps |
| Denoise fuerte en poca luz | Modelo de denoise por IA (a elegir tras medir) o `nlmeans_vulkan` intenso | Igual |

Botón "Calidad máxima" apagado por defecto; avisa del tiempo estimado (medido en esa máquina) antes de empezar. En Mac, equivalentes con Metal/MoltenVK por verificar.

## Alternativas descartadas
Correcciones siempre activas (sobreprocesa material bueno); corrección por cuadro (parpadeo); IA de mejora en el MVP (descargas y tiempos desconocidos).

## Medición
Fase 0 (continuación): costo de tiempo de cada filtro del Nivel 1 sobre 60 s de 1080x1920 (con y sin `nlmeans`/`vidstab`). Spike de Nivel 2 (con OK): segundos por minuto de Real-ESRGAN y RIFE en la RX 6800 XT. Todo NO DISPONIBLE hasta medir.
