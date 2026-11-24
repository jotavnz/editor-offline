# Requisitos: Editor de Video Offline

Versión 0.2 · 2026-11-23 · Autor: app-architect · Estado: propuesto (Job delegó las decisiones; ver `decisions/`)
Cambios v0.2 (comentarios de Job sobre el boceto): Automático como modo principal; varios paquetes de estilo; sonidos con licencia; estilo desde ejemplo; sin internet primero e internet solo opcional; CapCut solo como nota futura; corrección automática de imagen y audio (Nivel 1) y "Calidad máxima" opcional (Nivel 2); rendimiento CPU + GPU con ajuste "Automático"/"Solo CPU"; datos de la Fase 0.A.
Identificadores de código en inglés; documento en español. Prioridad: **M** = MVP (Fases 0-3), **L** = después del MVP.

## 1. Problema

La agencia ya sabe editar video corto con su estilo (scripts del estilo Gabriel, `yt-edit`, `yt-shorts`, `ig-reel`, `talking-head-recut`), pero ese conocimiento solo se usa con comandos y con Claude en línea. La conexión de Job en Venezuela falla con frecuencia. El conocimiento está repartido entre dos oficinas (agencia y FCB Group) que no deben mezclar datos.

## 2. Objetivos

- O1. **Edición automática de punta a punta sin internet**: material en, video revisado en `final/`.
- O2. Varios estilos repetibles (paquetes de estilo), separados por oficina.
- O3. Revisión humana obligatoria antes de exportar; corrección fácil (modo Asistido y Editor).
- O4. Crear estilos nuevos a partir de un video de referencia (después del MVP).
- O5. Reutilizar lo que ya existe (ffmpeg, faster-whisper `medium` en caché, scripts, fuentes Inter, 19 SFX, cama musical CC0).

## 3. No objetivos

Editor multipista general; transiciones y efectos fuera de lo que pida un estilo; grabación; publicación; colaboración en línea; generación de video o voz con IA; cuentas de usuario; app de teléfono; automatizar o generar proyectos de CapCut (solo nota futura, ver ADR-002).

## 4. Usuarios

| Usuario | Perfil | Necesidad |
|---|---|---|
| Job | Líder de marketing, no programador; Windows 11 y Mac M4 16 GB | Soltar el material y recibir un video con estilo, sin internet ni comandos |
| Editor del equipo (p. ej. Víctor) | Conoce el estilo Gabriel | Afinar estilos y corregir borradores |
| Agentes de Claude (`video-strategist`) | Usan scripts por línea de comandos | El mismo motor por CLI |
| Oficina FCB | Equipo de Caché/Zimaxx | El mismo programa con sus estilos |

## 5. Historias de usuario

- HU-01. Como Job, quiero soltar un clip, pulsar un botón y recibir un borrador completo (cortes, gancho, subtítulos con resaltados, sonidos, volumen) en el estilo de la marca.
- HU-02. Como Job, quiero revisar el borrador en una sola pantalla y exportar con un clic si está bien.
- HU-03. Como Job, quiero elegir entre 3 ganchos propuestos sin volver a editar.
- HU-04. Como editor, quiero corregir cortes borrando o recuperando texto de la transcripción.
- HU-05. Como Job, quiero que nada de Caché aparezca cuando trabajo para la agencia, y al revés.
- HU-06. Como Job, quiero elegir entre varios estilos y saber de dónde viene cada uno.
- HU-07. Como Job, quiero saber qué sonidos tienen licencia comprobada antes de usarlos.
- HU-08 (L). Como Job, quiero dar un video de referencia y obtener un borrador de estilo para editar "así".
- HU-09. Como agente `video-strategist`, quiero llamar al motor por CLI con el mismo `project.json`.
- HU-10. Como Job, quiero exportar un paquete (cortes, .srt, textos) para terminar en otro editor.

## 6. Requisitos funcionales

### 6.1 Espacios de trabajo y proyectos
- **REQ-001 (M)** Registrar espacios de trabajo con carpeta raíz, tipo (`agency`/`office`) y color (turquesa agencia, ámbar oficina, aprobados por Job). Se configuran dos: Barketing (`Agenc.IA - v1`) y Oficina FCB (`Oficina - IA - Cache Zimaxx/agenc-ia-main`).
- **REQ-002 (M)** Con un espacio abierto, solo se listan clientes/marcas, proyectos y estilos de ese espacio; el color del espacio está siempre visible.
- **REQ-003 (M)** Crear `<raíz>/clientes/<cliente>/videos/<AAMMDD>-<slug>/` (agencia) o `<raíz>/marcas/<marca>/videos/<AAMMDD>-<slug>/` (oficina) con `raw/`, `work/`, `final/`, `thumbnails/` y `project.json`; fecha del reloj del sistema.
- **REQ-004 (M)** Copiar los clips a `raw/` (nunca moverlos ni modificarlos) y registrar duración, resolución, fps y audio.
- **REQ-005 (M)** Al exportar una versión nueva, mover la anterior a `final/_anteriores/`; nunca sobrescribir.
- **REQ-006 (M)** Estados del proyecto: `new`, `processing`, `draft`, `reviewed`, `exported`.
- **REQ-007 (M)** Si el espacio tiene un archivo de estado de ediciones (p. ej. `marcas/cache/videos/ESTADO-EDICIONES.md`), el programa no reprocesa proyectos existentes por su cuenta; solo trabaja en proyectos que crea o que la persona abre.

### 6.2 Pasada automática (modo principal)
- **REQ-010 (M)** El modo por defecto al crear un video es **Automático**. Asistido es una opción visible pero secundaria.
- **REQ-011 (M)** La pasada automática ejecuta, sin intervención: probe → proxy → extraer audio WAV 16 kHz → transcripción con tiempos por palabra → propuestas de corte → aceptación según reglas del estilo → elección de gancho → subtítulos con resaltados → sonidos según reglas → zoom según formato → medición y corrección de imagen y audio (Nivel 1, REQ-120) → loudness de dos pasadas → render de borrador → revisión automática.
- **REQ-012 (M)** Al terminar, el proyecto queda en `draft` y se abre la pantalla Revisión. Exportar a `final/` requiere una aprobación explícita de la persona (REQ-060).
- **REQ-013 (M)** Antes de tener interfaz (Fase 1), la pasada automática debe poder lanzarse arrastrando un clip sobre un lanzador (`Editar automatico.bat`) con un menú simple de cliente/marca y estilo, y terminar mostrando el informe de revisión y pidiendo confirmación para exportar.
- **REQ-014 (M)** Cada decisión automática se guarda con su motivo (p. ej. `silence 0.82s`, `filler "este"`, `retake`, `hook score 74`, `sfx rule overlay_in`) para que la persona entienda y deshaga.

### 6.3 Transcripción
- **REQ-020 (M)** Transcripción local con tiempos por palabra y el idioma del estilo (por defecto `es`), sin conexión. El audio se extrae antes a WAV 16 kHz (en la Mac, faster-whisper falló al abrir video directo por PyAV; anotado en la oficina).
- **REQ-021 (M)** Perfil "preciso" (`medium`, ya en caché). Se pasa al modelo una indicación inicial (`initial_prompt`) con las marcas del estilo, porque `small` confundió "Caché Match" con "Cachemacho" en pruebas de la oficina. Perfil "rápido" solo si se mide y aprueba (ADR-003).
- **REQ-022 (M)** Resaltar para corrección las palabras parecidas a las marcas del estilo que no coinciden.
- **REQ-023 (M)** Corregir una palabra no cambia sus tiempos.

### 6.4 Cortes
- **REQ-030 (M)** Silencios con los parámetros del estilo (por defecto los de `jumpcut.py`: -32 dB, 0.28 s, colchón 0.06 s, tramo mínimo 0.4 s).
- **REQ-031 (M)** Muletillas de una lista del estilo (lista venezolana inicial, a afinar con videos reales).
- **REQ-032 (M)** Tomas repetidas: si una frase se reinicia, se conserva la **última** toma completa (lógica de `deadair.py`, comparando contra la última frase hablada).
- **REQ-033 (M)** Ningún corte parte una palabra.
- **REQ-034 (M)** Borrar o restaurar palabras en la transcripción crea o quita el corte equivalente.

### 6.5 Gancho
- **REQ-040 (M)** El sistema puntúa las frases de la transcripción con reglas (longitud decible en menos de 3 s, marcador concreto, algo en juego, lo importante al principio; lógica de `hookscore.py`, que hoy está calibrado en inglés y debe adaptarse al español) y propone las 3 mejores.
- **REQ-041 (M)** En Automático se usa la mejor como texto de gancho en pantalla durante los primeros ~2 s (duración del estilo), con la posición del estilo; las otras 2 quedan como alternativas de un clic.
- **REQ-042 (M)** El gancho en pantalla nunca agrega promesas, precios ni fechas que no estén dichos en el video.
- **REQ-043 (L)** "Arranque en frío": mover la mejor frase al inicio del video. Solo en Asistido y con confirmación (cambia el orden del contenido).

### 6.6 Subtítulos y resaltados
- **REQ-050 (M)** Subtítulos palabra por palabra con los parámetros del estilo (fuente, tamaño, altura, minúsculas, `keep_case`, sombra, máximo de palabras por tarjeta).
- **REQ-051 (M)** Resaltado de palabras clave con el color/peso del estilo; reglas: términos de `keep_case`/marcas, números, palabras de la lista `keywords` del estilo, y como máximo N resaltados por frase (del estilo). Un estilo puede apagar los resaltados (Gabriel A no los usa).
- **REQ-052 (M)** Zona segura configurable por estilo; por defecto la de Meta 9:16 anotada en la oficina (14 % arriba, 35 % abajo, 6 % lados). Si un estilo medido la contradice (Gabriel A pone subtítulos al 70-75 % de la altura), la Revisión avisa y el estilo decide.

### 6.7 Sonidos y música
- **REQ-060 (M)** Revisión obligatoria antes de exportar (pantalla o informe en Fase 1).
- **REQ-061 (M)** Colocar SFX por reglas del estilo: en entrada de superposición, en revelación (formato H), en corte con punch-in, o en ninguno. Por defecto, los estilos hablados de Gabriel no llevan SFX.
- **REQ-062 (M)** Biblioteca de sonidos con manifiesto (`sounds.json`): archivo, origen, licencia, URL de origen, SHA-256, estado (`verified`, `declared`, `unknown`). Solo `verified` y `declared` se pueden incluir en un paquete; `unknown` se muestra en amarillo/rojo y no se empaqueta (ADR-012).
- **REQ-063 (M)** Música solo si el estilo la pide y desde la carpeta del proyecto o del paquete del estilo, con licencia registrada; nivel de partida del estilo (p. ej. -20 dB) a ajustar de oído.
- **REQ-064 (M)** Normalización final al objetivo del estilo (por defecto -14 LUFS, pico real -1.0 dBTP).

### 6.8 Estilos
- **REQ-070 (M)** Paquetes de estilo versionados (`style.json` + assets) validados por esquema; un estilo inválido no se carga.
- **REQ-071 (M)** Paquetes del MVP: `base-barketing`, `limpieza-yt-edit`, `reel-guionizado` (agencia) y `gabriel-cache` formatos A, E, F (oficina). Lista completa en ADR-006.
- **REQ-072 (L)** Formatos de Gabriel B, C, D, G, H, I; `clip-video-largo`; `cabeza-parlante-tarjetas` (requiere HyperFrames local); `cache-ediciones-agencia`.

### 6.9 Edición, vista previa y exportación
- **REQ-080 (M)** Proxy de baja resolución y reproducción saltando tramos cortados; textos como capa sobre la vista previa; "vista exacta" de hasta 5 s con el motor real.
- **REQ-081 (M)** Deshacer/rehacer al menos 50 pasos; autoguardado atómico cada ≤ 10 s tras un cambio.
- **REQ-082 (M)** Revisión: hoja de contactos (1 cuadro cada 2-3 s); silencios > 0.25 s en tramos hablados; loudness y pico real; textos dentro de la zona segura del estilo; duración; lista de decisiones automáticas.
- **REQ-083 (M)** Exportar H.264 + AAC 48 kHz, 30 fps por defecto, resolución de origen (720x1280 o 1080x1920 según el material); GPU opcional (`h264_amf`, `h264_videotoolbox`), respaldo `libx264`.
- **REQ-084 (M)** Paquete de edición: lista de cortes (JSON y texto), `.srt` y `.ass`, tabla de textos y sonidos con tiempos.
- **REQ-085 (M)** CLI `bmedit` con los mismos comandos: `new`, `import`, `auto`, `transcribe`, `propose`, `apply-style`, `render`, `review`, `export`, `export-package`.

### 6.10 Estilo desde ejemplo (después del MVP)
- **REQ-090 (L)** Analizar un video de referencia **sin internet** y producir: `01-analisis-referencia.md` (estructura de `yt-edit/references/reference-edit-teardown.md`) y un borrador `style.json` con nivel de confianza por valor.
- **REQ-091 (L)** Mediciones: duración, resolución, fps; puntos de corte y largo de planos; cortes por segundo y curva de ritmo; silencios y loudness; presencia de habla; tiempos de golpes de sonido por detección de inicios (onsets); pulso musical aproximado; posición vertical y tamaño aproximado de bloques de texto; duración del primer texto (gancho); color dominante del texto. Lo que no se pueda medir se marca "no medible" (ver ADR-011).
- **REQ-092 (L)** La referencia se guarda en `referencias/` del proyecto o del estilo, nunca dentro de un paquete distribuible. Se copia la gramática de edición, no el guion, la música ni los sonidos de la referencia.
- **REQ-093 (L)** El borrador de estilo requiere revisión de la persona antes de quedar disponible.

### 6.11 Extras en línea (opcionales, futuros)
- **REQ-100 (L)** Cualquier función que use internet es opcional, está apagada por defecto, se activa por acción explícita, vive en un módulo separado y ningún flujo la necesita. En el MVP no existe ninguna.

### 6.12 IA local de sugerencias (después del MVP)
- **REQ-110 (L)** Sugerir clips de 20-55 s en videos largos y ganchos con un modelo local, citando tiempos reales de la transcripción; nunca se aplican sin acción de la persona (ADR-004).

### 6.13 Corrección y mejora de imagen y audio (ADR-014)
- **REQ-120 (M)** Nivel 1 automático en la pasada automática: medir cada clip (`signalstats`, `astats`, `ebur128`, detección de movimiento) y aplicar solo las correcciones cuyo problema supere el umbral del estilo: exposición/contraste, balance de blancos (`grayworld`/`greyedge`), LUT del estilo (`lut3d`, solo si el estilo trae uno), denoise (`hqdn3d`/`nlmeans`), nitidez suave (`cas`/`unsharp`), estabilización (`vidstab`/`deshake`, apagada si el estilo la prohíbe); audio: `afftdn`, quitar zumbido de 60 Hz y armónicos, `highpass` suave, igualar volumen entre tomas, `deesser`, `loudnorm` de dos pasadas.
- **REQ-121 (M)** Cada corrección guarda medición, umbral, ajuste y motivo; se puede apagar por clip; las intensidades tienen tope en el estilo.
- **REQ-122 (M)** La Revisión muestra antes/después (cortina sobre el mismo cuadro) de imagen y permite escuchar antes/después del audio.
- **REQ-123 (M)** El motor comprueba al arrancar qué filtros tiene la ffmpeg disponible y desactiva (con aviso) las correcciones cuyo filtro falte.
- **REQ-124 (L)** Nivel 2 "Calidad máxima" (dispositivo según REQ-131) (botón opcional, apagado por defecto): escalado con Real-ESRGAN ncnn-vulkan, interpolación con RIFE ncnn-vulkan, denoise fuerte en poca luz; muestra el tiempo estimado medido en esa máquina antes de empezar. Requiere descargas con OK de Job + aduana.

### 6.14 Rendimiento (ADR-013)
Coincide con la pantalla 13 del boceto (`mockup/index.html`, sección "Rendimiento").
- **REQ-130 (M)** Ajustes → "Rendimiento" con 4 modos seleccionables:
  - **Automático** (por defecto): usa la GPU donde rinde más y reparte el resto.
  - **Repartir CPU + GPU**: tubería en paralelo; la GPU transcribe mientras la CPU prepara y exporta.
  - **Priorizar GPU**: pasa a la tarjeta todo lo posible para dejar la PC libre.
  - **Solo CPU**: sin tarjeta; para PCs sin GPU compatible o si algo falla.
- **REQ-131 (M)** Tabla de dispositivo por tarea, que cambia con el modo y muestra "Medido en esta PC" (o "falta medir"):

  | Tarea | Automático | Repartir CPU + GPU | Priorizar GPU | Solo CPU |
  |---|---|---|---|---|
  | Transcribir (Whisper) | GPU | GPU | GPU | CPU |
  | Detectar silencios y cortes | CPU | CPU | CPU | CPU |
  | Vista previa liviana (proxy) | CPU | CPU | GPU | CPU |
  | Luz, color y ruido | CPU | CPU | GPU | CPU |
  | Exportar (codificar) | GPU | CPU+GPU | GPU | CPU |
  | Calidad máxima (IA) | GPU | GPU | GPU | CPU |

  "GPU" en una tarea significa "GPU si el camino existe en esta máquina": transcribir en GPU requiere whisper.cpp Vulkan aprobado (M8); proxy y luz/color en GPU requieren decodificación por hardware y filtros GPU (`nlmeans_vulkan`, `libplacebo`) medidos (M11, M12); "Calidad máxima" en CPU es posible pero lenta (velocidad NO DISPONIBLE). Mientras un camino GPU no exista o no esté aprobado, la tabla muestra la tarea en CPU con la nota "GPU no disponible aún".
- **REQ-132 (M)** "Videos procesándose a la vez": 1, 2 o 3 (cola de trabajos). Con 2 o más, mientras uno se transcribe otro se exporta. Límite por recurso dentro de la cola.
- **REQ-133 (M)** Capa de enrutamiento por dispositivo en el motor (`device_router`): cada tarea pide un dispositivo según el modo; si el camino GPU falla (error, filtro o codificador ausente, salida inválida), se repite automáticamente en CPU y se anota en el proyecto y en el registro.
- **REQ-134 (M)** Detección de hardware al arrancar: CPU (modelo, hilos), GPU (modelo), codificadores (`h264_amf`, `h264_videotoolbox`...) verificados con una prueba corta real, filtros disponibles, backends de transcripción instalados. Se muestra en el encabezado ("Detectado: Ryzen 7 5800X · Radeon RX 6800 XT").
- **REQ-135 (M)** El modo, los videos a la vez y las velocidades medidas se guardan localmente en el perfil del usuario (`%APPDATA%/bmedit/settings.json`; en Mac `~/Library/Application Support/bmedit/`), nunca en un repo.
- **REQ-136 (M)** En Mac, camino propio: `h264_videotoolbox`; transcripción en CPU o whisper.cpp Metal si se mide y aprueba; sin Vulkan.
- **REQ-137 (M)** Ninguna pantalla promete una velocidad que no se haya medido en esa máquina; la columna "Medido en esta PC" se llena con mediciones reales.

## 7. Requisitos no funcionales

- **RNF-01 Sin red.** Ninguna conexión de red en el MVP. Verificable con el adaptador desactivado y con una prueba que falla ante cualquier intento de conexión.
- **RNF-02** Sin telemetría ni autoactualización.
- **RNF-03** Modelos solo desde carpetas locales registradas, con SHA-256.
- **RNF-04 Rendimiento.** Objetivo: pasada automática de un clip hablado de 60 s en ≤ 3 min en la PC de Job. Medido en Fase 0.A por partes (voz sintética): transcripción 0.72-0.85x tiempo real, proxy ~2.5 s/min, exportación ~20-23 s/min (2 pasadas). Suma estimada para 60 s ≈ 1.3 min **sin** correcciones de imagen; pasada completa real con Nivel 1 de calidad: **NO DISPONIBLE, medir en Fase 1**.
- **RNF-05** Interfaz siempre fluida; tareas largas con progreso y cancelables.
- **RNF-06 Plataformas.** Windows 11 x64 primero; macOS arm64 (Mac de Job: Apple M4, 16 GB, según la oficina 2026-11-11). ffmpeg no se asume en el PATH (en la PC de la oficina no lo está; allí se usa el de `imageio-ffmpeg`): el motor recibe la ruta de ffmpeg por configuración.
- **RNF-07** Recuperación tras cierre inesperado; `raw/` nunca se modifica.
- **RNF-08 Privacidad.** Caras y voces del equipo no salen de la PC.
- **RNF-09 Licencias.** Todo componente o recurso incluido tiene licencia registrada; ffmpeg GPL aceptable para uso interno.
- **RNF-10** Interfaz en español; código en inglés.

## 8. Propiedades que deben cumplirse siempre

- P1. Ningún archivo de `raw/` cambia su SHA-256.
- P2. Duración exportada = suma de tramos conservados (± 1 cuadro por corte).
- P3. Cada subtítulo cae dentro de un tramo conservado y en orden.
- P4. Un proyecto o estilo del espacio A nunca referencia rutas del espacio B.
- P5. Mismo `project.json` + mismo motor = mismos cortes, subtítulos y sonidos.
- P6. Ningún sonido con estado `unknown` aparece en un paquete de estilo.
- P7. Un clip cuya medición no supera ningún umbral sale sin correcciones de imagen ni de audio (salvo loudnorm).

## 9. Métricas de éxito (se miden)

- Minutos de Job por video de 60 s, antes y después: **NO DISPONIBLE, medir**.
- % de borradores automáticos exportados sin cambios / con cambios menores: **NO DISPONIBLE, medir en los primeros 10 videos**.
- % de veces que Job elige el gancho n.º 1 propuesto: **NO DISPONIBLE, medir**.

## 10. Preguntas abiertas (no bloquean)

- Otras Mac de la oficina (sin confirmar).
- Tipografía, gráficos, sonidos y música reales de Gabriel (aproximaciones).
- Estilo de Zimaxx y de los clientes de la agencia: sin referencias todavía.
- Página de origen de cada uno de los 19 SFX (licencia declarada, sin URL por archivo).
