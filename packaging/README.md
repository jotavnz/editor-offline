# packaging/ (spike R8)

Prototype of the Windows installer and of the separate updater. Full findings, decisions and open items: `../docs/investigacion/R8-empaquetado.md`.
Nothing here changes `app/` or `motor/`. Binaries, models, staging and build output are git-ignored.

| File | Purpose |
|---|---|
| `pins.json` | Pinned inputs (embedded Python 3.11.9 + hashes). ffmpeg/whisper/deep-filter hashes come from `../motor/tools.json`. |
| `requirements.runtime.lock` | `../motor/requirements.lock` minus dev/test-only packages. Installed offline with `--require-hashes` into the embedded Python. |
| `stage.py` | Builds `staging/` (embedded Python + wheels, engine from `git HEAD`, tools re-checked by SHA-256, compiled app bundle). |
| `build.mjs` | `node build.mjs user` (per-user, test) or `machine` (per-machine, UAC, production design): electron-builder + NSIS, asar + fuses. |
| `installer/firewall.ps1`, `installer/installer.nsh.tmpl` | Outbound-block rules per program, called by the installer (needs elevation) and the uninstaller. |
| `test-install.ps1` | Silent install to a test folder, payload hashes, updater demo, launch, uninstall, cleanup check. |
| `updater/` | Opt-in updater: signed manifest, SHA-256, staging, swap with rollback. `test_update.py` (9 tests), `make_fake_release.py`. |

Build (from `packaging/`, needs `app/out` built and the wheelhouse in `%LOCALAPPDATA%\bmedit\wheelhouse`):

    npm ci
    python -I stage.py
    node build.mjs user        # dist/user/bmedit-setup-user-0.0.1.exe
    python -I updater/test_update.py
