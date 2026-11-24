# App de escritorio (armazón endurecido, Fase 2 tarea 2.0)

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

## Notas
- Los fusibles se cambian en una copia del runtime, no en `node_modules` (se mantiene idéntico al oficial). `OnlyLoadAppFromAsar` y la integridad del asar se activan en la Fase 8 con `npm run harden -- --packaged`.
- Las pruebas E2E usan el Electron de `node_modules` (Playwright necesita la inspección activada); los fusibles se verifican en la copia endurecida.
- Hace falta una regla de firewall de salida para `electron.exe` (decisión de Job, S-05).
