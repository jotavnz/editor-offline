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

## Instalacion pendiente (necesita OK directo de Job en esta conversacion)
No se creo el venv ni se instalo nada: el mensaje de aprobacion llego por el coordinador, no de Job. Lista propuesta (solo PyPI oficial, versiones exactas, `pip install --require-hashes --only-binary=:all:` con lockfile generado al instalar; hashes NO DISPONIBLES sin red):
faster-whisper==1.2.1, ctranslate2==4.8.5, numpy==2.4.6 (el de la 3.11 actual), psutil==7.2.2 (solo spike), pytest (version a fijar al instalar), jsonschema (opcional; el motor no lo necesita). Dependencias transitivas de faster-whisper (av, onnxruntime, tokenizers, huggingface-hub...) quedan en el lockfile.
