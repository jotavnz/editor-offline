# Entorno del motor (2026-11-24)

## Interprete usado ahora (sin venv, sin instalar nada)
`C:\Users\Job\AppData\Local\Programs\Python\Python311\python.exe` (3.11.9): faster-whisper 1.2.1, ctranslate2 4.8.5, numpy 2.4.6, psutil 7.2.2. No tiene pytest ni jsonschema: las pruebas usan `unittest` y el motor trae su validador de esquemas minimo (`bmedit/schema.py`).
Otros: Python 3.14.3 (con jsonschema 4.26.0, sin pytest). No se usa.
Modelo: `~/.cache/huggingface/hub/models--Systran--faster-whisper-medium` (snapshot 08e178d4...), cargado por ruta con `local_files_only=True`.

Ejecutar pruebas (desde `motor/`): `python -m unittest discover -s tests -t .` (60 pruebas, ~40 s; `BMEDIT_SKIP_SLOW=1` omite la de Whisper real).
Ejecutar el motor: `python -I motor/bmedit_cli.py auto ...` con `BMEDIT_FFMPEG` apuntando al ffmpeg dedicado.

## ffmpeg dedicado (S-12) y reglas de firewall
Copia local (no descargada) de WinGet Gyan.FFmpeg 9.0.2 full_build:
- `C:\Users\Job\AppData\Local\bmedit\bin\ffmpeg.exe` SHA-256 `589e50b766d251afdf181dd664d40bd94407e200b019989fd7468c7d118a28d0`
- `C:\Users\Job\AppData\Local\bmedit\bin\ffprobe.exe` SHA-256 `02264dfa4f56baaa31e443ece8aa16d397f6b008200e7fd184d22b9009e75fd3`
Fijados en `motor/tools.json`; el motor se niega a ejecutar un binario distinto y nunca busca en PATH.
Reglas (las crea Job, PowerShell como administrador; no se crearon aqui):
```
New-NetFirewallRule -DisplayName "BMEdit ffmpeg - sin internet" -Direction Outbound -Program "C:\Users\Job\AppData\Local\bmedit\bin\ffmpeg.exe" -Action Block -Profile Any
New-NetFirewallRule -DisplayName "BMEdit ffprobe - sin internet" -Direction Outbound -Program "C:\Users\Job\AppData\Local\bmedit\bin\ffprobe.exe" -Action Block -Profile Any
```
Python: un `python.exe` de venv lanza el interprete base, asi que una regla por programa sobre el venv no funciona; y bloquear el Python del sistema cortaria internet a todo lo demas. La Fase 2 debe empaquetar el Python embebido oficial dentro de la carpeta de la app para darle su propia regla. Mientras tanto la garantia es la guardia de sockets (`bmedit/guard.py`) y sus pruebas.

## Venv dedicado (2026-11-24, aprobado por Job)
`%LOCALAPPDATA%\bmedit\venv` creado con `venv` desde Python 3.11.9 del sistema. Pasos: `python -I -m pip download --only-binary :all: --index-url https://pypi.org/simple` de `faster-whisper==1.2.1 ctranslate2==4.8.5 numpy==2.4.6 pytest jsonschema` (resolvio pytest 9.2.0, jsonschema 4.26.0) a `%LOCALAPPDATA%\bmedit\wheelhouse`; `motor/requirements.lock` generado con el SHA-256 de cada wheel (34 paquetes con transitivas, un solo indice PyPI); instalacion `python -I -m pip install --require-hashes --only-binary :all: --no-deps --no-index --find-links <wheelhouse> -r motor/requirements.lock` (los hashes se calcularon sobre lo descargado de PyPI; no se cruzaron contra el JSON de PyPI). `pip check`: sin conflictos.
Notas: `httpx2`, `httpcore2` y `truststore` vienen como transitivas de `huggingface-hub 2.4.0`; `huggingface-hub` sigue sin red por S-05 (modelo cargado por ruta). Pendiente: `pip-audit` y `bandit` (necesitan OK para enviar nombres/versiones a la base de vulnerabilidades).
Pruebas con el venv: `cd motor` + `BMEDIT_FFMPEG=<ffmpeg dedicado>` + `python -I -m unittest discover -s tests -t .` -> **Ran 60 tests, OK (37.7 s)**; `python -I -m pytest -q tests` -> **60 passed, 51 subtests passed (37.2 s)**. El interprete del sistema ya no hace falta para el motor.

## DeepFilterNet (spike R2)
`%LOCALAPPDATA%\bmedit\bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe`, SHA-256 `75e11fa16445f560cb6b021521ddb89e89270d13b83089705d98776f58fd7915` (en `tools.json`; la release no publica digest). Resultados: `spike/RESULTADOS-R2.md`. Regla de firewall sugerida (Job, administrador): `New-NetFirewallRule -DisplayName "BMEdit deep-filter - sin internet" -Direction Outbound -Program "C:\Users\Job\AppData\Local\bmedit\bin\deep-filter-0.5.6-x86_64-pc-windows-msvc.exe" -Action Block -Profile Any`.

## Biblioteca compartida (spike R7)
`%LOCALAPPDATA%\bmedit\library\` (66 MB, fuera de git); catalogos y script en `library/`.

## Instalacion (historico)
La lista propuesta antes del OK de Job quedo cumplida arriba (venv + lockfile); el texto original esta en el historial de git.

## Fase 1 completa (2026-11-24)
- Pruebas: `python -I -m unittest discover -s tests -t .` desde `motor/` -> 169 OK (~170 s).
- Lanzador: `Editar automatico.bat` (una linea; menus en Python). Arrastrar clips o abrirlo sin argumentos (dialogo de archivos). Limite de cmd, no corregible en un .bat: un `&` SIN comillas parte la linea y un `%VARIABLE%` definido se expande antes de que corra nada; con nombres entre comillas (como los pasa el shell cuando hay espacios) todo llega intacto (prueba `test_launcher`).
- Ajustes y registro locales (fuera de git): `%LOCALAPPDATA%\bmedit\settings.json`, `workspaces.json`, `speed-log.jsonl` (`BMEDIT_HOME` lo cambia).
- Transcripcion en GPU: la ruta ya existe en `perf.py` (`whisper-cpp-vulkan`); se activa al detectarse el backend.
