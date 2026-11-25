# BMEdit · Bitácora compartida

**Leer al abrir o reanudar una sesión, antes de editar o ejecutar pruebas.** Compare este archivo con `git status --short --branch` y lea la entrada más reciente (la primera). Anote quién toma el trabajo, la fecha y hora de Caracas, los archivos, lo que comprobó (con la orden y su resultado) y el siguiente paso. Hoy trabaja un solo agente a la vez (Claude, `app-developer`; Codex está en pausa por decisión de Job).

Cómo correr las pruebas, siempre en serie y nunca dos a la vez:
- Motor, desde `motor/`: `"$LOCALAPPDATA/bmedit/venv/Scripts/python.exe" -I -m unittest discover -s tests -t .`
- App, desde `app/`: `npm test` (tipos, unitarias, build, E2E con Playwright). Las E2E regeneran capturas en `docs/evidencia-2.*`: si no cambiaron a propósito, se restauran con `git checkout --`.
- Empaquetado, desde `packaging/`: `python -I -m unittest discover -s tests -t .`
- Instalación por usuario (sin administrador): `packaging/README.md`, sección Build.

## 2026-11-25 · Claude (`app-developer`): revisión de seguridad de la Fase 3

`security-guardian` revisó 3.1-3.6 y 3.E1: aprobado con cambios. F3-01..F3-06 cerrados (detalle en `docs/plan/fases.md`); F3-07 y F3-08 (Bajos) pendientes. Ojo para Job: `edicion.otio` ahora apunta al clip de forma relativa (`../../raw/...`); si Resolve o Premiere no lo encuentran al importar, se reenlaza una vez.

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.E1 (motor del editor de estilos)

**3.E1 HECHA**: duplicar, validar por campo, guardar con versión e historial, volver a una versión anterior (`motor/bmedit/style_edit.py`). **Siguiente:** 3.E2 (formulario generado del esquema en la pantalla Estilos), luego 3.E3 (`.bmstyle`).

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.6 (recuperación y modo Asistido)

**3.6 HECHA**: un video que quedó a medias por un cierre se recupera al abrir el espacio (último borrador, ediciones intactas, aviso en la Biblioteca). Nuevo video ofrece el modo Asistido (muletillas y repeticiones quedan dudosas para decidir en el editor). Con esto las tareas del editor 3.1-3.6 están hechas. **Siguiente:** 3.E1 (motor del editor de estilos), 3.E2, 3.E3.

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.5 (OpenTimelineIO)

**3.5 HECHA con salvedad**: el paquete de exportación trae `edicion.otio` (Premiere / DaVinci Resolve) y el `.srt` con las palabras corregidas. No validado con la librería oficial ni abierto en Premiere/Resolve: **pendiente que Job lo pruebe** importando `final/<video>-paquete/edicion.otio` en Resolve (Archivo → Importar → Línea de tiempo). **Siguiente:** 3.6 (recuperación y modo Asistido).

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.4 (vista exacta)

**3.4 HECHA**: «Ver exacto (5 s)» en el Editor renderiza con el motor real y las ediciones actuales solo ese tramo, sin tocar el borrador. Evidencia `docs/evidencia-3/3-4-vista-exacta.png`. **Siguiente:** 3.5 (exportar OpenTimelineIO).

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.3 (paneles del editor)

**3.3 HECHA**: pestañas Cortes, Sonidos y Arreglos en el inspector del Editor; recuperar un corte automático (también silencios), quitar, recuperar o mover un sonido, apagar un arreglo en este clip; todo con deshacer y aplicado al rearmar. Evidencia `docs/evidencia-3/3-3-*.png`. **Siguiente:** 3.4 (vista exacta de 5 s).

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.2 (pantalla Editor)

**3.2 HECHA**: pantalla Editor (desde la Revisión, «Corregir en el editor»): clic en una palabra la corta o la recupera, Mayús+clic corta un tramo, el inspector corrige una palabra sin mover tiempos, I/O + «Cortar tramo», Ctrl+Z / Ctrl+Y, vista previa que salta los cortes al instante y «Rearmar el borrador». Evidencia `docs/evidencia-3/3-2-editor.png`. Pruebas: app 202 unitarias + 68 E2E OK, empaquetado 49 OK; el motor no cambió (último verde: 360 en `8ba0a4c`). **Siguiente:** 3.3 (paneles y pistas de la línea de tiempo).

## 2026-11-25 · Claude (`app-developer`): Fase 3, tarea 3.1 (motor del editor)

**3.1 HECHA**: modelo de edición en el motor (`motor/bmedit/edit.py`; `edit.get/apply/undo/redo` en `serve`). Borrar palabras crea el corte, recuperarlas lo quita, corregir una palabra no mueve sus tiempos, 50 pasos de deshacer, conflicto por `base_rev`, y `project.rerender` rearma con todo eso. Tareas 3.1-3.6 definidas en `docs/plan/fases.md`. Pruebas: motor 360 OK, app 197 + 62 E2E OK, empaquetado 49 OK. **Siguiente:** 3.2 (pantalla Editor).

## 2026-11-25 15:57 (Caracas) · Claude (`app-developer`): 3.W1 espacios desde la app

Único agente en el árbol. **3.W1 HECHA**: en una PC sin `workspaces.json`, la pantalla de espacios es el formulario «Agrega tu primer espacio» (tipo agencia turquesa / oficina FCB ámbar, carpeta con el diálogo nativo, nombre). Luego: «+ Agregar espacio», «Cambiar nombre» y «Quitar…» (confirmación nativa; nunca borra la carpeta). El motor valida y escribe (`motor/bmedit/workspaces.py`, métodos `workspace.check/add/rename/remove`); la página solo ve un `root_id` opaco y el nombre de la carpeta. Agencia y oficina no se pueden solapar ni repetir. Evidencia: `docs/evidencia-3/3w1-*.png`. Revisión estática de `security-guardian`: aprobado con cambios; W1-01..W1-07 cerrados (ver `docs/plan/fases.md`, Estado 3.W1).

**Pruebas, en serie:** motor 347 OK; app 197 unitarias y 62 E2E OK (capturas de 2.x restauradas); empaquetado 49 OK.

**Para Job:** con el build instalado actual (sin 3.W1) la app sigue sin poder agregar espacios; hace falta un instalador nuevo cuando lo decidas (no lo reconstruí, por la regla de no tocar `packaging/dist`).

**Siguiente:** Fase 3 en orden (editor para corregir), luego 3.E1-3.E3.

## 2026-11-25 · Claude (`app-developer`): hallazgos de la firma 2.7 cerrados

Único agente en el árbol. Todo está confirmado y enviado a `origin/main`.

**Hallazgos cerrados** (firma `docs/seguridad/FIRMA-instalador-2.7-2026-11-25.md`):
- **I-2:** `firewall.ps1` fija `PSModulePath` a `$PSHOME\Modules` e importa NetSecurity por ruta completa. Toma Program Files de la carpeta conocida. Una prueba con un módulo NetSecurity falso en `PSModulePath` confirmó el ataque antes del cambio y que ya no se carga. `packs.py` toma System32 de `GetSystemDirectoryW` y ProgramData de `SHGetKnownFolderPath`, cotejado con la unidad del sistema. Las pruebas ponen `ProgramData`, `SystemRoot` y `windir` falsos.
- **I-3:** `build.mjs` escribe `resources\installer\elevado.sha256` (8034 archivos de `installer\` y `python\`) y compila su SHA-256 en el script NSIS. Antes de cualquier paso elevado, el instalador escribe `verificar-elevado.ps1` desde cadenas que lleva dentro el exe y lo ejecuta. Si un archivo sobra, falta o cambió, o si hay un enlace, deshace la instalación sin ejecutar `firewall.ps1` ni `packs.py` (marca `.bmedit-no-verificado`). Además se adoptó NSIS 3.12 (`toolsets.nsis: "1.2.1"`; corrige CVE-2023-37378). Compiló, y la instalación por usuario pasó con el verificador real. Lo que no se ejercitó: alterar un byte durante una instalación real, porque necesita Sandbox. Las pruebas unitarias sí cubren el byte cambiado, la DLL plantada, el archivo faltante, el manifiesto reescrito y la unión.
- **I-4:** `app/src/main/launch-guard.ts`. La app empaquetada sale con código 2 ante `--remote-debugging-*`, `*-cmd-prefix`, `--gpu-launcher`, `--browser-subprocess-path`, `--no-sandbox`, `--disable-web-security`, `--inspect*`, `--js-flags`, `--load-extension` y otros. La compilación de PRUEBA por usuario los acepta solo con `BMEDIT_E2E=1`, y la por máquina nunca. Elegí no abrir jamás la app por máquina con DevTools: la ventana se lee por CDP solo en la de PRUEBA, sin elevar (`ui-instalado.mjs` se niega a correr elevado). La aceptación por máquina comprueba 9 rechazos de la guarda.
- **I-5:** el script de administrador exige un único `BMEdit-Setup-*.exe` y compara su hash con `-Sha256` (o con `SHA256SUMS.txt`) antes de ejecutar nada.
- **I-6:** en la aceptación por máquina, la parte elevada solo instala, desinstala y revisa restos. Hashes, paquetes, fusibles, reglas, canario, ACL, el motor, la app y la guarda corren sin elevar con una tarea programada temporal (`\BMEdit\aceptacion-sin-elevar-*`, usuario interactivo, `RunLevel Limited`, se borra al final). La mecánica se probó aquí sin elevar: la tarea corrió como `PCJOB\Job` sin administrador y se borró.
- **I-8:** la compilación por máquina rechaza las variables que cambian el kit (`ELECTRON_BUILDER_NSIS_DIR`, `ELECTRON_BUILDER_CACHE`, los mirrors y otras) y borra las carpetas descomprimidas del kit para que se vuelvan a extraer del archivo verificado.
- **I-9:** `verify` exige perfil `Any` y sale con 5 si hay reglas de más.
- **I-10:** `customInstall` borra `elevate.exe`; la aceptación lo comprueba.
- **Mojibake:** la consola, Python (`-X utf8`), `ui.json` y `resultado.json` van en UTF-8 sin BOM.

No toqué **I-1** (ACL y `PATH` de `C:\VulkanSDK`): lo lleva el coordinador con Job. Siguen abiertos I-7, I-11, I-12, I-13 y Q-15 (firma Authenticode).

**Primer arranque sin `workspaces.json`:** la app instalada abre y su motor corre; ahora es una comprobación de la aceptación. El aviso ya no manda a un `.bat` que la instalación no trae. Registrar espacios desde la app queda como la tarea **3.W1** en `docs/plan/fases.md`. Esta PC hoy no tiene espacios registrados.

**Pruebas, en serie:**
- Motor: 321 OK (300 s).
- App: 180 unitarias y 53 E2E OK. Las capturas regeneradas se restauraron.
- Empaquetado: 49 OK.
- Instalación por usuario sin elevar (`ae50bfc`): **24/24** (`docs/evidencia-2.7/resultado-por-usuario.json`).

**Instalador nuevo:** `packaging/dist/machine/BMEdit-Setup-0.0.1.exe`, commit `ae50bfc`, limpio, NSIS 3.12. Pesa 481 328 713 bytes (459 MB). SHA-256 `0e602e467baec99c9b5c4eda30b442903cfe6befcff1a94eeefb02897feb488f`. Los hashes de los componentes están en `SHA256SUMS.txt`, junto al instalador.

**Siguiente (Job, PowerShell como administrador):**

    powershell -ExecutionPolicy Bypass -File "C:\Users\Job\Documents\Proyectos OnGoing\BarketingMedia\Apps\editor-offline\packaging\admin\ejecutar-como-administrador.ps1" -Sha256 0e602e467baec99c9b5c4eda30b442903cfe6befcff1a94eeefb02897feb488f -DejarInstalado -SinSandbox

Después: registrar la evidencia de esa corrida, que `security-guardian` firme otra vez, decidir I-1 y activar Windows Sandbox para la prueba sin red.

## Historia condensada (2026-11-23 a 2026-11-25)

- **23-24 nov:** plan, ADR-001..018, Fase 0 (mediciones con voz sintética), Fase 1 (motor de punta a punta, 169 pruebas), transcripción en GPU con whisper.cpp Vulkan. Detalle en `motor/ENTORNO.md` y `spike/RESULTADOS-*.md`.
- **24-25 nov:** Fase 2.0-2.3 (app Electron endurecida, motor por stdio, flujo automático completo), firmadas por `security-guardian`.
- **25 nov, madrugada:** Codex integró 2.4-2.6 con varios agentes. Sus cifras eran comunicadas, no comprobadas. A las 07:15 Job pasó todo el árbol a Claude, y Codex quedó en pausa. Claude encontró la app en rojo (un `serve` que bloqueaba la carga de DLL en Windows) y la dejó en verde: motor 307 OK, app 167 unitarias y 53 E2E OK. 2.4-2.6 quedaron firmadas con cambios. Durante esa noche Codex registró a mano `%LOCALAPPDATA%\bmedit\workspaces.json` y creó un `.docx` de relevo. Por decisión de Job, los dos se borraron después junto con el respaldo del registro de velocidades sintético: la PC empieza **sin espacios registrados** y sin ese documento.
- **25 nov, mañana:** tarea 2.7 construida (instalador por máquina y compilación de PRUEBA por usuario; Q-1, Q-9, Q-10 y Q-11 cerrados; E2E por usuario 20/20). Firma `docs/seguridad/FIRMA-instalador-2.7-2026-11-25.md`: aprobado con cambios, I-1 a I-13.
- **25 nov, 08:54:** Job corrió la aceptación como administrador sobre el build `6783d12`: **24/24**, y luego desinstaló. Windows Sandbox no está activado en esta PC. Evidencia en `docs/evidencia-2.7/aceptacion-admin-261125/`.
