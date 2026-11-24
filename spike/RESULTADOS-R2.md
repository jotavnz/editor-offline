# R2: limpieza de voz con DeepFilterNet (2026-11-24)

**Estado: medido con voz sintetica; falta la escucha a ciegas de Job con voz real.** No esta integrado al motor mas alla del comando documentado.

## Herramienta
- `deep-filter-0.5.6-x86_64-pc-windows-msvc.exe` (release v0.5.6 de github.com/Rikorose/DeepFilterNet, 2023-08-31), 26 912 256 bytes.
- SHA-256 `75e11fa16445f560cb6b021521ddb89e89270d13b83089705d98776f58fd7915`, fijado en `motor/tools.json` (clave `deep_filter`). **La API de GitHub no publica digest para esta release** (`digest: null`), asi que el hash es el calculado al descargar por HTTPS desde la release oficial; no hay un valor oficial con el que compararlo.
- Ubicacion: `%LOCALAPPDATA%/bmedit/bin/` (fuera de git). Modelo incluido en el exe (no descarga nada). Pasa por la aduana: descargado a `%TEMP%/bmedit-cuarentena/r2/`, solo ejecutado como proceso hijo sobre WAV.
- Comando: `deep-filter.exe -D -o <carpeta_salida> <entrada.wav>` (`-D` compensa el retraso; `--pf` post-filtro mas fuerte). Procesa a 48 kHz.

## Metodo (`spike/scripts/r2_bench.py`)
- Voz: `spike/media/voz_a.wav` (60 s desde 0) y `voz_b.wav` (60 s desde 30 s), **voz sintetica TTS de Windows** (no hay voz real aun), llevadas a 48 kHz mono.
- Ruido generado con `ffmpeg anoisesrc` (semilla fija) y mezclado con numpy a SNR exacto sobre los cuadros con voz: pink 10 dB, brown (rumor tipo calle) 5 dB, white + zumbido de 60 Hz y armonicos a 15 dB.
- Metricas contra la voz limpia (alineado por correlacion): nivel en pausas (dBFS, menor = mas limpio) y SNR de la voz (dB, mayor = mejor; sube si se quita ruido sin danar la voz). Tiempo real medido con `perf_counter`. `ffmpeg astats` se calculo tambien (`RMS level`/`Noise floor`, en el JSON de salida; DFN da `-inf` en pausas porque las deja casi en silencio digital).
- Base de comparacion: `highpass=80, afftdn=nr=18:nf=-35:tn=1` de ffmpeg (parametros por defecto razonables, **no ajustados**).

## Resultados (promedio de los 2 clips; ambos dieron casi lo mismo)
| Ruido | Entrada: pausas / SNR | DFN: pausas / SNR | DFN `--pf`: pausas / SNR | afftdn: pausas / SNR |
|---|---|---|---|---|
| pink 10 dB | -28.9 dBFS / 10.0 dB | -48.1 / 14.7 | -52.2 / 14.7 | -33.7 / 8.0 |
| brown 5 dB | -23.9 / 5.0 | -67.3 / 12.0 | -98.2 / 11.9 | -26.0 / 4.9 |
| 60 Hz + white 15 dB | -33.7 / 15.0 | -54.9 / 20.3 | -59.2 / 20.4 | -39.2 / 8.8 |

Velocidad (CPU, 60 s de audio): DeepFilterNet **4.5 a 7.6 s por 60 s (8 a 13x tiempo real)**; `--pf` suma 0 a 2 s; `afftdn` 0.2 a 0.4 s (250 a 330x). Un video de 1 min cuesta ~5-8 s de limpieza.

## Lectura
- DeepFilterNet baja el ruido de pausas 20 a 43 dB y **sube el SNR de la voz 5 a 7 dB** en los tres casos. afftdn baja 2 a 5 dB las pausas y **empeora o no mejora el SNR** (8.0, 4.9, 8.8 contra 10, 5, 15 de entrada): con esos parametros distorsiona la voz. Podria mejorar con ajuste fino; no se hizo.
- `--pf` mejora pausas (sobre todo rumor), con la voz igual; a cambio hay riesgo de artefactos en voz real: decidir con la escucha de Job.
- Nivel de voz: DFN la baja ~1.5 a 2.4 dB (RMS -18.7 a ~-20.7): la cadena debe normalizar despues (loudnorm de 2 pasadas ya planeado).

## Limites (no verificado)
- Voz sintetica y ruido sintetico: no prueba la calidad con voz humana, respiraciones, cuartos con eco ni ruido real. El SNR de arriba mide fidelidad a la voz limpia TTS, no agrado de escucha.
- Falta: escucha a ciegas de Job (3 clips con ruido real), 44.1/48 kHz de video real (aqui todo a 48 kHz), y mezcla de vuelta al video (el exe produce un WAV nuevo; ffmpeg lo remuxa).
- Binario sin digest oficial: confiar en el hash propio; recomendado crear regla de firewall de salida para este exe igual que ffmpeg.

## Propuesta
Adoptar DeepFilterNet como `VoiceCleaner` por defecto cuando se **mida** ruido (nivel de pausas > -50 dBFS) y mantener `afftdn`/`highpass` como respaldo; confirmar con la escucha de Job antes de activarlo en entregas. Archivos de salida de la prueba: `%TEMP%/bmedit-cuarentena/r2/work/` (fuera de git).
