# ADR-016: Base de la aplicación de escritorio (resultado del spike R4)

- Estado: Propuesta aceptada por `app-architect` por delegación de Job (2026-11-24); Job puede revertir antes de empezar la Fase 2.
- Contexto: ADR-001 (Electron + React + TypeScript + motor Python), ADR-007 (JSON Lines por stdio), ADR-008 y revisión S-05/S-08 (cero red, Electron endurecido), ADR-015 #15 (evaluar CutScript y dawn-cut antes de construir). Evidencia: `docs/investigacion/R4-evaluacion-ui.md`.

## Decisión

**No se hace fork de CutScript ni de dawn-cut. La app se construye nueva sobre el boceto aprobado (`mockup/`)**, en Electron 45 + React 18 + TypeScript, con el motor `bmedit` como única fuente de verdad. De los dos candidatos se copian solo piezas pequeñas y se leen ideas, con aviso de licencia (ambos MIT, uso interno).

## Por qué

1. **Encaje con el motor.** CutScript habla con un servidor HTTP propio que sirve cualquier archivo local (`GET /file?path=`, CORS abierto): lo contrario de ADR-007/008. dawn-cut guarda el estado de edición en el renderer (command bus en TypeScript) y llama a ffmpeg desde Node: habría que quitarle ese cerebro, que es justo lo que lo hace valioso, para dejar el nuestro. Con cualquiera de los dos habría dos fuentes de verdad.
2. **Cobertura de pantallas.** Ninguno trae Espacios, Biblioteca, Procesando, Revisión con semáforo, Estilos por paquete ni Rendimiento. El boceto sí, y ya pasó revisión UI/UX y 34 comprobaciones de teclado. Un fork aporta, como mucho, la mitad de una pantalla (transcripción y forma de onda).
3. **Seguridad.** Los dos tienen que endurecerse de cero (sin `sandbox` o con `sandbox: false`, `file://`, IPC con rutas libres, sin controladores de navegación ni permisos) y dawn-cut suma 3 destinos de nube, ~735 paquetes y un `.claude/settings.json` con hook de arranque. Auditar y desarmar eso cuesta más que escribir un shell pequeño y correcto.
4. **Mantenimiento por agentes.** dawn-cut tiene una UI de un solo archivo de 4 754 líneas con cadenas en coreano; CutScript está parado desde 2026-03-06. Un código propio, partido en componentes y con pruebas, es lo que `app-developer` mantiene mejor.
5. **Alcance.** dawn-cut apunta a otro producto (editor general con IA en la nube, MCP, TTS, pegatinas, Mac primero). Lo nuestro es una pasada automática con revisión; la edición es la excepción (Asistido).

## Qué se toma (con `NOTICE-terceros.md` en la app: origen, commit, archivo, licencia)

- De **CutScript** (MIT, commit `e5c47e31`): lógica de selección de palabras con clic, arrastre y Mayús sobre lista virtualizada (`react-virtuoso`), adaptada a ids de palabra y al reloj del reproductor. Fase 3.
- De **dawn-cut** (MIT, commit `7de68fce`): solo lectura como referencia de (a) la conversión tiempo de programa ↔ tiempo de fuente con tramos eliminados y el salto de cortes en la vista previa (`packages/core/src/sync.ts`, `timeline.ts`, `preview.ts`: TS puro, se puede copiar con aviso si calza con ADR-005), (b) el patrón de caché de picos y miniaturas, (c) el banner de recuperación. El resto no entra.
- **Librerías**: `react`, `react-dom`, `zustand` (espejo del proyecto, sin `zundo`: deshacer lo hace el motor), `react-virtuoso`, `wavesurfer.js` (forma de onda de la voz con picos que entrega el motor; no decodifica el archivo en el renderer).
- **Línea de tiempo**: 4 carriles fijos del boceto (video+cortes, subtítulos, textos y gráficos, sonidos) como componente propio. **No se adopta `react-timeline-editor` en la Fase 2**: su modelo es de animación, trae `react-virtualized`, `interactjs` y un motor propio (~1 MB) y no hace falta para 4 carriles fijos. Se vuelve a evaluar en la Fase 3 si se piden arrastrar/redimensionar con zoom; `dnd-kit` solo entonces.

## Qué se quita o no se copia nunca

Backend FastAPI y `python-shell`; `GET /file` y CORS abierto; IPC `fs:readFile`/`fs:writeFile`; cualquier LLM o TTS en la nube (OpenAI, Anthropic, ElevenLabs, OpenRouter) y el almacenamiento de claves; Google Fonts (las fuentes van empaquetadas); descarga de modelos desde el main; servidor MCP; scripts `setup-*.sh` que clonan o descargan; `.claude/`, `CLAUDE.md` y `AGENTS.md` de dawn-cut; los 44 binarios de demostración; `file://` y `'unsafe-inline'`.

## Consecuencias

- Fase 2 arranca con una "tarea 2.0" de armazón endurecido antes de cualquier pantalla (ver `plan/fases.md`).
- Costo: se escriben ~11 pantallas, pero ya están diseñadas y en HTML; se portan, no se inventan.
- Riesgo asumido: la línea de tiempo y la edición por transcripción son código nuestro. Mitigación: prueba de humo de rendimiento con un video de 10 min (transcripción de ~1 500 palabras) en la tarea 2.4, y plan B (react-timeline-editor) documentado.
- ADR-001 se mantiene (Electron + React + TS); el contenedor sigue siendo cambiable a Tauri porque la UI es web pura.
- Si Job prefiere un fork pese a esto, el menos malo es CutScript (pequeño, fácil de vaciar), no dawn-cut.

## Versiones a fijar (verificadas en el registro de npm el 2026-11-24; la tarea 2.0 las reconfirma el día de instalar)

| Paquete | Versión exacta | Nota |
|---|---|---|
| Node (herramientas de desarrollo) | 24.14.0 (instalado en la PC) | Electron 45.3.4 trae Node 24.22.3 y Chromium 156.0.8078.100 |
| `electron` | **45.3.4** (publicada 2026-11-17) | Línea 45 con parches activos (la 44 también). Antes de instalar, tomar el parche más nuevo de 45.x con ≥ 7 días; `npm audit signatures`. Integridad npm de 45.3.4: `sha512-cqU5u6arfGd9KJvCODjj32ckxkDQbweTL3v8J51tAsKGmDWYKcAqszvie0NDKBIGl6Ze19QTL74yIAUHrqNDig==` |
| `react`, `react-dom` | **18.3.1** | `design.md` ya decía React 18; `react-virtuoso` y `wavesurfer.js` no lo impiden |
| `typescript` | **5.9.3** | La 7.x salió esta semana: se evita |
| `vite` | **7.3.8** (2026-11-09) | |
| `@vitejs/plugin-react` | **5.2.0** | |
| `electron-vite` | **6.0.0** (2026-10-14; usa rolldown). Plan B: **5.0.0** si 6.0.0 da problemas; o Vite directo | Es la pieza más joven del conjunto |
| `zustand` | **5.1.0** | |
| `react-virtuoso` | **4.18.21** | |
| `wavesurfer.js` | **8.0.5** | |
| `zod` | **4.6.7** | Validación de mensajes en main y preload (mismos esquemas JSON del motor cuando se pueda) |
| `vitest` | **3.2.7** | Pruebas de unidad de la UI |
| `@playwright/test` | **1.65.0** | Pruebas E2E con Electron |
| `electron-builder` | 26.18.1 | Solo Fase 8 (instalador); no se instala antes |

Regla: `save-exact`, `package-lock.json` en el repo, `npm ci --ignore-scripts`; solo se permite el script de instalación de `electron` (descarga del binario) y se hace a mano con el hash del paquete verificado, ya que `--ignore-scripts` impide que `electron` baje su binario (la tarea 2.0 documenta el paso: ejecutar `node node_modules/electron/install.js` tras revisarlo, o instalar el `.zip` de la release oficial con `ELECTRON_MIRROR` local). `esbuild`, `rolldown` y similares: revisar sus scripts en `npm ci --ignore-scripts --dry-run` antes.

## Contrato IPC entre UI y motor (resumen; el detalle vive en `plan/fases.md`, tarea 2.1)

Renderer → (preload, funciones concretas) → main → (valida con esquema) → `bmedit serve` por stdin/stdout, JSON Lines. El renderer maneja **ids**, no rutas; los videos llegan por el esquema propio `bmedit-media://<id>` (S-08).

## Revisión

`security-guardian` firma el armazón de la tarea 2.0 (opciones de `webPreferences` leídas de la ventana, CSP, fusibles, prueba de red con servidor canario) antes de agregar pantallas.
