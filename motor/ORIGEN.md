# Origen del codigo copiado (ADR-002)

Repo de la agencia: `Agenc.IA - v1` (copiado el 2026-11-24). El motor copia y refactoriza; no importa nada de `.claude/`.

| Modulo bmedit | Origen | Que se tomo | Cambios |
|---|---|---|---|
| `cuts.py` (`detect_silences`, `speech_segments`, `split_long`) | `.claude/skills/cache-gabriel-edit-style/scripts/jumpcut.py` | silencedetect, tramos de habla con colchon y minimo, partir tramos largos (max-hold) | funciones puras; la division cae en huecos entre palabras (REQ-033); ffmpeg por `proc` |
| `cuts.py` (`removal_candidates`, `filler_regex`) | `.claude/skills/yt-edit/deadair.py` | FILLER (cue solo de muletillas) y REPEAT (primeras 5 palabras iguales: se quita la toma anterior) | lista de muletillas del estilo (espanol), sin acentos; aplicado a segmentos de Whisper; DEAD lo cubre silencedetect |
| `ass.py` (`group_words`, `style_text`, `build_ass`) | `.../scripts/subtitulos_ass.py` | agrupar palabras cortas, minusculas salvo marcas, posicion `\pos`, sombra | escape ASS (S-02), ts redondeado a centesimas, parametros del estilo; prueba de paridad con el original |
| `ass.py` (gancho) | `.../scripts/texto_gancho.py` | texto fijo, estilo, `\blur1.2`, mayusculas opcionales | texto escapado; duracion por formato |
| `render.py` (`encoder_args`, `detect_gpu_encoder`, loudnorm) | `.../scripts/_comun.py`, `jumpcut.py` | deteccion de codificador GPU con prueba real, cadena trim/zoom/concat | un solo filtergraph, loudnorm de dos pasadas, grafo desde archivo, sin rutas en el grafo |

No copiados todavia (fuera del hito): `mezclar_sfx.py` (SFX), `hookscore.py` (`ig-reel`, version en ingles; hay otra distinta en `yt-script`), `recortes_frascos.py` (Fase 4). Sonidos: 19 mp3 y `CREDITS.md` en `styles/base-barketing/sfx/` (declarados Pixabay; `sounds.json` pendiente), fuentes Inter (OFL) en los paquetes.

## Muletillas, tomas repetidas y gancho (spike R3, 2026-11-24)

| Modulo bmedit | Origen | Que se tomo | Cambios |
|---|---|---|---|
| `fillers.py` | `ai-video-editor` de Timur Kulbaev (`github.com/timkulbaev/ai-video-editor`), commit `cce2114019ca237a5e38468789ddac5eb764b9bd`, **licencia MIT** (Copyright (c) 2026 Timur Kulbaev; aviso conservado aqui). Archivo leido completo: `src/steps/edit_decisions.py` (346 lineas) | Ideas y reglas: marcadores de reinicio hablados ("cut cut" -> "corte corte"), inicio de frase repetido (mismas primeras palabras: se quita la toma anterior), muletillas por rango de tiempo de palabra, rafagas cortas. Se reescribio, no se copio literal | Lexico venezolano/LatAm con reglas de contexto (no se corta "este producto", "es muy bueno", "un tipo de"); confianza y motivo por decision (>= 0.75 se aplica, 0.5-0.75 propuesta); comparacion difusa de palabras; la ultima toma completa se queda; tartamudeo; sin VAD ni YAML ni red |
| `hooks.py` | `hookscore.py` de `.claude/skills/ig-reel/` (nuestro) | Cinco comprobaciones (largo, especifico, tension, frente, dirigido), combinacion media x 0.6 + minimo x 0.4 - 15 por punto eliminatorio | Lexico en espanol; patrones: pregunta, numero, contraste, POV, habla al espectador, brecha de curiosidad; candidatos sacados de la transcripcion; texto limpio (S-10) |

No se copio de ai-video-editor: `smart_hook.py`, `chapters.py`, `utils/openrouter.py` (llamadas a OpenRouter por red), VAD, color, audio, ni su CLI. El repo se descargo a cuarentena fuera del proyecto (`%LOCALAPPDATA%\Temp\bmedit-quarantine`), pasó `scripts/auditar-repo.py` (solo hallazgos esperados: OpenRouter/httpx en los pasos de gancho y capitulos, `subprocess` en su envoltorio de ffmpeg, lectura de `.env`; ninguno se uso) y no se ejecuto ninguno de sus archivos. Licencia MIT: sin restriccion, no hay entrada nueva en `docs/licencias-permiso-pendiente.md`.
