# editor-offline (bmedit)

Offline desktop editor for short vertical video. Automatic-first: give it the footage and it cuts silences, fillers and retakes, picks a hook, places word-by-word captions with keyword highlights and SFX, corrects light/colour/audio only where measured, and exports to `final/` after human review. Applies Barketing Media's style packs; serves the agency workspace (turquoise) and the FCB Group office workspace (amber: Caché, Zimaxx), kept separate.

Status 2026-11-25: Phase 1 engine (`motor/`) and Phase 2.0-2.6 app (`app/`, Electron) built and signed; 2.7 (Windows installer, `packaging/`) built, security findings I-2..I-10 closed, waiting for Job's per-machine acceptance run. Private remote `jotavnz/editor-offline`. **Before resuming work, read the shared log [docs/CONTINUIDAD.md](docs/CONTINUIDAD.md)** (latest state first, last verified test run).

Docs (Spanish):
- `docs/vision.md` — what it does, a day of use, styles, sounds, quality, performance, screens
- `docs/requirements.md` — numbered requirements
- `docs/design.md` — architecture, data, device routing, diagrams
- `docs/decisions/ADR-001..018` — decisions with alternatives
- `docs/plan/fases.md` — phases and the status of each task
- `packaging/README.md` — the Windows installer; `app/README.md` — the desktop app; `motor/ENTORNO.md` — the engine environment

Agency project card: `Agenc.IA - v1/docs/desarrollo/proyectos/editor-video-offline.md`.

## Usar o seguir desarrollando en otra PC

Lo que está en git es el código, las pruebas, los catálogos y la documentación. **No están en git** (son grandes o de terceros, y van verificados por hash): el kit del instalador, el Python embebido, las herramientas (ffmpeg, whisper.cpp, DeepFilterNet, Real-ESRGAN, RIFE), los modelos de transcripción y los archivos de la biblioteca de sonidos y LUTs.

**a) Solo usarlo.** Copie por USB la carpeta completa `packaging\dist\machine\` de la PC donde se construyó (`BMEdit-Setup-<versión>.exe` + `componentes\` + `SHA256SUMS.txt`; ~3,4 GB; la carpeta tiene que ir entera). En la otra PC compruebe el hash (`Get-FileHash .\BMEdit-Setup-0.0.1.exe`) contra el que figura en `docs/CONTINUIDAD.md` y ejecute el `.exe` (pide administrador una vez; instala en `C:\Program Files\BMEdit` y los modelos en `C:\ProgramData\BMEdit`). La primera vez la app no tiene espacios de trabajo: hasta la Fase 3 se registran en `%LOCALAPPDATA%\bmedit\workspaces.json` (formato en `motor/bmedit/launcher.py`, `save_workspaces`).

**b) Seguir desarrollando (o construir el instalador allí).** Un clon limpio no alcanza: el motor, las pruebas y `stage.py` leen sus insumos de `%LOCALAPPDATA%\bmedit\`. Copie por USB de esta PC, tal cual, `%LOCALAPPDATA%\bmedit\{wheelhouse,bin,models,library}` y la carpeta del modelo de Hugging Face que fija `packaging/pins.json` (`%USERPROFILE%\.cache\huggingface\hub\models--Systran--faster-whisper-medium`). No copie `settings.json`, `workspaces.json` ni `speed-log.jsonl`: son de cada PC. Todo se vuelve a verificar por hash (`motor/tools.json`, `packaging/pins.json`, `library/*.json`); si algo no coincide, el motor o `stage.py` se niegan a usarlo. Requisitos: Python 3.11.9 de python.org, Node 24 y Git.

    git clone https://github.com/jotavnz/editor-offline.git
    cd editor-offline
    # motor: venv dedicado, sin red (desde el wheelhouse copiado, con hashes)
    python -m venv "$env:LOCALAPPDATA\bmedit\venv"
    & "$env:LOCALAPPDATA\bmedit\venv\Scripts\python.exe" -I -m pip install --require-hashes --only-binary :all: --no-deps --no-index --find-links "$env:LOCALAPPDATA\bmedit\wheelhouse" -r motor\requirements.lock
    cd motor; & "$env:LOCALAPPDATA\bmedit\venv\Scripts\python.exe" -I -m unittest discover -s tests -t .; cd ..
    # app: dependencias exactas, sin scripts; el binario de Electron se baja aparte y se verifica con su checksums.json
    cd app; npm ci; node node_modules/electron/install.js; npm test; cd ..
    # instalador (solo desde un árbol limpio): baja el Python embebido de python.org y el kit NSIS (hash fijado en ambos)
    cd packaging; npm ci; python -I -m unittest discover -s tests -t .; python -I stage.py; node build.mjs machine

  El ffmpeg fijado viene de WinGet (Gyan.FFmpeg 9.0.2 full_build) y no tiene enlace propio; el resto de las herramientas tiene su
  `source` en `motor/tools.json`. Si no puede copiarlas, descárguelas de esas fuentes y el hash dirá si son las mismas. Las reglas
  de firewall de la copia de desarrollo están en `motor/tools/reglas-firewall.ps1` (las corre un administrador).

**c) Retomar.** Lea primero [docs/CONTINUIDAD.md](docs/CONTINUIDAD.md): qué está hecho, la última corrida de pruebas comprobada y el siguiente paso. Anote ahí lo que haga.
