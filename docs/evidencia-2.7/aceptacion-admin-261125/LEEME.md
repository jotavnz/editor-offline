# Aceptación por máquina como administrador (2026-11-25 08:54-08:57)

Corrida de Job en una consola de administrador: `packaging/admin/ejecutar-como-administrador.ps1` (sin `-DejarInstalado`), sobre el
instalador del commit `6783d12` (`BMEdit-Setup-0.0.1.exe`, SHA-256 `7e9e77a7…53e2b`, el que firmó `security-guardian`).
Carpeta original (no versionada): `packaging/dist/aceptacion/261125-085414/esta-pc/`.

- `resultado.json`: **24 comprobaciones, 0 fallas**. Instaló en `C:\Program Files\BMEdit` (109 s), verificó hashes, componentes,
  fusibles, las 9 reglas del grupo "BMEdit (sin internet)", el canario (`winerror=10013`, bloqueo del firewall), la ACL de
  `C:\ProgramData\BMEdit` (propietario Administradores, solo lectura para usuarios), editó un clip de punta a punta con el motor
  instalado (transcripción en GPU, 52 palabras, 19 s) y exportó, abrió la app instalada, desinstaló y comprobó que no quedó nada
  (carpeta, datos, reglas, registro, accesos directos) y que el espacio y `%LOCALAPPDATA%\bmedit` no cambiaron.
- `ui.json`: lectura de la ventana real (bien en UTF-8). En `resultado.json` el mismo texto salió con mojibake
  (`TranscripciÃ³n`, `âœ“`): PowerShell 5.1 leyó `ui.json` y la salida de Node con la página de códigos ANSI/OEM. Corregido después
  (UTF-8 de punta a punta en `probar-instalado.ps1`); los datos no cambian, solo su codificación en este archivo.
- `speed-log.jsonl`: el registro de velocidades del motor instalado en esa corrida (carpeta `home` de la prueba, no el real).
- No se copiaron: la captura PNG, el clip, el espacio de prueba ni el perfil de Electron (binarios o desechables).

**Windows Sandbox: NO activado en esta PC** (el script lo detectó e imprimió la orden para activarlo; no cambió nada). La prueba
dentro de Sandbox sigue pendiente.

Esta corrida abrió la app por máquina **elevada y con el puerto de DevTools** (hallazgo I-4) y corrió el motor elevado (I-6). Desde
la corrección de la firma 2.7 ya no se hace así: ver `docs/CONTINUIDAD.md`.
