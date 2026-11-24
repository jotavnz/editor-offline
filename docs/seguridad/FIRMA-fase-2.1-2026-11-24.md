# Firma de seguridad: Fase 2.1 (IPC por stdio entre Electron y el motor Python)

Fecha: 2026-11-24. Revisor: `security-guardian`. Exigida por la firma 2.0 (condición 5) y ADR-016.
Alcance: estado confirmado en git `585e09d` (incluye `7e86791` motor y `ddaaa01` app). Se leyó con `git show`: `motor/bmedit/{serve,paths,schema,proc,export,jobqueue,whispercpp}.py`, `app/src/{main,preload,shared}/*`, pruebas de ambos lados, `package-lock.json`, `.gitignore`. El árbol de trabajo tiene cambios sin confirmar de la tarea 2.2 (controller, index, preload, ipc): quedan fuera de esta firma y exigen revisión propia si tocan rutas, medios o el canal de exportar.

## Veredicto: APROBADO CON CAMBIOS

El diseño es correcto: el motor valida cada petición contra esquemas cerrados, el renderer solo tiene 15 funciones concretas (cada una atada a un canal fijo, sin canal genérico), las rutas absolutas nunca llegan a la página, `bmedit-media://` sirve solo ids opacos del espacio abierto, el hijo se lanza sin shell, con rutas absolutas y entorno mínimo, y las banderas de desarrollo no pueden activarse desde el renderer. No hay hallazgos Críticos ni Altos. Se firma con 3 cambios Medios: S-1 y S-3 antes de cerrar la tarea 2.3 (cuando una ruta de clip real entre por el canal), S-2 antes de cerrar 2.2. Los Bajos son recomendaciones.

## Hallazgos

### Medio

**S-1. `_check_clip` deja pasar rutas de red con prefijo NT `\??\UNC\...`, unidades de red mapeadas y flujos NTFS (`motor/bmedit/serve.py`, función `_check_clip`).**
Evidencia (ejecutado hoy en local, solo comprueba la función, sin tocar red real): `os.path.isabs(r"\??\UNC\x\y.mp4")` es `True` en Python 3.11.9 y `_check_clip(r"\??\UNC\127.0.0.1\nada\x.mp4")` llega a la comprobación de existencia (`FileNotFoundError`) en vez de rechazarse con `PathError`; lo mismo `\??\C:\...`. La guardia solo mira `\\` y `//`. Un `.mp4` en un recurso compartido SMB hostil, abierto por ffprobe/ffmpeg, provoca una conexión SMB saliente del sistema operativo (filtración de hash NTLM); la guardia de red de Python (`guard.install`) no cubre SMB. Además: una unidad mapeada de red (`Z:\...`) no se rechaza (sí lo hace `check_local_root` para raíces), `C:\x\a.txt:s.mp4` pasa la extensión (flujo alterno NTFS), y solo se comprueba que el último componente no sea enlace (una junction en una carpeta padre sí se sigue; es lectura de un clip que la persona eligió, riesgo bajo).
Hoy NO es explotable desde la interfaz: el renderer solo puede pedir `test_clip` (`RENDERER_PARAMS['job.startAuto'].source = lit('test_clip')`) y el controlador fuerza `source:{kind:'test_clip'}`. Se vuelve explotable cuando la tarea 2.3 pase una ruta real.
Arreglo: reemplazar `_check_clip` por una validación en lista blanca: `re.fullmatch(r"[A-Za-z]:[\\/](?!.*[\\/]{2}).+", path)` (solo unidad con letra), rechazar cualquier `\\`, `//`, `\??\`, `:` más allá de la posición 1, `\x00`, y los segmentos que rechaza `paths._check_segment`; después comprobar `GetDriveTypeW(unidad) != DRIVE_REMOTE` (reutilizar la lógica de `check_local_root`) y `os.path.realpath(path)` con la misma unidad y `is_reparse` en cada componente. Añadir a `test_job_start_path_escape_and_bad_input_attempts`: `\??\UNC\h\s\x.mp4`, `\??\C:\x.mp4`, `C:\x\a.txt:s.mp4`, `Z:\x.mp4` con Z: de red (puede simularse parcheando `GetDriveTypeW`). En 2.3 la ruta debe venir de un diálogo de archivos del proceso principal (`dialog.showOpenDialog`) o de `webUtils.getPathForFile`, nunca de texto libre del renderer, y el principal vuelve a comprobar el formato antes de enviarla.

**S-2. Bucle de reinicios sin tope si el motor cae justo después del `hello` (`app/src/main/engine.ts`, `launch()` y `onExit()`).**
`this.failures = 0` se restablece en cada `hello` correcto; si el motor arranca, responde `hello` y muere (por ejemplo una petición que lo tumba, reenviada por la interfaz tras `onReady`), la secuencia es: reinicio a 250 ms, `hello`, caída, `failures=0`, reinicio a 250 ms... indefinidamente, ~4 arranques de Python+numpy por segundo, perdiendo cada vez los trabajos. La prueba existente solo cubre morir antes del `hello` (`--die-on-start`).
Arreglo: restablecer `failures` solo tras un periodo estable (p. ej. 60 s en estado `ready` con un temporizador que se cancela en `onExit`), o contar caídas en una ventana (más de 5 en 10 min: estado `down` y mensaje a la persona). Prueba nueva en `engine.test.ts` con un motor falso `--die-after-hello` que debe terminar en `down`.

**S-3. "approve" es una constante, no una aprobación (`preload/index.ts`, `controller.ts`, `ipc.ts`).**
`exportProject` envía `approve: true` fijo, el esquema del renderer es `lit(true)` y el controlador lo repite. El motor exige `approve === true`, pero quien llama (cualquier código del renderer) lo escribe siempre: la "aprobación explícita de la persona" (REQ-060) depende solo de que la interfaz muestre el botón. Un fallo de la interfaz o código inyectado en el renderer exporta a `final/` sin gesto humano. Impacto acotado: solo escribe dentro del proyecto del espacio abierto, y mueve la versión previa a `final/_anteriores/` (no pierde nada); la CSP estricta reduce la probabilidad.
Arreglo: confirmación en el proceso principal, no en el renderer: en `Controller.call('project.export')` mostrar `dialog.showMessageBox` (modal sobre la ventana, con el nombre del proyecto) y solo si la persona pulsa "Exportar" enviar `approve:true`; en caso contrario devolver `E_APPROVAL_REQUIRED`. Alternativa equivalente: el renderer pide `export.prepare` y recibe un token de un solo uso y 30 s que main solo emite desde un evento de usuario (`event.sender` con gesto reciente) y `project.export` lo consume. Prueba: la E2E "approve and export" debe aceptar el cuadro; una llamada directa sin cuadro no exporta.

### Bajo

**S-4. Exportación: ruta y concurrencia (`serve.py` `m_export`, `export.py`).** `export_project` crea `final/` y lee `work/draft.mp4` sin pasar por `safe_join`/`is_reparse` (solo se confinó la carpeta del proyecto en `project_by_id`); una junction plantada en `final/` o `work/` desviaría la escritura (requiere escritura del mismo usuario en el espacio). `m_export` es un método con hilo propio y no cuenta como trabajo: `workspace.open` puede cambiar `self.ws` durante una exportación y `self.rel(...)` calcularía rutas relativas contra la raíz nueva. El cliente da 300 s y el motor no tiene tope: tras el tiempo agotado la respuesta llega con id desconocido (`protocolErrors++`) y la interfaz podría reexportar (el semáforo `export` las serializa, y el estado `exported` no impide una segunda). Arreglo: `safe_join(ws.root, rel(proj.dir)+"/final")` y `/work/draft.mp4` antes de usarlos; contar la exportación en `self.running`-like (`self.exporting`) y que `m_ws_open` devuelva `E_BUSY` mientras exista; no reducir el tiempo del cliente por debajo de lo medido.

**S-5. Registro y mensajes de error con rutas (`index.ts` `engineLogger`, `serve.py` `_map_error`).** `engine.log` (en `userData`, 1 MB) solo se recorta al arrancar; en una sesión larga con un motor ruidoso crece sin límite. Las trazas (`traceback.format_exc()` de `E_INTERNAL`) y los mensajes `E_NOT_FOUND`/`E_PATH` (`str(e)` de excepciones del sistema, hasta 300 caracteres) incluyen rutas absolutas y nombres de cliente; esos mensajes llegan también al renderer como `error.message`, lo que contradice la regla "el renderer nunca ve una ruta absoluta" (solo para errores; los resultados sí están limpios: `ENGINE_RESULT` reconstruye por claves declaradas). No se envía nada fuera del PC. Arreglo: en `_map_error` sustituir cualquier ruta absoluta por el nombre de archivo (`re.sub(r"[A-Za-z]:[\\/][^'\"]*", "<ruta>", msg)`), recortar el registro durante la sesión (cada N escrituras o rotar a `engine.log.1`). El registro no contiene contenido de clientes: `hook_text`, palabras ni transcripciones no se registran; las trazas sí pueden nombrar archivos.

**S-6. Cola sin tope (`serve.py` `m_job_start`).** Un renderer comprometido (o un bucle de interfaz) puede encolar trabajos indefinidamente (`self.queue` y `self.jobs` crecen). Arreglo: máximo 20 en cola (`E_BUSY`) y conservar solo los últimos 200 terminados en `self.jobs`.

**S-7. Carpeta de whisper.cpp: solo se vigilan extensiones (`whispercpp.py` `_check_folder`).** No se rechazan subcarpetas ni `whisper-cli.exe.local` (redirección de DLL de Windows), `.manifest` ni nombres sin extensión. Arreglo: aceptar únicamente los nombres de `pins["files"]` y rechazar cualquier otra entrada, carpeta incluida. Residual (F-5): la huella por (tamaño, mtime) permite a quien escriba en `%LOCALAPPDATA%\bmedit` reponer la fecha tras cambiar un `.dll` ya verificado en el proceso; mismo supuesto de amenaza que ya se aceptó.

**S-8. Dos nociones de "dev" y una cadena mal escapada.** (a) La interfaz usa `dev = ELECTRON_RENDERER_URL válido`, el motor usa `dev = !app.isPackaged` (`engine-config.ts`): una ejecución sin empaquetar y sin Vite (como la copia `.hardened-electron/`) lanza el motor con `--dev` y pasa `BMEDIT_IPC_FAKE_ASR` si el entorno la define. En el binario empaquetado (`isPackaged === true`) ambas quedan apagadas y no hay forma de activarlas desde el renderer ni desde variables de entorno (`app.isPackaged` no es modificable por entorno). Arreglo: usar el mismo criterio para ambas, y rechazar `BMEDIT_IPC_FAKE_ASR` salvo con una variable explícita de pruebas más `!isPackaged`. (b) `engine.ts` `kill()`: `'C:\Windows'` en una cadena JS pierde la barra (`C:Windows`); solo afecta al respaldo cuando `SYSTEMROOT` no existe (nunca en Windows). Escribir `'C:\\Windows'`.

**S-9. `hook_text` sin límite de caracteres (`serve.py` esquema `job.start`, `ipc.ts`).** Solo `maxLength 200`; admite sustitutos Unicode sueltos (hacen fallar la serialización y el trabajo termina en `E_INVALID`, sin caída) y caracteres de control. El texto va a un `.ass` y a `project.json`; no se verificó el escape de llaves `{\...}` de ASS en el render (fuera de esta fase). Arreglo: rechazar `[\x00-\x08\x0b-\x1f\ud800-\udfff]` en el esquema del motor y en `RENDERER_PARAMS`.

**S-10. Informativos.** (1) `Controller.running` solo contiene trabajos que ya emitieron `progress`: un trabajo en cola cuando cae el motor no recibe `job.error` y la interfaz lo espera para siempre; poblar el conjunto al responder `job.start`. (2) `taskkill /PID <pid> /T /F` usa ruta absoluta `System32\taskkill.exe`, `shell:false` y solo el árbol del hijo; queda una ventana minúscula de reutilización de PID si el hijo ya salió entre la comprobación y la llamada; aceptable. (3) `python.exe` del venv en `%LOCALAPPDATA%` no tiene huella fijada (ffmpeg y whisper sí); en la Fase 8 el motor debe ir embebido en la instalación, con la misma regla de firewall. (4) `MediaRegistry.setRoot` confía en la raíz que reporta el motor (ya validada por `check_local_root`); añadir un rechazo de UNC/relativa en el proceso principal costaría dos líneas.

## Protocolo: resultado por ataque

| Ataque | Resultado | Evidencia |
|---|---|---|
| Línea de más de 1 MB | Rechazada (`E_TOO_LARGE`), se drena y el flujo sigue; el cliente descarta también líneas >1 MB del motor | `serve.run/_drain_line`; `test_oversized_line...`; `engine.test` |
| JSON mal formado, UTF-8 inválido, `NaN`, 20 000 `[` | `E_BAD_JSON` sin caída (RecursionError capturado) | `test_malformed_and_hostile...` |
| Método desconocido / no cadena / `__import__` | `E_UNKNOWN_METHOD`; solo hay un diccionario cerrado de 14 métodos | idem |
| Confusión de tipos (`id` cadena, booleano, float, negativo, `params` lista, campos extra) | `E_BAD_REQUEST`/`E_INVALID_PARAMS`; `bool` no pasa por `integer` | `schema.py`, pruebas |
| Escapes de ruta (`..`, `\n` final, UNC, `\\?\`, ADS, enlaces) en identificadores | Imposible: los ids son slug (`\Z`) o UUID; las rutas se derivan del espacio abierto con `safe_join` (sin `..`, `:`, nombres reservados, enlaces) | `paths.py`, `serve.py` |
| Escape en la ruta del clip | `\\`, `//`, `\\?\`, relativa, extensión: rechazados. `\??\UNC\`, unidad de red, ADS: NO (S-1) | prueba ejecutada |
| Reutilización de id | `in_flight` rechaza un id aún en vuelo; el cliente usa ids crecientes y descarta respuestas con id desconocido | `serve.handle_line`; `engine.ts` |
| Carrera cancelar / exportar | `export_project` solo acepta `draft` o `reviewed`; durante el trabajo el proyecto está en `processing` y tras cancelar vuelve a `new`; la cancelación en cola y la ejecución se protegen con el mismo `RLock`; la exportación es serial (`slot("export")`) | `export.py`, `auto.py` líneas 58/296/317, `m_job_cancel` |
| Exportar sin aprobación | El motor exige `approve===true`; sin ello `E_APPROVAL_REQUIRED`/`E_INVALID_PARAMS`. En la app la aprobación es constante (S-3) | `test_export_needs_explicit_approval...` |
| Cancelar mata el árbol | `proc._run_cancellable` hace `p.kill()` del hijo (ffmpeg, whisper-cli) con sondeo de 0,25 s; `Cancelled` es `BaseException` | `proc.py`, pruebas |
| Motor huérfano si la app muere | stdin cerrado: cancela y sale; hijos terminan por el mismo sondeo | `run()/shutdown()`, pruebas |

## Protocolo `bmedit-media://` y superficie del renderer

- Ids opacos de 96 bits (`randomBytes(12)`), validados con `^[a-z0-9]{8,64}$` antes de tocar disco; el renderer nunca aporta una ruta. Solo se registran archivos que el motor declara dentro del espacio abierto; en cada petición se vuelve a comprobar `lstat` (archivo normal, no enlace) y `realpath` igual a `<raíz real>/<relativa>` (cubre junctions y symlinks en cualquier tramo), extensión en lista blanca, y los ids se invalidan al cambiar de espacio. Solo `GET` y `HEAD`; cabeceras `nosniff`, `no-store`, CSP `default-src 'none'`, `cross-origin-resource-policy: same-origin`; sin `corsEnabled`/`bypassCSP`, así que `fetch` desde la página a este origen no puede leer el cuerpo.
- Rangos: solo un `bytes=a-b` (los múltiples se sirven completos); números fuera de rango seguro, `start >= size`, `-0` y `-` vacío dan 416; sin desbordes. Pruebas unitarias y E2E (206/416/403).
- El renderer solo tiene `window.bmedit` con 15 funciones (`ping`, `engineStatus`, `systemInfo`, `settingsGet`, `settingsSet`, `workspacesList`, `workspaceOpen`, `stylesList`, `startAutoTestClip`, `cancelJob`, `projectsList`, `projectGet`, `reportPath`, `exportProject`, `onEvent`), cada una atada a un canal literal; el objeto de evento de Electron no llega a la página; `handleRendererCall` usa `hasOwnProperty` (sin `__proto__`/`constructor`); cada canal valida `senderFrame.url` y que sea el marco principal. No existe acceso a archivos ni ruta de red desde la página.
- Validación en tres capas: `RENDERER_PARAMS` (objetos cerrados), `ENGINE_RESULT` y `ENGINE_EVENT` (reconstruyen por claves declaradas; los campos `abs` y la raíz quedan en el proceso principal).

## Proceso hijo, reinicios, registros, banderas

- Lanzamiento: `shell:false`, comando y script absolutos (`%LOCALAPPDATA%\bmedit\venv\Scripts\python.exe`, `-I`, `motor\bmedit_cli.py`, `ffmpeg` absoluto), `windowsHide`, lista de argumentos. Entorno por lista blanca (12 variables + `DO_NOT_TRACK`, `PYTHONUTF8`): sin `PATH`, tokens, proxies ni `NODE_OPTIONS` (prueba unitaria). El motor reduce aún más el entorno de sus hijos (`proc.child_env`).
- `taskkill /PID <pid> /T /F`: alcance limitado al árbol del hijo directo (necesario porque el python del venv es un lanzador).
- Reinicios: backoff 250 ms a 15 s, 5 intentos, luego `down`; los pendientes fallan con `E_ENGINE_DOWN`; tras reiniciar se reabre el espacio. Falla S-2 (restablecer tras `hello`).
- Banderas de desarrollo: `--dev` solo si `!app.isPackaged`; `ELECTRON_RENDERER_URL` solo igual a `http://127.0.0.1:5173` y no empaquetado (`resolveDevOrigin`, probado); `BMEDIT_IPC_FAKE_ASR` exige `--dev` en el motor y `!packaged` en la app; `test_clip` se rechaza con `E_FORBIDDEN` fuera de `--dev` (prueba). DevTools solo en dev. Ver S-8.
- Instancia única: `requestSingleInstanceLock()` con prueba E2E; `second-instance` solo enfoca la ventana.
- Cierre: `before-quit` cierra stdin, espera 4 s y mata el árbol; `process.on('exit')` mata de forma síncrona.
- Registros: `engine.log` guarda las líneas de stderr del motor (recortadas a 2000 caracteres) y mensajes de ciclo de vida; no se registran parámetros de peticiones, `hook_text`, transcripciones ni medios. Ver S-5 (rutas en trazas, tope de tamaño).

## Estado de F-2 a F-10 (firma 2.0)

| Id | Estado | Evidencia |
|---|---|---|
| F-2 cadena de dependencias | CERRADO | Lockfile de `585e09d`: 173 versiones únicas, todas de `registry.npmjs.org`, todas con `integrity`, ninguna `git:`/`http:`; consultada la fecha de publicación de cada una en el registro: 0 posteriores a 2026-11-10 (todas con más de 14 días a hoy). `.npmrc` conserva `ignore-scripts` y `save-exact`; las 11 dependencias directas no cambiaron. No se volvió a ejecutar `npm audit` |
| F-3 whisper.cpp | CERRADO (residual S-7) | `_check_folder` en cada llamada (enlaces y ejecutables no fijados), clave de caché con (tamaño, mtime_ns) de cada archivo fijado y del modelo, rehash al cambiar; `test_whispercpp.py` ampliado (37 líneas) |
| F-4 `ELECTRON_RENDERER_URL` | CERRADO | `resolveDevOrigin` exige origen exacto y no empaquetado; prueba unitaria |
| F-5 sello `.verified` | CERRADO (residual aceptado) | Ya no hay sello en disco; el modelo se hashea en memoria y se precalienta en un hilo al arrancar `serve`; el residual es la huella (tamaño, mtime) de los archivos ya verificados |
| F-6 `.gitignore` | CERRADO | `*.p12`, `*.pfx`, `credentials*.json`, `service-account*.json`, `*.exe`, `*.dll`, `app/playwright-report/`, `app/dist/` presentes |
| F-7 `ENTORNO.md` | CERRADO | El archivo en `585e09d` ya no contiene el carácter de retroceso (0 coincidencias) |
| F-8 `decodeURIComponent` | CERRADO | `protocols.ts` dentro de `try`, 400 en `%` mal formado |
| F-9 pruebas | PARCIAL | Añadidas: redirecciones, proxy directo, spellcheck/crashReporter, WebRTC con sonda ICE, instancia única, hostile renderer. Sigue sin prueba de igualdad exacta de la CSP de producción (`security.test.ts` usa `toContain` por directiva); prueba de humo del binario empaquetado, pendiente de la Fase 8 |
| F-10 operativo | CERRADO | Bloqueo de instancia única con E2E. Sigue sin verificarse que el remoto `origin` fuera orden de Job (el repo es privado según la firma 2.0) |

F-1 (regla de firewall de `whisper-cli.exe`) depende de Job con permisos de administrador; no se volvió a comprobar en esta revisión.

## Condiciones de la firma

1. S-2 (tope de reinicios) antes de cerrar la tarea 2.2.
2. S-1 (validación del clip) y S-3 (confirmación de exportar en el proceso principal) antes de cerrar la tarea 2.3, y nueva revisión de la tarea 2.3 cuando una ruta de clip real entre por el canal.
3. Mantener F-9 (CSP exacta) como tarea de pruebas pendiente; los Bajos S-4 a S-10 se programan sin bloquear.
4. Los cambios sin confirmar de 2.2 (controller, index, preload, ipc) no están firmados.

## Verificado

Lectura completa de `serve.py`, `paths.py`, `schema.py`, `proc.py`, `export.py`, `jobqueue.py`, `whispercpp.py` (carpeta, huellas, caché), `engine.ts`, `engine-config.ts`, `controller.ts`, `media.ts`, `protocols.ts`, `security.ts`, `preload/index.ts`, `ipc.ts`, `validate.ts`, `index.ts`; la lista de pruebas de motor (`test_serve.py`), unitarias y E2E; `.gitignore`; edades y origen de las 173 versiones del lockfile (consulta de metadatos públicos al registro npm); comportamiento de `_check_clip` con rutas `\??\` y ADS (ejecución local de la función).

## No verificado

- No se ejecutaron `npm test`, las E2E ni las pruebas del motor: otro agente edita `app/` (tarea 2.2) y el árbol de trabajo tiene cambios sin confirmar; el estado de las pruebas se toma del informe de la tarea, no de esta revisión.
- No se probó una conexión SMB real con `\??\UNC\` (solo que la validación no la rechaza); no se comprobó si ffmpeg abre esa ruta en este equipo.
- Reproducción real de vídeo bajo `cross-origin-resource-policy: same-origin` (la E2E afirma reproducción; no se reejecutó).
- Escape de ASS en `hook_text` durante el render; `pip-audit`/`bandit` del motor; `npm audit` del lockfile actual; regla de firewall F-1; comportamiento con junctions reales sobre `bmedit-media` (cubierto por prueba unitaria, no reproducido).
- Empaquetado (Fase 8): fusibles `OnlyLoadAppFromAsar`, ubicación del motor embebido y reglas de firewall del ejecutable final.
