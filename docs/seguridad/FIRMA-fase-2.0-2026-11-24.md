# Firma de seguridad: Fase 2.0 (armazón Electron endurecido) y backend de transcripción GPU

Fecha: 2026-11-24. Revisor: `security-guardian`. Exigida por ADR-016 y la revisión S-05/S-08 (`REVISION-SEGURIDAD-plan-2026-11-23.md`).
Alcance: commit `dea9440` (app/) y `449bb32` (motor: `whispercpp.py`, `perf.py`, `tools.json`, `ENTORNO.md`). Se revisó el estado confirmado en git (el lockfile y `.npmrc` no cambiaron entre `dea9440` y HEAD). Solo lectura sobre el código; no se instaló nada.

## Veredicto: APROBADO CON CAMBIOS

El armazón cumple todos los puntos de endurecimiento de la revisión y no hay hallazgos Críticos ni Altos. La firma se condiciona a 4 cambios (F-1 a F-4). F-1 y F-2 son de ejecución inmediata, antes de usar la app con material de clientes. Los fusibles de empaquetado (`OnlyLoadAppFromAsar` y la integridad del asar) siguen pendientes por diseño hasta la Fase 8; sin ellos NO se firma una entrega.

## Hallazgos (por severidad)

### Medio

**F-1. `whisper-cli.exe` no tiene regla de firewall de salida (ya está conectado al enrutador).**
Evidencia: `Get-NetFirewallRule 'BMEdit*'` devuelve solo ffmpeg, ffprobe y deep-filter. `%LOCALAPPDATA%\bmedit\bin\whisper-vulkan\` existe (con `whisper-cli.exe`) pero la carpeta se creó después de correr `motor/tools/reglas-firewall.ps1`. La garantía "cero red" del GPU hoy depende solo de que whisper.cpp no abre sockets.
Arreglo (Job, PowerShell como administrador): volver a ejecutar `motor\tools\reglas-firewall.ps1`; ya recorre `whisper-vulkan\*.exe`. Verificar que aparezca `BMEdit whisper-cli - sin internet`. Añadir la regla a `motor/ENTORNO.md`.

**F-2. Cadena de dependencias: 66 paquetes del lockfile tienen menos de 14 días (24 nombres distintos sin contar binarios de plataforma).**
Evidencia (fecha de publicación en el registro npm vs. hoy): `electron-to-chromium` 1.5.493 (0.6 d), `tinybench` 6.2.5 (0.9 d), `caniuse-lite` (1.6 d), `rollup` 4.68.8 y sus 20+ binarios `@rollup/*` (3.2 d), `cac` 7.1.1 (3.7 d), `@babel/{generator,helpers,traverse,parser,types,helper-string-parser}` 7.29.15 (3.8 d), `baseline-browser-mapping`, `source-map-js`, `node-releases`, `csstype`, `browserslist`, `update-browserslist-db`, `@tybys/wasm-util`, `postcss` 8.5.33 (10.6 d), `@rolldown/pluginutils`, `@jridgewell/resolve-uri`, `graceful-fs`, `@babel/helper-module-transforms`, `rolldown` y `@rolldown/binding-*` 1.2.19 (13.2 d). Las 11 dependencias directas SÍ cumplen (todas con más de 14 d). Todo es de desarrollo (build/test): el bundle que se distribuye solo contiene react y react-dom, pero el build corre en el PC de Job.
Arreglo: regenerar el lockfile con una fecha de corte y volver a revisar:
`npm install --package-lock-only --ignore-scripts --before=2026-11-10` (en `app/`), luego repetir `npm audit` y `npm audit signatures`, y volver a calcular las edades. Si algún directo exige una transitiva más nueva, fijarla con `overrides` y anotar la excepción. Alternativa aceptable: aprobar la excepción por escrito (todo dev-only) y rehacer el lockfile en ~14 días.

**F-3. Verificación de whisper.cpp incompleta (`motor/bmedit/whispercpp.py`).**
(a) `locate()` solo hashea los 6 archivos fijados; no rechaza archivos extra en la carpeta. Windows busca DLL primero en la carpeta del exe, así que un `.dll` plantado (p. ej. `version.dll`) se cargaría aunque los 6 hashes pasen. Hoy la carpeta contiene exactamente los 6 archivos fijados y sus SHA-256 coinciden con `tools.json` (verificado).
(b) La caché `_OK` se indexa por la fecha del modelo, no por la del exe/DLL: tras la primera verificación del proceso, un reemplazo posterior de `whisper-cli.exe` no se detecta (TOCTOU).
Arreglo: en `locate()` listar la carpeta y rechazar cualquier `*.dll`/`*.exe` que no esté en `pins["files"]`; incluir en la clave de caché `(size, mtime_ns)` de cada archivo fijado (o volver a hashear exe+DLL, unos MB, justo antes de cada lanzamiento). Añadir prueba en `test_whispercpp.py` (DLL extra rechazada; exe cambiado tras el primer `locate` rechazado).

### Bajo

**F-4. `ELECTRON_RENDERER_URL` se acepta sin validar (`app/src/main/index.ts`, líneas 13-15 del commit).** Si la variable existe y la app no está empaquetada, `dev=true`: se abre DevTools y la CSP/guardia permiten el host que diga la variable (una IP literal ignora `host-resolver-rules`). Requiere control del entorno del mismo usuario y no aplica a la app empaquetada. Arreglo: aceptar solo `http://127.0.0.1:5173` exacto (si no coincide, `dev=false`), con prueba unitaria.

**F-5. Sello `.verified` del modelo falsificable.** Tamaño + `mtime_ns` se pueden restaurar tras cambiar el archivo, así que un modelo alterado evitaría el hash y llegaría al cargador de ggml (superficie de memoria). Requiere escritura del mismo usuario. Arreglo sugerido: re-hashear el modelo al inicio del motor (1,5 GB, pocos segundos, en segundo plano) o guardar el sello en un lugar no editable por procesos de baja confianza. Riesgo residual aceptable mientras la carpeta sea solo de Job.

**F-6. `.gitignore` sin algunos patrones de la regla §4 de `dev-security-rules.md`:** faltan `*.p12`, `*.pfx`, `credentials*.json`, `service-account*.json`, `*.exe`, `*.dll` (binarios de whisper/ffmpeg si alguien los copia al repo), `app/playwright-report/`, `app/dist/`. Hoy no hay ningún secreto ni binario rastreado (ver "Verificado").

**F-7. `ENTORNO.md` (sección "Transcripción en GPU conectada") tiene caracteres de control (retroceso, `\b` interpretado) en las rutas:** debería decir `%LOCALAPPDATA%\bmedit\bin\whisper-vulkan\` y `%LOCALAPPDATA%\bmedit\models\ggml-medium.bin`. Es un error de documentación, pero una ruta mal copiada de ahí falla en silencio. Corregir.

**F-8. Robustez del protocolo `bmedit-app` (`app/src/main/protocols.ts`):** `decodeURIComponent` está fuera del `try`; un `%` mal formado lanza excepción en el manejador (no hay fuga: la ruta se confina con `isPathInside`). Envolverlo y devolver 400.

**F-9. Pruebas: cobertura y rigor.**
- La CSP se prueba con `toContain` por directiva; una regresión que añada un host a `script-src 'self' …` pasaría el chequeo de substring (solo la salva el `not.toMatch(/https?:/)`). Añadir una prueba de igualdad exacta de la cadena de producción.
- No hay prueba de `will-redirect`, de `setProxy({mode:'direct'})`, de la política WebRTC ni de que `crashReporter` no esté activo. Añadirlas (ver "No verificado").
- Las E2E corren con el Electron de `node_modules` (sin fusibles, por Playwright); los fusibles se comprueban solo leyendo la copia `.hardened-electron/`. Es aceptable en 2.0, pero en la Fase 8 hace falta una prueba de humo sobre el binario empaquetado y endurecido.

**F-10. Operativo menor:** sin `app.requestSingleInstanceLock()`; el remoto `origin` ya existe (`https://github.com/jotavnz/editor-offline.git`, verificado PRIVADO con `gh repo view`) aunque el `.gitignore` dice "nunca añadir remoto sin orden de Job": confirmar que fue orden de Job. Los mensajes de error de whisper incluyen los últimos 300 caracteres de stderr (pueden traer rutas locales); no se envían fuera.

## Lista de comprobación de endurecimiento (revisión S-05 / S-08)

| Punto | Estado | Evidencia |
|---|---|---|
| contextIsolation | OK | `security.ts` `buildWebPreferences`; E2E lee `getLastWebPreferences()` |
| sandbox | OK | idem; preload CJS compatible con sandbox |
| nodeIntegration (y en workers/subframes) | OK | false en las tres |
| webSecurity / allowRunningInsecureContent | OK | true / false |
| webviewTag | OK | false + `will-attach-webview` con `preventDefault`; E2E lo prueba |
| CSP sin unsafe-inline | OK en producción | `default-src 'none'`, `script-src 'self'`, `style-src 'self'`, `connect-src 'none'`, `object-src/base-uri/form-action/frame-src 'none'`. Se aplica por cabecera del protocolo y por `onHeadersReceived`. Solo el modo dev añade `unsafe-inline` y el origen de Vite |
| Navegación / ventana nueva | OK | `will-navigate`, `will-frame-navigate`, `will-redirect` (todo redirect bloqueado), `setWindowOpenHandler` deny; E2E con canario |
| Permisos | OK | `setPermissionRequestHandler`/`CheckHandler`/`DevicePermissionHandler` deniegan todo; E2E (geolocalización, notificaciones) |
| Protocolos propios | OK | `bmedit-app://` confinado a `out/renderer` (host fijo, `isPathInside`, 403/404; E2E con `..%2f`); `bmedit-media://` devuelve 403/501 hasta 2.1, ids opacos `^[a-z0-9]{8,64}$`. Sin `bypassCSP` ni `corsEnabled` |
| Proxy / WPAD | OK | `--no-proxy-server` + `ses.setProxy({mode:'direct'})` |
| Resolución de nombres | OK (con matiz) | `MAP * ~NOTFOUND`; las IP literales no pasan por el resolvedor: lo cubren CSP, guardia `webRequest` y la regla de firewall |
| Spellcheck | OK | desactivado y URL de diccionarios apunta a esquema propio |
| WebRTC | PARCIAL | `disable_non_proxied_udp` aplicado; sin prueba que lo demuestre (ver "No verificado") |
| DevTools en producción | OK | `devTools: dev`; E2E llama `openDevTools()` y confirma que no abre |
| Crash reporter / telemetría / auto-update | OK | no hay `crashReporter.start`, `autoUpdater` ni dependencias de ello; `disable-background-networking`, `disable-component-update`, `no-pings`, `disable-domain-reliability`, etc.; `DO_NOT_TRACK=1` en `run.mjs` |
| Fusibles (copia `.hardened-electron/`) | OK en 2.0 | RunAsNode off, NodeOptionsEnv off, NodeCliInspect off, GrantFileProtocolExtraPrivileges off, CookieEncryption on; E2E lee los fusibles y comprueba que `ELECTRON_RUN_AS_NODE` no abre modo Node. `OnlyLoadAppFromAsar` + integridad del asar: pendientes (Fase 8) |
| IPC | OK | un solo canal `bm:ping`; valida `senderFrame.url`; preload expone una función concreta, nunca `ipcRenderer` |

## La guardia de red y sus pruebas: son significativas

Sí. La prueba "hostile renderer" lanza `fetch`, XHR, WebSocket, `img`, CSS, `script`, `sendBeacon`, `window.open`, `location.href`, enlace `_blank` contra un servidor canario en 127.0.0.1 y exige `canaryHits === 0`; esto importa porque las IP literales no las frena `host-resolver-rules`, así que lo que se demuestra es la CSP y la guardia `webRequest`, no solo el resolvedor. La prueba `session.fetch` ejercita la guardia de la sesión y comprueba que el registro no contiene ruta ni token (redacción). Lagunas: iframes, formularios, WebRTC y `will-redirect` (F-9).

## Cadena de suministro y binario de Electron

- `package-lock.json` v3: 181 entradas, todas con `integrity`, todas de `registry.npmjs.org`, ninguna `git:`/`http:`/`file:`. Versiones directas exactas (`save-exact=true`). `.npmrc`: `ignore-scripts=true`. Únicos paquetes con script de instalación: `esbuild` y `fsevents` (no se ejecutan; `fsevents` es solo macOS).
- `npm audit --package-lock-only`: 0 vulnerabilidades. `npm audit signatures`: 109 paquetes instalados con firma de registro verificada, 62 con atestaciones verificadas.
- Binario de Electron 45.2.3: el zip en caché (`%LOCALAPPDATA%\electron\Cache\...\electron-v45.2.3-win32-x64.zip`) tiene SHA-256 `489cd061...ab2dec0`, idéntico al de `node_modules/electron/checksums.json` (y ese archivo viene en un paquete con firma verificada). El `electron.exe` instalado es byte a byte el del zip (SHA-256 `15e815a2...5399b`). `install.js` usa `checksums.json` local, no los remotos. Nota informativa: `Get-AuthenticodeSignature` lo reporta `NotSigned`; la confianza descansa en la comprobación de hash, no en firma de Windows.

## whisper-cli: invocación

Correcto: ruta absoluta, nunca PATH ni cwd; lista de argumentos con `shell=False` (`proc.run` rechaza cadenas); `lang` validado con `^[a-z]{2,3}$`; el `--prompt` (marcas del estilo) va como valor de su flag; entorno mínimo (`child_env()`: sin PATH, sin tokens, sin proxies, `NO_PROXY=*`); `cwd` en carpeta temporal propia que se borra; tiempo máximo `180 + 3*duración`; cualquier error cae a CPU sin detener el flujo. Candidatos de ruta rechazan UNC y rutas relativas. Los hashes de `whisper-cli.exe`, las 5 DLL y `ggml-medium.bin` en disco coinciden con `tools.json` (verificado hoy). Pendiente de F-3, F-5.

## Secretos e historial

`git log --all -p` (12 commits, sin lockfile ni PNG) buscando `ghp_`, `github_pat_`, `sk-`, `AKIA`, `xox*-`, `hf_`, claves privadas y asignaciones `api_key/secret/token/password = valor`: sin coincidencias. Ningún `.env`, `.pem`, `.key`, `.bin`, `.onnx`, medios ni `settings.json` rastreado. Repo remoto privado confirmado.

## Regla de firewall que necesitará la app empaquetada

Bloqueo de SALIDA por programa (los procesos hijos de Chromium son el mismo exe, así que una regla los cubre a todos; el tráfico a 127.0.0.1 no se filtra por el firewall de Windows, por eso el servidor Vite de dev y la comunicación local no se ven afectados):

```
New-NetFirewallRule -DisplayName "BMEdit app - sin internet" -Direction Outbound -Program "<carpeta de instalacion>\<nombre-final>.exe" -Action Block -Profile Any
```
- Una regla para el ejecutable empaquetado definitivo (el nombre lo fija el empaquetador en Fase 8; la ruta debe ser la de instalación real).
- Mientras tanto, para desarrollo/pruebas: `app\node_modules\electron\dist\electron.exe` y `app\.hardened-electron\electron.exe` (misma regla, nombres "BMEdit electron dev - sin internet" y "BMEdit electron hardened - sin internet").
- Añadir la de `whisper-cli.exe` (F-1) y, cuando se empaquete, la del Python embebido del motor (ENTORNO.md ya lo prevé).
- Incluir estas reglas en `motor/tools/reglas-firewall.ps1` para un solo punto de aplicación. Aplicarlas es decisión de Job (administrador).

## Riesgos residuales

1. Sin fusibles de empaquetado hasta la Fase 8: la app podría cargar código de una carpeta `app/` suelta o un asar modificado.
2. IP literales no pasan por el resolvedor: la barrera real es CSP + guardia + firewall; si falla la CSP en 2.1+ (por ejemplo, al servir informes o medios), el firewall pasa a ser la única defensa.
3. Superficie de memoria de parsers (ggml, ffmpeg) con archivos de clientes: mitigada por hash de binarios y modelo y por el bloqueo de red; no eliminada.
4. El binario `whisper-cli` lo compilamos nosotros (commit 96ec4d98, Vulkan); el hash garantiza que no cambie, no que la compilación sea reproducible. El SDK de Vulkan y los controladores de GPU son código de terceros fuera de nuestro control.
5. Un atacante con escritura en `%LOCALAPPDATA%\bmedit\` (mismo usuario) puede degradar F-3/F-5; fuera del modelo de amenaza actual.
6. `--remote-debugging-port` no lo desactiva ningún fusible; solo importa si alguien lanza la app con argumentos propios (mismo usuario).

## Verificado

Lectura completa del código del shell, preload, protocolos, `security.ts`, pruebas unitarias y E2E, scripts de fusibles y lanzador, `.npmrc`, `package.json`, `.gitignore`; lockfile (integridad, origen, scripts de instalación); `npm audit`; `npm audit signatures`; edades de publicación de las 180 entradas; SHA-256 del zip y del exe de Electron; `whispercpp.py`, `proc.py`, `perf.py`, `tools.json`; SHA-256 de los 6 archivos de whisper y del modelo en disco; reglas de firewall existentes; historial de git en busca de secretos; visibilidad del repo.

## No verificado

- No se ejecutaron `npm test` ni las E2E (el árbol de trabajo lo está editando otro agente en la tarea 2.1; solo se leyó el código confirmado). La afirmación de que pasan viene del informe de la tarea, no de esta revisión.
- WebRTC: se hizo un sondeo local en una carpeta temporal (RTCPeerConnection con servidores TURN/STUN apuntando a un canario TCP/UDP en 127.0.0.1) y no hubo conexiones ni con la política `disable_non_proxied_udp` ni con la política por defecto; el sondeo no distingue las dos políticas, por lo que NO prueba que la política sea la que bloquea. Añadir una E2E propia (ICE a IP literal, canario) en la tarea 2.1.
- Comportamiento de los fusibles de asar y empaquetado (Fase 8), firma de código del instalador, actualizaciones.
- `pip-audit` y `bandit` del motor (pendientes desde ENTORNO.md; necesitan OK de Job para consultar la base de vulnerabilidades).
- Reproducibilidad de la compilación de whisper.cpp y su cadena de herramientas.
- Comportamiento de `bmedit-media://` cuando 2.1 lo conecte a archivos reales: requiere una nueva revisión (confinamiento a la raíz activa, rangos, symlinks/junctions, ADS de NTFS).

## Condiciones de la firma

1. F-1: reglas de firewall de whisper-cli (Job, administrador). Antes de procesar material de clientes con el GPU.
2. F-2: lockfile regenerado con fecha de corte, o excepción escrita de Job. Antes del siguiente `npm ci`.
3. F-3: carpeta de whisper sin archivos extra y verificación por archivo en cada lanzamiento. Antes de cerrar la tarea 2.1.
4. F-4: validar el origen de Vite. Antes de cerrar la tarea 2.1.
5. Tarea 2.1 (conexión de `bmedit-media://` y primer canal IPC con rutas): nueva revisión de seguridad antes de fusionar.
