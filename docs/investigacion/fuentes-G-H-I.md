# Fuentes reutilizables G-H-I: mejora de imagen y audio, sonidos y música, editores y componentes de línea de tiempo

Fecha: 2026-11-23 · Alcance: solo investigación (no se clonó, descargó ni instaló nada) · Para: app-architect y Job.

## Reglas de lectura

- **Uso del editor:** interno y privado, nunca distribuido ni vendido (instrucción de Job). La licencia ya no excluye fuentes; la columna "Licencia / acción" dice qué hacer.
  - Permisiva / CC0 = **OK**.
  - GPL / AGPL = **OK uso interno (no distribuir)**.
  - Sin licencia / no comercial / dudosa = **Usar · pedir permiso (Job enviará correo)**, con el contacto visible.
- **Aviso:** los videos que salen del editor son trabajo para clientes (uso comercial). Una licencia "no comercial" cubre la herramienta, pero no necesariamente el resultado; por eso esas fuentes llevan "pedir permiso".
- **Verificación:** "API GitHub" = campos `license`, `pushed_at`, `archived` leídos el 2026-11-23. "Sitio" = página oficial leída. "Secundaria" = blog o buscador, no verificado en el original. `NOASSERTION` = GitHub no detectó la licencia; la tabla dice qué se leyó en el archivo LICENSE cuando se pudo.
- **Seguridad (se mantiene):** los binarios descargados de releases requieren hash y revisión de `security-guardian` antes de entrar. Sin auto-actualización ni telemetría activa en la app final.
- Vulkan/ncnn corre en la RX 6800 XT sin CUDA.

---

## G. Mejora de video y audio offline

| # | Fuente | URL | Qué es | Licencia (exacta) | Última actividad | Windows / AMD | Offline | Cómo lo usaríamos | Riesgos | Licencia / acción |
|---|---|---|---|---|---|---|---|---|---|---|
| G1 | Real-ESRGAN-ncnn-vulkan | github.com/xinntao/Real-ESRGAN-ncnn-vulkan | Ejecutable de upscale con ncnn + Vulkan | MIT (leído en LICENSE; API dice NOASSERTION) | push 2024-05-10; último release v0.2.0 de 2022-04-24 | Sí, release `windows.zip`; Vulkan, sin CUDA | Sí | Subir clips de 720p a 1080p; proceso hijo | Binario de release sin firmar; casi sin cambios; modelos sin licencia propia declarada | OK (MIT). Verificar hash |
| G2 | waifu2x-ncnn-vulkan | github.com/nihui/waifu2x-ncnn-vulkan | Upscale/denoise de imagen con ncnn | MIT (API) | push 2026-04-13 | Sí (Intel/AMD/NVIDIA por Vulkan) | Sí | Logos, stickers, ilustraciones; no caras reales | Pensado para anime | OK |
| G3 | rife-ncnn-vulkan | github.com/nihui/rife-ncnn-vulkan | Interpolación de cuadros RIFE con ncnn | MIT (API); los modelos RIFE no declaran licencia propia en el README | push 2024-01-02 | Sí, Windows/Linux/macOS, AMD sin CUDA | Sí | Cámara lenta suave, 30 a 60 fps; trabaja sobre carpeta de cuadros | Extraer y reensamblar cuadros (disco); modelos sin licencia explícita | OK (código). Modelos: usar; contacto en el repo upstream de RIFE |
| G4 | TNTwise/rife-ncnn-vulkan (fork) | github.com/TNTwise/rife-ncnn-vulkan | Fork de G3 con mantenimiento | MIT (API) | push 2026-02-05 | Igual que G3 | Sí | Alternativa activa si G3 falla con drivers nuevos | Fork de la comunidad: revisar el diff | OK |
| G5 | Video2X | github.com/k4yt3x/video2x | Upscale + interpolación de video completo | AGPL-3.0 (API) | push 2026-03-07 | Sí (Vulkan) | Sí | Referencia de la tubería extraer-procesar-reensamblar; solo ejecutable aparte | AGPL: copiar código obligaría a publicar la app | OK uso interno (no distribuir) |
| G6 | ncnn (Tencent) | github.com/Tencent/ncnn | Motor de inferencia con Vulkan, base de G1-G4 | BSD-3-Clause para binario y mayor parte del código; terceros con términos propios (LICENSE.txt) | push 2026-11-23 | Sí | Sí | Si incrustamos modelos propios | Compilar requiere cadena C++ | OK |
| G7 | FFmpeg `nlmeans` / `hqdn3d` / `atadenoise` | ffmpeg.org/ffmpeg-filters.html | Denoise de video ya incluido en ffmpeg | LGPL por defecto; las partes GPL exigen `--enable-gpl` (ffmpeg.org/legal.html; qué filtro es GPL no verificado) | Vigente | Sí, CPU (nlmeans lento) | Sí | Primer denoise sin dependencias nuevas | Documentación de estos filtros no leída | OK |
| G8 | FFmpeg `lut3d` / `eq` / `colorbalance` / `curves` / `loudnorm` / `arnndn` | ffmpeg.org/ffmpeg-filters.html | Color, LUT .cube, loudness y denoise de voz en el mismo ffmpeg | LGPL (build sin `--enable-gpl`) | Vigente | Sí; ffmpeg 9.0.2 con AMF ya está en la PC | Sí | Corrección automática (medir y aplicar eq/curves), LUT .cube, loudness; `arnndn` carga modelos `.rnnn` | De la página de filtros (592 000 caracteres) solo se leyó el primer 100 000 | OK |
| G9 | vid.stab | github.com/georgmartius/vid.stab | Biblioteca de estabilización (`vidstabdetect` / `vidstabtransform`) | LGPL-2.1-o-posterior (README; hasta v1.1.2 fue GPL; API: NOASSERTION). FFmpeg exige `--enable-gpl` para compilar con ella | push 2026-08-14 | Sí, CPU | Sí | Estabilizar video a pulso, dos pasadas | Un ffmpeg con `--enable-gpl` es GPL: mantenerlo como ejecutable aparte | OK uso interno (no distribuir) |
| G10 | RNNoise (Xiph) | github.com/xiph/rnnoise | Reducción de ruido de voz con red recurrente | BSD-3-Clause (API) | push 2025-02-22; release v0.2 2024-04-15 | Sí | Sí | Denoise ligero de voz (`arnndn` lo usa) | Calidad menor que DeepFilterNet | OK |
| G11 | rnnoise-models (GregorR) | github.com/GregorR/rnnoise-models | Modelos para `arnndn` (rnnoise-nu) | **Sin licencia** (API: `null`) | push 2018-09-02 | Sí | Sí | Modelos `.rnnn` listos | Sin licencia; sin actividad desde 2018 | Usar · pedir permiso (Job enviará correo). Contacto: perfil github.com/GregorR |
| G12 | DeepFilterNet | github.com/Rikorose/DeepFilterNet | Denoise de voz de alta calidad en Rust | MIT o Apache-2.0 a elección, código y pesos (README); API: NOASSERTION por ser doble | push 2026-11-06; release v0.5.6 2023-08-31 | Sí: `deep-filter-0.5.6-x86_64-pc-windows-msvc.exe`, sin Python, CPU | Sí | Mejor denoise de voz, ejecutable aparte | `.exe` de release: verificar hash | OK |
| G13 | noisereduce | github.com/timsainb/noisereduce | Spectral gating en Python | MIT (API) | push 2025-08-19 | Sí, CPU | Sí | Plan B para ruido de fondo constante | Calidad menor con voz | OK |
| G14 | Demucs (fork adefossez) | github.com/adefossez/demucs | Separación de voz y música | MIT (API); el original facebookresearch/demucs está archivado | push 2026-10-26 | PyTorch sin CUDA en AMD: CPU, lento (GPU AMD no verificada) | Sí tras bajar pesos | Aislar la voz de música de fondo | Pesos se bajan de internet la primera vez | OK. Bajar pesos a mano y revisarlos |
| G15 | pyloudnorm | github.com/csteinmetz1/pyloudnorm | Loudness ITU-R BS.1770 en Python | MIT (API) | push 2026-01-04 | Sí | Sí | Medir LUFS en el paso `review` | Redundante con `loudnorm` de ffmpeg | OK |
| G16 | libebur128 | github.com/jiixyj/libebur128 | Medición EBU R128 en C | MIT (API) | push 2026-11-20 | Sí | Sí | Medidor de loudness; ffmpeg ya trae `ebur128` | Poco que añadir | OK |
| G17 | Anime4K | github.com/bloc97/Anime4K | Shaders de upscale en tiempo real | MIT (API) | push 2024-08-17 | Sí | Sí | Idea para vista previa mejorada, no exportar | Pensado para anime | OK |
| G18 | Film-Luts (YahiaAngelo) | github.com/YahiaAngelo/Film-Luts | Colección G'MIC convertida a .cube | MIT (API) | push 2024-03-07 | N/A | Sí | Paquete base de LUTs de película | Conservar el aviso de copyright | OK |
| G19 | Colección Hald CLUT de RawTherapee | rawpedia.rawtherapee.com/Film_Simulation | Simulaciones de película (convertibles a .cube con G'MIC `output_cube`) | CC BY-SA 4.0 según README (secundaria); autoría de CreativePack-1 poco clara | Colección de 2015 | N/A | Sí | Más looks de película | CreativePack-1 puede no ser libre | OK uso interno; CreativePack-1: Usar · pedir permiso |
| G20 | G'MIC color presets | gmic.eu/color_presets | CLUTs originales y comando `output_cube` | G'MIC: CeCILL (software); cada CLUT con licencia de su autor (secundaria) | Vigente | Sí | Sí | Fuente de looks y generador de .cube | Licencia por CLUT no confirmada | OK uso interno; CLUT de autor con términos propios: Usar · pedir permiso |
| G21 | Editor Hub LUTs | editor-hub.com/assets/luts | 70 LUTs .cube gratis | CC0 las propias; FreshLUTs CC0; Film-Luts MIT (secundaria) | Vigente | N/A | Sí | Looks listos y variados | Leído solo en buscador | OK; revisar el aviso de cada archivo |
| G22 | FreshLUTs | freshluts.com (según buscador) | LUTs subidas por usuarios | CC0 (secundaria); requiere cuenta | Vigente | N/A | Sí tras bajar | Complemento puntual | Contenido de usuarios | OK |
| G23 | Packs gratis Cinecom / RocketStock / FilterGrade | cinecom.gumroad.com y similares | LUTs gratis con términos restrictivos | Cinecom: gratis personal, comercial solo con licencia Premium; RocketStock y FilterGrade: "free · no redistribution" (secundaria) | N/D | N/A | Sí | No incluir en la app | Gratis no cubre trabajo de cliente (Cinecom) | Usar · pedir permiso (Job enviará correo); contacto en cada tienda |
| G24 | GFPGAN | github.com/TencentARC/GFPGAN | Restauración de caras con IA | API: NOASSERTION (archivo LICENSE sin leer) | push 2024-07-26 | PyTorch sin CUDA en AMD, lento | Sí tras bajar pesos | Mejora de cara solo con revisión humana (riesgo de piel "de plástico") | Pesos de internet | Usar · pedir permiso hasta leer LICENSE; contacto: GitHub TencentARC |
| G25 | CodeFormer | github.com/sczhou/CodeFormer | Restauración de caras con IA | API: Other / NOASSERTION; se sospecha licencia S-Lab no comercial (no verificado) | push 2025-11-18 | PyTorch sin CUDA en AMD | Sí tras bajar pesos | Igual que G24 | Posible no comercial | Usar · pedir permiso (Job enviará correo); contacto: GitHub sczhou |
| G26 | ONNX Runtime + DirectML | github.com/microsoft/onnxruntime | Inferencia ONNX en GPU AMD vía DirectML | No verificado: el API devolvió 404 | N/D | Sí en Windows (no verificado) | Sí | Ruta para modelos fuera de ncnn | Sin licencia ni releases leídos | Verificar antes de usar |

### Top 3 en G

1. **FFmpeg con filtros propios (G7+G8):** ya instalado con AMF, LGPL, cubre color, LUT, denoise, loudnorm y `arnndn` sin dependencias nuevas.
2. **DeepFilterNet (G12):** MIT/Apache con pesos incluidos, `.exe` aparte para Windows, sin Python.
3. **Real-ESRGAN-ncnn-vulkan (G1) con RIFE-ncnn (G3):** MIT, Vulkan en AMD sin CUDA; mejoran más la imagen, pero con binarios poco mantenidos (2022 y 2024).

Estabilización: **vid.stab (G9)** con ffmpeg en ejecutable separado.

---

## H. Efectos de sonido y música para formato corto

"Se puede incluir dentro del programa" es información, no filtro: indica si los archivos pueden ir dentro del instalador de una app distribuida. La app es interna, así que no bloquea el uso.

| # | Fuente | URL | Qué es | Términos leídos | Se puede incluir dentro del programa | En videos de clientes | Verificado en | Riesgos | Licencia / acción |
|---|---|---|---|---|---|---|---|---|---|
| H1 | Freesound (filtro CC0) | freesound.org | Banco colaborativo | CC0: "puedes hacer casi lo que quieras", sin decir que eres el autor. CC BY: crédito obligatorio. CC BY-NC: sin ganar dinero. Sampling+: sin publicidad comercial. Bajar requiere cuenta. La FAQ no trata apps | **Sí** en archivos CC0 (revisar cada uno); CC BY con crédito | Sí (CC0) | Sitio (FAQ) | Licencias mezcladas: filtrar CC0; los re-hospedadores copian de Freesound | OK (CC0). BY-NC: Usar · pedir permiso al autor |
| H2 | Kenney (audio) | kenney.nl/assets/category:Audio | 10 packs: Interface Sounds, Impact Sounds, UI Audio, Digital Audio, Music Jingles, etc. | CC0, "libre incluso en proyectos comerciales", crédito opcional; no usar el logo suelto | **Sí** | Sí | Sitio | Sin conteo de sonidos por pack | OK |
| H3 | OpenGameArt (filtro CC0) | opengameart.org | Repositorio de arte y audio | CC0 en packs como Swishes Sound Pack (13 swishes) y Sound Effects Pack (OwlishMedia). Cada ficha tiene su licencia; un caso listaba nueve licencias a la vez | **Sí** solo en fichas con CC0 único | Sí | Buscador (la FAQ dio 403) | Licencia por ficha | OK (CC0 único). Otros: Usar · pedir permiso al autor |
| H4 | Pixabay | pixabay.com/service/license-summary | Banco con Content License propia | Uso gratis, modificar, sin crédito. Prohibido vender o distribuir "Standalone" (sin esfuerzo creativo), usar como marca, engañar; prohibida minería de datos e IA. Actualizado 2026-10-20 | **Dudoso: no.** Meter el archivo sin modificar en una app distribuida es distribuirlo "standalone"; no menciona apps | Sí | Sitio | Términos cambian | OK uso interno. Si se distribuye: Usar · pedir permiso a Pixabay |
| H5 | Mixkit | mixkit.co/license | Banco gratis de Envato | Existe "Sound Effects Free License"; el texto oficial no se pudo leer. Secundarias: comercial permitido, sin crédito; no redistribuir solo ni en herramientas; música solo online | **No** (según secundarias) | Sí (según secundarias) | **Secundaria** | Texto oficial sin verificar | OK uso interno; confirmar el texto oficial |
| H6 | Sonniss GDC Game Audio | sonniss.com/gameaudiogdc | Paquetes anuales de efectos (2015-2024; 2026 en gdc.sonniss.com) | Libre de regalías, comercial, sin crédito, "solo producción de medios". Prohibido revender como efectos, incluir en "asset pack, project template, software development kit o similar", sublicenciar, entrenar IA. Apps y proyectos terminados permitidos | **No** (cláusula explícita de SDK/asset pack) | Sí | Sitio (página y licencia) | Bundles de 9 a 48 GB | OK uso interno. Para el instalador: Usar · pedir permiso a Sonniss |
| H7 | BBC Sound Effects (RemArc) | sound-effects.bbcrewind.co.uk/licensing | ~33 000 efectos de la BBC | Gratis para uso personal, educativo e investigación; comercial requiere licencia (BBC dirige a Pro Sound Effects) | **No** | **No sin permiso** (cliente = comercial) | **Secundaria** (dominio bloqueado) | Crédito obligatorio; FAQ y licencia se contradicen | Usar · pedir permiso (Job enviará correo); contacto: BBC / Pro Sound Effects, vía "Show details" |
| H8 | YouTube Audio Library | studio.youtube.com | Música y efectos gratis | Dos licencias por pista: estándar (sin crédito) o CC BY (crédito). YouTube no da orientación legal fuera de su plataforma | **No** (alcance fuera de YouTube no confirmado) | Solo YouTube seguro | Sitio (support.google.com/youtube/answer/3376882) | Ambigua fuera de YouTube | Usar · pedir permiso fuera de YouTube; contacto: soporte de YouTube |
| H9 | Incompetech (Kevin MacLeod) | incompetech.com | Música | CC BY 4.0 con crédito visible; licencia de pago si no hay crédito | Sí con crédito (apps no verificado) | Sí con crédito | Sitio (FAQ) | Crédito en cada video | OK |
| H10 | Zapsplat | zapsplat.com | Banco de efectos | No verificado: la página dio 403 | N/D | N/D | No verificado | — | Verificar antes de usar |
| H11 | Free Music Archive | freemusicarchive.org | Música con CC variadas | No verificado: 404 | N/D | N/D | No verificado | Algunas no comerciales | Verificar por pista |
| H12 | VideoEditingSFX | videoeditingsfx.com | 100 efectos (26 whoosh, 19 UI, 12 cámara, 11 reverse, 11 impactos, 9 buildups, 7 cinematic, 5 risers) | CC0 según buscador | Sí si es CC0 | Sí | **Secundaria** | Re-hospeda | OK uso interno; confirmar en el sitio |
| H13 | StoryCut (cámara y risers) | storycut.com/sound-effects | 8 obturadores y 10 risers | "Publicados en Freesound bajo CC0 1.0" (buscador) | Sí si es CC0 | Sí | **Secundaria** | Re-hospeda | OK uso interno; ir a la ficha en Freesound |

**Dónde conseguir el set típico:** whoosh/swoosh → Kenney Impact/Interface, OGA Swishes, VideoEditingSFX. Pop/ding/notificación/click → Kenney Interface y UI Audio, OGA Sound Effects Pack. Riser e impacto → VideoEditingSFX, StoryCut, Freesound tag `riser` en CC0. Obturador → Freesound "Camera Shutter" de roachpowder (CC0, 0,295 s, id 170229) y StoryCut. Tecleo → sin fuente verificada (pendiente).

### Top 3 en H

1. **Kenney (H2):** CC0 verificado en el sitio oficial; se puede incluir dentro del programa.
2. **Freesound filtrado a CC0 (H1):** mayor variedad (obturador, risers, whoosh); se comprueba cada ficha.
3. **OpenGameArt CC0 (H3):** swishes y UI listos; exige revisar la licencia de cada ficha.

Sonniss (H6) tiene la mejor calidad pero no puede ir dentro de un programa distribuido; para uso interno sirve.

---

## I. Editores de video de código abierto y componentes de línea de tiempo

| # | Fuente | URL | Qué es | Licencia (API GitHub) | Última actividad | Windows / AMD | Offline | Cómo lo usaríamos | Riesgos | Licencia / acción |
|---|---|---|---|---|---|---|---|---|---|---|
| I1 | LosslessCut | github.com/mifi/lossless-cut | Corte sin recodificar, Electron | GPL-2.0 | 2026-11-22; 46 362 estrellas | Sí | Sí | Referencia de arquitectura Electron + ffmpeg, atajos | Telemetría y revisión de actualizaciones sin verificar; su J-K-L es poco común (issue #652, antiguo) | OK uso interno (no distribuir) |
| I2 | Olive | github.com/olive-editor/olive | Editor no lineal, Qt/C++ | GPL-3.0 | push 2024-12-05 | Sí | Sí | Ideas de línea de tiempo y nodos | Rama estable atrasada | OK uso interno (no distribuir) |
| I3 | Shotcut (MLT) | github.com/mltframework/shotcut | Editor Qt sobre MLT | GPL-3.0 | 2026-11-23 | Sí | Sí | Cómo MLT hace filtros, LUT y proxies | Auto-actualización sin verificar | OK uso interno (no distribuir) |
| I4 | Kdenlive | github.com/KDE/kdenlive | Editor KDE sobre MLT | GPL-3.0 | 2026-11-24 | Sí | Sí | Proxies, subtítulos, flujo con transcripción | Red sin verificar | OK uso interno (no distribuir) |
| I5 | OpenShot | github.com/OpenShot/openshot-qt | Editor Python/Qt con libopenshot | API: Other (openshot-qt GPL-3.0 y libopenshot LGPL, sin comprobar) | 2026-11-23 | Sí | Sí | Interfaz sencilla para principiantes | Licencia sin leer; posibles métricas anónimas (no verificado) | OK uso interno si GPL; confirmar en openshot.org |
| I6 | Flowblade | github.com/jliljebl/flowblade | Editor Python/GTK sobre MLT | GPL-3.0 | 2026-11-23 | Principalmente Linux | Sí | Atajos y modos de edición | No multiplataforma | OK uso interno (no distribuir) |
| I7 | Pitivi | github.com/pitivi/pitivi (espejo de GNOME GitLab) | Editor GStreamer | API: Other | 2026-10-08 | Principalmente Linux | Sí | Ideas de interfaz | Licencia real sin leer (suele ser LGPL-2.1, no verificado) | Usar · pedir permiso o confirmar en gitlab.gnome.org/GNOME/pitivi |
| I8 | wavesurfer.js | github.com/katspaugh/wavesurfer.js | Forma de onda en el navegador | BSD-3-Clause | 2026-11-12 | Sí (web) | Sí | Forma de onda de la voz en React | Ninguno relevante | OK |
| I9 | peaks.js (BBC) | github.com/bbc/peaks.js | Forma de onda con zoom y segmentos | LGPL-3.0 | 2026-10-21 | Sí (web) | Sí | Alternativa con segmentos | LGPL: biblioteca separada | OK |
| I10 | audiowaveform (BBC) | github.com/bbc/audiowaveform | CLI de datos de forma de onda | GPL-3.0 | 2025-08-24 | Compilar en Windows (no verificado) | Sí | Pre-calcular picos de audios largos | GPL | OK uso interno (no distribuir) |
| I11 | react-timeline-editor | github.com/xzdarcy/react-timeline-editor | Componente React de línea de tiempo | MIT | 2026-01-25 | Sí (web) | Sí | Base de nuestra línea de tiempo | Pensado para animación; sin zoom de audio | OK |
| I12 | OpenCut | github.com/OpenCut-app/OpenCut | "Alternativa abierta a CapCut" | MIT | 2026-09-24 | Sí (web) | A revisar | UI de editor moderno en React/TypeScript | Posibles servicios en la nube (no verificado) | OK |
| I13 | Mediabunny | github.com/Vanilagy/mediabunny | Lectura, escritura y conversión de media en TypeScript | MPL-2.0 | 2026-11-23 | Sí | Sí | Cuadros y miniaturas con WebCodecs sin ffmpeg | MPL: cambios a sus archivos se comparten solo al distribuir | OK |
| I14 | mpv | github.com/mpv-player/mpv | Reproductor; libmpv | API: NOASSERTION (GPL-2+ o LGPL-2.1+ según build, no verificado) | 2026-11-23 | Sí | Sí | Reproductor frame-accurate aparte o por libmpv | Integración con Electron incómoda | OK uso interno (no distribuir) |
| I15 | dnd-kit | github.com/clauderic/dnd-kit | Arrastrar y soltar para React | MIT | 2026-10-31 | Sí (web) | Sí | Mover y reordenar clips | Ninguno | OK |
| I16 | CutScript (DataAnts-AI) | github.com/DataAnts-AI/CutScript | Editor por texto: Electron + React + WhisperX + ffmpeg | MIT | 2026-03-06 | Sí | Sí; usa LLM para muletillas (revisar si es en la nube) | La referencia más cercana a nuestra pantalla de transcripción | Posible llamada a la nube | OK |
| I17 | dawn-cut | github.com/kwakseongjae/dawn-cut | Editor local por texto, silencios, subtítulos | MIT | 2026-07-20 | Sí (Electron) | Sí (según descripción) | Paquetes de estilo y quitar silencios | Proyecto joven | OK |
| I18 | Open Script Editor | github.com/rbrown101010/Open-Script-Editor | Editor local por texto con API para agentes | MIT | 2026-10-06 | Sí | Sí | Modelo de edición en TypeScript y API para agentes | Proyecto joven | OK |
| I19 | rescript (wassgha) | github.com/wassgha/rescript | Editor por transcripción con Electron; exporta a Resolve/Premiere/Final Cut | API: Other (buscador: PolyForm Noncommercial) | 2026-11-05 | Sí | Sí | Ver cómo exporta a timelines de otros editores | No comercial | Usar · pedir permiso (Job enviará correo); contacto: perfil github.com/wassgha (sin correo visible) |
| I20 | ScriptCut | github.com/FernandoAbishai/ScriptCut | Editor local por texto: FastAPI + ffmpeg | AGPL-3.0-o-posterior (buscador) | N/D | Sí | Sí | Ideas de flujo para shorts | AGPL | OK uso interno (no distribuir) |
| I21 | Convención J/K/L | nofilmschool.com/2018/10/how-use-j-k-and-l-keys-premiere-pro-speed-your-workflow | J atrás, K pausa, L adelante; repetir sube la velocidad; K+J/L un cuadro; Shift+J/L cámara lenta; I/O entrada y salida; M marcador | N/A | Vigente | N/A | Sí | Mapa de teclas por defecto (igual en Premiere, Resolve, Final Cut) | Shift+flecha difiere entre programas; fuentes se contradicen | OK |
| I22 | Vista previa frame-accurate | web.dev/articles/requestvideoframecallback-rvfc; github.com/w3c/media-and-entertainment/issues/4 | `<video>` no garantiza búsqueda exacta; rVFC dice qué cuadro se mostró; WebCodecs da exactitud con coste de memoria | N/A | Vigente | Sí | Sí | `<video>` + rVFC para reproducir; cuadros exactos con ffmpeg o WebCodecs | Comparativa de rendimiento viene de nota de comunidad (repo ripley) | OK |

### Top 3 en I

1. **react-timeline-editor (I11) + dnd-kit (I15):** MIT, React; la base más directa para la línea de tiempo.
2. **CutScript (I16) y dawn-cut (I17):** mismas piezas que nuestra pantalla de transcripción, MIT.
3. **LosslessCut (I1):** referencia madura de Electron + ffmpeg, activa; GPL = aprender y usar internamente.

Forma de onda: **wavesurfer.js (I8)**, BSD-3.

---

## Advertencias de licencia y seguridad

- **Sin licencia o no comercial (Usar · pedir permiso):** rnnoise-models (G11), LUTs de Cinecom/RocketStock/FilterGrade (G23), GFPGAN y CodeFormer (G24-G25), BBC RemArc (H7), YouTube Audio Library fuera de YouTube (H8), rescript (I19), Pitivi (I7).
- **AGPL / GPL (OK uso interno, no distribuir):** Video2X, ffmpeg con `--enable-gpl` para vid.stab, LosslessCut, Olive, Shotcut, Kdenlive, Flowblade, audiowaveform, mpv, ScriptCut. Si un día se distribuye la app, esto cambia.
- **Binarios:** G1, G3 y G12 llegan como `.exe` o `.zip` de releases de GitHub: hash y revisión de `security-guardian`. Los pesos de Demucs, GFPGAN y CodeFormer se bajan de internet la primera vez: copiarlos a mano.
- **Red:** Freesound pide cuenta para bajar. Bajar una vez y guardar offline.

## Qué no se pudo verificar

- Texto oficial de Mixkit (solo enlaces), Zapsplat (403), Free Music Archive (404), BBC (dominio bloqueado) y FAQ de OpenGameArt (403): se usó buscador como fuente secundaria.
- Licencia de ONNX Runtime/DirectML (404 del API), GFPGAN, CodeFormer, OpenShot, Pitivi y mpv: el API devolvió Other/NOASSERTION sin leer el archivo LICENSE.
- Qué filtros de ffmpeg exigen `--enable-gpl` más allá de libvidstab; solo se leyó el primer 100 000 de 592 000 caracteres de la página de filtros.
- Telemetría, auto-actualización y llamadas de red de los editores (I1-I7, I12, I16): requieren leer el código; no se hizo.
- Sonido de tecleo: sin fuente verificada.
- Sin correos de contacto visibles salvo perfiles de GitHub; Job los buscará en cada sitio.
