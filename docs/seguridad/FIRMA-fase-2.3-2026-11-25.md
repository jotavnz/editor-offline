# Firma de seguridad: Fase 2.3 (Nuevo video, Procesando, Revisión, Exportar; clip real por el canal; S-3..S-6, N-1..N-4) y spikes R5 / G

Fecha: 2026-11-25. Revisor: `security-guardian`. Exigida por las condiciones de las firmas 2.1 y 2.2 (S-3 bloqueaba el cierre de 2.3; nueva revisión cuando una ruta de clip real entrara por el canal).
Alcance: `git diff 4ccd3eb..1edd11d`: `52dd96b` (motor 2.3), `6e50340` (analizador de referencia R5, dependencias nuevas), `0850e85` (Calidad máxima, `enhance_ai.py`, pines en `tools.json`), `1edd11d` (app 2.3). Lectura completa de `motor/bmedit/{serve,auto,export,project,enhance_ai}.py`, `motor/bmedit/reference/*` (búsqueda de subprocesos, red y archivos), `app/src/main/{clips,controller,index,ui-store,security,engine-config}.ts`, `app/src/preload/index.ts`, `app/src/shared/ipc.ts`, pantallas nuevas (búsqueda de sinks XSS) y pruebas nuevas de ambos lados.
Fuera de alcance: `35c3671` (spike de empaquetado R8) y los cambios SIN confirmar que hay en el árbol de trabajo (otro agente conecta `style.fromReference` en `serve.py`, `controller.ts`, `ipc.ts`, `preload`): no están firmados y necesitan revisión propia (ver P-1 y P-2, que pasan a bloquear esa tarea).

## Veredicto: APROBADO CON CAMBIOS (2.3 queda firmada; sin Críticos ni Altos)

S-3 está cerrado de verdad: la página ya no puede llevar ninguna aprobación (esquema cerrado sin `approve`), el proceso principal pide una confirmación nativa modal con el nombre y la carpeta de destino, y solo entonces envía `approve:true`; rechazo, cierre o excepción del cuadro = nada exportado (pruebas unitarias y E2E). El canal de ruta real es correcto: la ruta sale del diálogo nativo del proceso principal o de `webUtils.getPathForFile` en el preload (un `File` fabricado por la página no tiene ruta y se rechaza), el proceso principal repite el formato (`looksLikeLocalPath`), el motor aplica la lista blanca S-1 y comprueba con ffprobe que hay video, y la página solo recibe un `clip_id` opaco de 96 bits; `job.start` vuelve a pasar `_check_clip` y el clip se copia a `raw/` con SHA-256. S-4, S-5, S-6 y N-1..N-4 están cerrados con pruebas, con un residuo de S-5 (P-4).

Hay 2 Medios nuevos, ambos del analizador de referencia (R5), que hoy solo corre por la línea de comandos: **deben resolverse antes de conectar el analizador a la app** (la tarea que está en curso en el árbol de trabajo) y antes de empaquetar el venv. No bloquean 2.4 si 2.4 no toca el analizador.

## Hallazgos nuevos

### Medio

**P-1. Siete dependencias Python nuevas tienen menos de 14 días (`motor/requirements.lock`, bloque "Reference analyzer").**
Fecha de publicación en PyPI (primer archivo de esa versión) frente a hoy 2026-11-25: `charset-normalizer` 3.5.3 (2026-11-23, 2 d), `decorator` 5.3.2 (11-21), `certifi` 2026.11.20 (11-20), `platformdirs` 4.14.8 (11-20), `cloudpickle` 3.1.3 (11-18), `narwhals` 2.29.0 (11-17), `opencv-python-headless` 5.1.0.95 (11-17). Las otras 23 tienen más de 14 días. Lo bueno: las 30 líneas llevan `--hash=sha256`, se instalaron con `--require-hashes --only-binary :all: --no-deps --no-index` desde un wheelhouse local, origen único PyPI, y ninguna de las 7 está retirada (`yanked=False`) ni tiene vulnerabilidades en la ficha de PyPI (consulta de metadatos, 0 en las 30). Es la misma regla que F-2 (firma 2.0), pero aquí se trata de código que corre en el motor, no de herramientas de desarrollo.
Arreglo: volver a fijar esas 7 a la versión anterior publicada antes de 2026-11-11 (son transitivas de `requests`/`pooch`/`numba`/`joblib`/`scikit-learn`/`scenedetect`; cualquier versión de las últimas semanas sirve) y repetir la comprobación cruzada de hashes; o que Job apruebe la excepción por escrito y se rehaga el bloque a partir del 2026-12-07. Además, `requests`, `urllib3` y `certifi` quedan instalados en el venv del motor solo porque `pooch` los pide: no se usan (la guardia de sockets lo cubre); anotarlo en `ENTORNO.md`.

**P-2. ONNX Runtime puede emitir telemetría ETW en Windows y nadie la apaga (`motor/bmedit/reference/texts.py`, `get_engine`).**
RapidOCR corre sobre `onnxruntime` 1.32.0. Las compilaciones oficiales de ONNX Runtime para Windows registran eventos de uso por ETW, que Windows puede enviar con sus datos de diagnóstico según la configuración del equipo; la guardia de sockets de Python y la regla de firewall de `python.exe` no los ven, porque no los envía el proceso del motor sino el servicio de diagnóstico de Windows. El contenido son metadatos de la sesión del modelo, no video ni texto del cliente, pero contradice "sin telemetría". Se comprobó que la función para apagarla existe en el venv (`onnxruntime.disable_telemetry_events` presente); NO se comprobó si el wheel de PyPI emite esos eventos.
Arreglo (una línea): llamar `onnxruntime.disable_telemetry_events()` en `get_engine()` antes de crear `RapidOCR` (y en cualquier otro uso futuro de `onnxruntime`, por ejemplo un filtro VAD), con una prueba que lo verifique simulando el módulo. Hoy `transcribe.py` usa `vad_filter=False`, así que el único uso es el analizador.

### Bajo

**P-3. La exportación no excluye `project.decide` ni `project.rerender` sobre el mismo proyecto (`serve.py` `m_export`, `m_project_decide`, `m_project_rerender`; `export.py`).**
`project.export` corre en su propio hilo; `decide` y `rerender` corren en el hilo lector y no saben que hay una exportación en curso. Secuencias posibles: (a) `decide` guarda las decisiones mientras `export_project` tiene una copia vieja de `project.json` y la guarda al final con `status: exported`: las decisiones de la persona se pierden sin aviso; (b) `rerender` pone `processing` y el trabajo renombra `work/draft.mp4` a `draft.prev.mp4` mientras se copia (en Windows el renombrado falla con el archivo abierto y el trabajo termina en error), y luego la exportación sobrescribe el estado. La interfaz no ofrece esas acciones durante la exportación, así que solo ocurre con un renderer manipulado o un fallo de interfaz; es integridad, no fuga. El motor tampoco exige `needs_render == false` para exportar (la interfaz sí lo exige y el cuadro nativo sigue siendo la decisión humana).
Arreglo: `self.busy_projects` (conjunto de ids) bajo `self.lock`: `m_export` lo marca antes del hilo y lo libera en `finally`; `decide`, `rerender` y una segunda exportación del mismo id devuelven `E_BUSY`. Opcional: `m_export` rechaza con `E_STATE` si `_needs_render(d)`. Prueba: con `exporting` simulado, `decide` y `rerender` dan `E_BUSY` y `project.json` no cambia.

**P-4. Residuo de S-5: los avisos del proyecto guardan mensajes de excepción sin redactar y llegan a la pantalla de Revisión (`auto.py` líneas 342 y bloque `except BaseException`; `Review.tsx` sección `warnings`).**
`_map_error` y las trazas ya pasan por `redact`, pero `run_auto` añade a `d["warnings"]` `f"Error: {type(e).__name__}: {str(e)[:300]}"` y `"No se pudo generar el informe: …{str(e)[:200]}"`. Un `OSError` lleva la ruta absoluta (con la carpeta del cliente); `project.get` la devuelve y `Review.tsx` la pinta (texto escapado, sin XSS). `redactPaths` del proceso principal solo se aplica a errores, no a `warnings`, `checks[].detail` ni `fallbacks`.
Arreglo: mover `redact` a `paths.py` y usarlo en esos dos puntos de `auto.py`; segunda barrera en `Controller.projectView`: `warnings.map(redactPaths)`, igual para `checks[].detail` y `fallbacks`. Prueba: un trabajo que falla con `FileNotFoundError` de ruta absoluta deja un aviso sin `X:\` y el `project.get` del controlador tampoco lo contiene.

**P-5. Ventana entre la comprobación del clip y su copia (`serve.py` `m_job_start` → `auto.run_auto` → `project.import_clip`).**
`_check_clip` se aplica al encolar; la copia a `raw/` ocurre cuando el trabajo arranca, que puede ser minutos después (cola de hasta 20). `import_clip` solo vuelve a mirar `\\`, `//`, existencia y que el último componente no sea enlace: una carpeta padre sustituida en ese intervalo por una unión o un symlink de directorio (un symlink sí puede apuntar a UNC, aunque crearlo exige privilegio o modo desarrollador) no se detecta. Requiere escritura del mismo usuario en la carpeta del clip; riesgo bajo.
Arreglo: mover `_check_clip` a `paths.py` (p. ej. `check_clip_path`) y llamarlo también al principio de `import_clip`, justo antes de `probe_summary`/`copyfile`.

**P-6. Separación agencia / FCB en la entrada de clips (`clips.ts` `ClipStage`, `controller.ts` caso `workspace.open`; `serve.py` `m_clip_check`/`m_job_start`).**
Los clips preparados no están atados al espacio: un `clip_id` obtenido con la agencia abierta sigue sirviendo tras cambiar a la oficina FCB (y al revés). Y el motor no comprueba si el clip elegido está dentro de la raíz del OTRO espacio: se puede, por error, importar material crudo de un cliente de la agencia en una marca de FCB a través del diálogo. Es una decisión de la persona con un diálogo nativo, por eso Bajo, pero contradice "separación por diseño".
Arreglo: `ClipStage.clear()` al abrir otro espacio (en `workspace.open` del controlador); en el motor, si `realpath(clip)` está dentro de la raíz de un espacio distinto del abierto, rechazar con `E_PATH` ("este clip pertenece al otro espacio: cópielo fuera primero") o al menos devolver un aviso que la interfaz muestre. Prueba unitaria en ambos lados.

### Informativo

**P-7. Diálogos nativos sin gesto del usuario.** `pickClips` y `exportProject` abren un cuadro nativo cada vez que la página los llama, aunque nadie haya pulsado nada. La decisión sigue siendo humana (el cuadro muestra proyecto y destino, el botón por defecto es Cancelar), así que no hay derivación de S-3; solo cansancio de diálogos con un renderer manipulado. Opcional: en el preload, llamar solo si `navigator.userActivation.isActive`.

**P-8. Calidad máxima (`enhance_ai.py`, `tools.json`).** Revisado: comandos como listas sin shell vía `proc.run`/`proc.run_ffmpeg`, ejecutables por ruta absoluta, carpeta temporal privada como `cwd`, modelos de una enumeración cerrada, SHA-256 de exe, `vcomp140.dll` y modelos usados, carpeta sin enlaces ni ejecutables no fijados, rutas de entrada absolutas (nunca empiezan por `-`), el concat de ffmpeg con `-safe 1` y lista generada por el propio motor. Sin inyección posible por nombres de archivo. Residuos: (1) los hashes son de confianza en el primer uso (las publicaciones de 2022 no tienen digest publicado y los exe no están firmados); (2) `BMEDIT_REALESRGAN`/`BMEDIT_RIFE` permiten cambiar la carpeta (siguen valiendo los pines; la app no pasa esas variables); (3) `_check_folder` mira solo extensiones ejecutables, como S-7 (un `.manifest` suelto no se rechaza); aceptar solo los nombres de `files`; (4) las reglas de firewall de los dos exe están en `reglas-firewall.ps1` pero dependen de que Job las aplique (como F-1). No está conectado a la app.

**P-9. Varios.** (1) `rerender` reutiliza `work/words.json` sin tope de tamaño ni esquema (mismo supuesto de escritura local que S-4; añadir tope de 20 MB y validar tipos). (2) `m_project_rerender` comprueba la existencia de `pr.dir / sources[0].path` sin `safe_join` (solo `is_file`; el uso real va por `proj.path`, que sí confina): usar `pr.path(...)`. (3) El informe `.md` del analizador incluye texto OCR de la referencia (sin caracteres de control); si algún día se muestra en la app, como texto, nunca como HTML. (4) `MediaRegistry` tiene tope de 500 ids: con bibliotecas grandes, carátulas y hojas de contacto pueden desalojar el id del video en reproducción (funcional, no de seguridad).

## Comprobaciones pedidas

### Canal de ruta real (¿puede la página influir en una ruta?)

| Punto | Resultado | Evidencia |
|---|---|---|
| Origen de la ruta | Solo `dialog.showOpenDialog` (proceso principal) o `webUtils.getPathForFile` en el preload, mundo aislado. La página no tiene `ipcRenderer` ni canal genérico; `dropClips` solo acepta objetos `File`, y un `File` creado por la página da ruta vacía y se rechaza | `index.ts pickFiles`, `preload dropClips`; E2E "a dropped File…" (`inventado.mp4` → `E_PATH`) |
| Lo que recibe la página | `clip_id` aleatorio de 96 bits (`randomBytes(12)`), nombre de archivo (sin carpeta), tamaño, duración, dimensiones. `job.startAuto` acepta `clip_id` u `source:'test_clip'`, nunca una ruta; un id inventado da `E_NOT_FOUND` | `clips.ts`, `ipc.ts`, `controller.startAuto`; E2E |
| Segunda barrera en main | `looksLikeLocalPath`: letra de unidad + separador, sin `\0`, sin dobles separadores, sin `:` después de la unidad, ≤ 1024 | `clips.ts`; `flow.test.ts` (lista hostil) |
| Autoridad | Motor: `_check_clip` (S-1) en `clip.check` y otra vez en `job.start`; ffprobe exige pista de video | `serve.py`; `test_serve_app`, unitarias del controlador |
| Enlaces / uniones | Rechazados en cada componente al comprobar; ventana hasta la copia: P-5 | |
| Nombres de clip o de proyecto | El nombre del clip solo se muestra (React lo escapa); en `raw/` se usa `sanitize_filename`. El nombre del proyecto es un slug validado en renderer, main y motor (`check_slug`), y la carpeta se crea con `safe_join` desde la raíz del espacio: sin travesía posible | `project.py`, `ipc.ts` |
| Mensajes con rutas | Redactados en motor (`_map_error`, trazas) y en main (`toError`, `job.error`); residuo en avisos: P-4 | `test_s5_…`, `controller.test` |

### S-3: confirmación de exportar

Cerrado. `RENDERER_PARAMS['project.export']` es `obj({project_id})` cerrado: cualquier `approve` (true, false, 'yes', 1) da `E_INVALID_PARAMS` sin abrir el cuadro. `Controller.exportProject` comprueba el estado (`draft`/`reviewed`), muestra `dialog.showMessageBox` modal sobre la ventana con slug y destino absoluto (el destino no vuelve a la página), botón por defecto y de cancelación = "Cancelar", `noLink`; solo `response === 0` envía `approve:true`. Un cuadro que lanza excepción no exporta; dos confirmaciones no se solapan (`exportPending`). El motor sigue exigiendo `approve === true`. No hay ningún atajo en el código de producto: los cuadros solo se sustituyen en las pruebas E2E (`app.evaluate` sobre `dialog`), no por variables de entorno. Pruebas: 5 unitarias (`controller.test.ts`, bloque S-3) y E2E `export: S-3, the page cannot approve…` (rechazo, intento directo con y sin bandera, confirmación).

### Validación de los métodos IPC nuevos

| Método | Renderer → main | Motor | Respuesta a la página |
|---|---|---|---|
| `clips.pick` | `obj({})` | `clip.check` por ruta | `ClipsResult` sin rutas |
| `clips.drop` | `paths`: ≤ 20 cadenas de 1..1024; `unreadable` 0..20 | `clip.check` | idem |
| `clips.forget` | `clip_id` `^[a-f0-9]{24}$` | no llega | booleano |
| `job.startAuto` | `clip_id` o `test_clip` (exactamente uno), slugs, `hook_text` sin controles ni sustitutos (S-9) | `job.start` con esquema propio | `job_id` |
| `project.decide` | UUID + ≤ 200 decisiones `{id:^p[0-9]{1,6}$, status∈3}` | mismo esquema (prueba `test_decide_schema_is_closed`), ids desconocidos → `E_NOT_FOUND`, estado comprobado bajo lock | propuestas reconstruidas por claves |
| `project.rerender` | UUID | estado, clip en `raw/`, restaura el estado si se cancela en cola (prueba) | `job_id` |
| `project.export` | UUID (sin `approve`) | ver S-3 | `final` como id de medio, `package.rel` |

`ENGINE_RESULT` nuevo (`clip.check`, `project.decide`, `project.rerender`, campos nuevos de `project.get`/`project.list`) valida tipos y longitudes; las referencias de archivo (`poster`, hoja de contacto) se convierten a ids `bmedit-media://` en main y el `abs` no sale de main. La CSP añade `img-src bmedit-media:` (necesario para carátulas; la prueba F-9 compara la cadena exacta nueva). Lista exacta de funciones del preload actualizada a 23 en las dos E2E.

### Subprocesos en `enhance_ai.py` y `reference/`

Sin `shell=True`, sin `os.system`, sin cadenas de comando: todo pasa por `proc.run`/`proc.run_ffmpeg` (entorno mínimo, lista blanca de protocolos `file,pipe`, entradas `file:`). El analizador decodifica con ffmpeg y entrega arreglos de numpy a OpenCV, PySceneDetect y librosa (ninguno abre el archivo); los modelos OCR se cargan por ruta tras comprobar su SHA-256 (`PINNED_MODELS`); `parse_cube` es estricto y con tope de tamaño. Ver P-8.

### Dependencias pip nuevas

30 líneas con hash, origen PyPI, instalación sin red desde wheelhouse. Red: `pooch` solo descarga si se llama `librosa.ex()` (no se llama); `numba` cachea en disco local, sin red; scikit-learn, scenedetect, opencv-headless, shapely, pyclipper, soundfile y soxr no abren red; `rapidocr-onnxruntime` 1.4.4 trae los modelos en el wheel (las versiones 2.x/3.x sí descargan: no actualizar sin revisión). El informe dice que la prueba `test_runs_with_the_socket_guard_installed` exige cero conexiones bloqueadas. Hallazgos: P-1 (edad) y P-2 (telemetría ETW de ONNX Runtime).

## Estado de S-1..S-10, N-1..N-4

| Id | Estado | Evidencia |
|---|---|---|
| S-1 | CERRADO, incluida la condición de 2.3 | Ruta por diálogo/`webUtils`, formato repetido en main, `clip.check`, copia a `raw/` con SHA-256; residuo P-5 |
| S-2 | CERRADO (2.2) | sin cambios |
| S-3 | CERRADO | ver arriba |
| S-4 | CERRADO | `safe_join` de `final` y `work/draft.mp4` en `m_export`; `is_reparse` de 7 rutas en `export_project`; `exporting` impide cambiar de espacio; pruebas con unión NTFS real y con `exporting` simulado. Concurrencia por proyecto: P-3. El tiempo de 300 s del cliente no cambió (sin efecto de seguridad) |
| S-5 | CERRADO con residuo P-4 | `redact` en `_map_error` y trazas, `redactPaths` en main, `engine.log` rota a `engine.log.1` al pasar 1 MB durante la sesión |
| S-6 | CERRADO | `MAX_QUEUE = 20` (`E_BUSY`), `MAX_FINISHED_JOBS = 200`; prueba `test_s6_…` |
| S-7 | ABIERTO (Bajo) | sin cambios en `whispercpp.py`; mismo patrón en `enhance_ai` (P-8) |
| S-8 | ABIERTO (Bajo) | sin cambios en la cadena `'C:\Windows'`; `BMEDIT_IPC_FAKE_ASR` ahora admite `proposals`, siempre con `--dev` y sin empaquetar |
| S-9 | CERRADO en la app | patrón sin controles ni sustitutos en `RENDERER_PARAMS`; falta el mismo patrón en el esquema del motor (Bajo, sin efecto con la app actual) |
| S-10 | CERRADO (1) | `running` se llena al responder `job.start` y `project.rerender` |
| N-1 | CERRADO | `statSync` > 16 KB → valores por defecto; prueba |
| N-2 | CERRADO | `uiSet` solo acepta `null` o el espacio abierto, `kind`/`label` del motor, `remember:false` → `null`; prueba |
| N-3 | CERRADO | todos los botones deshabilitados con cualquier apertura en curso; `loadSeq++` y `setProjects(null)` antes del `await`; prueba de pantalla |
| N-4 | CERRADO | `toError` y `job.error` redactados en main; pruebas; residuo P-4 |
| F-1 | Pendiente de Job | firewall de `whisper-cli.exe`; ahora también `realesrgan-ncnn-vulkan.exe` y `rife-ncnn-vulkan.exe` |

## Qué hay que arreglar y cuándo

- **Antes de conectar el analizador de referencia a la app (tarea en curso) o de empaquetar el venv:** P-1 y P-2.
- **Antes de cerrar 2.4 (Revisión con decisiones, que usa `decide`/`rerender`):** P-3 y P-4 (pocas líneas cada uno).
- **Programar sin bloquear:** P-5, P-6, S-7, S-8, S-9 (motor), P-7..P-9.
- **Revisión propia:** el trabajo sin confirmar de `style.fromReference` (otro canal que llevará una ruta real de la persona: debe reutilizar el mismo patrón diálogo → main → `_check_clip` → id opaco) y `35c3671` (empaquetado).

## Verificado

- `git diff 4ccd3eb..1edd11d` de motor, app y pruebas; lectura completa de los archivos listados en Alcance.
- Búsqueda de sinks XSS en `app/src` (sin `dangerouslySetInnerHTML`, `innerHTML`, `eval`; los `href` dinámicos usan UUID validados; `src` solo `bmedit-media://` emitidos por main).
- Que ningún stub de diálogos existe en código de producto (solo en `tests/e2e`).
- Fechas de publicación, estado retirado y vulnerabilidades de las 30 dependencias nuevas en la API pública de PyPI (solo nombres y versiones).
- `onnxruntime` 1.32.0 en el venv expone `disable_telemetry_events`.
- Pruebas del motor en una copia limpia de `1edd11d` (git worktree aparte, sin tocar el árbol de trabajo): 281 pruebas, 1 fallo y 4 errores, **todos por choque con otra ejecución simultánea de la suite** (otro agente la lanzó mientras corría): `FileExistsError` en `%TEMP%\bmedit-tests\serve-e2e`, clip de prueba borrado ("El clip no existe… zumbido.mp4"), cola vacía y menú del lanzador con 2 proyectos de más. Ninguno toca la lógica revisada. Esta ejecución NO cuenta como evidencia; vale la del coordinador en `1edd11d` (motor 284 OK; app 142 unitarias + 49 E2E OK), que este revisor no repitió. Informativo: las pruebas del motor usan una carpeta fija `%TEMP%\bmedit-tests`, así que dos ejecuciones a la vez se pisan; una carpeta única por ejecución (`tempfile.mkdtemp`) evitaría falsos fallos.

## No verificado

- Pruebas de la app (unitarias y E2E): no se ejecutaron para no chocar con otro agente que trabaja en el mismo repositorio; se toman las cifras del coordinador. Suite del motor: ejecución propia invalidada por el choque (ver arriba).
- Si el wheel de `onnxruntime` de PyPI emite eventos ETW en este equipo (P-2).
- `pip-audit` (no instalado; habría que enviar la lista a un servicio externo); `npm audit` (el lockfile de npm no cambió en este rango).
- Comportamiento real de `webUtils.getPathForFile` con archivos arrastrados desde OneDrive o desde un recurso de red (se razona que dan ruta UNC o marcador de nube y se rechazan).
- Binario empaquetado, firewall (F-1) y reglas de los dos exe nuevos.
