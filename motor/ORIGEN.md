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
