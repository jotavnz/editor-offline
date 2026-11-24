# ADR-011: Estilo desde ejemplo — análisis offline de un video de referencia

- Estado: Aceptada · 2026-11-23 · Fase 5 (después del MVP automático)

## Contexto
Job quiere dar un video de referencia y que el programa edite "así". La agencia ya tiene el método manual: `.claude/skills/yt-edit/references/reference-edit-teardown.md` (hoja de contactos, anatomía por dimensión, "movimientos firma" + tabla de beats, adaptar sin copiar contenido). El estilo Gabriel se midió así, con sus límites anotados (rangos de ritmo, zoom digital no separable del movimiento, música detectada por señal).

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Analizador local con ffmpeg (filtros ya instalados: `scdet`, `silencedetect`, `ebur128`, `astats`, `aspectralstats`, `signalstats`) + numpy + Whisper; produce `01-analisis-referencia.md` y un borrador `style.json` con confianza por valor** | Offline, sin instalar nada nuevo para lo básico; reutiliza el método del teardown | Lo visual (texto en pantalla, zoom) queda con confianza media o baja |
| B. Igual que A + OpenCV/OCR (Tesseract) para leer texto en pantalla | Más dimensiones medibles | Instalaciones nuevas (OK + aduana); OCR de subtítulos estilizados es poco fiable |
| C. Modelo de visión multimodal local | "Entiende" el video | Pesado, calidad desconocida, descarga grande |
| D. Análisis en la nube | Mejor calidad | Viola offline |

## Decisión: A; B solo si la Fase 5 muestra que hace falta (con OK y aduana)

## Qué se puede medir offline y qué no

| Dimensión | Método | Confianza esperada |
|---|---|---|
| Duración, resolución, fps | ffprobe | Alta |
| Puntos de corte, largo de planos, cortes por segundo, curva de ritmo | `scdet` (cambio de escena) + umbral | Media-alta en cortes secos; baja en planos con mucho movimiento |
| Corte seco vs transición | Perfil de la puntuación de escena (salto vs rampa) | Media |
| Silencios, densidad de habla | `silencedetect` + Whisper | Alta |
| Loudness y pico | `ebur128` | Alta |
| Tiempos de golpes de sonido (SFX) | Detección de inicios (onsets) por energía/flujo espectral con numpy sobre el audio | Media sin música; **baja** con música o voz encima (no se separa SFX de golpes musicales) |
| Pulso musical (BPM) | Autocorrelación de onsets | Media (así se midieron 99 y 129 BPM en Gabriel) |
| ¿Hay música? | Energía fuera de la voz + Whisper sin habla | Baja-media |
| Posición vertical y tamaño de subtítulos/textos | Bandas de alto contraste que aparecen y desaparecen entre cuadros (diferencia de cuadros + umbral de brillo) | Media-baja |
| Duración del gancho (primer texto) | Persistencia de la primera banda de texto + primer corte | Media-baja |
| Color del texto | Muestreo de píxeles en la banda detectada | Media |
| Palabras por tarjeta de subtítulo | Comparar cambios de banda con tiempos de palabras de Whisper | Baja-media |
| Punch-in / zoom digital | Cambio de escala de la cara entre planos | **Baja** (ya documentado como no separable del movimiento real) |
| Tipografía exacta | — | **No medible** (se elige la más parecida a mano) |
| Texto exacto en pantalla | Solo con OCR (opción B) | No medible en A |
| Gráficos, sonidos y música originales | — | **No medible y no se copian** |
| Intención o chiste | — | No medible: lo escribe una persona (teardown, sección aparte) |

## Reglas
- Se copia la gramática de edición, nunca el guion, el material, la música ni los sonidos de la referencia.
- La referencia vive en `referencias/` (fuera de git y de cualquier paquete).
- Cada valor del borrador lleva su confianza; lo "no medible" queda vacío para que la persona lo complete.
- El borrador no se usa hasta que la persona lo revisa y guarda (REQ-093).
- Primer uso previsto: medir los finales aprobados de Caché para crear `cache-ediciones-agencia`.

## Medición de esta función (antes de darla por buena)
Analizar los 11 videos de referencia de Gabriel y comparar con `formatos.md` (ritmos, alturas, BPM). Error aceptado por dimensión: se fija al empezar la fase; resultado NO DISPONIBLE hasta medir.
