# Licencias con permiso pendiente

Fecha: 2026-11-24 · Para: Job (envía los correos él mismo) · Origen: ADR-015 y catálogos en `docs/investigacion/`.

**Cómo se usa este documento**
- Aquí están **solo** los recursos restrictivos que elegimos (sin licencia, no comercial o con términos propios). Lo permisivo (MIT, Apache, BSD, CC0) y lo GPL/AGPL de uso interno no necesita correo.
- Todo lo de esta lista entra **aislado y reemplazable**: apagado por defecto, en una carpeta o backend aparte, con una alternativa permisiva que ya funciona sin él.
- No inventamos correos: el canal es el que aparece en el repositorio o sitio. Si el canal es un *issue* de GitHub, el mensaje es público: no mencionar clientes ni detalles internos (la plantilla ya está escrita así).
- Cuando llegue una respuesta, anotarla en la columna "Estado" (fecha + resumen) y guardar la respuesta en `docs/licencias/` (carpeta a crear). Hasta entonces, el estado es **Pendiente**.

## Tabla

| # | Recurso | Restricción | Autor / titular | Canal de contacto | Para qué lo usaríamos | Alternativa si dicen que no | Estado |
|---|---|---|---|---|---|---|---|
| P1 | Pesos de **CrisperWhisper** (`nyralabs/CrisperWhisper`, Hugging Face) | Pesos CC-BY-NC-4.0 (el código es MIT) | nyra health / nyralabs | Sitio nyra-labs.com (formulario o correo de contacto del sitio); página del modelo en Hugging Face (`nyralabs`) | Transcripción literal que conserva muletillas y tartamudeos para cortarlas mejor | faster-whisper + lista de muletillas + lógica de repeticiones (ya en el plan) | Pendiente |
| P2 | Modelos de **RIFE** usados por `rife-ncnn-vulkan` | Los modelos no declaran licencia propia | Autores de RIFE (Practical-RIFE, perfil de GitHub `hzwer`); empaquetado ncnn por `nihui` | Issue en github.com/hzwer/Practical-RIFE (o el correo que figure en su perfil/paper) | Interpolación de cuadros (cámara lenta suave) en "Calidad máxima" | Interpolación `minterpolate` de ffmpeg (peor calidad) o no ofrecer la función | Pendiente |
| P3 | **rnnoise-models** (modelos `.rnnn` para `arnndn` de ffmpeg) | Repositorio sin licencia | GregorR (GitHub) | Issue en github.com/GregorR/rnnoise-models o perfil github.com/GregorR | Opción ligera de limpieza de voz dentro de ffmpeg | DeepFilterNet (MIT/Apache) y `afftdn` de ffmpeg (ya elegidos) | Pendiente |
| P4 | **Sonniss GDC Game Audio Bundles** | Prohíbe incluirlos en "asset pack, project template, SDK o similar"; nuestra biblioteca interna podría leerse así | Sonniss | Formulario o correo de contacto en sonniss.com | Biblioteca compartida de efectos de alta calidad (whoosh, impactos, ambientes) | Kenney (CC0), Freesound CC0, OpenGameArt CC0, los 19 actuales | Pendiente |
| P5 | **Mixkit** (música y efectos; ya se usó la pista 1140 y otras en Caché) | Texto oficial no leído; según fuentes secundarias: no redistribuir solo ni dentro de herramientas | Envato (Mixkit) | Página de contacto / soporte de mixkit.co o de Envato | Música de fondo y efectos guardados en la biblioteca compartida | Música CC0 propia (`bed.wav`), Incompetech CC BY con crédito | Pendiente (primero leer el texto oficial; quizá no haga falta escribir) |
| P6 | **YouTube Audio Library** fuera de YouTube (p. ej. "Classique", Francis Preve) | YouTube no confirma el alcance fuera de su plataforma; licencia por pista | YouTube (Google); autor de cada pista | Ayuda de YouTube Studio (formulario de soporte); para una pista concreta, el sitio del autor si lo tiene | Música aprobada para reels de Instagram/TikTok | Mismas alternativas que P5 | Pendiente (recomendado: reemplazar en lugar de pedir) |
| P7 | **RawTherapee Film Simulation, CreativePack-1** (Hald CLUT → `.cube`) | Autoría y licencia del CreativePack-1 poco claras | Comunidad RawTherapee / autores del pack | Foro de RawTherapee (discuss.pixls.us) o página rawpedia.rawtherapee.com/Film_Simulation | Más "looks" de color para la biblioteca de LUTs compartida | Film-Luts (MIT) y LUTs CC0 | Pendiente (opcional, baja prioridad) |

No están en la lista porque **no se eligieron** (hay alternativa permisiva): Gemma y Llama (se usa Qwen, Apache), modelos de madmom (librosa + beat_this), GFPGAN y CodeFormer (no se planifica restaurar caras), BBC Sound Effects (comercial de pago), Remotion, InsightFace, rescript y autocut (solo ideas leídas, nada copiado), packs de Cinecom/RocketStock/FilterGrade.

Por verificar (no es pedir permiso, es leer bien la licencia antes de empaquetar): LICENSE de Silero VAD (el badge contradice al archivo), modelos incluidos en la release de Real-ESRGAN-ncnn-vulkan, checkpoints de beat_this y panns, LUTs de Editor Hub y VideoEditingSFX (CC0 según buscador), página de origen de cada uno de los 19 SFX de Pixabay.

---

## Plantilla genérica (inglés)

> **Subject:** Permission request: internal use of [RESOURCE] in a private video-editing tool
>
> Hello [NAME / TEAM],
>
> I run Barketing Media, a small marketing agency. We are building a private, internal desktop tool to edit short vertical videos (Reels, TikTok, Shorts) for our team. It runs offline on our own computers and is **not sold, published or distributed** to anyone outside our company.
>
> We would like to use **[RESOURCE]** ([LINK]) for **[PURPOSE]**. Its current terms say [RESTRICTION], so we would rather ask before using it.
>
> Specifically, we are asking whether you allow:
> 1. Using [RESOURCE] inside our internal tool, on our own computers only.
> 2. Using the results (the edited videos) in commercial work for our clients.
> [3. Keeping a copy of the files in our internal asset library (not shared outside the company).]
>
> We will credit you wherever you prefer, keep your license and copyright notices, and we will not redistribute the files. If this needs a paid license, please let us know the terms.
>
> Thank you for your work and for your time.
>
> Best regards,
> Job [SURNAME]
> Barketing Media · [EMAIL] · [WEBSITE]

## Plantilla genérica (español)

> **Asunto:** Solicitud de permiso: uso interno de [RECURSO] en una herramienta privada de edición de video
>
> Hola, [NOMBRE / EQUIPO]:
>
> Dirijo Barketing Media, una agencia de marketing pequeña. Estamos construyendo una herramienta de escritorio privada e interna para editar videos verticales cortos (Reels, TikTok, Shorts) para nuestro equipo. Funciona sin internet en nuestras propias computadoras y **no se vende, publica ni distribuye** fuera de la empresa.
>
> Nos gustaría usar **[RECURSO]** ([ENLACE]) para **[PARA QUÉ]**. Sus términos actuales dicen [RESTRICCIÓN], así que preferimos preguntar antes de usarlo.
>
> En concreto, queremos saber si nos permite:
> 1. Usar [RECURSO] dentro de nuestra herramienta interna, solo en nuestras computadoras.
> 2. Usar el resultado (los videos editados) en trabajos comerciales para nuestros clientes.
> [3. Guardar una copia de los archivos en nuestra biblioteca interna de recursos (sin compartirla fuera de la empresa).]
>
> Le daremos crédito donde prefiera, conservaremos sus avisos de licencia y derechos de autor, y no redistribuiremos los archivos. Si hace falta una licencia de pago, le agradecemos que nos indique las condiciones.
>
> Gracias por su trabajo y por su tiempo.
>
> Saludos,
> Job [APELLIDO]
> Barketing Media · [CORREO] · [SITIO WEB]

Nota: los campos entre corchetes los llena Job. El punto 3 solo se deja cuando se guardan archivos (sonidos, LUTs, modelos).

## Datos para llenar en cada caso

| # | [RESOURCE] / [RECURSO] | [LINK] | [PURPOSE] / [PARA QUÉ] | [RESTRICTION] / [RESTRICCIÓN] | Punto 3 | Idioma sugerido |
|---|---|---|---|---|---|---|
| P1 | the CrisperWhisper model weights / los pesos del modelo CrisperWhisper | huggingface.co/nyralabs/CrisperWhisper | verbatim transcription that keeps filler words, so we can cut them precisely / transcripción literal que conserva muletillas para cortarlas con precisión | the weights are licensed CC-BY-NC-4.0 (non-commercial) / los pesos tienen licencia CC-BY-NC-4.0 (no comercial) | Sí (copia local de los pesos) | Inglés |
| P2 | the RIFE frame-interpolation models (as packaged in rife-ncnn-vulkan) / los modelos de interpolación RIFE | github.com/hzwer/Practical-RIFE · github.com/nihui/rife-ncnn-vulkan | smooth slow motion in an optional "maximum quality" mode / cámara lenta suave en un modo opcional de "calidad máxima" | we could not find an explicit license for the model files / no encontramos una licencia explícita para los modelos | Sí | Inglés |
| P3 | the rnnoise-models collection (.rnnn files) / la colección rnnoise-models | github.com/GregorR/rnnoise-models | voice noise reduction through FFmpeg's arnndn filter / reducción de ruido de voz con el filtro arnndn de FFmpeg | the repository has no license file / el repositorio no tiene archivo de licencia | Sí | Inglés |
| P4 | the GDC Game Audio Bundles / los GDC Game Audio Bundles | sonniss.com/gameaudiogdc | sound effects in edited videos, stored in our internal shared asset library / efectos de sonido en los videos editados, guardados en nuestra biblioteca interna compartida | the license excludes inclusion in an "asset pack, project template, software development kit or similar" / la licencia excluye incluirlos en un "asset pack, plantilla de proyecto, SDK o similar" | Sí | Inglés |
| P5 | Mixkit music and sound effects / música y efectos de Mixkit | mixkit.co/license | background music and effects for client videos, kept in our internal asset library / música y efectos para videos de clientes, guardados en nuestra biblioteca interna | (escribir solo si, al leer el texto oficial, prohíbe guardarlos en una biblioteca interna o usar la música fuera de línea) | Sí | Inglés |
| P6 | the track "[TRACK]" by [ARTIST] from the YouTube Audio Library / la pista "[PISTA]" de [ARTISTA] de la YouTube Audio Library | studio.youtube.com (Audio Library) | music in short videos published on Instagram and TikTok / música en videos cortos publicados en Instagram y TikTok | the Audio Library terms do not say whether use outside YouTube is allowed / los términos no aclaran el uso fuera de YouTube | No | Inglés (soporte de YouTube) o español |
| P7 | the RawTherapee Film Simulation CreativePack-1 / el CreativePack-1 de Film Simulation de RawTherapee | rawpedia.rawtherapee.com/Film_Simulation | color "looks" (converted to .cube LUTs) in our internal LUT library / "looks" de color convertidos a LUT .cube en nuestra biblioteca interna | we could not confirm the author or the license of this pack / no pudimos confirmar el autor ni la licencia de este pack | Sí | Inglés |
