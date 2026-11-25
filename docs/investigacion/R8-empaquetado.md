# R8: Empaquetado (instalador único sin internet) y actualizador · 2026-11-25

Spike hecho en `packaging/` (README ahí). No toca `app/` ni `motor/`. Entrada para ADR-017 (instalador y actualizador). Todo lo medido es de esta PC (Windows 11, Node 24, Python 3.11.9); lo no medido está marcado.

## 1. Resultado

Un solo `.exe` (NSIS, sin firma) instala sin internet: la app Electron (asar + fusibles), Python 3.11.9 embebido oficial con el motor y sus 57 wheels con hash, ffmpeg/ffprobe, deep-filter y whisper.cpp Vulkan (los cuatro con SHA-256 comprobado contra `motor/tools.json` al armar). Probado de punta a punta con el instalador por-usuario de prueba: instala en silencio, el motor corre con el Python embebido (sin venv), la app abre y lanza el motor desde `resources\python`, el actualizador de prueba funciona dentro del árbol instalado y la desinstalación deja la carpeta vacía. **No probado: la elevación (UAC) y la creación real de reglas de firewall** (esta sesión no es administrador y no se pidió UAC a Job sin aviso).

## 2. Herramienta: electron-builder + NSIS (elegida)

| Criterio | electron-builder NSIS | Inno Setup | WiX (MSI) |
|---|---|---|---|
| Fusibles + integridad del asar | Nativo (`electronFuses`; lo comprobé en el exe) | A mano (otro paso con `@electron/fuses`) | A mano |
| Por usuario / por equipo | `perMachine` + `allowElevation`; mismo instalador sirve a ambos | `PrivilegesRequired` + diálogo; muy flexible | MSI por equipo es lo natural; por usuario posible, más trabajo |
| Carga de ~3-5 GB | **Tope conocido de NSIS ~2 GB por instalador** (no medido aquí) | Soporta más de 4 GB con discos divididos | Cabinets de 2 GB c/u, varios permitidos |
| Reglas de firewall / limpieza al desinstalar | Macros `customInstall` / `customUnInstall` (hecho) | `[Run]` / `[UninstallRun]` | Custom actions (más pesado) |
| Mantenimiento | Ya es JS, encaja con `app/` | Otro lenguaje y otra herramienta | .NET + XML; lo mejor para GPO empresarial |
| Probado aquí | **Sí** | No (no instalado) | No |

Decisión propuesta: **electron-builder NSIS para el instalador base** (~420 MB) y **dividir la carga grande en packs** (modelos Whisper, biblioteca de sonidos/LUTs) que se instalan con el actualizador desde carpeta/USB o release. Con modelos dentro, el instalador pasaría de ~1.9 GB y chocaría con el tope de 2 GB; Inno Setup sería el plan B si Job prefiere un único `.exe` gigante (no evaluado a fondo).

## 3. Qué instala y cuánto pesa (medido)

| Pieza | Descomprimido |
|---|---|
| Python embebido + wheels (tras quitar 92 carpetas `tests`) | 732 MB (cv2 126, scipy 119, llvmlite 117, av 74, ctranslate2 63, onnxruntime 54, sklearn 47) |
| ffmpeg + ffprobe + deep-filter + whisper-vulkan | 503 MB (ffmpeg y ffprobe 218 MB c/u, whisper-vulkan 44, deep-filter 26) |
| Electron 45.2.3 (357 MB) + app + motor (git HEAD, sin pruebas; menos de 1 MB) | ~360 MB |
| **Instalado** | **1594 MB** |
| **Instalador base** (`compression: normal`, 7z) | **421 MB** (el armado tarda ~14 min, un hilo) |
| Modelo `ggml-medium.bin` | 1.5 GB (fuera del base, pack) |
| Biblioteca compartida | 66 MB (pack) |

Ahorro posible, sin medir: ffmpeg "full" trae lo que el motor quizá no usa (una compilación mínima pesaría mucho menos pero sería otro binario a fijar); varias dependencias del motor (`numba`/`llvmlite`, `scikit-learn`, `opencv`, `scenedetect`, `rapidocr`) pesan >400 MB: conviene que `app-developer` confirme cuáles usa el motor en runtime y cuáles solo las pruebas.

## 4. Python embebido

- python.org `python-3.11.9-embed-amd64.zip`: MD5 `6d9aa085...` coincide con el que publica la página de la versión; `python.exe` con firma Authenticode válida (Python Software Foundation); SHA-256 calculado al bajar (`009d6bf7...`, fijado en `packaging/pins.json`; python.org publica MD5 y sigstore/GPG, no SHA-256; la firma GPG/sigstore no se verificó).
- Wheels: `pip install --require-hashes --only-binary :all: --no-deps --no-index --target` desde el wheelhouse local y un lockfile de runtime (`packaging/requirements.runtime.lock` = el del motor sin pytest, iniconfig, pluggy, pygments, jsonschema y sus dependientes, que el motor no importa). Se compila a `.pyc` al armar (la carpeta del programa será de solo lectura).
- `python311._pth` fijo (`python311.zip`, `.`, `Lib\site-packages`, sin `import site`): ignora PYTHONPATH y el registro.
- **Pruebas del motor con ese intérprete: 228 pruebas OK (5 omitidas), `python -I -m unittest discover` sobre una copia de `git HEAD`, ~250 s.** Una corrida intermedia falló 3 pruebas por chocar con otro proceso que usaba `%TEMP%\bmedit-tests` al mismo tiempo; repetida con `TEMP` propio, limpia.
- Da una regla de firewall por programa real (`resources\python\python.exe`), lo que un venv no permite.

## 5. Seguridad del paquete

- **Fusibles y asar (cierra lo pendiente de F-9c / firma 2.0):** `electronFuses` aplica RunAsNode off, NodeOptions off, NodeCliInspect off, FileProtocolExtraPrivileges off, CookieEncryption on, **OnlyLoadAppFromAsar on y EnableEmbeddedAsarIntegrityValidation on**. Lectura del exe empaquetado con `@electron/fuses`: `{0:off,1:on,2:off,3:off,4:on,5:on,6:off,7:off,8:on}` = lo pedido.
- **Integridad probada** (`packaging/test_asar_integrity.py`): app.asar intacto abre; un byte cambiado en la cabecera del asar: el exe se cierra (código 0x80000003); un byte cambiado en el cuerpo: se cierra (código 1).
- **Por equipo (recomendado para producción):** instala en `Program Files`, que un usuario normal no puede modificar. Eso protege los binarios fijados por hash (S-12) y el asar. La elevación ocurre una sola vez e incluye las reglas de firewall.
- **Firewall** (`installer/firewall.ps1`, llamado por el instalador y el desinstalador): reglas de SALIDA bloqueada, una por programa: Python embebido, ffmpeg, ffprobe, deep-filter, whisper-cli y el exe de la app (prefijo "BMEdit"; las de prueba usan "BMEdit-TEST" y nunca tocan las reales). Sin elevación sale con código 3 y no cambia nada (verificado). **La rama que crea las reglas no se ejecutó** (sintaxis verificada con el parser de PowerShell).
- Sin `electron-updater`, sin `app-update.yml`, `publish: null`: el editor no sabe actualizarse solo. Nota para `security-guardian`: electron-builder agrega `resources\elevate.exe` (ayudante de elevación que solo usa `electron-updater`); no lo usamos y conviene revisar su origen o quitarlo.
- Dependencias del empaquetado: `electron-builder 26.18.1` (publicado 2026-10-26, 30 días), `.npmrc` con `ignore-scripts=true` y `before=2026-11-11`, lockfile con integridad, 276 paquetes de herramienta de build (avisos de deprecación de `inflight`, `rimraf 2`, `glob 7`, `boolean`: solo build). `npm audit` no se corrió (necesita OK para enviar nombres/versiones al registro). Al armar bajó, de GitHub (electron-builder-binaries), NSIS 3.0.4.1, nsis-resources 3.4.1 y 7zip; no se usó winCodeSign. Electron salió del runtime ya verificado en `app/node_modules` (`electronDist`), no se bajó otro.

## 6. Firma de código y SmartScreen (sin certificado)

- Instalador y exe sin firmar: Windows mostrará "Windows protegió su PC / editor desconocido" (SmartScreen) cuando el archivo llegue con marca de internet, y el aviso de UAC dirá "Editor desconocido". Defender puede marcar falsos positivos en un NSIS sin firmar (no medido).
- Para uso interno hay salidas sin costo: entregar por carpeta compartida/USB o `gh release download` (no ponen marca de internet, esperado pero **no verificado**), o firmar con un certificado propio y confiarlo en las PCs de la oficina (Job las controla). Certificado público (OV/EV) o servicio de firma en la nube: **precio NO DISPONIBLE, cotizar** si algún día se entrega a terceros. `signAndEditExecutable: false` está puesto a propósito (evita bajar winCodeSign); al firmar habrá que activarlo y se pierde nada.

## 7. Desinstalación (medido)

Por-usuario de prueba: `Uninstall ... /S` borra la carpeta completa, accesos directos y entrada de registro; no deja procesos. Primer intento, con la carpeta de prueba bajo una ruta larga, dejó 21 `.pyc` por superar MAX_PATH (260) en rutas profundas de onnxruntime/sklearn; arreglado quitando las carpetas `tests` y confirmado con ruta corta. Riesgo que queda: ruta de instalación muy larga. `customUnInstall` quita las reglas de firewall, `.update\` y `packs\`. **No se toca** `%LOCALAPPDATA%\bmedit` (espacios, ajustes, biblioteca del usuario) ni los datos de Electron en `%APPDATA%` (`deleteAppDataOnUninstall: false`).

## 8. Actualizador (prototipo, separado y opcional)

`packaging/updater/bmedit_update.py` (solo biblioteca estándar). Ni la app ni el motor lo llaman ni usan red.
- **Manifiesto** `release.json` (componentes: nombre, versión, destino, archivo, SHA-256, tamaño, health check opcional) **firmado con Ed25519** vía `ssh-keygen -Y sign` (viene con Windows; sin dependencias nuevas). La clave pública viaja en el instalador; la privada no existe aún (decisión de Job: dónde se guarda).
- **Origen:** `folder:<ruta>` (USB / carpeta) implementado; `gh:<repo>@<tag>` baja los assets con `gh release download` a una carpeta temporal y sigue el mismo camino, solo con `--allow-network` (nunca ejecutado).
- **Flujo:** verifica la firma (antes de leer el JSON) → valida nombres y que el destino esté en una lista cerrada (`resources/{motor,python,bin,styles}`, `packs/<nombre>`) → comprueba tamaño y SHA-256 de cada zip → descomprime todo a `.update/staging` (anti zip-slip, sin enlaces, tope de tamaño) → intercambia cada carpeta (la vieja a `.update/backup`) → health check (p. ej. `python -I motor/bmedit_cli.py --help`) → escribe `installed.json`. Cualquier fallo restaura todo lo cambiado. `rollback` vuelve a la versión anterior (un nivel).
- **Pruebas:** `updater/test_update.py`, 9 pruebas: éxito + rollback + sin cambio; zip alterado; manifiesto alterado tras firmar; firma con otra clave; zip-slip; destino fuera de la lista; health check fallido restaura todos los componentes; health check bueno + pack nuevo; salida del CLI y negativa a usar red sin `--allow-network`. **Y contra el árbol realmente instalado** (instalador de prueba): release con motor roto → salida 4 y motor restaurado; release buena → motor 0.0.2 y pack nuevo en `packs\demo`; `rollback` → motor anterior; firma con otra clave → salida 3.
- **Pendiente de diseño (ADR-017):** el actualizador necesita su propio intérprete (el Python del motor tiene la salida a internet bloqueada): una segunda copia del zip embebido (~11 MB) en `updater\`, sin regla de bloqueo; con instalación por equipo, aplicar un pack o motor nuevo pide UAC (aceptable: es raro y opcional); el instalador debe escribir el `installed.json` inicial; una versión nueva de Electron/Python/ffmpeg se entrega como instalador base nuevo (`/S`), no como componente.

## 9. Cambio pedido a la app (no lo hice: `app/` es de otro agente)

`engine-config.ts` solo conoce el layout de desarrollo (`%LOCALAPPDATA%\bmedit\venv`, `...\bin\ffmpeg.exe`). Hace falta una rama `packaged` con `process.resourcesPath`:
- Python: `<resources>\python\python.exe`; ffmpeg: `<resources>\bin\ffmpeg.exe`; motor: `<resources>\motor\bmedit_cli.py` (el cálculo actual `appPath/../motor` ya cae ahí).
- Variables que el motor ya lee y `minimalEnv` debe dejar pasar: `BMEDIT_WHISPER_CPP=<resources>\bin\whisper-vulkan`, `BMEDIT_DEEPFILTER=<resources>\bin\deep-filter-...exe`, `BMEDIT_WHISPER_MODEL=<install>\packs\models\ggml-medium.bin`, `BMEDIT_LIBRARY=<install>\packs\library`.
Mientras tanto `stage.py` aplica exactamente eso sobre el bundle compilado con reemplazos de cadena exactos (falla si el código cambia). Con el cambio hecho en `engine-config.ts`, se borra ese parche. Ese parche toca `app/out`, que hoy se compiló con el código sin confirmar de otro agente: antes de empaquetar de verdad hay que recompilar desde un commit limpio.

## 10. Lo que necesita a Job

1. **Elevación (UAC):** correr `dist/machine/bmedit-setup-machine-0.0.1.exe` y aceptar, o probar `resources\installer\firewall.ps1` como administrador; con eso se verifica la creación real de las reglas (la única rama sin probar). Ya está construido, 421 MB.
2. **Firma:** decidir entre entrega interna sin firma, certificado propio confiado en las PCs, o certificado público (cotizar).
3. **Dónde vive la clave privada de las releases** (el actualizador firma con ella).
4. **Por equipo vs por usuario** como valor por defecto de producción (se recomienda por equipo).
5. Dividir en packs (modelos, biblioteca) o intentar un solo instalador con Inno Setup.

## 11. Reproducir

Desde `packaging/`: `npm ci`, `python -I stage.py`, `node build.mjs user|machine`, `python -I updater/test_update.py`, y `powershell -File test-install.ps1 -Setup <exe> -Target <carpeta nueva corta> -UpdaterDir <...\updater> -WorkDir <carpeta>` (instalación silenciosa, hashes, actualizador, abrir la app, desinstalar). No probado: Mac (Fase 8), instalación en otra PC limpia, GPU en la PC destino, pack de modelos real.
