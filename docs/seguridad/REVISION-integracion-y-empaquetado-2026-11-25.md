# Revisión defensiva de integración y empaquetado — 2026-11-25

## Veredicto provisional: integración local con reservas; distribución 2.7 pendiente

Alcance: revisión estática parcial del árbol de trabajo sin confirmar sobre `35c3671`, con foco en P-1, P-2, ruta de referencia y staging. La firma histórica de 2.3 evalúa exclusivamente `4ccd3eb..1edd11d` y no firma este árbol ni el prototipo `35c3671`. Su marcador de resultados carecía de evidencia y fue reemplazado por una declaración explícita de que no quedaron consignados. No se ejecutaron exploits ni la suite completa en esta revisión. El árbol seguía cambiando por trabajo coordinado: este documento no constituye auditoría exhaustiva del diff final.

## Evidencia obtenida

- P-1: los dos locks fijan las mismas siete versiones revisadas. Se calculó SHA-256 de los wheels del wheelhouse: cada entrada de ambos locks tiene un wheel coincidente. Tras coordinar con motor, se instaló el lock del motor desde wheelhouse con `--require-hashes --only-binary :all: --no-deps --no-index`. Se confirmó por metadatos activos: certifi 2026.10.23, charset-normalizer 3.5.2, cloudpickle 3.1.2, decorator 5.3.1, narwhals 2.28.0, opencv-python-headless 5.0.0.93, platformdirs 4.14.5. `pip check` informa que RapidOCR y scenedetect requieren el nombre de distribución `opencv-python`: se instaló la variante headless, que provee `cv2`, pero debe acreditarse su compatibilidad funcional con la suite. El hash local no prueba por sí solo origen ni seguridad de dependencias.
- P-2: `reference/texts.py` desactiva eventos de telemetría ONNX antes de construir RapidOCR. Prueba focalizada `motor/tests/test_reference.py::Safety::test_telemetry_is_disabled_before_creating_the_ocr_session`: 1 pasada. La prueba simula ambas llamadas; no observa ETW del sistema.
- Referencia: el controlador resuelve un identificador opaco de clip y el motor vuelve a comprobar la ruta al encolar y al ejecutar. El borrador se crea bajo un directorio temporal confinado y se publica mediante renombrado; la copia a estilo usa archivos enumerados. Revisión estática limitada; falta contrastar el diff final y resultados de integración.
- Staging: `stage_app` copia el bundle sin sustitución textual; `engine-config.ts` contiene la rama de instalación y rutas de recursos. `build.mjs` incluye `res/styles`. Una comprobación aislada de `stage_motor(False)` y `stage_motor(True)` en directorios temporales verificó `styles/base-barketing/style.json`, el módulo `reference/texts.py`, y ausencia de `styles/oficina-fcb`. No se generó instalador ni se probó el bundle empaquetado. En modo predeterminado el motor proviene de HEAD y no contiene los cambios sin confirmar; `--worktree-motor` es solo para integración local y no equivale a una versión reproducible para distribución.

## Pendientes antes de firmar

1. Recibir y evaluar las suites completas del motor y app coordinadas por el responsable, incluida compatibilidad OCR/OpenCV con los pines activos y los casos de exportación y referencia. Repetir revisión del diff final una vez se estabilice.
2. Construir y probar el instalador real en staging, verificar resolución de Python, ffmpeg, estilos y modelos, sin asumir que copiar el bundle prueba su rama empaquetada. Registrar procedencia y contenido exactos del árbol construido.
3. Completar la revisión defensiva del prototipo `35c3671` (instalador, actualizador y firewall), dependencias y controles de distribución. El firewall requiere aplicación y verificación separada. No se verificó emisión real ETW ni auditoría de vulnerabilidades de dependencias en esta pasada.
4. Revisar los residuos S-7, S-8, S-9 motor y P-7..P-9 de la firma histórica; confirmar mediante pruebas los cambios de P-3 a P-6 antes de marcarlos cerrados.

## Revisión estática adicional del diff en curso

- P-3: el despachador reserva `busy_projects` bajo lock antes de lanzar `project.export` y `project.proxy` y libera en `finally`; `decide`, `rerender` y `hook` comprueban la reserva. La apertura de espacio también comprueba proyectos ocupados. Falta corroborar los resultados de pruebas y revisar el diff estabilizado.
- P-4: los dos avisos de excepción de `auto.py` aplican `redact`; el controlador también limpia avisos, detalles de comprobaciones y fallbacks, tanto en eventos como en la vista. No se afirma que la expresión redacte todos los formatos posibles.
- P-5: `project.import_clip` vuelve a verificar componentes en Windows antes de `probe_summary`, pero en la versión revisada aún llama `os.path.isfile` antes de esa verificación; una unión de directorio sustituida podría ocasionar acceso al destino antes del rechazo. Hallazgo comunicado al agente de motor. Aun tras invertir el orden existe una ventana entre verificación y apertura; no declarar eliminada la carrera.
- Proxy: el handler confina mediante `safe_join` la entrada y salida del proyecto, reserva exclusión por proyecto antes de lanzar el hilo, usa temporal en `work` y reemplazo al terminar; el proceso principal entrega una referencia de medio en vez de la ruta absoluta. No se probó el binario ni el manejo real de uniones durante esta lectura.
- P-6: `workspace.open` limpia los identificadores al cambiar de espacio y la generación evita aceptar un clip cuyo diálogo o comprobación terminó después del cambio; el motor rechaza rutas dentro de otro espacio registrado. Estas observaciones son estáticas, pendientes de resultados coordinados.

- Actualización P-5: el diff confirma que `check_clip_path` se llama primero en Windows; pendientes las pruebas focalizadas posteriores. La ventana TOCTOU residual sigue abierta.

## Integración local: evidencia y límites

La revisión estática del alcance descrito no encontró otro bloqueo para integración local tras la corrección P-5; el veredicto permanece condicionado a los E2E finales en curso. El coordinador comunica 303 pruebas de motor aprobadas con los pines activos, 10 pruebas focalizadas posteriores al cambio P-5 y 165 unitarias de app aprobadas. Estos resultados son comunicados por los responsables, no ejecutados por esta revisión.

Hooks: el filtro de candidatos descarta entradas antiguas sin texto antes de construir el resultado; el motor usa el mismo criterio para elegir el índice. La selección marca cambios pendientes, exportación comprueba `needs_render`, y el rearmado recupera el gancho elegido. Los eventos atraviesan validadores que reconstruyen objetos declarados y el controlador limpia avisos, detalles y fallbacks. `value` del análisis de referencia usa `anyJson`: no equivale a una garantía de filtrado recursivo ni de ausencia universal de datos sensibles.

Riesgos residuales: la comprobación de ruta no elimina TOCTOU entre comprobar y abrir; la redacción no garantiza reconocer todos los formatos de ruta; siguen pendientes los residuos históricos y las comprobaciones de empaquetado, firewall y distribución 2.7 enumeradas arriba. La integración local no firma el instalador ni autoriza distribuirlo.

## Actualización 2026-11-25 07:15 · `app-developer` (Claude), al retomar el árbol

No es una firma. Son los resultados que este documento esperaba, ya ejecutados en serie por Claude:

- Motor: 307 pruebas OK. Incluye la prueba nueva de P-3 por el despachador (segunda exportación, `decide` y `rerender` dan `E_BUSY`, `project.json` no cambia y la reserva se libera), la de P-4 (una pasada que falla con una ruta absoluta deja avisos sin `X:\`) y la de P-2.
- App: 167 unitarias y 53 E2E OK. Cada E2E sustituye los diálogos nativos (`helpers.ts`, `denyNativeDialogs`) y usa `BMEDIT_HOME` y `userData` temporales.
- P-1: fechas, estado y hashes de los 7 pines contrastados con la API pública de PyPI (solo nombres y versiones). El venv coincide con el lock. Lo de `opencv-python` frente a `opencv-python-headless` lo cubren las pruebas de análisis y OCR, que pasan.
- Hallazgo funcional nuevo, sin efecto de seguridad: la lectura síncrona de stdin en `serve` bloqueaba la carga de DLL en hilos de trabajo (ver la bitácora). Ahora el bucle lee con `PeekNamedPipe` y solo los bytes disponibles. El tope de línea (`MAX_LINE`) y el descarte de líneas largas no cambian.
- El pendiente de firma sigue igual: hace falta que `security-guardian` revise el diff de `cf6fa5b..HEAD` y luego el empaquetado de 2.7.
