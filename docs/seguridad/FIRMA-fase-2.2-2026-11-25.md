# Firma de seguridad: Fase 2.2 (carcasa, selector de espacios, biblioteca, ajustes de interfaz; arreglos S-1, S-2, F-9)

Fecha: 2026-11-25. Revisor: `security-guardian`. Exigida por las condiciones de la firma 2.1.
Alcance: commits `28a9bd2` (motor, S-1) y `2f5c5ac` (app 2.2), comparados con `f898703` mediante `git diff` / `git show`. Se leyó el estado confirmado; no se tocó el árbol de trabajo (otro agente edita `app/` y `motor/` para la tarea 2.3), no se ejecutó ninguna prueba y no se hizo commit. Archivos leídos completos: `app/src/main/{ui-store,controller,engine,index,security}.ts`, `shared/ipc.ts`, `preload/index.ts`, `renderer/{App.tsx, screens/*, components/*, lib/*}`, `motor/bmedit/{serve._check_clip, paths}.py`, pruebas nuevas o modificadas (unitarias, E2E, motor). Dependencias: `package.json`, `package-lock.json`, `.npmrc` y `.gitignore` no cambian entre `f898703` y `2f5c5ac`.

## Veredicto: APROBADO CON CAMBIOS (2.2 queda firmada; sin hallazgos Críticos, Altos ni Medios nuevos)

Qué se cierra: S-2 (tope de reinicios), S-1 (validación del clip), F-9 (CSP exacta). La carcasa y las pantallas añaden solo texto renderizado por React (sin `dangerouslySetInnerHTML`, sin HTML dinámico), dos canales IPC nuevos de alcance mínimo (`ui.get`, `ui.set`, validados con esquema cerrado y atendidos en el proceso principal, sin pasar por el motor) y ningún acceso a rutas, red o archivos desde la página. Quedan 4 Bajos nuevos (N-1 a N-4), recomendados y sin bloquear. S-3 sigue abierto y bloquea el cierre de 2.3, como ya exigía la firma 2.1.

## Hallazgos nuevos de 2.2 (todos Bajo o Informativo)

**N-1. `ui-settings.json` se lee sin tope de tamaño (`app/src/main/ui-store.ts`, constructor).** `readFileSync(file,'utf8')` carga el archivo completo; uno enorme plantado por alguien con escritura en `userData` retrasa o agota memoria al arrancar. El contenido en sí es inocuo (ver tabla abajo). Arreglo: `statSync(file).size > 16_384` → ignorar y usar valores por defecto (dentro del mismo `try`). Prueba: archivo de 1 MB devuelve los valores por defecto sin leerlo.

**N-2. `ui.set` acepta cualquier `last_workspace` bien formado, aunque no sea el espacio abierto (`controller.ts` caso `ui.set`, `ipc.ts` esquema).** Un renderer comprometido puede escribir un id/etiqueta ficticios; el efecto real es solo preseleccionar (el arranque abre únicamente si el motor lista ese id, `resolveBoot`) y mostrar la etiqueta falsa en la tarjeta "no encontrada". Sin ruta, sin código. Arreglo: en `Controller.call('ui.set')`, aceptar `last_workspace` solo si es `null` o su `workspace_id === this.openWorkspace`, y tomar `kind` y `label` de la respuesta de `workspace.open` guardada en el controlador, no del parámetro. Con `remember:false`, guardar `last_workspace:null` (no persistir qué marca se usó cuando la persona pidió no recordar).

**N-3. Dos `workspace.open` simultáneos posibles desde el selector (`screens/Spaces.tsx`, `App.tsx openWorkspace`).** Solo la tarjeta pulsada se deshabilita (`busy`); se puede abrir otra durante la espera. El motor atiende en orden y el último resultado gana (prueba E2E "rapid switching" lo cubre), pero mientras el motor ya cambió de espacio y el renderer aún muestra el anterior, un `project.list` en vuelo (semilla igual a `loadSeq` actual) puede llegar con datos del espacio nuevo etiquetados con el viejo, hasta que la respuesta de `workspace.open` lo borra (`setProjects(null)`). Ventana de milisegundos, ambos espacios son de la misma persona, y la etiqueta correcta se restablece sola; es el único punto donde la regla P4 se apoya en el orden de respuestas. Arreglo: pasar `busy !== null` como `disabled` a todos los botones "Abrir" y, en `openWorkspace`, hacer `loadSeq.current++` y `setProjects(null)` antes del `await` (no después) para invalidar cualquier lista en vuelo desde el primer momento.

**N-4. Informativo: mensajes de error del motor llegan a la pantalla con rutas (continuación de S-5).** `Library.tsx` (`library-error`) y `App.tsx`/`Spaces.tsx` (`open-error`) muestran `error.message` tal cual; `toError` solo reemplaza los errores internos, no los `EngineError`. Un `E_PATH`/`E_NOT_FOUND` del motor puede contener la ruta absoluta de la raíz del espacio. Es texto escapado por React (no hay XSS) pero contradice "el renderer nunca ve una ruta absoluta". Se resuelve con el arreglo ya descrito en S-5 (sustituir rutas en `_map_error`); añadir además en `toError` un `replace(/[A-Za-z]:[\\/][^\s'"]*/g,'<ruta>')` como segunda barrera.

## Comprobaciones pedidas

### `ui-settings.json` y canales `ui.get` / `ui.set`

| Punto | Resultado | Evidencia |
|---|---|---|
| Ubicación | `app.getPath('userData')/ui-settings.json`, carpeta del usuario; no se comparte ni se sube | `index.ts:149` |
| Esquema al leer | `sanitize()` reconstruye solo `remember` (booleano) y `last_workspace` (`workspace_id` con `SLUG`, `kind` en `agency`/`office`, `label` cadena ≤ 80). Todo lo demás se descarta, incluidas claves extra y `__proto__` (se lee por clave nombrada, no se copia el objeto) | `ui-store.ts:12-27`; prueba "hostile file" |
| Archivo manipulado → código o ruta | Imposible: no se almacena ni se usa ninguna ruta; `workspace_id` es un slug (sin `..`, separadores ni `:`) y solo sirve para pedir `workspace.open` a un id que el motor ya lista; la etiqueta se pinta como texto. JSON corrupto → valores por defecto sin excepción | `workspace.ts resolveBoot`, `Spaces.tsx` |
| Secretos | Ninguno: ids, tipo y etiqueta de espacio, un booleano | `ui-store.ts` |
| Escritura | Archivo temporal + `renameSync`; cualquier fallo se traga y la app sigue en memoria. Nombre `.tmp` fijo (Informativo: requiere escritura local del mismo usuario) | `ui-store.ts:46-53` |
| Esquema del canal | `ui.set`: objeto cerrado (`remember` booleano opcional, `last_workspace` nulo u objeto cerrado de 3 campos); `ui.get`: objeto vacío. Pasan por `RENDERER_PARAMS` y `handleRendererCall` (`hasOwnProperty`), cada canal exige `senderFrame` de confianza y marco principal; son 17 funciones en `window.bmedit`, ninguna genérica (prueba E2E y unitaria actualizadas) | `ipc.ts`, `index.ts:159-167`, `preload/index.ts` |
| Lo que NO hace | `ui.*` no llega al motor ni toca disco fuera del archivo | `controller.ts` |

Hallazgos asociados: N-1 y N-2.

### Separación agencia / FCB

- El estado del renderer etiqueta los proyectos con el espacio al que pertenecen (`projects.ws`) y la biblioteca solo los muestra si coincide con `current.workspace_id`; al cambiar de espacio se limpian los proyectos, se invalida la carga en vuelo (`loadSeq`) y se reinician los filtros. No hay caché de proyectos ni de rutas por espacio; `media.setRoot` invalida los ids de medios (ya firmado en 2.1). La única persistencia es `ui-settings.json` (un último espacio, sin datos de proyectos). Las rutas son hash (`#/proyecto/<UUID>`, UUID validado; cualquier otra cosa cae a `library`), así que no contienen nombres. E2E: "switching to the office: ZERO agency data" y "rapid switching" cubren cambio simple y rápido.
- Salvedad: N-3 (ventana de milisegundos con un `project.list` en vuelo).
- El texto "Separación por diseño. Nada de la oficina FCB aparece en la agencia" de `Spaces.tsx` es cierto para datos de proyectos; ambas etiquetas sí coexisten en el selector y en `ui-settings.json` (una sola persona usa ambos espacios).

### Superficies XSS

Sin `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `new Function` ni `href` construido con texto no validado (búsqueda en `src/renderer` y `src/main`). Los únicos `href` dinámicos son `#/proyecto/${project_id}` con UUID validado por el esquema de `project.list`. Nombres de proyecto, de cliente/marca y etiquetas de espacio se pintan como hijos de React (escapados) y como `aria-label`; `owner`, `slug` y `workspace_id` ya llegan validados como slug, y la etiqueta como texto ≤ 80. Los identificadores `id="g-${owner}"` y `data-testid` usan slugs. `document.title` sale de una tabla fija (`routeTitle`), no de datos del disco. Prueba unitaria "renders hostile names as text" (`<img onerror>` y `<b>`). Sin estilos en línea (CSP `style-src 'self'`).

### Ruta de depuración solo en desarrollo

`#/debug` se muestra únicamente si `engine.dev` es verdadero; ese valor lo reporta el motor en el `hello` y llega por el evento de estado del proceso principal (el renderer no puede fijarlo). `--dev` solo se pasa al motor con `!app.isPackaged` (`engine-config.ts`); en el binario empaquetado queda "No disponible" y `test_clip` devuelve `E_FORBIDDEN`. DevTools solo con `dev`. Las E2E de la app sin empaquetar ven `dev=true` (S-8a), por eso la prueba "debug only on the dev route" no prueba el caso empaquetado; el código lo cubre por construcción. Recomendación (Informativo): prueba de componente de `App` con `engine.dev=false` que muestre "No disponible" y no monte `DebugPanel`, y prueba de humo del binario en la Fase 8.

### S-1: lista blanca de la ruta del clip (`motor/bmedit/serve.py _check_clip`, `28a9bd2`)

La función exige `fullmatch` de `[A-Za-z]:[\\/](?!.*[\\/]{2})[^\x00]+`, rechaza `:` más allá de la posición 1, valida cada segmento con `_check_segment`, comprueba extensión, `is_remote_drive`, existencia, enlaces en cada componente y que `realpath` conserve la unidad. Razonamiento por casos (sin ejecutar):

| Caso | Resultado |
|---|---|
| `\\?\C:\x.mp4`, `\\?\UNC\...`, `\\.\C:\...`, `\??\UNC\...`, `\??\C:\...` | Rechazado: no empieza por letra de unidad + `:` + separador |
| `//h/s/x.mp4`, `\\h\s\x.mp4` | Rechazado (no empieza por letra) |
| `C:x.mp4` (relativa a la unidad), `x.mp4` | Rechazado (falta separador tras `:`) |
| Mezcla `C:/a\b/c.mp4` | Permitido y correcto: sigue siendo unidad local y cada segmento se valida (separa por ambas barras) |
| Doble separador `C:\x\\a.mp4`, `C:\x//a.mp4` | Rechazado por la anticipación negativa |
| Doble separador justo tras la unidad `C:\\x\a.mp4` | Pasa la expresión (la anticipación empieza tras la primera barra), pero Windows lo normaliza a `C:\x\a.mp4`, unidad local: sin impacto de seguridad (Informativo; tarea de pulido: usar `(?!.*[\\/]{2})` desde el índice 2 o normalizar) |
| Salto de línea dentro de la ruta | La anticipación no ve más allá del salto, pero el segmento que lo contiene lleva carácter de control y `_check_segment` lo rechaza; un `\n` final también |
| ADS `a.txt:s.mp4`, `a.mp4:Zone.Identifier`, `C::x` | Rechazado (`":" in path[2:]`) |
| Nombres cortos 8.3 (`PROGRA~1`) | Permitido: es el mismo archivo local; los enlaces se comprueban sobre cada componente tal cual se escribió |
| Punto o espacio final (`a.mp4 `, `a.mp4.`) | Rechazado por segmento |
| Nombres reservados `CON.mp4`, `nul`, `com1.x` | Rechazado. Lagunas Informativas, sin efecto: `COM¹`/`COM²`/`COM³`, `CONIN$`, `CONOUT$` y `CON .mp4` (espacio antes del punto) no están en la lista; el dispositivo no pasa `os.path.isfile` y termina en `FileNotFoundError` antes de llegar a ffprobe |
| Unidad de red mapeada (`Z:`) | Rechazado vía `GetDriveTypeW == DRIVE_REMOTE` (probado con `is_remote_drive` simulado) |
| Unidad `subst` | `GetDriveTypeW` la ve local, pero `realpath` resuelve al destino y, si es otra unidad, se rechaza ("sale de su unidad"); un `subst` dentro de la misma unidad es una ruta local normal. No puede apuntar a UNC |
| Junction / symlink / punto de montaje en cualquier carpeta o en el archivo | Rechazado (`is_reparse` por componente; prueba de junction real en `test_clip_path_refuses_a_link...`) |
| Falsos positivos de uso real | Los archivos en marcador de posición de OneDrive/nube llevan el atributo de punto de reanálisis y se rechazan: seguro pero confuso; en 2.3 mostrar un mensaje claro ("el archivo está solo en la nube o es un enlace: cópialo a una carpeta local") |
| Carrera comprobación/uso | Persiste (un enlace puesto entre el chequeo y la lectura de ffprobe/ffmpeg); requiere escritura del mismo usuario sobre el clip; aceptable. En 2.3 conviene copiar el clip a `raw/` y validar la copia |

Pruebas: `test_clip_path_allow_list_s1` (15 rutas hostiles + unidad de red simulada + ruta buena), `test_clip_path_refuses_a_link_in_any_parent_folder` y 3 casos nuevos en `test_job_start_path_escape_and_bad_input_attempts` (llegan a `E_PATH` por el canal real). Cubren los casos exigidos por la firma 2.1. Quedan sin prueba: `C:\\x\a.mp4` (inocuo) y los nombres Informativos. **Veredicto S-1: CERRADO en el motor.** Condición de 2.3 que se mantiene: la ruta debe provenir de `dialog.showOpenDialog` o `webUtils.getPathForFile` en el proceso principal, no de texto libre del renderer, y el proceso principal repite el formato antes de enviarla; esa parte aún no existe (el renderer solo puede pedir `test_clip`), así que se revisa en 2.3.

### S-2: ventana de estabilidad (`engine.ts`, `2f5c5ac`)

`failures` ya no se pone a 0 en `hello`; un temporizador (`stableMs`, 60 s por defecto, `unref`) lo restablece solo si el mismo hijo sigue vivo, y se cancela en `onExit`. Un motor que contesta `hello` y muere acumula fallos hasta agotar la lista de esperas (`down` tras 5), con tope inferior de una caída por minuto si dura más de 60 s estable. Pruebas: `--die-after-hello` termina en `down` con `restarts == 3` (lista de 3) y un motor sano que cae una vez tras estabilizarse vuelve a reiniciarse. **CERRADO.**

### F-9: CSP exacta

`security.test.ts` compara la política de producción con la cadena completa (`toBe`), y la E2E `CSP header is strict on our own scheme` compara con la misma cadena la cabecera realmente servida por `bmedit-app://` (no solo la función) y mantiene las negaciones de `unsafe-inline`/`unsafe-eval`. La cadena coincide con `buildCsp({dev:false})`. **CERRADO en lo comprobable sin empaquetar**; la prueba de humo del binario sigue para la Fase 8.

### Cambios de robustez de las E2E (¿debilitan las pruebas de seguridad?)

No. `expect.timeout` global de 20 s solo alarga las esperas de aserciones positivas; la prueba de renderer hostil sustituye un `waitForTimeout(500)` por sondeos de los registros de bloqueo (`window-open-blocked`, `navigation-blocked`) y mantiene `canaryHits === 0`, una sola ventana y URL de la app (la expresión admite `#hash`, necesario por el enrutado). `--user-data-dir` y `BMEDIT_HOME` propios evitan tocar los ajustes reales y hacen que el bloqueo de instancia única se pruebe por carpeta de datos. `BMEDIT_IPC_FAKE_ASR` solo se activa en el entorno de las pruebas y con `!isPackaged` (S-8a sin cambios). Las listas de funciones del preload se actualizaron de 15 a 17 de forma explícita (sigue siendo igualdad exacta).

## Estado de S-1 a S-10 y F-1 a F-10

| Id | Estado | Nota |
|---|---|---|
| S-1 | CERRADO (motor) | Lista blanca, pruebas; la entrada de la ruta por diálogo del proceso principal se revisa en 2.3 |
| S-2 | CERRADO | Ventana estable de 60 s + pruebas |
| S-3 | ABIERTO, bloquea 2.3 | `controller.ts` sigue enviando `approve: true` constante a `project.export`; confirmación en el proceso principal (`dialog.showMessageBox`) antes de cerrar 2.3 |
| S-4 | ABIERTO (Bajo) | Sin cambios en `export.py` / `m_export` |
| S-5 | ABIERTO (Bajo) | Sin cambios; ahora los mensajes con rutas se ven en la interfaz (N-4) |
| S-6 | ABIERTO (Bajo) | Sin cambios |
| S-7 | ABIERTO (Bajo) | Sin cambios |
| S-8 | ABIERTO (Bajo) | `engine.ts:315` sigue con `'C:\Windows'` sin escapar; dos criterios de "dev" |
| S-9 | ABIERTO (Bajo) | `hook_text` sin cambios |
| S-10 | ABIERTO (Informativo) | `Controller.running` solo trabajos con progreso |
| F-9 | CERRADO (sin binario empaquetado) | CSP exacta |
| F-1 | Pendiente de Job | Regla de firewall de `whisper-cli.exe`, no comprobada |
| F-2..F-8, F-10 | Sin cambios desde 2.1 | Dependencias idénticas (`package.json`, lockfile y `.npmrc` intactos) |

## Condiciones

1. S-3 antes de cerrar 2.3; nueva revisión de 2.3 cuando una ruta de clip real entre por el canal (origen por diálogo del proceso principal, repetición del formato en main, copia a `raw/`).
2. N-1 a N-4 y S-4..S-10 se programan sin bloquear (N-3 y N-2 son dos líneas cada uno).
3. Revisión de 2.3 debe incluir mensaje claro para clips en la nube o con enlaces (falso positivo de S-1).

## Verificado

`git diff f898703 2f5c5ac` completo en `motor/bmedit/{serve,paths}.py`, `app/src/{main,preload,shared,renderer}`; lectura completa de las pantallas, utilidades y pruebas nuevas; búsqueda de sinks de XSS; comparación de la cadena CSP de la prueba con `buildCsp`; que el lockfile y `.npmrc` no cambiaron.

## No verificado

- No se ejecutó ninguna prueba (unitarias, E2E, motor): se razonó desde el código; los resultados de pruebas se toman del informe de la tarea.
- Comportamiento real de `os.path.realpath` con unidades `subst` y de `GetDriveTypeW` con unidades virtuales (OneDrive, Google Drive) en este equipo; el análisis es teórico.
- Binario empaquetado (ruta de depuración, `isPackaged`, fusibles): Fase 8.
- Que `engine.dev` no se pueda alterar en tiempo de ejecución por un renderer comprometido: el valor sale del proceso principal por el evento de estado, no se hizo una prueba hostil específica.
- `npm audit` y `pip-audit`: no ejecutados (sin cambios de dependencias).
