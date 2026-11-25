# ADR-017: Instalador único de Windows y actualizador aparte, opcional y verificado

- Estado: Aceptada por `app-architect` por delegación de Job (2026-11-25). Recoge el diseño propuesto por el coordinador y lo concreta; no se encontró uno mejor.
- Contexto: Job pide (1) un solo instalador de Windows que deje todo listo: app, Python oficial embebido con el motor, ffmpeg/ffprobe, whisper.cpp con Vulkan y sus modelos, DeepFilterNet, la biblioteca compartida de sonidos y LUTs, reglas de firewall y desinstalador; (2) actualizaciones "con las herramientas más nuevas cuando se pueda". Restricciones vigentes: el editor no usa red (ADR-008, S-05), binarios y modelos con SHA-256 fijado (S-09, S-12), aduana para todo lo de terceros (S-06), firmas 2.0-2.2 con F-1 pendiente (regla de firewall de `whisper-cli.exe`) y la nota de `motor/ENTORNO.md`: una regla de firewall por programa no funciona con un `python.exe` de venv, hace falta el Python embebido oficial.
- Reemplaza la parte Windows de ADR-009 (lanzador `.bat` del MVP → instalador). La parte Mac sigue en la Fase 8.

## Decisión

### 1. Instalador (Windows)

| Tema | Decisión | Por qué |
|---|---|---|
| Herramienta | **electron-builder (NSIS)**, ya previsto en el plan (26.18.1, versión a reconfirmar en la fase), con un script NSIS propio para lo que necesita permisos de administrador | Empaqueta Electron con ASAR, integridad y fusibles (S-08, firma 2.1 "Empaquetado"); un solo proyecto de build |
| Alcance | Instalación **por máquina** en `C:\Program Files\BMEdit\` (solo lectura para el usuario), con elevación una sola vez | Los binarios no se pueden alterar sin administrador; las reglas de firewall exigen elevación de todos modos |
| Python | **Paquete embebido oficial** de python.org (`python-3.11.9-embed-amd64.zip`, hash fijado) con las dependencias del motor ya instaladas en el build desde el lockfile con hashes (`--require-hashes --only-binary=:all:`) | Es un `python.exe` real: la regla de firewall por programa funciona (cierra la nota de `ENTORNO.md`); el usuario no necesita Python instalado |
| Herramientas | ffmpeg/ffprobe (los de `tools.json`), `whisper-cli.exe` con Vulkan (compilado por nosotros desde el tag fijado, hash registrado), `deep-filter.exe` 0.5.6; cada uno verificado contra `tools.json` en el build y al arrancar (como hoy) | Mismo control que ya firmó `security-guardian` |
| Modelos y biblioteca | Componentes separados (`models/`, `recursos/`) con `assets.json`/`models.json`; se instalan en `C:\ProgramData\BMEdit\` con permisos de solo lectura para usuarios | Son grandes (varios GB) y cambian a otro ritmo que la app; se comparten entre versiones |
| Formato de entrega | Una carpeta de instalación: `BMEdit-Setup-<versión>.exe` + `componentes/*.bmpkg` (modelos, biblioteca) + `manifest.json` firmado. Job ejecuta **un solo archivo**; el instalador verifica y desempaqueta los componentes que están a su lado. Si el total cabe en un solo `.exe`, se entrega así | NSIS tiene un límite práctico de tamaño para un único ejecutable (**por verificar** con el tamaño real); la carpeta sirve igual en USB |
| Firewall | El instalador crea el grupo de reglas **"BMEdit (sin internet)"**: salida bloqueada para `BMEdit.exe` (Electron), `python.exe` embebido, `ffmpeg.exe`, `ffprobe.exe`, `whisper-cli.exe`, `deep-filter.exe` (y `llama-server.exe` cuando llegue). **No** bloquea `BMEdit-Actualizador.exe`. La app comprueba al arrancar que las reglas existen y lo muestra en Ajustes (si leerlas sin administrador funciona: **por verificar**) | Defensa en profundidad sobre la guardia de sockets (S-05); cierra F-1 |
| Desinstalador | Quita archivos de programa, `ProgramData\BMEdit`, las reglas del grupo y los accesos directos; pregunta si borrar ajustes y registros de `%LOCALAPPDATA%\bmedit`. **Nunca** toca las carpetas de los espacios (proyectos, videos, estilos de marca) | Los proyectos son del usuario |
| Firma del instalador | Sin firma Authenticode al inicio (uso interno): Windows SmartScreen mostrará un aviso ("Más información → Ejecutar de todos modos"). Certificado de firma de código: costo **NO DISPONIBLE** (cotizar) como mejora posterior. La integridad de lo que se instala la garantiza nuestra firma Ed25519 del `manifest.json` (abajo) | No bloquea el uso interno; la firma propia cubre la manipulación |
| Prueba | **Windows Sandbox** (incluido en Windows 11 Pro) sin red: instalar, editar un clip de prueba de punta a punta, comprobar reglas, desinstalar y verificar que no queda nada fuera de lo esperado | Repetible y sin ensuciar la PC de Job |

### 2. Actualizador (aparte, opcional, solo cuando Job lo abre)

- **El editor sigue sin red.** No busca actualizaciones ni avisa solo. En Ajustes → "Versión" muestra la versión instalada y un botón "Abrir actualizador".
- **`BMEdit-Actualizador.exe`** es un programa aparte (segunda app mínima, misma regla de endurecimiento), el único de la instalación al que el firewall le deja salir. Solo corre cuando Job lo abre; no hay tarea programada ni servicio.
- **De dónde descarga:** de un **repo privado solo de versiones** (`editor-offline-releases`, propiedad de Job; crearlo requiere su orden), nunca del código fuente ni de los proyectos originales de terceros. Acceso con un token de GitHub de solo lectura limitado a ese repo, guardado cifrado con DPAPI de Windows (`safeStorage`); si se filtra, no expone el código. Alternativa a evaluar en la fase: un enlace público con contenido cifrado (sin token).
- **Qué descarga:** paquetes de versión **nuestros y probados**: `manifest.json` (versión, notas en español, componentes con tamaño y SHA-256, versión mínima previa) + `manifest.json.sig` + solo los componentes que cambiaron.
- **Verificación:** firma **Ed25519** del manifiesto con la clave pública incrustada en el actualizador (verificación con el `crypto` de Node, sin dependencias nuevas) y SHA-256 de cada componente. La clave privada vive fuera del repo y de la PC de trabajo (USB + respaldo en el gestor de contraseñas de Job); solo se usa para publicar. Si algo no coincide, no se instala nada.
- **Aplicar y volver atrás:** versiones en carpetas paralelas (`C:\Program Files\BMEdit\versiones\<versión>\` + `actual.json`); se conservan la actual y la anterior; botón "Volver a la versión anterior". Los modelos y la biblioteca se comparten entre versiones (por hash). Aplicar pide elevación (instalación por máquina) y cierra el editor antes.
- **Sin internet (oficina FCB):** la misma carpeta de versión copiada a un USB; el actualizador tiene "Actualizar desde carpeta o USB" con exactamente la misma verificación. El instalador también funciona desde el USB.

### 3. Canal interno de versiones ("las herramientas más nuevas cuando se pueda")

"Lo más nuevo" significa **lo más nuevo que pasó nuestra aduana y nuestras pruebas**, nunca lo último sin revisar.

1. **Vigilar:** cada mes (y ante avisos de seguridad) se revisan las versiones nuevas de Electron (parches de Chromium), Python 3.11.x, dependencias del motor y de la app, ffmpeg, whisper.cpp, DeepFilterNet y modelos. Se puede sumar estos orígenes al vigilante de la agencia (`scripts/actualizar-origenes.ps1`) en modo solo aviso.
2. **Cuarentena y aduana:** descarga de la fuente oficial, `auditar-repo.py`, revisión de `security-guardian`; whisper.cpp se recompila desde el tag nuevo sin red.
3. **Fijar:** actualizar `tools.json`, `models.json`, lockfiles con hashes, `VENDORED.md`.
4. **Construir** en una máquina de build limpia (o Windows Sandbox) desde un commit etiquetado.
5. **Probar todo:** pytest del motor, vitest y Playwright de la app, prueba canario sin red, instalación en Windows Sandbox, y **pruebas de regresión de resultado** sobre clips fijos (mismos cortes y subtítulos, P5; loudness; tiempos por tarea comparados con la versión anterior). Un cambio de modelo solo entra si la medición en español (R1/M2) es igual o mejor.
6. **Firma de seguridad** (`docs/seguridad/FIRMA-version-<x>.md`) y **OK de Job**.
7. **Publicar:** firmar el manifiesto con la clave Ed25519, subir al repo de versiones y preparar la carpeta USB.
8. Canales: "prueba" (primero en la PC de Job) y "estable" (oficina FCB y demás PCs).

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Actualización automática dentro del editor (electron-updater, Squirrel) | Rompe "el editor no usa red" y la regla de firewall; decide sin Job |
| Descargar directo de los proyectos originales (GitHub de ffmpeg, whisper.cpp, Hugging Face) en la PC del usuario | Saltaría la aduana y las pruebas; versiones sin fijar |
| Instalación por usuario en `%LOCALAPPDATA%` | Binarios modificables sin administrador; las reglas de firewall igual piden elevación |
| MSI (WiX) o Inno Setup | Válidos, pero duplicarían lo que electron-builder ya hace para Electron (ASAR, integridad, fusibles); se reconsideran si NSIS falla con el tamaño |
| Python del sistema o venv | No admite regla de firewall por programa (ver `ENTORNO.md`); depende de la PC |
| Sin firma propia, solo HTTPS | HTTPS no protege de un archivo cambiado en el repo, en el USB o en la PC |

## Consecuencias
- Pendiente de Job: crear el repo privado de versiones; generar y guardar la clave Ed25519; aprobar la tecnología del actualizador en su fase.
- La firma 2.1 pedía revisar en el empaquetado los fusibles `OnlyLoadAppFromAsar`, la ubicación del motor embebido y las reglas del ejecutable final: entran como criterios de aceptación de la fase del instalador.
- Las rutas de `%LOCALAPPDATA%\bmedit\bin|models` que hoy usa el motor pasan a `Program Files`/`ProgramData` en la versión instalada; en desarrollo se mantienen.
- Mac (Fase 8): `.dmg` con notarización (US$99/año) o sin firmar; mismo actualizador y mismo formato de versión.
