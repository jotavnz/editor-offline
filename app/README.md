# App de escritorio (armazón endurecido 2.0 + conexión con el motor 2.1)

Electron + React + TypeScript. Todavía sin pantallas de producto: solo la base segura (ADR-016, revisión S-05 y S-08).
Todo corre sin internet; cualquier intento de red se bloquea y se anota.

## Requisitos
- Node 24 y npm (ya instalados).
- Una sola vez, después de `npm ci`: `node node_modules/electron/install.js`. Baja el binario de Electron 45.2.3 desde la release oficial de GitHub y lo verifica con `node_modules/electron/checksums.json` (el instalador se revisó antes). `.npmrc` tiene `ignore-scripts=true`, por eso no corre solo.

## Comandos (dentro de `app/`)
| Comando | Qué hace |
|---|---|
| `npm ci` | Instala las versiones exactas del lockfile (sin scripts de instalación) |
| `npm run dev` | Abre la app con recarga en vivo (servidor Vite solo en 127.0.0.1:5173) |
| `npm run build` | Compila a `out/` |
| `npm test` | Tipos + pruebas unitarias (vitest) + build + copia con fusibles + pruebas E2E con Playwright sobre Electron |
| `npm run harden` | Copia Electron a `.hardened-electron/` y activa los fusibles de seguridad en la copia |

## Qué protege
Aislamiento de contexto, sandbox, sin Node en la UI, CSP estricta sin `unsafe-inline`, UI cargada desde `bmedit-app://` (no `file://`), `bmedit-media://` devuelve 403 hasta la tarea 2.1, navegación, ventanas nuevas y webview bloqueados, permisos negados, sin proxy ni resolución de nombres, sin corrector con descarga, sin telemetría ni actualización automática, protección de WebRTC. El registro de seguridad sale por la salida estándar con `[bmedit-security]` (solo esquema y host, nunca rutas ni contenido).

## Motor por stdio (tarea 2.1)
El proceso main lanza `python -I motor/bmedit_cli.py --ffmpeg <ffmpeg fijado> serve` (venv de `%LOCALAPPDATA%meditenv`, rutas absolutas, lista de argumentos, `shell: false`, entorno mínimo por lista blanca) y habla JSON Lines por stdin/stdout, protocolo `bmedit.ipc/1` (docstring de `motor/bmedit/serve.py`). Sin puertos ni red.
- `src/shared/ipc.ts`: contrato y validadores (a mano, sin zod: menos cadena de suministro) en tres capas: lo que el renderer puede pedir (objetos cerrados), lo que el motor puede responder y los eventos del motor.
- `src/main/engine.ts`: cliente (tope de 1 MB por línea, id/duplicados, expiración, reinicio con espera creciente, mata al hijo al salir). `controller.ts` traduce y entrega al renderer solo ids; `media.ts` sirve `bmedit-media://<id>` únicamente para archivos registrados dentro del espacio abierto (extensiones permitidas, sin enlaces, rangos).
- Preload: 15 funciones concretas, cada una ligada a un canal fijo `bm:<método>`; un solo canal de eventos `bm:event`. Nunca `ipcRenderer` ni un `invoke` genérico.
- Panel de depuración (`DebugPanel.tsx`, no es la pantalla final): estado del motor, hardware, espacios, "Probar con clip de prueba" con progreso, cancelar y exportar. El clip de prueba y el transcriptor falso (`BMEDIT_IPC_FAKE_ASR=1`) solo existen con la app sin empaquetar.
- Registro del motor: `engine.log` en la carpeta de datos de la app (tope ~1 MB, local).

## Notas
- Los fusibles se cambian en una copia del runtime, no en `node_modules` (se mantiene idéntico al oficial). `OnlyLoadAppFromAsar` y la integridad del asar se activan en la Fase 8 con `npm run harden -- --packaged`.
- Las pruebas E2E usan el Electron de `node_modules` (Playwright necesita la inspección activada); los fusibles se verifican en la copia endurecida.
- Hace falta una regla de firewall de salida para `electron.exe` (decisión de Job, S-05).
