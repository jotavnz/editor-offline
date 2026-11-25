# Firma de seguridad: Fases 2.4-2.6 (Revisión con vista previa, gancho, opciones de exportar, Estilos desde ejemplo, Rendimiento) y prototipo de empaquetado R8

Fecha: 2026-11-25. Revisor: `security-guardian`. Revisión **estática** (no se ejecutaron las suites: el coordinador informa en `b6116b0` motor 307 OK, app 167 unitarias + 53 E2E OK; esta firma no repite esas cifras como evidencia propia).
Alcance: `git diff cf6fa5b..b6116b0`: `78b47b1` (P-1, P-2), `87f37d2` (motor 2.4-2.6, P-3..P-6, P-9, `serve._PipeReader`), `e67e151` (app 2.4-2.6), `1c4db2f` (empaquetado), `b6116b0` (documentos); y `35c3671` (prototipo de instalador NSIS, Python embebido, fusibles, `firewall.ps1`, actualizador con manifiesto firmado), que no tenía revisión. Lectura completa de `motor/bmedit/{serve,export,proxy,paths}.py`, el diff de `auto.py`, `perf.py`, `project.py`, `cli.py`, `reference/texts.py`, `enhance_ai.py` (detección de GPU), `reference/{analyzer,draft}.py` (rutas y archivos), `app/src/main/{controller,clips,engine-config,index,media,protocols,security}.ts`, `preload`, `shared/ipc.ts`, búsqueda de sinks en `renderer/`, y de `packaging/` completo (`stage.py`, `build.mjs`, `pins.json`, `.npmrc`, `.gitignore`, `installer/*`, `updater/*`, `test-install.ps1`, `test_asar_integrity.py`).
Parte del código lo escribieron agentes Codex (OpenAI) y luego lo revisó `app-developer` (Claude). Se buscó a propósito lo que sale del encargo: red, telemetría, escrituras fuera del espacio, cambios en `workspaces.json` y validación debilitada.
La revisión provisional `REVISION-integracion-y-empaquetado-2026-11-25.md` (Codex) se contrastó punto por punto: sus afirmaciones sobre P-3..P-6, proxy y staging coinciden con el código confirmado; no revisó el instalador ni el actualizador, y no se toma como evidencia.

## Veredicto

- **Fases 2.4-2.6: APROBADO CON CAMBIOS.** Sin Críticos ni Altos. Los canales nuevos con ruta real (estilo desde ejemplo) y los nuevos archivos servidos (proxy) siguen el patrón firmado en 2.3. Un Medio (Q-1: la pantalla Rendimiento ejecuta Real-ESRGAN sin que la persona lo active), de pocas líneas, debe cerrarse antes de 2.7.
- **Prototipo de empaquetado (`35c3671` + `1c4db2f`): NO APROBADO para distribución tal cual.** Sirve para pruebas locales por usuario (prefijo `BMEdit-TEST`). La compilación por máquina necesita Q-2 cerrado. **El actualizador no se puede distribuir** hasta cerrar Q-3, Q-4, Q-6, Q-7 y Q-8. Hoy no forma parte del instalador (`extraResources` no lo incluye), así que no bloquea 2.7.
- Ningún cambio de Codex abre red ni añade telemetría. La validación no se debilitó: se endureció en P-5 y P-6. Hay dos efectos fuera del repositorio que Job debe confirmar (Q-13).

## Hallazgos nuevos

### Medio

**Q-1. Abrir la pantalla Rendimiento ejecuta `realesrgan-ncnn-vulkan.exe` aunque Calidad máxima esté apagada (`serve.py` `m_perf_table` → `enhance_ai.available()` → `gpu_device()`; `Performance.tsx` líneas 131 y 146).**
`perf.table` llama `available()`. Esa función llama `gpu_device()`, que lanza el exe con una imagen de 32x32 en `%TEMP%\bmedit-gpu-*` para averiguar el nombre de la GPU (una vez por proceso). Solo ocurre si los archivos están instalados y coinciden con los hashes fijados en `tools.json`: no es código desconocido. Aun así incumple la regla "ningún exe opcional corre si la persona no lo activa". Además, ese exe no tiene firma digital, no figura en `firewall.ps1` y su regla F-1 sigue pendiente de Job. El trabajo automático (`auto._enhance_draft`) sí respeta la casilla: solo mejora si `upscale` o `interpolate` están en `true`.
Arreglo: `perf.table` informa `installed` solo con la comprobación de archivos y hashes (`locate_esrgan`/`locate_rife`, sin ejecutar nada). `gpu_device()` corre la primera vez que la persona marca la casilla (o justo antes de `enhance`). Prueba: con `proc.run` simulado, `perf.table` no lanza ningún proceso.

**Q-2. El paso de firewall corre elevado un script que está en la carpeta de instalación, y esa carpeta la puede elegir la persona (`installer.nsh.tmpl` `customInstall`/`customUnInstall`; `build.mjs` `allowToChangeInstallationDirectory: true`, `perMachine` en modo `machine`).**
En la compilación por máquina, el instalador (elevado por UAC) ejecuta `powershell -ExecutionPolicy Bypass -File "$INSTDIR\resources\installer\firewall.ps1"`, y el desinstalador hace lo mismo. Si la carpeta elegida no es `Program Files` (por ejemplo `C:\BMEdit` o una carpeta del usuario), un proceso sin privilegios puede cambiar `firewall.ps1` entre la copia y la ejecución, o en cualquier momento antes de desinstalar. El resultado es ejecución de código como administrador. Además, el script añade a la lista de reglas cualquier `*.exe` de la raíz de instalación (no hay elevación por esa vía, pero confía en el contenido de la carpeta).
Arreglo (cualquiera de los dos, y el primero en todo caso): (a) en modo `machine`, `allowToChangeInstallationDirectory: false` (fijo `$PROGRAMFILES64\BMEdit`, como dice el plan 2.7); (b) no ejecutar desde `$INSTDIR`: `InitPluginsDir` + `File /oname=$PLUGINSDIR\firewall.ps1 ...` dentro de `customInstall` y `customUnInstall`, y llamar esa copia; o crear las reglas con `nsExec` y `netsh advfirewall` con rutas fijas. Prueba en Windows Sandbox: instalar en carpeta elegida y comprobar que el script elevado no se lee de ella.

**Q-3. El actualizador acepta versiones anteriores firmadas (ataque de degradación o repetición) (`bmedit_update.py` `plan`).**
`plan` aplica cualquier componente cuya versión sea **distinta** de la instalada. Un `release.json` antiguo con su firma válida (por ejemplo, una publicación anterior con una falla conocida) se instala como si fuera nuevo. El manifiesto tampoco tiene número de secuencia ni fecha de caducidad.
Arreglo: comparar versiones (orden total; un esquema numérico simple) y rechazar lo que sea igual o menor salvo con el subcomando explícito `rollback`. Añadir `sequence` (entero creciente) y `expires` al manifiesto firmado y guardar el último `sequence` aceptado en `installed.json`. Prueba: un manifiesto firmado con versión menor da código 3 y no cambia nada.

**Q-4. Se verifica un archivo y después se vuelve a leer otro (TOCTOU) en el manifiesto y en los zip (`load_manifest`, `apply` fase 1).**
`verify_signature` abre `release.json` para `ssh-keygen`; luego `load_manifest` lo vuelve a leer con `read_text`. Con los zip pasa lo mismo: `sha256_file(f)` y después `safe_extract(f, ...)` vuelve a abrirlo. Si alguien puede escribir en el origen (la carpeta temporal de `gh release download`, una memoria USB, una carpeta compartida), puede cambiar el archivo entre la comprobación y el uso. Así un manifiesto o un zip sin firma pasan por buenos.
Arreglo: leer los bytes del manifiesto una sola vez, pasarlos a `ssh-keygen` por stdin y analizar esos mismos bytes. Copiar cada zip a `.update/staging/<name>.zip` (o hashear mientras se copia) y extraer de esa copia, que está en la carpeta de instalación. Prueba: simular el cambio entre verificación y uso (por ejemplo, parchear `verify_signature` para que reescriba el archivo) y exigir el rechazo.

### Bajo

**Q-5. El firewall falla en abierto y le faltan programas (`installer.nsh.tmpl`, `firewall.ps1`).**
Si el instalador no está elevado (modo por usuario) o falla una regla (código 4), solo queda un `DetailPrint` que nadie ve en una instalación normal. El motor (`python.exe`) queda sin regla de salida y la única defensa es la guardia de sockets dentro del proceso. La lista tampoco incluye `realesrgan-ncnn-vulkan.exe` ni `rife-ncnn-vulkan.exe` (viven en `%LOCALAPPDATA%\bmedit\bin`, fuera de `$INSTDIR`).
Arreglo: en modo `machine`, un código distinto de 0 muestra `MessageBox` y pide repetir (o aborta). En modo por usuario, aviso visible con la orden exacta que debe correr un administrador. Añadir reglas por ruta para los dos exe de Calidad máxima (o mover esos exe a `$INSTDIR\resources\bin` si se distribuyen). El plan 2.7 exige comprobar las reglas en Windows Sandbox.

**Q-6. Un fallo a mitad del cambio de carpetas puede dejar un componente sin carpeta (`apply`, bloque de la fase 2).**
Si `os.replace(dest, bak)` funciona y luego `os.replace(staging, dest)` falla (archivo en uso, antivirus), el componente actual no está todavía en `done` y el `except` no lo restaura: el motor (o Python) desaparece. Además: `shutil.rmtree(bak)` borra la copia anterior antes de saber si el cambio funcionará, `rollback()` escribe `installed.json` sin archivo temporal, y los componentes nuevos (sin copia anterior) no se quitan al restaurar.
Arreglo: registrar `(c, bak, dest)` en `done` justo después de mover `dest` a `bak`, y en la restauración mover `bak` de vuelta si `dest` no existe. Escritura atómica también en `rollback`. Prueba: simular el fallo del segundo `os.replace`.

**Q-7. Endurecimiento del actualizador (`bmedit_update.py`).**
(1) `BMEDIT_SSH_KEYGEN` permite cambiar el verificador por cualquier exe que devuelva 0. En producción, usar solo `%SystemRoot%\System32\OpenSSH\ssh-keygen.exe` y quitar la variable, o aceptarla solo en pruebas. (2) `gh` se busca en el PATH: usar una ruta absoluta. (3) El `tag` de `gh:<repo>@<tag>` no se valida y uno que empiece por `-` se lee como opción de `gh`: validar con `^[A-Za-z0-9._-]{1,64}$` y sin `-` inicial, y poner `--` antes de los posicionales. (4) `healthcheck` viene del manifiesto firmado, pero `@/<ruta>` no se confina (`..`): pasar por un `safe_join`. (5) No se validan los tipos de `size`, `file` y `healthcheck`: validar con un esquema cerrado antes de usarlos. (6) `safe_extract` no limita el número de entradas: poner un tope (por ejemplo 50 000).

**Q-8. La clave privada de publicación no existe todavía y nadie decidió dónde vivirá (`make_fake_release.py`, `.gitignore`).**
El prototipo solo usa una clave de usar y tirar, creada en `%TEMP%` y borrada al salir (correcto: en el repo no hay ninguna clave privada; se comprobó `.gitignore` y que en `updater/` solo hay código). Para producción hace falta una política antes de publicar el primer manifiesto: Ed25519 generada fuera de la PC de compilación, con frase de paso o llave física (`ed25519-sk`), guardada sin conexión por Job y con copia de respaldo. Solo el `.pub` va en el instalador (`allowed_signers` con `namespaces="bmedit-release"`). Hay que escribir el procedimiento de rotación. `.gitignore` cubre `*.key`, `*_key` e `id_*`, pero no un nombre libre como `bmedit-release`: añadir una carpeta `packaging/keys/` ignorada y que `auditar-repo.py` o un hook busque `BEGIN OPENSSH PRIVATE KEY`.

**Q-9. No queda constancia de qué se empaquetó (`stage.py`, `build.mjs`).**
`--worktree-motor` copia archivos sin confirmar y nada impide usarlo en una compilación `machine`. El instalador no registra el commit ni si el árbol estaba limpio. Por otra parte, `stage.py` dice que no se descarga nada salvo Python, pero electron-builder baja su kit NSIS (`nsis`, `nsis-resources`) desde GitHub la primera vez. Esto **no se verificó** (no se ejecutó la compilación).
Arreglo: en modo `machine`, rechazar `--worktree-motor` y exigir `git status --porcelain` vacío. Escribir `res/BUILD.json` con `git rev-parse HEAD`, la fecha y los hashes de `pins.json`. Registrar en `ENTORNO.md` o `RECURSOS.md` qué binarios de electron-builder se descargan, con su versión y checksum, y dejarlos en caché.

**Q-10. Exportar: el paquete anterior se borra y pueden quedar restos en `final/` (`export.py`).**
(1) Al volver a exportar, el `<slug>-paquete` anterior se mueve a la carpeta temporal y se borra al salir. El video anterior sí va a `_anteriores`, pero el paquete no, y el cuadro nativo dice "no se borra nada" (`index.ts` `confirmExport`). (2) Si el motor se cierra a mitad de la exportación, queda en `final/` una carpeta `.export-*` con una copia completa del video. La regla de la agencia es que `final/` contenga solo el entregable. (3) La restauración se detiene en el primer paso que falla (por ejemplo, un `unlink` sobre un archivo bloqueado) y no intenta los siguientes.
Lo que está bien: preparación en una carpeta temporal dentro de `final/` (mismo volumen, renombres atómicos), `safe_join` en `_anteriores`, sin sobrescribir (sufijo `-n`), comprobación de enlaces en las 7 rutas, perfil, resolución y fps de lista cerrada en IPC, motor y `export_project`, filtros ffmpeg fijos, `-c:a copy`, y ENOSPC convertido en código de disco lleno. La restauración deja el estado anterior en todos los fallos simples.
Arreglo: mover el paquete anterior a `_anteriores/<slug>-<stamp>-paquete`; al empezar, borrar las `.export-*` viejas (solo directorios con ese prefijo, sin enlaces); cada paso de la restauración en su propio `try`. Opcional: mostrar en el cuadro nativo el perfil, la resolución y los fps elegidos (la página puede elegirlos; la persona confirma el destino, pero no ve el perfil).

**Q-11. El analizador de referencia escribe el audio extraído en `%TEMP%`, fuera del espacio (`reference/analyzer.py` línea 44; `serve._run_reference`).**
`analyze_reference` crea `bmedit-ref-*` con `ref.wav` en `%TEMP%` porque `serve` no pasa `work_root`. Se borra en un `finally`, pero si el motor muere a mitad, el audio de la referencia (que puede ser material de un cliente) queda fuera de la carpeta del espacio.
Arreglo: `style_from_reference(..., work_root=stage)` desde `_run_reference` (la carpeta temporal ya confinada en `referencias/borradores`).

**Q-12. Los borradores y estilos que el editor escribe en la raíz del espacio de la agencia no están en `.gitignore` del repo de la agencia.**
Con el `workspaces.json` actual, el espacio `agencia` es la raíz del repo `Agenc.IA - v1`. `referencias/borradores/<id>/` (con `analysis.json` y el `.md`, que llevan el nombre del archivo de referencia y el texto OCR) y `estilos-video/<id>/` no están ignorados (`git check-ignore` sin coincidencia). Los proyectos de video sí lo están (`clientes/*/videos/`). Un `git add -A` los subiría al remoto privado. Lo mismo hay que revisar en el repo de la oficina FCB.
Arreglo (decisión de Job): ignorar `referencias/borradores/` en ambos repos, y decidir si los estilos guardados (`estilos-video/`, `marcas/*/estilo-video/`) se versionan.

**Q-13. Efectos fuera del repositorio hechos por la pasada de Codex o por las pruebas.**
(1) `%LOCALAPPDATA%\bmedit\workspaces.json` se creó a las 02:10 (bitácora `docs/CONTINUIDAD.md`). Se leyó (solo lectura): 2 entradas, `agencia`/`agency` y `oficina-fcb`/`office`, con las raíces de las dos oficinas conocidas y sin campos extra. Es lo que pide el diseño, pero **Job no lo autorizó**: debe confirmarlo o borrarlo. El código del diff no escribe en ese archivo (solo `launcher.load_workspaces()` de lectura en `_workspace_clip`). (2) La suite del motor escribe en el registro real `%LOCALAPPDATA%\bmedit\speed-log.jsonl` (314 KB a las 07:22) y mezcla mediciones sintéticas con las de esta PC. Arreglo: fijar `BMEDIT_SPEED_LOG` (ya existe) y `BMEDIT_HOME` temporales en la configuración común de las pruebas. (3) Las pruebas del motor siguen usando una carpeta fija `%TEMP%\bmedit-tests` (informativo de 2.3).

### Informativo

**Q-14. `serve._PipeReader` es correcto.** Solo lee los bytes que `PeekNamedPipe` dice que hay (como mucho 1 MiB por lectura). El búfer queda acotado a `MAX_LINE + 1` más 1 MiB, porque al llegar al límite sin salto de línea devuelve `limit` bytes y `run()` descarta el resto con `_drain_line`. Una línea solo se analiza al encontrar `\n`, o al EOF con el resto (igual que el lector anterior), así que no se analizan líneas a medias ni se pueden pegar dos peticiones. Cualquier fallo de `PeekNamedPipe` se trata como EOF y termina en un apagado ordenado. Solo se activa con una tubería real (`GetFileType == FILE_TYPE_PIPE`); con consola o archivo se usa el lector normal. Mejora opcional: usar `bytearray` y buscar el salto desde la última posición (hoy, con una línea de 1 MB que llega en trozos pequeños, el trabajo crece de forma cuadrática pero acotada; el único que escribe es el proceso principal).

**Q-15. Varios del empaquetado.** (1) Instalador y exe sin firma Authenticode (`signAndEditExecutable: false`): uso interno, SmartScreen avisará. La integridad del ASAR (fusibles `OnlyLoadAppFromAsar` + `EnableEmbeddedAsarIntegrityValidation`, con la prueba `test_asar_integrity.py`) protege bien solo si `$INSTDIR` es de solo lectura para usuarios (por máquina en `Program Files`). (2) `requirements.runtime.lock` instala `requests`, `urllib3`, `certifi` y `truststore` en el Python distribuido aunque no se usan (la guardia de sockets lo cubre). (3) `python311._pth` sin `import site` y el motor con `-I`: el Python embebido ignora PYTHONPATH y el registro (correcto). (4) Python de python.org: SHA-256 fijado en `pins.json` y comprobado antes de extraer; firma Authenticode de `python.exe` anotada como verificada por quien lo descargó (no repetido aquí). (5) `.npmrc` con `ignore-scripts=true` y `before=2026-11-11`; `electron-builder 26.18.1` exacto. (6) El desinstalador borra solo `$INSTDIR\.update` y `$INSTDIR\packs`, nunca `%LOCALAPPDATA%\bmedit` ni los espacios (correcto). (7) `safe_extract` cubre zip-slip: rechaza rutas absolutas, `..`, `:` (unidad o flujo NTFS), barras invertidas normalizadas y enlaces simbólicos, con un tope de 8 GiB por tamaño declarado. `zipfile` lee como mucho el tamaño declarado y comprueba el CRC. Además el destino se limita a `ALLOWED_DEST`. La firma se verifica **antes** de analizar el JSON y los hashes **antes** de tocar la instalación: el orden es correcto salvo el TOCTOU de Q-4.

## Comprobaciones pedidas

### Estilo desde ejemplo: diálogo → main → id opaco → `check_clip_path`

| Punto | Resultado | Evidencia |
|---|---|---|
| Origen de la ruta | El mismo `pickClips` (diálogo nativo) y `ClipStage`; la página envía solo `clip_id` (`^[a-f0-9]{24}$`) y `owner` (slug) | `ipc.ts` `style.fromReference`, `Styles.tsx`, `controller.ts` |
| Segunda barrera | `clip.check` al preparar (S-1, ffprobe con video), cambio de espacio = `clips.clear()` + generación (P-6), el id se olvida al usarlo | `controller.ts` `stageMany`, `workspace.open`, `style.fromReference` |
| Motor | `_workspace_clip` = `check_clip_path` (lista blanca, enlaces revisados componente a componente **antes** de `isfile`, unidad de red, `realpath` en la misma unidad) + rechazo si está dentro de otro espacio; se repite al arrancar el trabajo | `serve.py` `m_style_from_reference`, `_run_reference`; `paths.py` |
| Escrituras | Carpeta temporal dentro de `referencias/borradores` (`safe_join`), publicación por `os.rename` bajo lock, id `check_slug`; un borrador distinto con el mismo id da error y nada se sobrescribe. `saveDraft`: nombres de archivo fijos, sin enlaces, `load_pack` antes y después, `provenance.review = "sin revisar"` forzado; `job.start` y `run_auto` rechazan estilos sin revisar | `serve.py`, `auto.py` |
| Lo que vuelve a la página | `draft_dir` relativo, campos (`value` `anyJson`, la evidencia cortada a 300), avisos con `redact`; el LUT sugerido es un nombre de archivo, no una ruta; `Styles.tsx` muestra todo como texto (sin sinks) | `ipc.ts` `refResult`, `draft.py` |
| Residuos | TOCTOU entre la comprobación y la apertura por ffmpeg (igual que P-5); audio temporal en `%TEMP%` (Q-11) | |

### Protocolo de medios de la vista previa

Sin cambios en `media.ts`, `protocols.ts` ni `security.ts` en este rango. El proxy (`work/proxy.mp4`) se registra por `this._file` → `mediaRef`; la página recibe `bmedit-media://<id>` y nunca `abs`. Se sigue sirviendo solo dentro de la raíz abierta, con lista de extensiones, sin enlaces (`realpath` exacto), comprobado en cada petición, con `Range`, solo GET/HEAD y cabeceras `nosniff`/CSP `default-src 'none'`. `PreviewPlayer.tsx` usa solo `proxyUrl`/`draftUrl` que vienen de main. CSP de la página sin cambios (`media-src bmedit-media: blob:`, `connect-src 'none'`). Lado del motor: `m_project_proxy` confina la entrada (`raw/` desde `project.json`) y la salida con `safe_join`, escribe en un temporal de `work/` y lo coloca con `os.replace`, reserva el proyecto (`busy_projects`) y queda dentro del tope de hilos.

### Exportar: preparación, renombre y restauración

Ver Q-10. S-3 se mantiene: `RENDERER_PARAMS['project.export']` sigue sin `approve`; las opciones nuevas son de lista cerrada en las tres capas; la confirmación nativa es la misma; `exportPending` cubre ahora toda la operación (cuadro + motor) y también bloquea `workspace.open`. El motor exige además `needs_render == false` (era opcional en P-3).

### Guarda `E_BUSY`

`busy_projects` se comprueba y se marca bajo `self.lock` en el hilo lector **antes** de crear el hilo (sin carrera), y se libera en `finally` de `_dispatch`. `export` y `proxy` se excluyen entre sí y con una segunda llamada; `decide`, `rerender` y `hook` comprueban la reserva bajo el mismo lock; `workspace.open` la respeta; los hilos tienen un tope de 20 (`MAX_QUEUE`). Los trabajos `auto`/`rerender` se siguen protegiendo por `status = processing` (la exportación lo vuelve a comprobar en `export_project`). El `on_cancel` del rearmado ahora también corre si hay error (restaura el estado), además de la restauración de `run_auto`; el efecto es el mismo y no hace daño. P-3 cerrado.

### Rendimiento y Calidad máxima

Ajustes `upscale`/`interpolate`: booleanos en el esquema cerrado de IPC y del motor, `save_settings` valida el tipo y los valores por defecto son `false`. La mejora solo corre en un trabajo cuando la casilla está activa (`auto._enhance_draft`), en una carpeta temporal dentro de `work/`, y se desactiva en "Solo CPU". **Excepción: Q-1** (la detección de la GPU ejecuta el exe al abrir la pantalla).

### Empaquetado y actualizador

| Pregunta | Resultado |
|---|---|
| Orden de verificación | Firma antes de analizar el JSON y hash antes de extraer y de tocar la instalación: correcto. Pero hay TOCTOU entre verificar y usar: Q-4 |
| Restauración | Copia anterior y estado en `installed.json` solo al final; health check con restauración. Hueco: Q-6 |
| Zip-slip | Cubierto (Q-15 punto 7); destino limitado a `ALLOWED_DEST` |
| Degradación | No protegida: Q-3 |
| Clave privada | No existe ninguna en el repo; falta la política: Q-8 |
| `firewall.ps1` y elevación | Comprueba que es administrador y sale con 3 si no lo es; reglas por programa, salida bloqueada, `-Profile Any`. Corre desde `$INSTDIR`: Q-2. Falla en abierto: Q-5 |
| Red en el actualizador | Solo con `gh:` y `--allow-network`; el editor nunca lo llama; no se distribuye en 2.7 |
| Red en `stage.py` | Solo la descarga de Python, verificada con SHA-256; ver Q-9 sobre electron-builder |

### `requirements.lock`

Comprobado con un script propio (`python -I`, solo lectura): las 63 líneas del lock del motor y las 54 del lock de ejecución tienen todas `==` y `--hash=sha256`. El de ejecución es exactamente el del motor menos las 9 de `excluded_from_runtime` en `pins.json`, con hashes idénticos. Los 7 pines nuevos de P-1 se contrastaron con la API pública de PyPI (solo nombres y versiones): cada hash coincide con el wheel publicado, ninguno está retirado, 0 avisos de vulnerabilidad, y todos se publicaron antes del 2026-11-11 (`certifi` 2026.10.23 el 10-23, `charset-normalizer` 3.5.2 el 09-30, `cloudpickle` 3.1.2 el 2025-11-03, `decorator` 5.3.1 el 05-18, `narwhals` 2.28.0 el 10-27, `opencv-python-headless` 5.0.0.93 el 07-02, `platformdirs` 4.14.5 el 11-04). P-1 cerrado.

### Fuera del encargo (trabajo de Codex)

Búsqueda en todo el diff de `urllib`, `requests`, `socket`, URLs, `fetch`, `net.`, `child_process`, `spawn`, `exec`, `openExternal`, `telemetry`, `workspaces.json`, `LOCALAPPDATA` y `home_dir`: no hay red nueva. La única referencia a telemetría es la que la **apaga** (P-2). Las únicas escrituras nuevas fuera del espacio son las de Q-11 (temporal en `%TEMP%`) y `%TEMP%\bmedit-gpu-*` (Q-1, imagen sintética). No hay cambios de código sobre `workspaces.json` (Q-13 es un efecto hecho a mano). `AGENTS.md`/`CLAUDE.md` nuevos solo remiten a la bitácora: sin órdenes peligrosas. Validación: ningún esquema se relajó. Se añadieron campos con lista cerrada o tipo, y `hookCandidates` filtra entradas viejas sin texto, manteniendo el índice que usa el motor.

## Estado de hallazgos anteriores

| Id | Estado | Evidencia |
|---|---|---|
| P-1 | CERRADO | ver `requirements.lock` arriba |
| P-2 | CERRADO (código) | `onnxruntime.disable_telemetry_events()` antes de `RapidOCR` en `get_engine`, con prueba. No verificado: si el wheel emite ETW en esta PC |
| P-3 | CERRADO | `busy_projects`; `needs_render` exigido por el motor |
| P-4 | CERRADO | `redact` en los dos avisos de `auto.py`, en `project.get` (`warnings`, `_fallbacks`) y segunda barrera en main (`warnings`, `checks[].detail`, `fallbacks` en `job.done` y en la vista). La expresión no reconoce todos los formatos de ruta posibles (por ejemplo, rutas relativas); aceptable |
| P-5 | CERRADO con residuo | `check_clip_path` en `import_clip` (Windows) antes de `probe_summary`/`copyfile`; los enlaces se revisan antes de `isfile`. Queda la ventana entre comprobar y abrir |
| P-6 | CERRADO | `clips.clear()` + generación en main; rechazo en el motor si el clip está en otro espacio registrado |
| P-7 | ABIERTO (Informativo) | sin cambios |
| P-8 | ABIERTO (Informativo) | sin cambios; ahora además Q-1 |
| P-9 | (1) y (2) CERRADOS; (3) y (4) abiertos | `_load_cached_words` con tope de 20 MB y tipos; `pr.path(...)` en `rerender` |
| S-7, S-8 | ABIERTOS (Bajo) | sin cambios |
| S-9 | Motor abierto (Bajo) | sin cambios en el esquema de `job.start` |
| F-1 | Pendiente | lo cierra el instalador por máquina (Q-2, Q-5) |

## Qué bloquea 2.7 y qué puede esperar

- **Antes de cerrar 2.7 (instalador):** Q-1 (pocas líneas en el motor); Q-2 (compilación por máquina: carpeta fija y script fuera de `$INSTDIR`); Q-5 (aviso visible si no hay reglas, y la decisión de Job sobre por usuario o por máquina); Q-9 (compilar desde HEAD limpio con `BUILD.json`). Las pruebas del plan 2.7 en Windows Sandbox sin red (reglas, canario, desinstalación) son condición de esta firma para el empaquetado.
- **Antes de distribuir el actualizador (no va en 2.7):** Q-3, Q-4, Q-6, Q-7 y Q-8, y una nueva revisión de `security-guardian`.
- **Programar sin bloquear:** Q-10, Q-11, Q-12 (decisión de Job sobre `.gitignore`), Q-13 (Job confirma `workspaces.json`; aislar `speed-log.jsonl` en las pruebas), Q-14, Q-15, P-7..P-9 pendientes, S-7, S-8 y S-9 (motor).

## Verificado

- Lectura de todo el diff `cf6fa5b..b6116b0` del motor y de la app de main, preload e IPC, y del contenido completo de `35c3671` y `1c4db2f` en `packaging/` (sin el `package-lock.json`, que solo se comprobó que existe).
- Búsqueda de sinks en `app/src/renderer` (sin `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `fetch`, `window.open`; los `href` son rutas hash internas con UUID validados).
- Locks: formato, hashes en cada línea, coherencia motor/ejecución, y los 7 pines contra PyPI (hash, fecha, retirado, avisos).
- `workspaces.json` real (solo lectura) y `git check-ignore` del repo de la agencia para las carpetas que escribe el editor.
- Que el actualizador no se incluye en el instalador (`build.mjs` `extraResources`).

## No verificado

- Suites del motor y de la app: no se ejecutaron por orden del encargo (otro agente compila y prueba). Se citan las cifras del coordinador.
- Compilación del instalador, instalación en Windows Sandbox, reglas de firewall reales, prueba de integridad del ASAR y descargas de electron-builder (Q-9).
- Emisión real de ETW por `onnxruntime` (P-2).
- `npm audit` del `package-lock.json` de `packaging/` y `pip-audit` (no instalados, y no se envía la lista a servicios externos más allá de la API pública de PyPI por nombre y versión).
- Comportamiento de `PeekNamedPipe` en condiciones reales distintas de las E2E (se razonó sobre el código; hay una prueba con el demonio real según la bitácora, que no se ejecutó aquí).
- Firma Authenticode de `python.exe` del zip embebido (se toma de `pins.json`).
