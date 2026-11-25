# packaging/ (task 2.7: Windows installer)

The single Windows installer of BMEdit (ADR-017, findings in `../docs/investigacion/R8-empaquetado.md`). Binaries, models, staging and
build output are git-ignored. The updater prototype (`updater/`) is NOT shipped in 2.7 (security sign-off Q-3, Q-4, Q-6..Q-8 open).

## What Job gets

    dist/machine/
      BMEdit-Setup-<version>.exe      base installer (app, embedded Python + engine, ffmpeg, whisper.cpp Vulkan, DeepFilterNet, Real-ESRGAN, RIFE)
      componentes/                    models and library packs, verified by the installer against the index embedded in the exe
        bmedit-whisper-gpu-1.bmpkg    ggml-medium.bin (whisper.cpp, GPU)
        bmedit-whisper-cpu-1.bmpkg    faster-whisper medium (CPU fallback)
        bmedit-biblioteca-1.bmpkg     sounds and LUTs of the shared library
        packs.json                    informative copy (the installer trusts only its embedded copy)
      SHA256SUMS.txt

Job runs only the `.exe` (the folder must stay together; it works from a USB stick). NSIS cannot hold the ~3 GB of models in one exe
(practical limit ~2 GB), so R8's split applies: base installer + packs next to it, applied by the same installer.

Installed layout (per-machine, UAC once): `C:\Program Files\BMEdit\` (fixed, admin-only) and `C:\ProgramData\BMEdit\{models,library}`
(owner Administrators, users read-only). Firewall group **"BMEdit (sin internet)"**: outbound block for BMEdit.exe, python.exe,
pythonw.exe, ffmpeg, ffprobe, deep-filter, whisper-cli, realesrgan and rife; the install stops if a rule cannot be created.
The uninstaller removes the program, the rules and only the pack files it recorded; it never touches `%LOCALAPPDATA%\bmedit`
(workspaces.json, settings, speed log) or any workspace folder.

## Files

| File | Purpose |
|---|---|
| `pins.json` | Pinned inputs: embedded Python 3.11.9 (zip + python.exe), faster-whisper model files, library pack sources, the NSIS kit electron-builder downloads. Tool and whisper.cpp model hashes come from `../motor/tools.json`. |
| `requirements.runtime.lock` | `../motor/requirements.lock` minus dev/test-only packages, installed offline with `--require-hashes`. |
| `stage.py` | Refuses a dirty tree; rebuilds the app; stages Python, engine/style/library catalog from `git HEAD`, every tool checked against `tools.json`; builds the packs; writes `BUILD.json`. |
| `build.mjs` | `node build.mjs machine` (release) or `user` (per-user TEST build, no UAC, data inside the install, rule group "BMEdit-TEST (sin internet)"). Checks BUILD.json (clean, HEAD) and the kit hashes; release builds refuse kit-override variables and re-extract the kit from its verified archives (I-8). NSIS 3.12 (`toolsets.nsis` 1.2.1). Writes the elevated manifest and compiles its SHA-256 into the NSIS script (I-3). |
| `afterpack.cjs` | Removes Electron's `default_app.asar` from the packed tree. |
| `installer/installer.nsh.tmpl` | NSIS hooks: fixed folder (Q-2), removes `elevate.exe` (I-10), verifies everything run elevated before the first elevated step (I-3), firewall fail-closed (Q-5), packs, uninstall. |
| `installer/verificar-elevado.ps1`, `elevado.mjs` | I-3: the verifier (written into the install by the installer itself from strings inside the exe) and the build-side manifest / NSIS writer. |
| `installer/firewall.ps1` | `add` / `remove` (admin), `verify` (profile Any, no extra rules), `list`. PSModulePath pinned, NetSecurity by full path (I-2). |
| `installer/packs.py` | Builds and installs `.bmpkg` packs (stdlib only; runs with the embedded Python). System32 and ProgramData from the Windows API, never from the environment (I-2). |
| `e2e/probar-instalado.ps1` | End-to-end test of an installed build. Per-machine: only install/uninstall run elevated; every app, engine and Node check runs unelevated through a temporary scheduled task (I-6), including the launch guard refusing DevTools switches (I-4). |
| `e2e/ui-instalado.mjs`, `e2e/fuses.mjs`, `e2e/canario_red.py` | Real window of the per-user TEST build over DevTools (`BMEDIT_E2E=1`, refuses to run elevated); fuse wire; network canary. |
| `admin/ejecutar-como-administrador.ps1` | The steps that need an administrator: `-Sha256 <hash>` is checked before the installer runs (I-5); `-DejarInstalado` keeps it installed. |
| `tests/` | `python -I -m unittest discover -s tests -t .` (packs and firewall script). |
| `test_asar_integrity.py` | R8 evidence: a changed byte in app.asar stops the exe. |
| `updater/` | Updater prototype (not shipped in 2.7). |

## Build

From `packaging/`, with the app's `node_modules`, the wheelhouse in `%LOCALAPPDATA%\bmedit\wheelhouse` and the tools/models in
`%LOCALAPPDATA%\bmedit\{bin,models,library}`:

    npm ci
    python -I -m unittest discover -s tests -t .
    python -I stage.py                 # clean HEAD only
    node build.mjs machine             # release kit in dist/machine/
    node build.mjs user                # per-user TEST kit in dist/user/
    powershell -ExecutionPolicy Bypass -File e2e\probar-instalado.ps1 -Mode user -Setup dist\user\BMEdit-PRUEBA-usuario-<v>.exe -Target C:\bmt\i -WorkDir C:\bmt\w
