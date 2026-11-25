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

## Transcripcion en GPU conectada (2026-11-24)
- Backend `motor/bmedit/whispercpp.py`: `whisper-cli.exe` (whisper.cpp v1.9.6 Vulkan) con ruta absoluta en `%LOCALAPPDATA%\bmedit\bin\whisper-vulkan\`; el SHA-256 del exe y de las 5 DLL esta fijado en `tools.json` (`whisper_cpp`), igual que ffmpeg. Lista de argumentos, sin shell, entorno minimo de `proc.child_env()`, cwd en carpeta temporal que se borra; las marcas del estilo van en `--prompt`.
- Modelo: `%LOCALAPPDATA%\bmedit\models\ggml-medium.bin` (copia del de `spike/tools/models/`), SHA-256 `6c14d5adee5f86394037b4e4e8b59f1673b6cee10e3cf0b11bbdbee79c156208` fijado en `tools.json`; se calcula una vez por proceso (sin sello en disco: un sello de tamano + fecha se puede falsificar, revision F-5) y de nuevo si cambia el tamano o la fecha de cualquier archivo fijado; la carpeta de whisper.cpp se rechaza si contiene un .dll/.exe/.bat/... que no este fijado o un enlace (F-3). `bmedit serve` la verifica en segundo plano al arrancar.
- Enrutador: Automatico, Repartir y Priorizar GPU transcriben en GPU cuando `whispercpp.available()`; cualquier fallo (binario, SHA, codigo de salida, JSON ilegible, tiempo) repite en faster-whisper CPU y lo anota en `warnings`, en `routing` y en el registro de velocidades (`speed-log.jsonl` guarda `backend`: `whisper-cpp-vulkan` / `faster-whisper-cpu`).
- Palabras: se unen los tokens de `-ojf` (un token con espacio inicial abre palabra; la puntuacion se pega a la palabra como en faster-whisper y no mueve sus tiempos; spans vacios se estiran hasta la palabra siguiente, maximo 0.2 s).
- Validacion contra faster-whisper (voz sintetica, mismas marcas en el prompt; emparejado por texto y tiempo, 1.5 s):
  | Clip | Palabras CPU / GPU | Emparejadas | Delta inicio mediana / p90 / max | Delta fin mediana | Punto medio de la palabra dentro de habla (audio) GPU / CPU |
  |---|---|---|---|---|---|
  | A (74 s) | 178 / 182 | 96.6 % | 0.13 / 0.34 / 0.82 s | 0.15 s | 90.1 % / 96.1 % |
  | B (297 s) | 716 / 728 | 94.8 % | 0.14 / 0.38 / 1.07 s | 0.16 s | 89.7 % / 95.7 % |
  Lectura: mismo texto y mismas palabras clave ("Barketing" sale bien con el prompt); los tiempos por palabra de whisper.cpp son menos finos (~0.14 s de diferencia mediana, 10 % de palabras con el centro en silencio frente a 4 %). Sirve para subtitulos y para que los cortes no partan palabras (los cortes salen del audio, no de estos tiempos); ~3 % de palabras quedan con span casi vacio. `--dtw` no se activo (t_dtw = -1 en esta build). Pendiente: voz real (M2).
- Velocidad medida de punta a punta (Automatico GPU+AMF vs Solo CPU, mismo codigo): A 74 s: transcribir 8.7 s vs 48.5 s, total 33.7 s vs 74.5 s. B 297 s: transcribir 27.0 s vs 159.7 s, total 113 s vs 254.7 s.

## Correcciones de la revision de Fase 1 (2026-11-24)
- Silencios: una sola fuente de verdad, `cuts.silence_policy(style)`: limite = `rules.max_silence_spoken`; el corte detecta desde `min(silence.min_silence, limite)` y el informe mide el borrador con ese mismo limite y el umbral de ruido corrido por la ganancia de loudnorm. Causa real de los 8 avisos: el limite del informe (0.25) era menor que el del corte (0.28) y, sobre todo, `snap_to_word_gaps` alargaba el corte hasta el fin de palabra que estima el transcriptor (faster-whisper dio "largas." 0.36 s despues de que el audio callo), devolviendo la pausa. Ahora una frontera que el audio prueba silenciosa no se mueve.
- Duracion: los tramos se alinean a la rejilla de cuadros (`cuts.quantize_keep`, hacia afuera) y el recorte de video resta 3 ms; el video queda exacto (62.0333 s planeado = 62.0333 s) y el audio decodificado tambien. Los ~0.07-0.10 s sobrantes eran el retraso/relleno del codificador AAC en la duracion del contenedor MP4; la revision ahora mide el video (tolerancia 0.05 s) y solo informa el del contenedor.
- Reproductor del informe: el video SI se carga y decodifica bajo la CSP del informe (Edge: readyState 4, 1080x1920; H.264 High, yuv420p, faststart, ruta relativa `work/draft.mp4`). El negro de la captura era un cuadro sin pintar (preload=metadata, sin poster). Se agrego `poster` (cuadro del borrador incrustado).


## --- Analizador de estilo desde ejemplo (R5 / ADR-011), agregado 2026-11-25 por app-developer ---
Seccion propia: no toca lo anterior. Instalado en el mismo venv `%LOCALAPPDATA%\bmedit\venv`, con el mismo proceso: `pip download --only-binary :all: --index-url https://pypi.org/simple` de `librosa scenedetect scikit-learn rapidocr-onnxruntime opencv-python-headless` (con sus transitivas) a una carpeta temporal; los 11 paquetes que ya estaban en el lockfile salieron con el MISMO SHA-256 (numpy, onnxruntime, protobuf, pyyaml, tqdm, click, colorama, flatbuffers, idna, packaging, typing-extensions: comprobacion cruzada); se copiaron los wheels a `%LOCALAPPDATA%\bmedit\wheelhouse`, se agregaron 30 lineas con hash a `motor/requirements.lock` (bloque marcado al final) e instalacion con `python -I -m pip install --require-hashes --only-binary :all: --no-deps --no-index --find-links <wheelhouse> -r motor/requirements.lock`.
- Paquetes nuevos (licencia segun su METADATA): librosa 0.11.0 (ISC), scenedetect 0.7.3 (BSD-3), scikit-learn 1.9.1 (BSD-3), rapidocr-onnxruntime 1.4.4 (Apache-2.0; modelos PaddleOCR PP-OCRv4 dentro del wheel), opencv-python-headless 5.1.0.95 (Apache-2.0; el wheel trae FFmpeg LGPL propio que NO se usa: nunca se deja que cv2 abra archivos), numba 0.68.1 / llvmlite 0.50.0 (BSD), scipy 1.17.1 (BSD), shapely 2.2.0 (BSD-3), pyclipper 1.4.0 (MIT), soundfile 0.14.0 (BSD), soxr 1.1.0 (LGPL-2.1+, uso interno), pillow 13.0.0 (MIT-CMU), pooch 1.9.0 (BSD-3; dependencia de librosa, NUNCA se llama: no hay descargas), y transitivas menores (audioread, decorator, joblib, lazy-loader, msgpack, narwhals, platformdirs, cffi, pycparser, cloudpickle, requests, urllib3, certifi, charset-normalizer, threadpoolctl, six). Origen unico: PyPI.
- `opencv-python-headless` reemplaza a `opencv-python` (que piden rapidocr y scenedetect): mismo modulo `cv2`, sin GUI. Por eso `pip check` avisa "requires opencv-python, which is not installed" para esos dos: aviso esperado, no es un conflicto real.
- Modelos OCR: no se descargan nunca. Vienen en el wheel (`rapidocr_onnxruntime/models/`) y el motor comprueba su SHA-256 antes de cargarlos (`bmedit/reference/texts.py`, `PINNED_MODELS`): det PP-OCRv4 `d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9`, rec PP-OCRv4 `48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b`, cls mobile v2.0 `e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c`.
- Sin red en ejecucion: ffmpeg decodifica por `proc` (lista blanca de protocolos); el analizador decodifica los cuadros y el audio y se los pasa a PySceneDetect, OpenCV y librosa como arreglos de numpy; ninguna de esas librerias abre el archivo de la referencia. La prueba `test_runs_with_the_socket_guard_installed` corre un analisis completo con la guardia de sockets instalada y exige cero eventos bloqueados.
- Pruebas: `cd motor` + `BMEDIT_FFMPEG=<ffmpeg dedicado>` + `python -I -m unittest discover -s tests -t . -p "test_reference.py"` -> 29 pruebas OK (~40 s). Detalle y exactitud medida: `docs/investigacion/R5-estilo-desde-ejemplo.md`.

### Revisión de los pines del analizador (2026-11-25)

El motor y el instalador fijan siete wheels revisados para Windows x64 y Python 3.11. Se comparó el SHA-256 del archivo descargado contra el de su distribución en PyPI y se verificó la integridad del ZIP. Las siete versiones tenían al menos 14 días de publicación y sus fichas de versión en PyPI registraban cero avisos de vulnerabilidad en la fecha de consulta. Los hashes están en `requirements.lock` y `../packaging/requirements.runtime.lock`.

| Paquete | Versión | Publicación del wheel (UTC) |
|---|---|---|
| certifi | 2026.10.23 | 2026-10-23 |
| charset-normalizer | 3.5.2 | 2026-09-30 |
| cloudpickle | 3.1.2 | 2025-11-03 |
| decorator | 5.3.1 | 2026-05-18 |
| narwhals | 2.28.0 | 2026-10-27 |
| opencv-python-headless | 5.0.0.93 | 2026-07-02 |
| platformdirs | 4.14.5 | 2026-11-04 |

`requests`, `urllib3` y `certifi` son dependencias transitivas de `pooch`. El analizador trabaja sobre archivos locales. RapidOCR usa los modelos del wheel, comprobados por SHA-256. El motor desactiva los eventos de telemetría de ONNX Runtime antes de crear la sesión OCR.

Para reproducir en una instalación existente, cerrar BMEdit y completar los trabajos de prueba que usan su venv. Ejecutar desde la raíz del repo:

```powershell
& "$env:LOCALAPPDATA/bmedit/venv/Scripts/python.exe" -I -m pip install --disable-pip-version-check --require-hashes --only-binary :all: --no-deps --no-index --find-links "$env:LOCALAPPDATA/bmedit/wheelhouse" -r motor/requirements.lock
```
