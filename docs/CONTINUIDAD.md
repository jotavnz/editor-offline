# BMEdit · Bitácora compartida

**Leer al abrir o reanudar una sesión, antes de editar o ejecutar pruebas.** Contrastar este archivo con `git status --short --branch`, `git worktree list` y los cambios del frente que se vaya a tomar. Registrar aquí quién lo toma, fecha y hora de Caracas, archivos, comprobación obtenida y siguiente paso. Si el frente ya tiene responsable, coordinar con él antes de tocarlo. En esta pasada el coordinador integra los avisos de los especialistas.

## Base recuperada · 2026-11-25

- Rama local `main`. Base de motor 2.3 en `52dd96b`, analizador en `6e50340`, mejora de imagen en `0850e85`, app 2.3 en `1edd11d`, prototipo de instalador en `35c3671`.
- El desarrollador anterior dejó trabajo sin confirmar en motor, IPC y reproductor. La revisión histórica se hizo en un árbol temporal de `1edd11d`. Conservarlo hasta que seguridad termine de verificar su evidencia.
- Seguir los criterios de [fases](plan/fases.md), [diseño](design.md), ADR-005, 011, 013, 014, 016–018 y el boceto de `mockup/`. El encargo interrumpido abarca ejemplo + 2.4, 2.5, 2.6. El instalador tiene su propia aceptación 2.7.

## Registro de integración · 2026-11-25 02:00 Caracas

| Frente | Responsable en esta pasada | Estado, evidencia y siguiente comprobación |
|---|---|---|
| Motor Python | Agente motor | Integra proxy, gancho, decisión pendiente, exclusión por proyecto, exportación configurable, análisis de ejemplo y mejoras opcionales. La suite completa está corriendo, sin solaparla con las pruebas Electron. Archivos en `motor/bmedit` y `motor/tests`. |
| Pantallas | Agente pantallas | Revisión, cortina, Exportar, Estilos y Rendimiento conectados. TypeScript pasó una primera comprobación. Faltan pruebas integradas y capturas en ambos frentes de UI y motor. Edita renderer y sus pruebas unitarias. |
| Seguridad e instalador | Agente seguridad | Retoma [firma 2.3](seguridad/FIRMA-fase-2.3-2026-11-25.md). Ajustó pines de motor y empaquetado, incorporó desactivación de telemetría OCR y revisa staging para las rutas reales de la instalación. Debe dejar veredicto y distinguir el árbol evaluado del prototipo anterior. |
| Integración, pruebas Electron y relevo | Coordinador Codex | Contratos IPC validados de exportación y rendimiento, confirmación nativa, limpieza de rutas en avisos, separación de clips por espacio. Pruebas de proxy, exportación real por perfil, estilo guardado y reproducción con proyecto sintético de 1.500 palabras en preparación. Se ejecutan después del motor. |

## Reglas para la siguiente sesión

1. Leer la **última entrada fechada** y comprobar la base y el diff local. Los archivos nuevos sin seguimiento también forman parte de la integración. La ficha de la oficina apunta aquí.
2. Reclamar el frente antes de editar. Para un relevo, anotar la última prueba que realmente terminó y el siguiente paso. Si se vuelve a abrir una sesión antigua, releer este archivo antes de ejecutar comandos de un mensaje anterior.
3. Ejecutar en serie la suite de motor desde `motor/` con el Python de `%LOCALAPPDATA%\bmedit\venv\Scripts` y la de la app con `npm test` desde `app/`. Las pruebas Electron usan confirmaciones nativas simuladas y espacios temporales.
4. Revisar los cambios contra el boceto y los ADR, ejecutar pruebas independientes, consignar discrepancias por archivo y dejar un veredicto con el alcance preciso. Actualizar aquí y en el plan al cerrar. Para material real, instalador final, firewall elevado y distribución, registrar evidencia por separado.

## 02:05 · Relevo a tres agentes Terra 6.1

Los tres agentes iniciales quedaron sin turno por un límite del servicio. `terra_motor`, `terra_ui` y `terra_seguridad` tomaron respectivamente los mismos archivos indicados en la tabla. La suite Python anterior siguió en ejecución; motor recuperó su registro en `%TEMP%\bmedit-codex-motor-suite.log` e investiga el fallo de `test_serve_app.Flow.test_flow`. La verificación TypeScript pasó. Seguridad comprobó que el marcador histórico `RESULTADOS_PRUEBAS` aún necesitaba sustituirse por evidencia. El coordinador mantiene el turno de Electron pendiente de liberación por motor.

## 02:06 · Pines activos y pruebas

Seguridad sincronizó las siete versiones con los archivos verificados del wheelhouse local. `pip check` observa que dos paquetes declaran `opencv-python`, aunque el entorno usa la variante `opencv-python-headless`; se contrasta con las pruebas de análisis y OCR. Motor corrigió la expectativa de `test_flow` para el rechazo de una exportación con cambios pendientes. La suite completa con el entorno actualizado escribe en `%TEMP%\bmedit-motor-suite-final.err.log`. Pantallas ya filtra los estilos sin revisar en Nuevo video y los conserva en Estilos. El documento Word está creado y pendiente de incorporar los resultados de las pruebas integradas.

## 02:10 · Primer uso en esta PC y candidato local

El archivo por usuario `%LOCALAPPDATA%\bmedit\workspaces.json` no existía. Se registraron los directorios locales ya existentes con IDs `agencia` y `oficina-fcb`, tipos `agency` y `office`, previa validación de raíz y de `clientes/` y `marcas/`. Se comprobó la lectura de ambos con `launcher.load_workspaces()`. Esta configuración vive fuera del repositorio. Las pruebas automáticas siguen usando espacios de prueba temporales. Terra QA prepara un candidato de instalación en una carpeta independiente del prototipo anterior.

## 02:15 · Motor validado y dos correcciones de integración

Con el entorno fijado, el motor aprobó **303 pruebas en 315,207 s**. Después de adelantar la validación de rutas en Windows, se repitieron las 10 pruebas de `test_serve_app`, todas aprobadas. La suite principal dejó avisos `ResourceWarning` por manejadores sin cerrar. En Electron, la primera ronda descubrió un caso de proyectos anteriores con entradas de gancho vacías; se adaptó el validador manteniendo la numeración del motor. Después pasaron 165 pruebas unitarias. La primera ronda E2E identificó que la cola ocultaba un video temprano sin nombre de proyecto visible. Se corrigió el filtro por etapa y se inició otra pasada completa. Ya se comprobó una exportación real a 720 × 1280 y 24 fps y una primera medición de 20 saltos del reproductor. El candidato de instalación espera a que quede firme el bundle.

## 05:20 · app-developer (Claude) reanudado: no edita, devuelve el frente

La sesión original de `app-developer` (la que dejó el trabajo sin confirmar: `style-from` en CLI, `style.fromReference`/`style.saveDraft` en motor e IPC, rama `packaged` de `engine-config.ts`, `proxy.py`, `lib/timeline.ts`, `PreviewPlayer.tsx` y sus pruebas `test_style_from.py`, `test_review_preview.py`, `style-from.test.ts`, `timeline.test.ts`) se reanudó a las 05:20 y encontró esta bitácora con los frentes ya tomados. No editó código ni ejecutó pruebas después de leerla, para no pisar a los responsables actuales. Su última corrida completa del motor (antes del relevo, árbol a mitad de cambio) dio 271 pruebas con 2 fallos y 4 errores; queda superada por la de 02:15 (303 aprobadas). El parche de `packaging/stage.py` (que esta sesión no pudo quitar: el clasificador de permisos bloqueó la edición en `packaging/`) ya no está en el árbol: lo retiró el frente de seguridad e instalador, y la rama `packaged` vive en `engine-config.ts`. Nada confirmado ni enviado por esta sesión.

## 07:15 · Claude (`app-developer`) retoma todo el árbol (decisión de Job: "Claude retoma todo")

Codex quedó en pausa por orden de Job. Desde esta entrada **Claude es el único que trabaja en este árbol**. Las cifras de las entradas anteriores eran comunicadas, no comprobadas. Esto es lo que se verificó:

- **Motor**: el árbol que dejó Codex dio 303 OK (278 s), cifra confirmada. Con los cambios de esta sesión da **307 OK** (277 s).
- **App**: lo que dejó Codex **no estaba en verde**. Había 166 unitarias OK y 50 E2E OK, pero `flow.spec.ts › styles` fallaba y 2 E2E no llegaron a correr. Causa: en Windows, el bucle de `serve` dejaba una lectura síncrona de stdin pendiente, y eso bloqueaba la carga de DLL nativas (numpy, cv2, numba...) en el hilo del trabajo. El análisis de referencia se quedaba en "Midiendo el ritmo de cortes" hasta que la app mandara otra petición. La CLI y las pruebas en proceso no lo reproducen. Arreglo: `serve._PipeReader` (PeekNamedPipe) más una prueba con el demonio real. Después: **167 unitarias y 53 E2E OK** (ver la entrada de cierre).
- **Venv**: coincide con `requirements.lock`. Comprobado con `pip install --dry-run --require-hashes --no-index` desde el wheelhouse y comparando `pip freeze`. Fechas y hashes de los 7 pines de P-1 contrastados con PyPI: publicados antes del 2026-11-11, sin retirar, 0 avisos.
- **Hallazgos 2.3 cerrados con prueba**: P-1, P-2, P-3 (prueba nueva por el despachador), P-4 (prueba nueva con una pasada que falla), P-5, P-6 y P-9 (1, 2). P-7 y P-8 siguen como informativos.
- **Otros arreglos**: `motor/ENTORNO.md` tenía los acentos convertidos en "?". Rendimiento ahora muestra modelos con "Falta modelo", el hardware detectado, chips CPU/GPU, la medición en "s por minuto" y los textos del boceto.
- **Mediciones**: `spike/RESULTADOS-fase2.md`.
- **Fuera del repositorio** (lo hizo Codex a las 02:10): `%LOCALAPPDATA%\bmedit\workspaces.json` registra la oficina de la agencia y la oficina FCB como espacios. Job debe confirmar que lo quiere así.
- **Pruebas y registro local**: la suite del motor escribe en el registro real `%LOCALAPPDATA%\bmedit\speed-log.jsonl`, y eso mezcla mediciones sintéticas en "Medido en esta PC". Pendiente aislarlo.
- **`docs/Relevo-BMEdit-2026-11-25.docx`**: no se confirma. Está desactualizado (dice que la app "está en curso") y repite esta bitácora.

Siguiente: firma de `security-guardian` del árbol nuevo, y luego 2.7 (instalador).

## 07:35 · Cierre de la toma de Claude

Árbol confirmado y enviado a `origin/main` en 5 commits: pines y telemetría (P-1, P-2), motor 2.4-2.6, app 2.4-2.6, empaquetado y documentación. La última corrida en serie dio: motor **307 OK**, app **167 unitarias y 53 E2E OK**. La E2E de rendimiento de la vista previa se corrió además 3 veces seguidas, las tres en verde. Las capturas de 2.2 y 2.3 que regeneran las E2E se restauraron (no cambiaron a propósito). Capturas nuevas a 1440x900: `docs/evidencia-2.4/`, `-2.5/` y `-2.6/`. `docs/Relevo-BMEdit-2026-11-25.docx` queda sin confirmar.

Abierto: firma de `security-guardian` sobre `cf6fa5b..HEAD`. Faltan también la prueba con material real de cámara, aislar `speed-log.jsonl` de las pruebas del motor y la tarea 2.7 (instalador; ver `docs/plan/fases.md`).

## 12:33 · Claude (`app-developer`): tarea 2.7, instalador único de Windows

Único agente escribiendo en el árbol (seguridad solo leyó y firmó `524f923`). Hecho y confirmado en `origin/main`:

- **Motor y app** (`df0532c`): Q-1 (Rendimiento ya no ejecuta Real-ESRGAN; la sonda de GPU corre solo con Calidad máxima activada), Q-10 (el paquete anterior va a `_anteriores`, se limpian `.export-*`, restauración paso a paso), Q-11 (`ref.wav` dentro del espacio), `BMEDIT_SPEED_LOG` (la suite escribe en un registro temporal; `test_zz_speed_log_isolation` comprueba que el real no cambia), `BMEDIT_FASTER_WHISPER_DIR` y la distribución instalada en `engine-config.ts` (`layout.json`: ProgramData por máquina, `<instalación>\data` en la prueba por usuario).
- **Registro real de velocidades**: las 1 946 líneas eran sintéticas (duraciones de los clips de prueba de 5/10/12/14/20 s y la voz SAPI de ~37,9 s, más sus exportaciones). Se quitaron; copia intacta en `%LOCALAPPDATA%\bmedit\speed-log.jsonl.respaldo-261125-antes-de-limpiar`.
- **Empaquetado** (`965ab39`, `3f74add`, y la corrección de la E2E): `stage.py` solo desde HEAD limpio con `BUILD.json`; paquetes `.bmpkg` verificados (índice confiable dentro del exe, copia verificada antes de extraer, raíz de datos creada con descriptor de seguridad); NSIS con carpeta fija (Q-2), firewall que falla cerrado y se deshace (Q-5), kit NSIS verificado por hash (Q-9); revisión independiente de código aplicada (2 Altos, 4 Medios).
- **Pruebas en serie**: motor 321 OK; app 168 unitarias + 53 E2E OK; empaquetado 29 OK; E2E de la versión instalada por usuario 20/20 (`docs/evidencia-2.7/`). Capturas 2.2, 2.3 y 2.6 restauradas.
- **Tamaños medidos**: instalador 459 MB; componentes 2 986 MB; instalado 1 661 MB de programa + 2 986 MB de datos.

Pendiente (Job, como administrador): `packaging/admin/ejecutar-como-administrador.ps1` (instalación por máquina, reglas reales, canario, ACL de ProgramData, desinstalación) y activar Windows Sandbox para la misma prueba sin red. Después, firma de `security-guardian` del empaquetado. `docs/Relevo-BMEdit-2026-11-25.docx` sigue sin confirmar.
