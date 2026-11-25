# Firma de seguridad: tarea 2.7, instalador real de Windows (por máquina y prueba por usuario)

Fecha: 2026-11-25. Revisor: `security-guardian`. Revisión **estática**. No se ejecutaron las suites, el instalador ni nada elevado. El coordinador informa en HEAD: motor 321 OK, app 168 unitarias + 53 E2E OK. Esta firma no repite esas cifras como evidencia propia.
Alcance: `git diff 524f923..1060990`: `df0532c` (motor y app: Q-1, Q-10, Q-11, registro de velocidades aislado, rutas de datos instaladas), `965ab39` (empaquetado: staging desde HEAD limpio, componentes verificados, carpeta fija, grupo de firewall que falla en cerrado), `3f74add`, `6783d12` y `1060990` (solo documentos). Se leyeron completos `packaging/admin/ejecutar-como-administrador.ps1`, `packaging/e2e/{probar-instalado.ps1,ui-instalado.mjs,fuses.mjs,canario_red.py}`, `packaging/installer/{installer.nsh.tmpl,firewall.ps1,packs.py}`, `build.mjs`, `stage.py`, `afterpack.cjs` y `pins.json`, el diff del motor y `engine-config.ts`. También las plantillas NSIS de electron-builder 26.18.1 que se usan (`installSection.nsh`, `extractAppPackage.nsh`, `uninstaller.nsh`, `installer.nsi`) y `app-builder-lib/out/toolsets/windows.js`.
Artefactos revisados en `packaging/dist/machine/`: `BUILD.json`, `SHA256SUMS.txt`, el instalador, `componentes/` y `win-unpacked/`.
Contexto de la PC (solo lectura): `PATH` de la máquina, ACL de sus carpetas, `HKCU\Environment`, `PSModulePath` y la carpeta de módulos del usuario. El repositorio es privado (`gh repo view`: PRIVATE).

## Veredicto

- **Job puede correr ahora el script de aceptación como administrador: SÍ, con las 4 comprobaciones previas de abajo.** El script hace lo que dice su cabecera. No usa red. Tampoco borra nada fuera de la instalación que él mismo crea (`C:\Program Files\BMEdit`, los archivos registrados en `C:\ProgramData\BMEdit`, las reglas del grupo) ni fuera de su carpeta de resultados. Nada toca `%LOCALAPPDATA%\bmedit` ni los espacios: la prueba incluso lo comprueba con una huella antes y después. Los riesgos que encontré exigen que ya haya código malicioso corriendo con la cuenta de Job sin elevar. Para una sola corrida vigilada son aceptables; para el uso diario y para distribuir, no.
- **Instalador 2.7: APROBADO CON CAMBIOS para pruebas en esta PC. NO APROBADO todavía para dejarlo instalado como herramienta diaria ni para otra PC.** Q-1, Q-2, Q-5, Q-9, Q-10 y Q-11 están cerrados en el código. Quedan tres Medios nuevos de la misma familia que Q-2 (un proceso elevado que confía en algo que el usuario sin elevar puede cambiar): I-2, I-3 e I-4. Además hay un Alto de la PC, fuera del código de BMEdit (I-1).
- `--remote-debugging-port`: **bloquearlo en la compilación por máquina** (I-4). `elevate.exe`: su contenido es el del kit NSIS fijado, pero no hace falta; **quitarlo** (I-10).

### Antes de correr `ejecutar-como-administrador.ps1` (4 comprobaciones, en una consola NORMAL)

1. Árbol sin cambios: `git -C "<repo>" status --short -- packaging` no imprime nada y `git -C "<repo>" rev-parse HEAD` da `1060990bc0495ace498a3ac0500ec119866211eb` (o un commit posterior que solo cambie documentos).
2. Instalador correcto: en `packaging\dist\machine\` hay **un solo** `BMEdit-Setup-*.exe` y `Get-FileHash` da `7E9E77A794B2AD370C63C551EBD272428E71165E541EC4F9D0BD9E2D13153E2B`. Esta firma lo comprobó y coincide con `SHA256SUMS.txt`. `BUILD.json` dice commit `6783d12`, `clean: true`, y de `6783d12` a `1060990` solo cambian `docs/`.
3. Nada suplanta programas del sistema (I-1, I-2): `Get-ChildItem 'C:\VulkanSDK\1.4.363.0\Bin\*' -Include powershell.exe,node.exe,taskkill.exe,git.exe,icacls.exe,netsh.exe` no devuelve nada, y `Test-Path "$HOME\Documents\WindowsPowerShell\Modules"` da `False`. Hoy (2026-11-25) las dos cosas son así.
4. Durante la corrida no hay otros agentes, descargas ni programas nuevos abiertos. La primera vez, córralo **sin** `-DejarInstalado` (instala, prueba y desinstala).

## Hallazgos nuevos

### Alto

**I-1. La PC tiene una carpeta escribible por cualquier usuario como PRIMERA entrada del `PATH` de la máquina: `C:\VulkanSDK\1.4.363.0\Bin` (ACL: `Authenticated Users: Modify`). Está fuera del código de BMEdit, pero afecta todo lo elevado.**
Cualquier proceso elevado o de servicio que busque un programa o una DLL por nombre en el `PATH` mira primero ahí, y cualquier proceso sin elevar puede dejar ahí un `powershell.exe`, `node.exe`, `taskkill.exe`, `git.exe` o una DLL. El resultado es ejecución como administrador, y como SYSTEM si un servicio carga una DLL que falta. En esta tarea lo usan `ejecutar-como-administrador.ps1` (`& powershell ...` por nombre), `probar-instalado.ps1` (`& powershell`, `node`) y `ui-instalado.mjs` (`taskkill`, `powershell`). El instalador NSIS no lo usa (llama por ruta absoluta). Es la única entrada escribible del `PATH` de la máquina. Hoy no hay ningún ejecutable que suplante a esos nombres.
Arreglo (decisión de Job, como administrador; no lo cambié): quitar la escritura de `Authenticated Users` en `C:\VulkanSDK` (por ejemplo, reinstalar el SDK en `C:\Program Files` o reemplazar ese ACE por lectura) y mover esa entrada del `PATH` detrás de `C:\Windows\system32`. En los scripts elevados, llamar por ruta absoluta (`"$PSHOME\powershell.exe"`, `[Environment]::SystemDirectory + '\taskkill.exe'`).

### Medio

**I-2. El código elevado confía en el entorno del usuario: módulos de PowerShell y variables (`firewall.ps1`, `packs.py` `lock_acl`/`data_root`).**
(1) El instalador y el desinstalador corren `firewall.ps1` elevado. Ese script usa `New-NetFirewallRule`, `Get-NetFirewallRule` y `Remove-NetFirewallRule`, que PowerShell 5.1 autocarga buscando en `PSModulePath`. La primera entrada es `%USERPROFILE%\Documents\WindowsPowerShell\Modules`, que el usuario sin elevar puede escribir. Un módulo `NetSecurity` falso en esa carpeta corre como administrador en cada instalación o desinstalación. A diferencia de I-3, no necesita ganar una carrera. `-NoProfile` no lo evita.
(2) `packs.py` ejecuta elevado `icacls.exe` desde `os.environ["SystemRoot"]` y elige la carpeta de datos con `os.environ["ProgramData"]`. El proceso elevado hereda las variables de `HKCU\Environment`, que el usuario puede escribir. Para `windir` está probado que una variable de usuario la redefine (es una técnica conocida); para `SystemRoot` y `ProgramData` no lo verifiqué. Con `SystemRoot` redefinida se ejecutaría otro `icacls.exe`. Con `ProgramData` redefinida, la raíz de datos quedaría dentro de una carpeta del usuario, que puede mover la carpeta creada aunque sea de Administradores (tiene permiso de borrar hijos en la carpeta madre) y poner un enlace en su lugar.
(3) `firewall.ps1` compara con `$env:ProgramFiles`. Si la redefinen, solo se rechaza la instalación (código 6), así que solo hay negación de servicio.
Hoy `HKCU\Environment` solo tiene `OneDrive`, `Path`, `TEMP` y `TMP`, y la carpeta de módulos del usuario no existe.
Arreglo: en `firewall.ps1`, como primera línea después de `param`: `$env:PSModulePath = Join-Path $PSHOME 'Modules'` e `Import-Module (Join-Path $PSHOME 'Modules\NetSecurity\NetSecurity.psd1') -ErrorAction Stop`. `$PSHOME` sale de la ruta del exe, que es `$SYSDIR`, y no de una variable. Lo mismo al principio de los dos scripts de aceptación. En `packs.py`, usar `GetSystemDirectoryW` y `SHGetKnownFolderPath(FOLDERID_ProgramData)` por ctypes en vez de `os.environ`. Otra opción: que NSIS pase `--data-root` (con `SetShellVarContext all`, `$APPDATA` sale de la API y no del entorno) y que `packs.py` exija que coincida con la carpeta conocida. Prueba: con `PSModulePath` y `SystemRoot` falsos en el entorno, `firewall.ps1 -Action list` y `packs.py` siguen usando las rutas del sistema.

**I-3. Todo el árbol del programa pasa por el `%TEMP%` del usuario antes de llegar a Program Files, y después se ejecuta elevado (`extractAppPackage.nsh` de electron-builder; `installer.nsh.tmpl`).**
electron-builder descomprime la app en `$PLUGINSDIR\7z-out`, dentro del `%TEMP%` de la cuenta que eleva, que es la de Job y que sus procesos sin elevar pueden escribir. Después la copia con `CopyFiles` a `C:\Program Files\BMEdit`. A continuación `customInstall` ejecuta elevados `firewall.ps1` y `python.exe packs.py` desde esa copia. La plantilla tiene razón en no usar `$PLUGINSDIR` para sus propios scripts, pero lo que llega a Program Files es tan confiable como lo que pasó por `%TEMP%`. Quien gane la carrera de cambiar `firewall.ps1`, `packs.py`, `python311.zip` o una `.pyd` en `7z-out` obtiene ejecución como administrador. Hay dos casos más de la misma clase. (a) El desinstalador NSIS se copia a `%TEMP%` y se vuelve a lanzar desde ahí; NSIS antes de 3.09 tiene CVE-2023-37378 en el manejo de esa carpeta, y el kit fijado es NSIS 3.0.4.1. (b) En una actualización (`isUpdated`), si un archivo está ocupado, `un.atomicRMDir` mueve Program Files a `$PLUGINSDIR\old-install` y después lo devuelve desde ahí. Los plugins NSIS (`nsExec`, `Nsis7z`) también se cargan desde `$PLUGINSDIR`. No verifiqué si NSIS 3.0.4.1 protege esa carpeta con una ACL propia al estar elevado.
Arreglo: (a) antes del primer paso elevado de `customInstall`, comprobar el SHA-256 de todo lo que se ejecuta o se lee elevado (`resources\installer\*`, todo `resources\python\`). Hacerlo con un manifiesto cuyo hash se compila en el script NSIS (`!define`) y una orden de PowerShell en línea, sin archivos y con `$SYSDIR`. Si no coincide, deshacer como en Q-5. (b) Probar `toolsets: { nsis: "1.2.1" }`: NSIS 3.12, ofrecido por electron-builder 26.18.1 con checksum fijado en `windows.js`. (c) Repetir la aceptación. Prueba: modificar un byte de `firewall.ps1` en `7z-out` (en Sandbox, con un punto de pausa) y exigir que la instalación se deshaga.

**I-4. La compilación por máquina acepta `--remote-debugging-port` y otros switches de Chromium, y la aceptación la abre ELEVADA con DevTools abierto (`ui-instalado.mjs`; `app/src/main/index.ts` no filtra `argv`).**
Con `--remote-debugging-port=N`, cualquier proceso local, incluso de otra cuenta, puede conectarse por CDP a `127.0.0.1:N` sin autenticarse. Así maneja la página y, a través del preload, el motor. En el uso diario solo puede hacerlo quien ya ejecuta código como Job, así que no da privilegios nuevos. En la aceptación es distinto: `probar-instalado.ps1` está elevado, lanza `node` (con `@playwright/test` desde `app/node_modules`, escribible por el usuario) y este abre `BMEdit.exe` elevado con el puerto. Mientras dura la prueba, un proceso sin elevar puede leer el puerto (`DevToolsActivePort` en `WorkDir`) y manejar la app elevada y su motor elevado. No verifiqué si CDP permite además escribir archivos con descargas. Lo mismo pasa con `--renderer-cmd-prefix`, `--gpu-launcher`, `--utility-cmd-prefix`, `--browser-subprocess-path`, `--no-sandbox`, `--disable-web-security`, `--js-flags`, `--remote-debugging-pipe` y `--load-extension`.
Decisión: **bloquear**. Al principio de `index.ts`, antes de cualquier otra cosa: si `app.isPackaged` y la instalación es por máquina (`layout.json` `data == "programdata"`, que está en Program Files, solo para administradores), cualquier switch que no esté en una lista permitida vacía corta el arranque con `app.exit(2)`. Es más seguro que `removeSwitch`, que podría llegar tarde para el servidor de DevTools. La compilación PRUEBA por usuario (`layout` `install`) solo lo acepta con `BMEDIT_E2E=1`. La variable sola no basta: también debe ser la compilación de prueba. `ui-instalado.mjs` debe correr contra esa compilación y sin elevar. En la aceptación por máquina, usar la rama `-NoUi`, que solo comprueba que el proceso arranca, y también sin elevar (ver I-6). Prueba: `BMEdit.exe --remote-debugging-port=0` instalado por máquina termina sin crear `DevToolsActivePort`.

### Bajo

**I-5. El script de administrador ejecuta un instalador sin firma, desde una carpeta escribible, sin comprobar su hash (`ejecutar-como-administrador.ps1` líneas 21-22).**
Elige `BMEdit-Setup-*.exe | Select-Object -First 1`. Como no tiene Authenticode (Q-15), el aviso de UAC dice "Editor desconocido" tanto para el bueno como para uno cambiado. Los componentes sí se verifican contra el índice dentro del exe; el exe no.
Arreglo: parámetro obligatorio `-Sha256` comparado con `Get-FileHash` antes de nada, y exigir exactamente un `BMEdit-Setup-*.exe`. Mientras tanto, la comprobación previa 2 de arriba.

**I-6. La aceptación ejecuta elevados pasos que no lo necesitan, en una carpeta escribible (`probar-instalado.ps1`).**
El motor (pasada automática y exportar), la app, `node`, `fuses.mjs` y `ui-instalado.mjs` corren como administrador dentro de `packaging\dist\aceptacion\<fecha>\`. Esa carpeta hereda la ACL del repositorio: el usuario sin elevar puede crear enlaces o uniones ahí antes de que el motor escriba. Las comprobaciones de enlaces del motor (`safe_join`, `is_reparse`) reducen el riesgo, pero no cubren todas las escrituras. Además, una prueba elevada **oculta** fallos que solo aparecen en el uso diario sin elevar. Por ejemplo, un motor que intente escribir en `ProgramData\BMEdit` funcionaría en la prueba y fallaría en la PC de Job.
Arreglo: el bloque elevado hace solo instalar, comprobar hashes, firewall, canario, ACL y desinstalar. La pasada del motor y la app se corren sin elevar: un segundo comando que el script imprime para una consola normal, o `runas /trustlevel:0x20000`. Usar rutas absolutas para `powershell` y `taskkill` (I-1).

**I-7. El desinstalador confía en `installed-packs.json` sin comprobar de quién es la carpeta de datos (`packs.py` `uninstall`, `_remove_file`).**
`uninstall` lee el registro de `ProgramData\BMEdit` y borra elevado cada archivo listado. `_remove_file` revisa enlaces solo en el archivo y en su carpeta inmediata, no en los niveles intermedios (por ejemplo `models/` como unión y `rel = "a/b.bin"`). Con la instalación normal la carpeta es de Administradores y solo de lectura para usuarios, así que hoy no se puede explotar. Solo sería un problema si la carpeta la controlara el usuario (por ejemplo, con I-2 (2)).
Arreglo: en el diseño `programdata`, `uninstall` exige propietario Administradores o SYSTEM y `_no_reparse_below(root)` antes de borrar nada, y comprueba cada componente de la ruta. Prueba: raíz con propietario usuario → no borra nada.

**I-8. La comprobación del kit NSIS mira los `.7z` del caché, no las carpetas que de verdad usa `makensis`, y unas variables de entorno pueden cambiar el kit (`build.mjs` `checkKit`).**
Los dos `.7z` coinciden con `pins.json` (comprobado: `9877df90…` y `593a9a92…`). `7zip-win-x64.tar.gz` también coincide. Pero electron-builder ejecuta `makensis.exe`, los stubs, los plugins y `elevate.exe` desde `nsis-3.0.4.1-1mx3n/` y `nsis-resources-3.4.1-2jx2y/`, ya descomprimidos y escribibles, y esas carpetas no se vuelven a comprobar. Además `ELECTRON_BUILDER_NSIS_DIR`, `ELECTRON_BUILDER_NSIS_RESOURCES_DIR` y `ELECTRON_BUILDER_RCEDIT_PATH` sustituyen el kit sin ningún hash, y `build.mjs` pasa `process.env` completo.
Arreglo: en modo `machine`, rechazar la compilación si alguna `ELECTRON_BUILDER_*_DIR/PATH` está definida, y borrar las carpetas descomprimidas antes de compilar (se vuelven a extraer del `.7z` verificado) o hashearlas contra un manifiesto.

**I-9. `firewall.ps1 verify` no comprueba el perfil ni rechaza reglas de más.**
`verify` comprueba que cada regla esté habilitada, sea de salida, bloquee y tenga la ruta exacta, pero no que tenga `Profile Any`: una regla cambiada a "Dominio" pasa. Las reglas que sobran en el grupo solo se imprimen. El canario prueba solo `python.exe`; para los otros 8 programas la prueba es la configuración de la regla, no una conexión. Esto es aceptable porque la regla es por ruta exacta.
Arreglo: exigir `Profile` igual a `Any` y salir con 5 si hay reglas `[sobra]`.

### Informativo

**I-10. `elevate.exe` dentro de Program Files.** electron-builder lo mete siempre que `perMachine` es `true` (`NsisTarget.js`: `packElevateHelper !== false || perMachine === true`). Es "Elevate" de Johannes Passing, 1.0.0.2894, sin firma. Su SHA-256 `9b1fbf0c…4dc37` es igual al del kit NSIS en caché, que viene del `.7z` fijado. Solo lo usa electron-updater, y BMEdit no lo usa. No da privilegios por sí solo, porque igual pide UAC. Arreglo: `Delete "$INSTDIR\resources\elevate.exe"` en `customInstall`, y una comprobación "sin elevate.exe" en la aceptación.

**I-11. Bordes de `ProgramData\BMEdit`.** (1) Si ya existe una raíz de Administradores (por ejemplo, de una prueba anterior), `lock_acl` cambia la ACL de la raíz y el propietario de todo, pero no quita los ACE explícitos de los hijos. La aceptación solo mira los ACE de la raíz y los propietarios. Arreglo: `icacls <root>\* /reset /T /L` después de `/setowner`, o comprobar los ACE de los hijos en la aceptación. (2) Una carpeta plantada se aparta como `BMEdit.apartado-*` y queda en ProgramData. Es correcto que no la borre; conviene avisarlo en la salida del instalador.

**I-12. Compilación PRUEBA por usuario.** Con `/D=` o carpeta elegida, el desinstalador de electron-builder hace `RMDir /r $INSTDIR`. Solo agrega `\BMEdit` si la ruta no contiene ya ese nombre. Nunca debe instalarse en una carpeta con contenido. `probar-instalado.ps1` ya exige una carpeta nueva. `--delete-app-data`, solo si se pasa a mano, borra `%APPDATA%\BMEdit` y `%APPDATA%\bmedit-app` (perfil de Electron en Roaming), **nunca** `%LOCALAPPDATA%\bmedit`.

**I-13. Red en la aceptación.** El canario conecta a `192.0.2.1:443` (TEST-NET-1, RFC 5737), así que no sale ningún dato. Si el firewall fallara, solo saldría un SYN hacia una red que no se enruta. Windows Sandbox va con `Networking Disable` y carpetas del kit en solo lectura. No verifiqué si `Get-AuthenticodeSignature` consulta en línea la revocación del certificado de la PSF. Si lo hace, es una consulta de Windows sin datos nuestros.

## Comprobaciones pedidas

### Hallazgos anteriores que debían cerrarse

| Id | Estado | Evidencia |
|---|---|---|
| Q-1 | CERRADO | `available()` por defecto solo comprueba archivos y SHA-256 (`_locate`); `gpu_device()` corre solo con `probe_gpu=True`, que `m_perf_table` pasa únicamente si `upscale` o `interpolate` están activos en los ajustes guardados; el resultado se guarda una vez por proceso. `enhance()` sigue llamando a `gpu_device()` solo cuando hay una mejora pedida |
| Q-2 | CERRADO (para la carpeta elegida) | Tres barreras: `customInit` fija `$PROGRAMFILES64\BMEdit` (sobre `/D=` y el registro), `customInstall` aborta si `$INSTDIR` es otra, y `firewall.ps1 add` sale con 6 si la carpeta no es `%ProgramFiles%\BMEdit`; `allowToChangeInstallationDirectory: !machine`. Residuo de la misma clase: I-2 e I-3 |
| Q-5 | CERRADO en el código; sin verificar elevado | Por máquina: código ≠ 0 → `MB_RETRYCANCEL` (`/SD IDCANCEL` en silencio) → desinstala con `_?=$INSTDIR`, `RMDir /r` de la carpeta fija, nivel de error 4. Por usuario: aviso visible con la orden. `realesrgan` y `rife` ahora en `resources\bin` y en la lista (9 reglas). La rama de deshacer no se ha ejercitado todavía |
| Q-9 | CERRADO con residuo I-8 | `stage.py` exige árbol limpio (`git status --porcelain --untracked-files=all`) y toma motor, estilo y catálogo de `git archive HEAD`; `build.mjs machine` exige `clean` y `commit == HEAD` y que el árbol siga limpio; `BUILD.json` del kit: `6783d12…`, `clean: true`, hashes de 5 archivos de pines |
| Q-10 | CERRADO | El paquete anterior va a `_anteriores/<slug>-<stamp>-paquete` (`_free_name`, `safe_join`, sin sobrescribir); `_clean_stale_staging` borra solo carpetas reales `.export-*` (no enlaces) con el proyecto reservado; cada paso de la restauración en su propio `try` |
| Q-11 | CERRADO | `_run_reference` pasa `work_root=stage` (carpeta temporal confinada en `referencias/borradores`) hasta `analyze_reference` |

Además: Q-13 (2) CERRADO. `tests/__init__.py` apunta `BMEDIT_SPEED_LOG` a un temporal antes de importar nada, y `test_zz_speed_log_isolation` comprueba la huella del archivo real. Q-12: la parte de la agencia está cerrada (`git check-ignore` coincide con `.gitignore:78 referencias/borradores/`); la de la oficina FCB no se verificó.

### Rutas elevadas

| Pregunta | Resultado |
|---|---|
| ¿Algo elevado corre desde una ubicación escribible por el usuario? | El instalador: `firewall.ps1` y `packs.py` desde Program Files (bien), pero el árbol pasó por `%TEMP%` (I-3), PowerShell carga módulos del perfil del usuario (I-2) y `packs.py` usa variables del entorno (I-2). El `.exe` del instalador y `componentes\` están junto al exe (escribibles): los componentes se verifican contra el índice dentro del exe; el exe no (I-5). La aceptación: scripts, `node_modules`, la app y el motor elevados en `dist\aceptacion` (I-4, I-6); `PATH` con `C:\VulkanSDK` primero (I-1) |
| ACL de `ProgramData\BMEdit` | Se crea de una vez con `CreateDirectoryW` y el descriptor `O:BAG:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)(A;OICI;0x1200a9;;;AU)`: propietario Administradores, sin herencia, usuarios solo lectura y ejecución, sin un instante con la ACL de ProgramData. Correcto |
| Carpeta plantada | Si existe y es un enlace o no es de Administradores o SYSTEM, se aparta sin tocar su contenido (`os.rename` a `.apartado-<pid>-<n>`) y se crea de nuevo; 3 intentos y después falla cerrado. Si es de Administradores, se vuelve a cerrar con `icacls` (ruta absoluta, `/L`) y se rechaza cualquier enlace debajo (`_no_reparse_below`). Bordes en I-11 |
| Copiar, verificar y extraer | Una sola pasada copia y hashea el origen (`open(src)` → `open(dst,"xb")`, con tope de tamaño del índice) dentro de la raíz cerrada; el tamaño y el SHA-256 se comparan con el índice **embebido**; se extrae de esa copia, no del origen. Cambiar el origen después no tiene efecto. Sin TOCTOU con el `componentes\` escribible |
| Zip-slip | `pack.json` primero y como mucho 8 MiB; sin cifrado; la lista de archivos y sus hashes deben ser **iguales** a los del índice confiable; cada nombre pasa `safe_rel` (sin raíz, `..`, `\`, `:`, nombres de dispositivo, punto o espacio final); los miembros deben ser exactamente los declarados (sin duplicados); tamaño por archivo exacto, tope de 4 GiB, solo STORED o DEFLATED; hash por archivo al extraer en `.<pack>.nuevo` con `"xb"`; destino sin enlaces; `os.replace` dentro del mismo volumen. Además, el zip entero ya coincide byte a byte con el hash fijado. Correcto |
| `python -I -B` y `._pth` | El Python embebido ignora `PYTHONPATH`, el registro y el directorio actual; `site` no se importa. Correcto |

### El desinstalador y los datos de Job

`customUnInstall` (si no es una actualización) quita las reglas del grupo y los archivos que `packs.py` registró en `ProgramData\BMEdit` (después borra las carpetas vacías y nada con contenido), y hace `RMDir /r "$INSTDIR\.update"`. electron-builder borra `$INSTDIR` (fijo en Program Files), los accesos directos y la entrada del registro. `deleteAppDataOnUninstall: false`. **No hay ninguna ruta hacia `%LOCALAPPDATA%\bmedit` ni hacia los espacios.** La prueba de aceptación lo comprueba con huellas de `%LOCALAPPDATA%\bmedit` y del espacio de prueba antes y después (20/20 por usuario, según la evidencia `docs/evidencia-2.7/resultado-por-usuario.json`). Residuos: I-7 e I-12.

### Grupo de firewall y canario

Hay 9 reglas de salida que bloquean, con ruta exacta y `-Profile Any`: `BMEdit.exe`, `python.exe`, `pythonw.exe`, `ffmpeg`, `ffprobe`, `deep-filter`, `whisper-cli`, `realesrgan` y `rife`. Coinciden con **todos** los `.exe` de `win-unpacked` menos `elevate.exe` (I-10), que solo lanza otros programas con UAC. Los procesos hijos de Electron también son `BMEdit.exe`. Solo se aceptan dos nombres de grupo (`ValidateSet`). `add` primero borra solo las reglas de ese grupo. El script sale con 3 sin cambiar nada si no está elevado. El canario es correcto: exige `WSAEACCES` (10013), que es la respuesta de una regla de bloqueo; un tiempo agotado o "inaccesible" cuentan como falla. Debilidades: I-2 (1) y I-9.

### Script de administrador: ¿hace solo lo que dice su cabecera?

| Pregunta | Resultado |
|---|---|
| Red | Ninguna propia. El canario va a TEST-NET-1. Sandbox sin red. Ver I-13 |
| Borrados | Ningún `Remove-Item` ni `RMDir`. Solo desinstala lo que instaló (sale con 4 si ya existía `Program Files\BMEdit`), cierra los procesos cuya ruta está en `Program Files\BMEdit` y el árbol que lanzó `ui-instalado.mjs`. Crea `dist\aceptacion\<fecha>\` y, con Sandbox, un `.wsb` |
| Otros cambios | Variables de entorno solo del proceso (se restauran). `Get-WindowsOptionalFeature` solo lee; si Sandbox está apagado, imprime la orden para activarlo y no la ejecuta |
| Lo que no dice la cabecera | Que el motor, la app (con DevTools) y Node corren **elevados** (I-4, I-6), y que llama a `powershell` por nombre (I-1) |

### Artefactos de `dist/machine`

`SHA256SUMS.txt` coincide con el instalador (`7e9e77a7…53e2b`, comprobado aquí) y con el SHA-256 de cada `.bmpkg` del índice. `BUILD.json`: commit `6783d12`, limpio, Python 3.11.9 y hashes de `pins.json`, `tools.json`, los dos locks y los dos `package-lock.json`. `win-unpacked/resources` no tiene `default_app.asar`, pero sí `elevate.exe` (I-10). El actualizador no va en el instalador (`extraResources`: `python`, `motor`, `styles`, `library`, `bin`, `installer`, `BUILD.json`).

## Qué arreglar y cuándo

- **Antes de dejar BMEdit instalado para el uso diario:** I-2 (módulos de PowerShell y variables de entorno en el código elevado; el desinstalador que quede en la PC es el que correrá elevado más adelante), I-4 (bloquear los switches de depuración en la compilación por máquina) e I-1 (la ACL y el `PATH` de `C:\VulkanSDK`; decisión de Job, afecta a todo lo elevado de esa PC). Después: nueva compilación limpia, nueva aceptación y, en esa corrida, `-DejarInstalado`.
- **Antes de instalar en otra PC o publicar una versión:** I-3 (verificar lo que se ejecuta elevado después de pasar por `%TEMP%`; probar NSIS 3.12), I-5, I-8, Q-15 (1) (firma Authenticode) y, para el actualizador, Q-3, Q-4, Q-6, Q-7 y Q-8 con nueva revisión.
- **Programar sin bloquear:** I-6, I-7, I-9, I-10, I-11, I-12, I-13, y los abiertos anteriores (Q-14, Q-15 (2), P-7..P-9, S-7..S-9).

## Verificado

- Lectura completa de los archivos de empaquetado y aceptación nombrados en el alcance, y del diff del motor y de `engine-config.ts`.
- Flujo real de electron-builder 26.18.1 en sus plantillas: extracción a `$PLUGINSDIR\7z-out` y copia, orden `installApplicationFiles` → `customInstall`, `customUnInstall` antes de `RMDir /r $INSTDIR`, ruta de `--delete-app-data`, y que `elevate.exe` se fuerza con `perMachine`.
- Hashes (solo lectura): el instalador contra `SHA256SUMS.txt`; los `.7z` del kit NSIS y `7zip` contra `pins.json`; `elevate.exe` empaquetado igual al del kit; firma de `elevate.exe` (`NotSigned`).
- Lista de `.exe` de `win-unpacked` contra las 9 reglas.
- PC (solo lectura): ACL de cada entrada del `PATH` de la máquina (solo `C:\VulkanSDK\1.4.363.0\Bin` es escribible); `HKCU\Environment` sin `SystemRoot`, `windir`, `ProgramData` ni `PSModulePath`; la carpeta `Documents\WindowsPowerShell\Modules` no existe; `node` se resuelve a `C:\Program Files\nodejs\node.exe`.
- `git status` (solo un `.docx` sin seguimiento en `docs/`), HEAD `1060990`, diff `6783d12..1060990` solo en `docs/`, repositorio privado.

## No verificado

- Suites, compilación, instalación por máquina, reglas reales, canario elevado, ACL real de `ProgramData\BMEdit` y la rama de deshacer de Q-5: es justo lo que va a ejecutar el script de aceptación. Esta firma no los da por buenos hasta ver `resultado.json`.
- Si NSIS 3.0.4.1 crea `$PLUGINSDIR` con una ACL restringida cuando está elevado, y si NSIS 3.12 (`toolsets.nsis: "1.2.1"`) cambia eso (I-3).
- Si una variable de usuario `SystemRoot` o `ProgramData` llega a un proceso elevado (sí es así para `windir`) (I-2).
- Si CDP permite escribir archivos en la versión de Electron empaquetada (descargas) con el puerto abierto (I-4).
- Si `Get-AuthenticodeSignature` hace consultas de revocación en línea (I-13).
- Si `removeSwitch('remote-debugging-port')` llegaría a tiempo; por eso se propone salir con `app.exit`.
