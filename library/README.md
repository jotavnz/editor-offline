# Biblioteca compartida de recursos (R7) - 2026-11-24

Una sola biblioteca para la agencia y la oficina FCB (ADR-015). **Los archivos viven fuera de git** en `%LOCALAPPDATA%/bmedit/library/{sounds,luts}/<fuente>/`; en el repo solo estan los catalogos y el script que los arma:
- `sounds.json`: 241 sonidos (id, file, category, source_url, author, license, license_status, sha256, reviewed).
- `luts.json`: 296 LUTs `.cube` (Film-Luts, commit fijado) con hash.
- `build_library.py`: reconstruye todo desde los zips de `%TEMP%/bmedit-cuarentena/r7/` (solo extrae audio, `.cube` y licencias; renombra a `[a-z0-9_.-]`; no ejecuta nada).
- `freesound-candidates.md`: lo que falta (obturador, risers, typing, whoosh) y que exige cuenta o descarga manual.

Reglas: `license_status` = `verified` (la ficha o el zip dicen CC0), `declared` (declarado por un tercero, p. ej. Pixabay de los 19 SFX internos), `declared-with-caveat` (LUTs). Las categorias salen del **nombre del archivo**; `reviewed=false` hasta que alguien los escuche. Los LUTs pasan por el parser `.cube` propio (S-10) antes de `lut3d`. Pixabay: uso interno, no distribuir los archivos sueltos.
