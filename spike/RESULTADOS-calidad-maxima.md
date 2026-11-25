# Spike G: "Calidad maxima" (nivel 2 de ADR-014) en la RX 6800 XT (2026-11-25)

**Estado: funciona en GPU AMD por Vulkan; velocidad medida; calidad medida con imagenes de prueba. Falta la prueba con video real de personas (no hay material propio disponible: ver "No verificado").**
Codigo listo para integrar: `motor/bmedit/enhance_ai.py` + `motor/tests/test_enhance_ai.py` (27 pruebas OK, 22 s; las de GPU se saltan solas sin Vulkan).

## Herramientas (aduana)
| | Real-ESRGAN-ncnn-vulkan | RIFE-ncnn-vulkan |
|---|---|---|
| Origen oficial | github.com/xinntao/Real-ESRGAN release v0.2.5.0, `realesrgan-ncnn-vulkan-20220424-windows.zip` (el zip de 2 MB del repo `-ncnn-vulkan` v0.2.0 trae el mismo exe pero SIN modelos) | github.com/nihui/rife-ncnn-vulkan release 20221029, `rife-ncnn-vulkan-20221029-windows.zip` (431 MB, 12 modelos) |
| SHA-256 del zip | `abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d` (45 474 481 B) | `d8e4d772d26cd8006ef0ad0bc82eb191b53c68677d1ae2f42506d74cbbbea606` (431 540 241 B) |
| Digest publicado | No (API: `digest=null`); hash calculado al bajar por HTTPS; tamano coincide con la API | Igual |
| `auditar-repo.py` | Solo binarios esperados (exe, vcomp140.dll) | Solo binarios y un `git clone` en el README |
| Revision a mano | El exe importa solo kernel32, ole32, oleaut32, vcomp140, vulkan-1 (ninguna DLL de red); sin URLs salvo la licencia BSD; **exe sin firma Authenticode**; vcomp140.dll firmada por Microsoft | Igual |
| Instalado en | `%LOCALAPPDATA%/bmedit/bin/realesrgan/` (exe, vcomp140.dll, 5 modelos; no se instalo vcomp140d.dll de depuracion ni los videos demo) | `%LOCALAPPDATA%/bmedit/bin/rife/` (exe, vcomp140.dll, modelos `rife-v4.6` y `rife-v4`) |

SHA-256 de cada archivo instalado: `motor/tools.json`, claves `realesrgan_ncnn` y `rife_ncnn` (nadie mas lo estaba editando). Regla de firewall: agregadas las dos rutas a `motor/tools/reglas-firewall.ps1` (Job debe volver a ejecutarlo como administrador).
Licencias: MIT/BSD-3 del codigo; los modelos no declaran licencia propia (uso interno aceptado por Job).

## Velocidad (RX 6800 XT, 10 s a 30 fps = 300 cuadros, clips de `spike/media`; la otra tarea del equipo pudo usar la PC a la vez: tomar como techo)
Solo la herramienta (PNG a PNG):
| Prueba | Resultado | VRAM extra (muestreo 1 Hz) |
|---|---|---|
| Real-ESRGAN `realesr-animevideov3-x2`, 720x1280 -> 1440x2560 | **7.2 a 9.2 cuadros/s** (mejor con `-t 400 -j 2:4:4`; `-t 100` -35 %; `-x` (TTA) 1.1 c/s: no usar) | ~190 MiB |
| Real-ESRGAN `realesrgan-x4plus -s 2` (modelo "foto") | **0.3 c/s** (~30 veces mas lento) | ~2.5 GiB |
| Real-ESRGAN fast, 1080x1920 -> 2160x3840 | 3.4 c/s | ~180 MiB |
| RIFE v4.6, 300 -> 600 cuadros, 720p o 1080p | **26 a 27 cuadros/s de salida** (23 s por clip de 10 s) | ~490 MiB |
| RIFE v4 | 23.7 c/s | ~450 MiB |
| RIFE UHD (`-u`) | falla: solo los modelos `rife-v4*` aceptan `-n` | |

De punta a punta con `enhance_ai.enhance()` (extraer, IA, codificar H.264 CRF 16, unir, audio original copiado), clip 720p de 10 s:
| Mejora | Tiempo por 10 s | **Por minuto de video** |
|---|---|---|
| Escalar 720p -> 1080p (x2 y reducir con Lanczos) | 34 s (clip a), 44 s (clip b) | **3.4 a 4.4 min** |
| Escalar a 1440x2560 (sin reducir) | 38 s | 3.8 min |
| Interpolar 30 -> 60 fps | 19 s | 1.9 min |
| Escalar + interpolar | 93 a 98 s | **9.3 a 9.8 min** |
Disco: se procesa por tandas de 90 cuadros y se borra todo al terminar o cancelar; maximo ~1.2 GiB de PNG a la vez.

## Calidad
Metodo: imagen original = verdad; se reduce a la mitad, se agranda con Lanczos y con Real-ESRGAN, y se compara (PSNR/SSIM; `hf_ratio` = microcontraste respecto del original, 1.0 igual, menos de 1 = alisado). Imagenes: retrato de la astronauta de skimage (cara y piel, dominio publico NASA), playa del release de Real-ESRGAN (arena, acantilado), cuadro del clip sintetico. PNG lado a lado en `spike/out/calidad/sbs_*.png` (carpeta fuera de git).

| Imagen | Lanczos PSNR / SSIM | ESRGAN fast PSNR / SSIM | microcontraste ESRGAN fast |
|---|---|---|---|
| Cara y piel (recorte) | 30.8 / 0.944 | 27.9 / 0.899 | 0.38 del original (Lanczos 0.15) |
| Retrato completo | 30.8 / 0.944 | 27.9 / 0.899 | 0.84 |
| Playa | 31.4 / 0.899 | 29.8 / 0.819 | 0.19 |
| Cuadro sintetico | 31.4 / 0.970 | 29.4 / 0.892 | 0.36 |

- **Cara/piel: se ve plastica.** Con el modelo rapido el retrato queda con piel lisa, "pintada", sin pecas ni poros, brillos suavizados y contornos de pelo tipo dibujo; mas nitido que Lanczos pero menos fiel (PSNR y SSIM mas bajos que un simple Lanczos). Es el riesgo que temiamos: para caras de clientes, **no es mejora segura**.
- El modelo "foto" (`realesrgan-x4plus`) dio salida invalida (gris borroso) en imagenes pequenas y es 30 veces mas lento: **descartado para el editor**.
- RIFE 30 -> 60 en el patron sintetico (inventar cuadros intermedios y compararlos con los reales): **27.7 dB / SSIM 0.968 frente a 22.9 dB / 0.952 de mezclar cuadros**; en movimiento rapido de bloques pequenos aparecen duplicados o deformaciones leves. Con personas reales (manos, pelo) lo normal es ver "fantasmas" en movimientos bruscos: no medido.
- Costura entre tandas verificada (SSIM > 0.9, cuenta exacta de cuadros 2x, sin cuadros repetidos ni perdidos). Color: se extrae y codifica en BT.709 (sin cambio de tono en la prueba).

## No verificado
- Video real con personas: **no hay clips reales no sensibles en la PC** (los de `spike/media` son cartas de ajuste sinteticas; no se uso material de clientes, regla S-07). Job: pasar 1 clip propio de 10 s (cara + movimiento de manos) y se repite la prueba.
- Video HDR/10 bits y de velocidad variable: el modulo los rechaza con aviso; no se probaron.
- VRAM por muestreo de 1 s (aproximada). Mac (Metal/MoltenVK): no probado.

## Recomendacion (cuando ofrecer "Calidad maxima")
1. **Escalar (Real-ESRGAN fast): solo si el clip es de menos de 1080 y NO muestra caras en primer plano**; producto, paisaje, texto, material generado. Con caras la piel sale plastica: dejar apagado o avisar y mostrar el antes/despues.
2. **Interpolar (RIFE): solo para camara lenta** o clips de menos de 30 fps, nunca por defecto; los 30 fps son el estilo de la casa (ADR-014).
3. Siempre apagado por defecto, con el tiempo estimado antes (`enhance_ai.estimate`: 1 min de video = ~4 min escalar, ~2 min interpolar, ~10 min ambos) y cancelable.
4. Ejecutar en segundo plano como trabajo de la cola (hasta ~10 min por minuto de video).

## Nota de integracion (para el coordinador; no se toco ningun archivo existente del motor)
```
from bmedit import enhance_ai
a = enhance_ai.available()            # {"gpu": "AMD Radeon RX 6800 XT", "upscale": True, "interpolate": True}
est = enhance_ai.estimate(duration, fps, upscale=True, interpolate=False)       # segundos
res = enhance_ai.enhance(src, dst, upscale=True, target_size=(1080, 1920), cancel=event, progress=cb, work_dir=<carpeta work/>)
# res.skipped -> sin GPU/herramientas: usar res.path (= src) y mostrar res.notice (espanol)
```
- Llamar desde el hilo del trabajo (usa el token de cancelacion de `proc`); cancelar lanza `proc.Cancelled` y limpia todo.
- Paso del render: aplicar ANTES de subtitulos/graficos (sobre el clip fuente o el corte), para no escalar el texto.
- `enhance()` puede lanzar `EnhanceError` para clips VFR, HDR, de 10 bits o disco insuficiente (mensaje en espanol).
- Pruebas: `BMEDIT_SKIP_SLOW` no aplica; las pruebas de GPU se saltan solas si no hay Vulkan.
- Scripts del spike: `spike/scripts/g_calidad_bench.py`, `g_calidad_e2e.py`, `g_calidad_quality.py`.
