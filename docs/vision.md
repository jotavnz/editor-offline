# Editor de Video Offline: la visión

Fecha: 2026-11-23 (v0.2) · Actualizada 2026-11-25 (v0.3: instalador, actualizador y editor de estilos) · Estado: el motor y las primeras pantallas de la app ya existen; sigue la pantalla "Nuevo video" · Para: Job y `web-designer`

## En una frase

Le das el material grabado y **el programa edita solo**: quita silencios, muletillas y tomas repetidas, elige el gancho, pone subtítulos palabra por palabra con palabras clave resaltadas, coloca los sonidos en su momento y deja el video listo en `final/` después de que tú lo revisas. Todo **sin internet**, con el estilo de la marca que elijas.

## Qué cambió en esta versión (comentarios de Job)

1. **Colores aprobados:** turquesa = Barketing Media (agencia); ámbar = Oficina FCB (Caché, Zimaxx).
2. **Primero lo automático.** El camino principal es "soltar el material y que edite solo". El modo Asistido queda para corregir. La primera pasada automática de punta a punta llega lo antes posible: en la Fase 1, antes incluso de tener las pantallas, arrastrando el clip sobre un ícono.
3. **Muchos estilos, no solo Gabriel.** Se hizo el inventario de los estilos que usan la agencia y la oficina; cada uno será un "paquete de estilo".
4. **Sonidos incluidos**, con su licencia anotada. Lo que no tenga licencia comprobada queda marcado y no se incluye hasta verificarlo.
5. **Estilo desde un ejemplo:** le das un video de referencia y el programa mide cómo está editado y arma un borrador de estilo para editar "así". Llega después de la primera versión automática.
6. **Sin internet primero; internet opcional después.** Todo funciona sin conexión. Si algún día se agrega algo que use internet, será un extra opcional, apagado por defecto y nunca necesario.
7. **CapCut:** posibilidad futura de exportar a CapCut. Por verificar. No se trabaja ahora.
8. **Luz, color y sonido mejorados automáticamente** (ver "La mejor calidad posible" abajo).
9. **Usar procesador y tarjeta de video a la vez** (ver "Velocidad" abajo).
10. **Un solo instalador y un actualizador aparte** (2026-11-25; ver "Instalar y actualizar" abajo).
11. **Crear y compartir estilos sin programar** (2026-11-25; ver "Crear y compartir estilos" abajo).

## Qué hará

**El flujo principal (Automático):**
1. Eliges cliente o marca, formato y estilo (el programa recuerda los últimos).
2. Sueltas el material.
3. El programa, solo y en la PC: transcribe; corta silencios, muletillas y tomas repetidas; arregla luz, color y sonido solo donde hace falta; elige el gancho y lo pone en pantalla los primeros 2 segundos; pone subtítulos palabra por palabra y resalta palabras clave (marcas, números, palabras de la lista del estilo); coloca sonidos donde el estilo los usa; nivela el volumen; arma un borrador.
4. Tú revisas: el video, una hoja con imágenes y un semáforo de reglas. Puedes corregir lo que quieras.
5. Exportas: el archivo queda en `final/` (la versión anterior pasa a `final/_anteriores/`).

**Además:** modo Asistido (el programa propone y tú decides cada corte, editando la transcripción); estilo desde un ejemplo (fase posterior); paquete de edición para terminar en otro editor (lista de cortes, subtítulos .srt, textos con posición y tiempo).

**No hará:** grabar, publicar, inventar guiones o promesas, ni saltarse tu revisión antes del archivo final. No es un editor profesional multipista.

## Un día con el programa

Son las 4 p. m. y se fue el internet. Víctor grabó una reseña de 2 minutos para Caché.

1. Job abre el editor. La barra superior está en **ámbar: "Oficina FCB · Caché"**. Nada de los clientes de la agencia aparece aquí.
2. Arrastra el clip a la ventana. El programa ya propone *Caché → Reseña hablada → Estilo Gabriel* (lo último que usó). Pulsa **Editar**.
3. Pantalla **Procesando**: vista previa, transcribir, cortar, gancho, subtítulos, sonidos, borrador. Indicador verde: **"Todo en esta PC, sin internet"**.
4. Aparece la **Revisión**: el borrador, el gancho elegido (con otras dos opciones al lado), las palabras resaltadas y el semáforo: "0 silencios largos ✓, volumen -14 ✓, subtítulo fuera de zona segura ✗ en 0:41".
5. Job toca el aviso; el programa lo lleva al Editor en ese segundo. Sube el subtítulo y corrige "rasasi" por "Rasasi" (resaltado en amarillo porque está en la lista de marcas del estilo).
6. Pulsa **Exportar**. El video queda en `marcas/cache/videos/261123-resena-rasasi/final/`.

Otro día, un cliente pasa un reel que le gusta: "quiero mis videos así". Job lo suelta en **Estilo desde ejemplo**; el programa mide el ritmo de cortes, dónde y de qué tamaño van los subtítulos, cuánto dura el gancho y dónde suenan los efectos, y arma un borrador de estilo que Job revisa antes de usarlo.

## La "inteligencia" sin internet, explicada simple

- **Transcribir**: el modelo Whisper "medium", ya descargado en la PC y en la Mac.
- **Cortar**: reglas medidas (pausas de más de un cuarto de segundo, muletillas de una lista venezolana, frases repetidas: se queda la última toma).
- **Elegir el gancho**: reglas que puntúan las frases del propio video (corta, concreta, con algo en juego, lo importante al principio). Es una ayuda, no una garantía: por eso muestra 3 opciones. Qué tan bien acierta en español: NO DISPONIBLE, se mide.
- **Resaltar palabras**: marcas y productos del estilo, números y las palabras clave que el estilo define.
- **Sonidos**: reglas del estilo (por ejemplo, un "pop" cuando aparece un frasco). Si el estilo dice "sin sonidos" (como las reseñas de Gabriel), no pone ninguno.
- **Más adelante**, un "cerebro" local opcional que sugiere ganchos y clips de videos largos. Solo sugiere.

## La mejor calidad posible (automático)

**Nivel 1, siempre activo y sin descargar nada:** el programa mide cada clip y **solo arregla lo que está mal**:
- Imagen: si está oscuro o quemado, ajusta la luz y el contraste; si se ve amarillento o azulado, corrige el color; si tiene grano, lo suaviza; da un toque leve de nitidez; si la cámara tiembla mucho, la estabiliza (salvo en estilos donde el movimiento de la mano es parte del estilo, como Gabriel). Si la marca tiene un "look" de color guardado en su estilo, lo aplica.
- Sonido: quita el ruido de fondo y el zumbido eléctrico, empareja el volumen entre tomas, suaviza las "eses" fuertes y deja el volumen final en el nivel de redes.
- Nunca exagera: si el clip ya está bien, no lo toca. En la Revisión ves **antes y después** con una cortina deslizable y puedes apagar cualquier arreglo en cualquier clip.

**Nivel 2, botón "Calidad máxima" (opcional, más adelante):** con inteligencia artificial que corre en la tarjeta de video: subir la resolución (por ejemplo de 720 a 1080), suavizar movimientos lentos y limpiar mucho ruido en videos con poca luz. Hay que descargar esas herramientas (con tu OK) y medir cuánto tardan: hoy **NO DISPONIBLE**.

## Velocidad: procesador y tarjeta de video a la vez

Ya medimos en tu PC (Fase 0, con voz de prueba): transcribir 1 minuto de video toma unos 45-50 segundos con el procesador, y exportar 1 minuto unos 20 segundos. La tarjeta de video ayuda poco al exportar porque el trabajo pesado (cortar, dibujar subtítulos) lo hace el procesador.

Por eso en **Ajustes → Rendimiento** eliges cómo repartir el trabajo:
- **Automático** (viene puesto): usa la tarjeta donde rinde más y reparte el resto.
- **Repartir CPU + GPU**: trabajan a la vez; la tarjeta transcribe mientras el procesador prepara y exporta.
- **Priorizar GPU**: casi todo a la tarjeta, para dejar la PC libre mientras haces otra cosa.
- **Solo CPU**: sin tarjeta, por si algo falla o en una PC sin tarjeta compatible.

Una tabla te muestra qué hace cada parte (transcribir, cortar, vista previa, luz y color, exportar, calidad máxima) y cuánto tardó **medido en tu PC**. También eliges cuántos videos procesar a la vez (1 a 3). Si algo falla en la tarjeta, el programa lo repite solo con el procesador. Para que la tarjeta transcriba hay que descargar una herramienta (whisper.cpp) con tu OK; mientras tanto, esa parte la hace el procesador. Cuánto se gana: **NO DISPONIBLE hasta medirlo**. En la Mac se usa su propio camino.

## Estilos (paquetes)

**Espacio Barketing (turquesa):**

| Estilo | Para qué | Cuándo llega |
|---|---|---|
| Base Barketing | Corte sin silencios + subtítulos palabra por palabra + gancho. Genérico, sin datos de clientes | Fase 1 |
| Limpieza de grabación (de `yt-edit`) | Quitar aire muerto, muletillas y repeticiones dejando respiraciones; sirve también para horizontal | Fase 2 |
| Reel guionizado (de `ig-reel`) | Gancho 0-2 s, "lo que está en juego", cuerpo con cambio de plano por idea, cierre que conecta con el inicio | Fase 2 |
| Clip de video largo (de `yt-shorts` + `yt-edit`) | Sacar un Short de 20-55 s de un video largo o un VOD de Twitch, con gancho nuevo en pantalla | Fase 4 |
| Cabeza parlante con tarjetas (de `talking-head-recut`) | Tarjetas gráficas sobre quien habla (10 diseños: académico, auditoría, editorial, geométrico, minimal, spotlight, suizo, terminal, pizarra, xhs) | Fase 4 (necesita el motor de gráficos HyperFrames instalado en la PC) |
| Por cliente (p. ej. RandomPlayer) | Lo define cada marca | Cuando haya referencias |

**Espacio Oficina FCB (ámbar):**

| Estilo | Para qué | Cuándo llega |
|---|---|---|
| Estilo Gabriel · Caché | Los 9 formatos medidos (A reseña hablada, B clones con frascos, C torneo VS, D original vs dupe, E POV, F producto con gancho, G reto grupal, H reto de caja, I unboxing ASMR) | A, E, F en Fases 1-2; el resto en Fase 4 |
| Caché · ediciones de la agencia | Lo que la agencia ya editó para Caché en noviembre (Dime quién eres, Tu nariz no sirve, Perfumes a ciegas): 1080x1920, música aprobada, pops en revelaciones | Fase 5, medido con "Estilo desde ejemplo" sobre esos finales |
| Zimaxx | Por definir | Cuando haya referencias |

Los promocionales que se arman desde cero con HyperFrames (promos de producto) no son edición de material grabado: el programa podrá recibirlos como clip, pero no los genera.

## Sonidos incluidos

- **19 efectos** (pop, whoosh, whoosh corto, whoosh cinemático, click, click suave, chime, ping, sparkle, riser, 2 impactos de bajo, 3 glitches, tecleo, tecla, notificación, error). Licencia declarada: Pixabay (uso comercial sin atribución). **Falta** anotar la página de origen de cada uno: se incluyen para uso interno y se verifican antes de dar el programa a otra PC o persona.
- Los sonidos que se usaron en Caché (pop, whoosh, whoosh corto) son **exactamente los mismos archivos** (comprobado byte a byte).
- Los sonidos propios de Gabriel: **NO DISPONIBLES** (nunca se compartieron).
- **Música:** la cama musical hecha por nosotros (CC0) se incluye. Las pistas de Mixkit y "Classique" (YouTube Audio Library) que aprobaste se quedan en sus proyectos y **no se incluyen** hasta guardar su licencia.

## Instalar y actualizar

**Instalar:** un solo archivo, `BMEdit-Setup.exe`. Lo abres, aceptas el permiso de administrador una vez y deja todo listo: el programa, el motor de edición, las herramientas de video, el reconocimiento de voz que usa la tarjeta de video, el limpiador de voz, la biblioteca de sonidos y LUTs, y las reglas del firewall de Windows que impiden que el editor se conecte a internet. No necesitas tener Python ni nada instalado antes. Como los modelos pesan varios GB, puede que el instalador venga en una carpeta con sus componentes al lado; igual ejecutas un solo archivo. Funciona desde un USB, sin internet. Windows puede mostrar un aviso azul al abrirlo la primera vez (porque el instalador no está firmado con un certificado comprado): se pulsa "Más información → Ejecutar de todos modos".

**Desinstalar:** desde Windows, como cualquier programa. Quita el programa y las reglas del firewall; **nunca borra tus proyectos ni tus videos**.

**Actualizar:** el editor nunca se conecta solo. Hay un programa aparte, **"Actualizador"**, que solo funciona cuando tú lo abres y tienes internet. Descarga versiones **hechas y probadas por nosotros** (no directo de internet), revisa que nadie las haya cambiado (firma digital) y guarda la versión anterior por si quieres volver atrás con un botón. En la oficina sin internet, la misma actualización se lleva en un USB.

**"Lo más nuevo cuando se pueda":** cada mes revisamos si salieron versiones nuevas de las herramientas (el motor de la ventana, el reconocimiento de voz, ffmpeg, el limpiador de voz, los modelos). Pasan por la revisión de seguridad y por todas las pruebas, incluida una de "el mismo video sale igual o mejor". Solo entonces se publica, primero en tu PC y luego en la oficina. Si algo urgente de seguridad sale antes, no se espera al mes.

## Crear y compartir estilos

- **Editor de estilos:** en la pantalla Estilos eliges uno y pulsas "Duplicar" o "Editar". Ves controles simples (deslizadores, colores, interruptores) agrupados en Cortes, Subtítulos, Gancho, Resaltados, Sonidos, Luz/color/audio y Formatos. Los sonidos, LUTs y fuentes se eligen de la biblioteca, con su licencia a la vista. A la derecha ves cómo queda en un cuadro de muestra y, con "Ver exacto", 5 segundos renderizados de verdad. Si pones un valor que no tiene sentido, el campo te lo dice. Cada vez que guardas queda la versión anterior por si quieres volver.
- **Compartir:** "Exportar como archivo" crea un solo archivo `.bmstyle` que puedes mandar por WhatsApp, USB o correo a la otra oficina o a otra PC. Al exportar puedes quitar logos y datos de la marca para compartir solo "la receta".
- **Importar:** al abrir un `.bmstyle` ves primero qué trae y una **huella** corta (por ejemplo `BMS-7F3A-91C2`): si coincide con la que te dijo quien lo mandó, nadie lo cambió en el camino. El archivo solo puede traer datos (ajustes, imágenes, fuentes, sonidos, LUTs), nunca programas. Entra desactivado hasta que lo revisas y guardas.
- **Estilo desde un ejemplo** (más adelante): el borrador que sale de un video de referencia se abre en este mismo editor, con la confianza de cada valor al lado.

## Pantallas (para web-designer)

| # | Pantalla | Qué muestra | Acciones |
|---|---|---|---|
| 1 | **Elegir espacio** | Dos tarjetas: Barketing (turquesa) y Oficina FCB (ámbar), ruta y último uso | Abrir; recordar |
| 2 | **Inicio / Soltar material** (pantalla principal nueva) | Zona grande para soltar clips; debajo, cliente/marca, formato y estilo ya elegidos (los últimos); botón **Editar automáticamente**; enlace pequeño "prefiero decidir yo (Asistido)". Barra superior con el color del espacio e indicador "sin internet: todo local" | Soltar, cambiar estilo, editar |
| 3 | **Biblioteca** | Videos del espacio por cliente/marca: miniatura vertical, fecha, formato, estilo, estado (procesando, borrador, revisado, exportado) | Abrir, buscar, abrir carpeta |
| 4 | **Procesando** | Pasos con progreso; cola si hay varios; tiempo estimado | Pausar, cancelar, seguir con otro |
| 5 | **Revisión** (destino del flujo automático) | Borrador; gancho elegido con 2 alternativas; resumen ("se quitaron 38 s: 21 silencios, 6 muletillas, 2 tomas repetidas"); arreglos de luz, color y sonido aplicados con cortina **antes/después**; semáforo de reglas; hoja de imágenes | Aprobar y exportar, cambiar gancho, apagar un arreglo, ir al punto con problema, abrir Editor |
| 6 | **Editor** | Video 9:16 al centro; transcripción a la izquierda (cortado tachado, resaltados en color); línea de tiempo abajo (video, subtítulos, textos y gráficos, sonidos); inspector a la derecha | Cortar o recuperar desde el texto, mover sonidos, cambiar altura, deshacer |
| 7 | **Propuestas de corte** (panel) | Cortes con motivo y duración | Aceptar, rechazar, escuchar |
| 8 | **Subtítulos, resaltados y textos** (panel) | Palabras con tiempos; marcas resaltadas; altura; gancho | Corregir, resaltar o quitar resaltado |
| 9 | **Sonidos** (panel) | Sonidos colocados con su motivo ("aparece frasco"); biblioteca con la licencia de cada uno (verde verificada, amarillo por verificar) | Mover, cambiar, quitar, escuchar |
| 10 | **Exportar** | Destino `final/`, perfil, tarjeta de video, paquete para otro editor | Exportar, abrir carpeta |
| 11 | **Estilos** | Estilos del espacio activo con vista previa; origen (programa, agencia, cliente, marca, "desde ejemplo") | Ver, duplicar, editar, predeterminado |
| 12 | **Estilo desde ejemplo** (fase posterior) | Video de referencia; lo medido con su nivel de confianza (alto, medio, bajo, no medible); borrador del estilo | Ajustar valores, guardar como estilo |
| 13 | **Ajustes y modelos** | **Rendimiento**: 4 modos (Automático, Repartir CPU + GPU, Priorizar GPU, Solo CPU), hardware detectado, tabla "Tarea · Lo hace · Medido en esta PC", videos a la vez (1-3); modelos instalados; carpetas; "Calidad máxima" (instalada o no); **Versión**: versión instalada, fecha, reglas del firewall activas o no, botón "Abrir actualizador" | Cambiar ajuste, cambiar modelo, revisar carpetas, abrir actualizador |
| 14 | **Editor de estilo** (dentro de Estilos) | Secciones con controles simples generados de las reglas del estilo; biblioteca de sonidos/LUTs/fuentes con licencia; vista previa en vivo y "Ver exacto"; historial de versiones | Guardar, duplicar, volver a una versión, exportar como archivo |
| 15 | **Importar estilo** (vista previa) | Qué trae el archivo (formatos, fuentes, sonidos, LUTs, logos), huella corta, avisos (p. ej. "trae logos de una marca de la otra oficina"), recursos que faltan en esta PC | Importar (queda "sin revisar"), cancelar |
| 16 | **Actualizador** (programa aparte) | Versión instalada y disponible, notas en español, tamaño de la descarga, origen (internet o carpeta/USB), resultado de la verificación | Buscar, actualizar, actualizar desde USB, volver a la versión anterior |

Notas de diseño: interfaz oscura; el video vertical siempre protagonista; el color del espacio siempre visible; un solo botón principal por pantalla; textos en español sin jerga técnica.

## Lo que queda a mano

Grabar; aprobar el borrador antes de exportar; corregir marcas mal escritas; elegir y licenciar música nueva; publicar.

## Lo que no se sabe todavía

- Cuánto tarda la pasada automática completa (con los arreglos de calidad) en tu PC: **NO DISPONIBLE**; por partes ya se midió (transcribir ~0.8 min por minuto, exportar ~20 s por minuto), el total se mide en la Fase 1.
- Qué tan buenas son las reglas para elegir el gancho en español: **NO DISPONIBLE, se mide con 10 videos reales**.
- Tu Mac es una Apple M4 de 16 GB (anotado en la oficina el 2026-11-11). Qué otras Mac use la oficina: **sin confirmar**.
