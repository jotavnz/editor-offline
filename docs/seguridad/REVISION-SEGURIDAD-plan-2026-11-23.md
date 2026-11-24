# Revisión de seguridad del plan: Editor de Video Offline (bmedit)

Fecha: 2026-11-23 · Autor: security-guardian · Alcance: plan v0.2 (README, requirements, design, ADR-001..014, fases, spike, boceto). No existe código de producto ni repo git todavía.
Veredicto: **plan sólido en intención, con 6 brechas Altas que conviene cerrar en el diseño antes de escribir código**. Ninguna impide empezar la Fase 1 si sus "imprescindibles" (sección 1) entran como requisitos y pruebas de la propia Fase 1.
Estado: DONE_WITH_CONCERNS.

Convención: Alto = rompe una garantía declarada (sin red, separación, no ejecutar lo no confiable) o permite ejecución/lectura fuera de lo previsto. Medio = debilita la garantía o amplía superficie. Bajo = higiene o legal.

---

## 1. Lista corta

### Imprescindible en Fase 1 (motor + lanzador, sin Electron)
1. **S-01** Ejecutor único de ffmpeg/ffprobe: ruta absoluta configurada, lista de argumentos, `-protocol_whitelist file,pipe`, prefijo `file:`, lista de formatos permitidos tras `ffprobe`, `-nostdin`, tiempo límite.
2. **S-02** Cero interpolación de texto de JSON/archivos en el filtergraph: archivos "puestos en escena" en `work/` con nombre generado y ffmpeg con `cwd=work/`; enumeraciones para nombres de filtro; números forzados a `float`/`int`; función única de escape para ASS.
3. **S-03** Biblioteca de confinamiento de rutas (rechaza UNC, `\\?\`, `..`, unidad distinta, `:` de flujos alternos, nombres reservados, enlaces/junctions) usada en cada lectura de `project.json`, `style.json`, `workspaces.json` y en la CLI.
4. **S-04** `Editar automatico.bat` mínimo (una línea), sin `set /p`/`call`/`echo` de nombres de archivo, probado con nombres hostiles.
5. **S-05 (parte motor)** Guardia de sockets en el motor + prueba "canario" con ffmpeg + regla de salida del firewall propuesta a Job.
6. **S-06** Venv con instalación por hashes (`--require-hashes`, `--only-binary=:all:`, un solo índice), `python -I`, sin scripts de instalación; lista final de paquetes a Job antes de instalar.
7. **S-11** Entorno del hijo con lista blanca de variables; stdout solo para protocolo.
8. **S-12** ffmpeg por ruta absoluta con SHA-256 fijado (nunca `ffmpeg` a secas).
9. **S-15** `.gitignore` en la raíz ANTES del primer `git add`; sin remoto hasta orden de Job.
10. **S-07 (parte)** Aclarar con Job dónde se escribe `gabriel-cache` (ver S-07) y que ninguna prueba use material de Caché.

### Antes de la Fase 2 (Electron)
S-05 (parte Electron), S-08, S-10 (paquetes de estilo editables desde la UI), S-09 (si M8 compila whisper.cpp), S-13, la parte npm de S-06 y la firma de seguridad del plan (ADR-008 la exige).

### Antes de Fases 4-8
S-09 (binarios/modelos por fase), S-16 (rembg, HyperFrames, llama.cpp, Real-ESRGAN/RIFE), S-14 (licencias al distribuir), instalador.

---

## 2. Hallazgos

### S-01 · Alto · ffmpeg/ffprobe como lector de red y de archivos con material no confiable
Evidencia: `design.md` §7 y ADR-008 hablan de "lista de argumentos" pero no restringen qué puede abrir ffmpeg. Los clips vienen de terceros (clientes, creadores, WhatsApp). ffmpeg detecta el formato por contenido: un archivo de texto con extensión `.mp4` puede ser interpretado como lista HLS/`concat`/SDP y pedir `http://...` o leer archivos locales y volcarlos en los cuadros (lectura local + salida de red). Esto rompe RNF-01 sin que Electron intervenga. Lo mismo para el video de referencia de ADR-011 y para los `.srt/.ass/.cube` externos.
Requisito:
- Un único `run_ffmpeg(args: list[str])` que antepone `-nostdin -hide_banner` y, antes de cada `-i`, `-protocol_whitelist file,pipe`; entradas siempre como `file:<ruta absoluta>` (evita `concat:`, `http:`, rutas que empiezan con `-`).
- Antes de procesar, `ffprobe` con la misma lista blanca; aceptar solo `format_name` en una lista cerrada (p. ej. `mov,mp4,m4a,matroska,webm,avi,wav,mp3,flac,ogg,aac`); rechazar `hls`, `concat`, `sdp`, `image2`, `lavfi`, etc. con mensaje claro.
- Tiempo límite por tarea y salida de error truncada.
- La interfaz solo reproduce el **proxy que genera nuestro motor**, nunca el original (Chromium no abre material externo).
Pruebas: (a) generar en la prueba un `.m3u8` renombrado `.mp4` que apunte a `http://127.0.0.1:<puerto>/x` con un servidor de escucha local propio: el contador de conexiones debe quedar en 0 y la importación debe fallar con error de formato; (b) mismo caso con `file:///` apuntando a otro archivo del PC; (c) archivo cuyo nombre empieza con `-`, contiene `concat:`, `|`, `'`, espacio y `ñ`.

### S-02 · Alto · Inyección en filtergraph / ASS / drawtext
Evidencia (scripts que el plan va a copiar a `motor/`):
- `_comun.py:36-39` `_escapar_ruta_filtro` solo escapa `\`, `:` y `'`. Dentro de comillas simples, `\'` no es un escape válido en ffmpeg (hace falta `'\''`), y no se tratan `,` `;` `[` `]` `=` ni `%`. Una carpeta de cliente con apóstrofo ("L'Oréal") ya rompe el filtro; un nombre malicioso puede cerrar la cadena y añadir filtros (`movie=`, `amovie=`, `sendcmd`, `drawtext=textfile=`, `subtitles=`) que leen archivos arbitrarios.
- `texto_gancho.py:67-95` y `subtitulos_ass.py:122-134` insertan texto (gancho, palabras de la transcripción, `font`) directamente en el `.ass`: `{\...}` (etiquetas de anulación), saltos de línea (crean líneas `Dialogue` extra) y comas en `Fontname` rompen el formato.
- `design.md` §4.3: `quality.denoise.filter: "hqdn3d"`, `sharpen.filter`, `white_balance.method` son cadenas del `style.json`. Si se interpolan en el grafo, un paquete de estilo ajeno puede inyectar filtros.
Requisito:
- Regla de diseño: **ningún texto proveniente de JSON, transcripción, nombre de archivo o argumento de CLI entra al grafo como cadena**. Nombres de filtro/método: enumeración cerrada del motor (el estilo solo elige una clave de la lista). Números: `float()`/`int()` y rango, luego formato propio.
- Archivos usados por filtros (`.ass`, fuentes, `.cube`, `.trf`): copiarlos a `work/` con nombre generado `[a-z0-9_]+` y lanzar ffmpeg con `cwd=work/` y rutas relativas: desaparece el problema de `C:` y apóstrofos.
- `ass_escape(text)`: neutraliza `{`, `}`, `\`, CR/LF y limita longitud; `Fontname` validado contra una lista de fuentes del paquete.
- Mantener `-filter_complex_script` / `-/filter_complex <archivo>` (ya usado, bien).
Pruebas (pytest, todo local): clips y carpetas llamados `a'b`, `a,b`, `a;b`, `a[0]b`, `a=b`, `100%`, `ñandú`, con 200 caracteres y con espacios finales; transcripción con `{\an9}`, `\N`, saltos de línea; `style.json` con `"filter": "hqdn3d,movie=..."` debe fallar la validación; el grafo generado se compara contra una plantilla esperada (snapshot) y se comprueba que solo contiene filtros de la lista permitida (analizar con un parser sencillo, no con regex del texto completo).

### S-03 · Alto · Confinamiento de rutas incompleto para Windows
Evidencia: `design.md` §7 dice "se resuelven y se comprueba que estén dentro de la raíz"; no cubre los casos propios de Windows. Una ruta UNC (`\\servidor\recurso`) hace que Windows intente autenticarse por red (fuga de hash NTLM) aunque ninguna librería "use internet". Las raíces vienen de `workspaces.json` (perfil de usuario, editable por cualquier proceso del usuario) y `project.json`/`style.json` viajan en repos/carpetas compartidas.
Requisito: `safe_join(root, rel)` único, con: rechazo de absolutas, UNC, prefijos `\\?\` y `\\.\`, letras de unidad, `:` (flujos NTFS alternos), segmentos `..`, nombres reservados (CON, NUL, COM1...), espacios/puntos finales y nombres 8.3 ambiguos; `realpath` y `commonpath` sobre la ruta resuelta (incluye junctions y enlaces simbólicos: **rechazar enlaces** dentro de proyectos y paquetes); comparación sin distinguir mayúsculas. Las raíces de espacios solo se aceptan si son carpetas locales de unidad fija (no de red) y se registran por diálogo nativo, no por texto de la interfaz. La CLI (`bmedit`, usada por agentes) aplica la misma regla.
Pruebas: tabla de rutas hostiles (`..\..\`, `C:\Windows`, `\\127.0.0.1\c$\x`, `x.mp4:stream`, `CON`, `a.mp4.`, enlace simbólico y junction dentro de `raw/` hacia fuera) que deben fallar; P4 (ningún acceso fuera del espacio activo) se prueba también con enlaces.

### S-04 · Alto (Fase 1) · Lanzador `Editar automatico.bat`
Evidencia: REQ-013 / Fase 1 tarea 7: arrastrar archivos sobre un `.bat` + menú + pregunta "s/n". En cmd, nombres con `%`, `^`, `!`, `&` o comillas se interpretan de formas inesperadas, sobre todo con `%*`, `set /p`, `call`, `echo` o expansión retardada.
Requisito: el `.bat` hace una sola cosa: `"<venv>\Scripts\python.exe" -I -m bmedit.launcher -- %*` (sin `setlocal enabledelayedexpansion`, sin `echo`/`call`/`for` con los nombres). Menús y preguntas se hacen en Python leyendo la entrada como datos. Lo mismo para `Abrir Editor.bat`.
Prueba: arrastrar archivos llamados `a&b.mp4`, `a%PATH%b.mp4`, `a^b.mp4`, `a!b.mp4`, `a'b.mp4`, `a b.mp4`, `ñ.mp4`, `a;b,c.mp4`; el resultado debe ser siempre el mismo y no ejecutar nada ajeno.

### S-05 · Alto · La garantía "cero red" hoy es una promesa de diseño sin imposición ni prueba suficiente
Evidencia: RNF-01 y `design.md` §7 piden una prueba "con el adaptador desactivado" y "con un proxy que registre". Desactivar el adaptador no demuestra que no haya intentos (fallan en silencio) y un proxy no ve lo que no lo usa. Hay además fuentes de red fuera de lo listado.
Requisitos, motor (Fase 1):
- Guardia de sockets al arrancar el motor: reemplazar `socket.socket.connect/connect_ex`, `socket.getaddrinfo`, `socket.create_connection` y la creación de sockets no `AF_UNIX`/no locales por funciones que lanzan error y escriben un evento de seguridad. Excepción única y explícita: ninguna.
- Variables fijas en el hijo: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`, `NO_PROXY=*`; los modelos se cargan por **ruta** con `local_files_only=True` (el spike usa `WhisperModel("medium")` por nombre y depende solo de la variable de entorno: pasar a ruta).
- Prueba canario: servidor de escucha local propio (127.0.0.1, puerto efímero) + pasada automática completa con material de prueba + entradas hostiles de S-01; contadores en cero. Más: instantánea de `Get-NetTCPConnection`/`netstat -ano` filtrada por el árbol de procesos durante la pasada (solo lectura): ningún `Established`, `SynSent` ni `Listen`.
- Imposición a nivel de sistema (propuesta; la decide Job, requiere administrador): regla de Windows Firewall de salida **bloqueada** para `python.exe` del venv, `ffmpeg.exe`, `ffprobe.exe` y `electron.exe`, con registro de paquetes descartados activado. Es la única forma de que un intento quede registrado y de que un componente futuro no pueda salir.
Requisitos, Electron (antes de Fase 2), además de lo ya listado en ADR-008:
- `session.setProxy({mode:'direct'})` y bandera `--no-proxy-server` (evita autodetección de proxy WPAD); `--host-resolver-rules="MAP * ~NOTFOUND"`; `--disable-background-networking`, `--disable-component-update`, `--disable-sync`, `--no-pings`, `--disable-domain-reliability`.
- Desactivar el corrector ortográfico o fijar sus diccionarios locales (Electron puede descargar diccionarios de un servicio externo si está activo).
- Desactivar WebRTC (`setWebRTCIPHandlingPolicy('disable_non_proxied_udp')` y denegar permisos), `crashReporter` sin iniciar, DevTools desactivadas en el paquete, `webviewTag:false`, `setPermissionRequestHandler`/`setPermissionCheckHandler` que niegan todo.
- El servidor de desarrollo de Vite/HMR (puerto local + WebSocket) existe solo en desarrollo; el build de producción no lo carga y una prueba lo comprueba.
- La regla `session.webRequest` que bloquea `http(s)/ws(s)` es defensa adicional, no la garantía principal.
Pruebas Electron (Playwright): página de prueba intenta `fetch`, `XMLHttpRequest`, `WebSocket`, `<img src=http://127.0.0.1:...>`, `navigator.sendBeacon`, `window.open`, `location=`, `<a target=_blank>`, arrastrar un enlace y cargar una fuente remota; el servidor de escucha local debe quedar en 0 y cada intento debe aparecer en el registro como bloqueado.

### S-06 · Alto · Cadena de suministro (se instala en la Fase 1)
Evidencia: ADR-009 y Fase 1 piden un venv propio "con versiones fijadas" y, en Fase 2, Electron + React + Vite + Zustand + TypeScript + Playwright. No hay lockfile, hashes ni plan de auditoría. El spike importa `psutil`, que no está en la lista de la Fase 1.
Requisito Python (Fase 1):
- Mostrar a Job la lista final (con transitivas) antes de instalar. Dependencias directas esperadas y sus transitivas relevantes: `faster-whisper 1.2.1` (trae `ctranslate2`, `av`/PyAV con sus propias bibliotecas de ffmpeg, `onnxruntime`, `huggingface_hub`, `tokenizers`), `numpy`, `jsonschema`, `pytest`, `psutil` si se usa.
- `requirements.lock` con hashes SHA-256 (`pip-compile --generate-hashes` o `uv pip compile --generate-hashes`), instalación con `pip install --require-hashes --only-binary=:all: --no-deps -r requirements.lock` y **un solo índice** (PyPI oficial, sin `--extra-index-url`: evita confusión de dependencias). `--only-binary` evita ejecutar `setup.py` de paquetes fuente.
- Ejecutar siempre `python -I` (ignora el directorio actual y variables `PYTHON*`).
- `pip-audit -r requirements.lock` antes de la firma (envía solo nombres y versiones a la base de vulnerabilidades; pedir OK de Job al ejecutarlo con internet). `bandit -r motor/` local para `shell=True`, `eval`, `pickle`, `yaml.load`, `subprocess` sin lista.
- Paquetes de mayor riesgo: `huggingface_hub` (capaz de red: bloqueado por S-05), `av` y `onnxruntime` (binarios grandes, superficie de análisis de medios), `imageio-ffmpeg` (trae un ffmpeg binario: fijar versión y hash, ver S-12), `ctranslate2` (binario nativo).
Requisito npm (Fase 2): `package-lock.json` confirmado en el repo; `.npmrc` con `save-exact=true` e `ignore-scripts=true`; instalar con `npm ci --ignore-scripts` y ejecutar a mano solo los pasos necesarios (descarga del binario de Electron, `esbuild`); `npm audit` y `npm audit signatures`; versión de Electron mantenida (sin autoactualización, el parche de Chromium es manual: revisar cada mes y tras cada aviso de seguridad). Fusibles de Electron: `RunAsNode` off, `EnableNodeCliInspectArguments` off, `OnlyLoadAppFromAsar` on, `EnableEmbeddedAsarIntegrityValidation` on, `GrantFileProtocolExtraPrivileges` off. Playwright descarga navegadores: usar el Chromium/Electron ya instalado y pedir OK antes de `npx playwright install`.
Aduana: cada paquete directo pasa por `scripts/auditar-repo.py` (es lo que exige `dev-security-rules.md` §1, y §5 exige OK de Job para instalar).

### S-07 · Medio · Separación entre la oficina de la agencia y la oficina FCB
Lo que está bien: un espacio abierto a la vez, estilos resueltos solo dentro de la raíz del espacio, registro de espacios fuera de los repos, P4.
Brechas:
1. Fase 1 tarea 4 dice que `gabriel-cache` se guarda en `marcas/cache/estilo-video/` **de la oficina**. Escribir en el repo de Caché desde una sesión de la agencia contradice la regla de `CLAUDE.md` (Caché y Zimaxx no se trabajan en este repo; si se piden aquí, confirmar). Decisión para Job: crear el paquete desde la carpeta de la oficina, o autorizar expresamente esa escritura. Hasta entonces, desarrollar con un estilo sintético.
2. P4 solo cubre referencias en `project.json`/`style.json`. Hay otros canales: caché de miniaturas y hojas de contactos, registro de recientes, perfil de Electron (`userData`: localStorage, IndexedDB, caché de Chromium), historial de deshacer, registros del motor y `settings.json`.
3. La app incluye `base-barketing` ("sin datos de clientes") pero el diseño de ejemplo cita marcas de Caché en `design.md` §4.3 y el boceto tiene `12-biblioteca-oficina-fcb.png`.
Requisito: (a) al cambiar de espacio, **terminar y relanzar** el proceso del motor con la raíz nueva como única raíz permitida (el confinamiento queda estructural, no una bandera); (b) todo caché derivado vive dentro de la carpeta del proyecto (`work/`), nunca en una carpeta global compartida; (c) Electron usa una partición de sesión distinta por espacio (`persist:ws-<id>`) o borra el almacenamiento al cambiar; (d) el nombre de espacio visible siempre y el color (ya previsto); (e) prueba automática "base limpia": recorrer `styles/` y `tests/` de la app y fallar si aparece cualquier nombre de cliente/marca. La lista de nombres se construye en la prueba a partir de las carpetas `clientes/*` y `marcas/*` de los espacios configurados, no se guarda en el repo de la app. Los fixtures de pruebas son sintéticos (como en el spike); ninguna prueba ni el repo de la app contiene material, voces ni guiones de Caché, Zimaxx ni de clientes.
Prueba extra: abrir espacio A, crear proyecto, cambiar a B, comprobar que no hay ningún proceso hijo con la raíz de A y que `style.list` no devuelve nada de A.

### S-08 · Medio · Electron: renderer e IPC (Fase 2)
Además de ADR-008:
- Inconsistencia: `design.md` §7 permite `media-src ... file: blob:` (el renderer podría reproducir cualquier archivo local) mientras ADR-008 pide protocolo propio restringido. Usar solo el protocolo propio (`bmedit-media://<id>`), con `protocol.handle`, soporte de rangos, resolución id → archivo dentro de la raíz activa y 403 para el resto. Quitar `file:` del CSP. Cargar la UI también desde un esquema propio, no `file://`.
- CSP completa: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'self'; media-src bmedit-media: blob:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'none'; frame-ancestors 'none'`. Sin `unsafe-inline` ni `unsafe-eval` (Vite en producción no los necesita).
- El renderer maneja **ids**, no rutas. La ruta de un archivo arrastrado se obtiene en el preload con `webUtils.getPathForFile` y se envía solo a `project.import` del main; el main valida contra S-01/S-03.
- Cada `ipcMain.handle` comprueba `event.senderFrame.url` (nuestro esquema) y valida el esquema del mensaje; el preload expone funciones concretas, nunca `ipcRenderer` ni un canal genérico.
- `will-navigate`, `will-redirect`, `setWindowOpenHandler` → negar; `will-attach-webview` → negar; `shell.openPath` solo sobre carpetas dentro de las raíces registradas; sin `shell.openExternal`.
- Transcripciones, ganchos y nombres de archivo son texto no confiable: se muestran con `textContent`/nodos de React, nunca `dangerouslySetInnerHTML`. Prueba: transcripción con `<img src=x onerror=...>` no ejecuta nada y no genera petición.
- Prueba de fusibles y de opciones de `webPreferences` (leerlas de la ventana creada y afirmar valores).

### S-09 · Medio · Modelos y binarios (descargas)
Lo que está bien: carpeta local, SHA-256 en `models.json`, `HF_HUB_OFFLINE`, nada se descarga sin OK de Job + aduana, preparar por USB/carpeta.
Requisitos:
- Verificar el SHA-256 **al cargar** (no solo al registrar) y guardar el resultado con fecha/tamaño para no re-hashear 1.5 GB cada vez; si no coincide, no cargar y avisar. La caché de Hugging Face del usuario (`~/.cache/huggingface`) la puede tocar cualquier programa: copiar el modelo aprobado a `%LOCALAPPDATA%/bmedit/models/<nombre>/` de solo lectura para el usuario de la app y cargar de ahí.
- El `models.json` (nombre, versión, URL oficial, tamaño, SHA-256) se commitea; el hash se toma de una fuente independiente de la descarga (p. ej. la API de Hugging Face del repo oficial o la página de la versión de GitHub), y se registra en `VENDORED.md`/`docs/seguridad/`.
- Fuentes oficiales únicamente: `Systran/faster-whisper-medium` (Hugging Face), `ggml-org/whisper.cpp` y `ggerganov/whisper.cpp` (modelos GGML), `xinntao/Real-ESRGAN`, `nihui/rife-ncnn-vulkan`, `ggml-org/llama.cpp`. Binarios con versión y hash fijados; nunca "latest".
- **M8 (whisper.cpp Vulkan)**: el spike halló que no hay binario oficial con Vulkan; compilar exige CMake, Visual Studio Build Tools y Vulkan SDK (instalaciones grandes de terceros) más el código fuente. Eso es una aduana en sí misma: fijar commit/etiqueta, leer el diff del código que se compila, compilar sin red, registrar hash del binario resultante. Recomendación: no adelantarlo si faster-whisper CPU ya cumple RNF-04 (0.72-0.85x medido); decisión de Job.
- Los formatos de modelo (GGML/GGUF, ncnn `.param/.bin`) los analiza código nativo: tratarlos como entrada no confiable, solo desde la ruta registrada y con hash verificado.
- `rembg` (Fase 4) descarga su modelo automáticamente al primer uso (a `~/.u2net`): proveer el modelo por adelantado y probar con la guardia de red activa; `HyperFrames`/`puppeteer`/`npx` descargan navegadores y tienen telemetría: ver S-16.

### S-10 · Medio · Paquetes de estilo, `.cube`, fuentes y estilo desde ejemplo
Evidencia: ADR-006 dice que los paquetes son "JSON + assets pequeños y pueden ir en git"; llegarán entre oficinas por `git pull` y, en Fase 3, se editarán desde la UI.
Requisito:
- `bmedit.style/1` con `additionalProperties: false`, tipos y **rangos** (tamaños, zoom, dB, listas con longitud máxima, colores `#RRGGBB`, ids `[a-z0-9-]+`); un valor fuera de rango se rechaza, no se "ajusta" en silencio; tamaño máximo del paquete y de cada archivo; extensiones permitidas (`.json .ttf .otf .png .wav .cube`); sin enlaces simbólicos; todas las rutas relativas dentro del paquete (S-03).
- Listas del estilo usadas en expresiones regulares (`fillers`, `keep_case`): `re.escape` y límite de longitud (evita ReDoS).
- `.cube`: leer con parser propio antes de dárselo a `lut3d` (tamaño `LUT_3D_SIZE` ≤ 65, número de líneas coherente, solo números y claves conocidas, máximo de bytes) y pasarlo por S-02 (copia a `work/` con nombre generado).
- Fuentes y PNG los interpreta código nativo (FreeType/libass/ffmpeg): aceptar solo desde paquetes ya presentes en el espacio (no importar fuentes sueltas de internet), con hash en `assets.json`.
- Importar un paquete de otra oficina (zip o carpeta) = acción explícita con aviso (ADR-006) y, si es zip, rechazar rutas con `..`/absolutas (zip-slip) y límites de tamaño/archivos.
- Estilo desde ejemplo (Fase 5): el video de referencia es entrada no confiable (S-01), se guarda en `referencias/`, y el `style.json` borrador nace marcado "sin revisar" y no se carga hasta que la persona lo guarda (ya en REQ-093).
Pruebas: paquete con valores fuera de rango, `fillers: ["(a+)+$"]`, `.cube` de 1 GB o con `LUT_3D_SIZE 100000`, fuente corrupta, symlink dentro del paquete, `"filter": "movie=..."`: todos rechazados sin cargar.

### S-11 · Medio · Canal stdio entre Electron y el motor
Lo que está bien (ADR-007): stdio en lugar de puerto, sin firewall, ningún otro proceso puede hablar con el motor, validación de esquemas en ambos sentidos, CLI sin RPC.
Requisitos:
- `child_process.spawn(python, ['-I','-m','bmedit.rpc'], {shell:false, cwd:<carpeta de la app>, env:<lista blanca>, windowsHide:true})`. Lista blanca de variables (`PATH` mínimo, `SYSTEMROOT`, `TEMP`, `HF_*`/`NO_PROXY` fijas, ruta de ffmpeg); no heredar tokens (`HF_TOKEN`, `GITHUB_TOKEN`, claves de nube) ni proxies.
- Protocolo: stdout solo para JSON Lines; las bibliotecas (tqdm, ctranslate2, ffmpeg heredando el handle) pueden imprimir ahí y corromper el canal: redirigir `sys.stdout` a stderr dentro del motor y usar un descriptor dedicado para el protocolo, y lanzar ffmpeg con `stdout=PIPE`/`DEVNULL`. Límite de tamaño por mensaje y por línea; mensaje inválido = error y cierre ordenado.
- Errores al renderer: mensaje corto y código; el rastreo de Python va al registro del proyecto, no a la pantalla.
- Si el main muere, el motor termina (detección de cierre de stdin) y no quedan procesos huérfanos; al cancelar un trabajo se mata el árbol (ffmpeg incluido) con objeto de trabajo de Windows.
- La CLI (para `video-strategist` y otros agentes) no tiene "argumentos libres para ffmpeg", ni `--exec`, ni acepta rutas fuera de las raíces (S-03). Los agentes reciben transcripciones y nombres como datos.
Pruebas: un modelo que imprime en stdout no rompe el protocolo; mensaje de 50 MB rechazado; matar el main deja 0 procesos hijos; el entorno del hijo no contiene variables fuera de la lista (volcar `os.environ` en una prueba).

### S-12 · Medio · Procedencia del ffmpeg
Evidencia: `_comun.py` llama a `ffmpeg` a secas (y `_detectar_gpu`, `jumpcut`), el spike usa 9.0.2 gyan "full", y RNF-06 dice que en la oficina se usa el de `imageio-ffmpeg`. En Windows, `CreateProcess` sin shell busca primero en la carpeta de la aplicación y en el directorio actual: un `ffmpeg.exe` colocado en una carpeta de clip/proyecto se ejecutaría.
Requisito: ruta absoluta de ffmpeg/ffprobe en la configuración del usuario (RNF-06), comprobada al arrancar contra un SHA-256 y una versión mínima registrados en `models.json`/`tools.json`; si no coincide, el motor no arranca y lo dice. Nunca resolver por `PATH` ni por el directorio actual. Origen del binario: sitio/proyecto oficial del ffmpeg elegido (versión fijada), registrado en `VENDORED.md`. ffmpeg y las bibliotecas de medios reciben archivos de terceros: actualizar la versión cuando salgan parches de seguridad (revisión periódica, sin autoactualización).

### S-13 · Medio · Registros y privacidad (RNF-08)
Requisito: registro global (`%LOCALAPPDATA%/bmedit/logs`) solo con ids de trabajo, dispositivo, duraciones, códigos de error y hash corto; **sin** texto de transcripción, textos de gancho, nombres de cliente ni rutas completas. El registro detallado (comandos de ffmpeg, rutas, motivos de cada corte) vive en `<proyecto>/work/` (queda en la carpeta del proyecto y fuera de git). Rotación por tamaño. Electron: `crashReporter` sin iniciar; sin volcados de memoria en carpeta global; el título de la ventana y la lista de recientes del sistema no incluyen nombres de cliente fuera del espacio activo. `settings.json` y `workspaces.json` solo guardan configuración y raíces. Prueba: pasada automática con una transcripción "centinela" (palabra única) y comprobar que no aparece en ningún archivo bajo `%LOCALAPPDATA%/bmedit` ni `%APPDATA%/bmedit`, solo dentro del proyecto.

### S-14 · Bajo · Licencias de sonidos, música y fuentes (ADR-012)
La política (`verified`/`declared`/`unknown`, P6, exclusión de la voz de Víctor) es correcta. Puntos a vigilar:
- Los 19 SFX están `declared` (Pixabay según `CREDITS.md`) y vienen de un repo sin archivo de licencia. La licencia de Pixabay, por lo que se sabe, no permite redistribuir los archivos sueltos como biblioteca; verificar el texto vigente cuando haya internet (NO verificado aquí). Incluirlos dentro de videos editados es un uso distinto a empaquetarlos en un paquete de estilo que se comparte. Para uso interno entre las dos oficinas ADR-012 lo acepta; si FCB Group se considera otra organización, aplicar la regla "solo `verified`" antes de compartir. Decisión de Job.
- Caveat, Virgil y LXGW WenKai: sin archivo de licencia junto a cada fuente; Virgil por confirmar (ya anotado). Inter y `bed.wav` (CC0) correctos.
- ffmpeg "full" de gyan es GPL: uso interno aceptable (RNF-09); al crear instaladores (Fase 8) o dar el programa a terceros, cumplir las obligaciones de la GPL (aviso y ofrecimiento de fuentes).
- Prueba: `assets.json` obligatorio con SHA-256; el empaquetador falla si hay un archivo sin entrada o `unknown`; añadir un control de que ningún `.wav` de `referencias-personas` (voz de personas) entra a un paquete.

### S-15 · Bajo · Higiene del repositorio
Estado actual: la carpeta no es un repo (`git init` está en la tarea 1 de la Fase 1, sin remoto), no hay `.gitignore` en la raíz; solo `spike/.gitignore` (ignora `media/` y `out/`).
Requisito: antes del primer `git add`, `.gitignore` raíz con: `.env*`, `*.pem`, `*.key`, `*.p12`, `credentials*.json`, `service-account*.json`, `node_modules/`, `dist/`, `out/`, `build/`, `*.log`, `last.err`, `raw/`, `work/`, `final/`, `thumbnails/`, `referencias/`, `models/`, `*.onnx`, `*.gguf`, `*.bin`, `*.mp4`, `*.mov`, `*.mkv`, `*.wav` (excepto una lista explícita de `!styles/**/sfx/*.wav` con entrada en `assets.json`), `*.trf`, `__pycache__/`, `.venv/`, `venv/`, `playwright-report/`, `test-results/`, y `spike/media/`, `spike/out/`. Añadir revisión previa al commit de tamaño (>5 MB por archivo requiere motivo) y de binarios inesperados. Preparar archivos **por nombre** (nunca `git add .`/`-A`). `git remote -v` debe ser un repo **privado** de Job; crear con `gh repo create --private` solo cuando Job lo ordene (no se ejecutó nada). Los PNG del boceto (`mockup/capturas/`) y `docs/` mencionan marcas de Caché: aceptable en repo privado de Job; si el repo se comparte con la oficina FCB o con terceros, revisarlos primero.

### S-16 · Bajo (futuro) · Fases 4-8
- Fase 4: HyperFrames (Node + Chrome headless, telemetría y auto-actualización de skills apagadas por `.claude/settings.json`; nunca `npx hyperframes skills update`) y `rembg` (descarga de modelo): ejecutar bajo la guardia de red y con la regla de firewall; plantillas PNG del paquete = entrada no confiable (S-10).
- Fase 6: Real-ESRGAN/RIFE ncnn-vulkan: binarios oficiales con versión y hash; modelos `.param/.bin` verificados; ejecutarlos con argumentos en lista y entradas/salidas en `work/`.
- Fase 7 (llama.cpp): las transcripciones son entrada no confiable para el modelo (inyección de instrucciones: "ignora lo anterior..."). Mantener "advisory" (ADR-004): el modelo no ejecuta herramientas ni escribe archivos, salida JSON validada por esquema, tiempos comprobados contra la transcripción real, sin acceso a red ni a otros proyectos. No usar Ollama como servicio residente (ya descartado).
- Fase 8: firma del instalador, ASAR con integridad, no incluir `.env`/rutas locales, SBOM (lista de dependencias) y revisión de licencias del paquete.
- "Extras en línea" (REQ-100): cualquier módulo futuro con red = nuevo ADR + aduana + OK de Job + regla de firewall distinta y visible; nunca en el mismo proceso del flujo principal.

---

## 3. Qué está bien en el plan (mantener)
- stdio en lugar de puerto local (ADR-007) y CLI sobre las mismas funciones.
- `raw/` inmutable con SHA-256 (P1), copiar en lugar de mover, exportar sin sobrescribir.
- ffmpeg con filtergraph desde archivo (`-/filter_complex`), evita límites de línea de comandos.
- Sin cuentas, sin telemetría, sin autoactualización, sin función en línea en el MVP; extras futuros aislados.
- Regla `unknown` = no se empaqueta (P6), voz de personas excluida, referencias fuera de paquetes (REQ-092).
- Lo que se descarga pasa por aduana + OK de Job; resultados de M8 anotados sin descargar nada.
- Un solo cliente del motor (main de Electron) con validación de esquemas.
- La vista previa usará el proxy generado por el motor (reforzar como regla, S-01).

## 4. Verificado y no verificado

Verificado (lectura): README, requirements, design, vision (no leído por completo), ADR-001, 003, 006, 007, 008, 009, 011, 012 completos; ADR-002, 004, 005, 010, 013, 014 por búsqueda de términos de seguridad; fases.md; `spike/RESULTADOS-fase0.md`, `spike/scripts/*`, `spike/.gitignore`; `_comun.py`, `texto_gancho.py`, `mezclar_sfx.py` y partes de `subtitulos_ass.py` de `cache-gabriel-edit-style` (base del motor); el boceto (`mockup/index.html`, `app.css`, `app.js`: sin URLs externas, solo `app.css` y `app.js` locales).
No verificado: no hay código de producto que auditar; no se ejecutó nada (ni instalaciones, ni `npm audit`/`pip-audit`, ni el escáner, ni pruebas de red); no se comprobó la licencia vigente de Pixabay ni las páginas de origen de los SFX; no se midió ninguna política de firewall; no se leyó el 100 % de `vision.md` ni de los scripts de Gabriel (`jumpcut.py`, `recortes_frascos.py`); no se probó el comportamiento real de ffmpeg 9.0.2 con listas `.m3u8` (la prueba S-01 lo confirmará; se asume el comportamiento documentado de ffmpeg); el comportamiento de dependencias futuras de Electron (diccionarios, proxy) se basa en documentación conocida y debe confirmarse con la prueba de S-05.

## 5. Decisiones que necesito de Job
1. ¿Autoriza la regla de Windows Firewall de salida bloqueada para el venv, ffmpeg y Electron (requiere administrador)? Recomendado.
2. `gabriel-cache`: ¿se crea desde la carpeta de la oficina FCB o se autoriza escribir ahí desde esta sesión?
3. ¿FCB Group cuenta como "otra organización" para ADR-012 (solo `verified`)?
4. M8 (compilar whisper.cpp con Vulkan): ¿se aprueba una aduana de CMake + Visual Studio Build Tools + Vulkan SDK, o se queda en CPU, que ya cumple RNF-04?
5. Lista final de paquetes Python de la Fase 1 antes de instalar (S-06).
