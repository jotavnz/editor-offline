# ADR-004: Decisiones automáticas — reglas primero (cortes, gancho, resaltados, sonidos); LLM local opcional después

- Estado: Aceptada · 2026-11-23 · v0.2: Automático es el modo principal (comentario de Job)

## Contexto
El flujo principal es "dar el material y que edite solo". Hay que decidir sin persona: qué cortar, qué gancho poner, qué palabras resaltar y dónde poner sonidos. El estilo Gabriel está medido como reglas; `deadair.py` ya detecta silencios, muletillas y repeticiones; `hookscore.py` (en `ig-reel` y `yt-script`) puntúa ganchos con 5 heurísticas locales, pero sus patrones están en inglés y su propio autor documenta que separa bien un gancho malo de uno real (AUC 0.83) y casi nada entre dos ganchos decentes (AUC 0.56).

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Reglas deterministas para todo el flujo automático (MVP)** | Predecible, explicable, rápido, sin descargas | No entiende el contenido; el gancho es aproximado |
| B. LLM local (llama.cpp con Vulkan/Metal, modelo instruct 7-8B Q4 GGUF de unos 4-5 GB; licencia a confirmar en la aduana) | Entiende el contenido | Descarga grande; calidad en español venezolano y velocidad NO DISPONIBLES; puede inventar tiempos |
| C. Ollama | Instalación cómoda | Servicio residente; actualizaciones y telemetría a revisar |
| D. LLM en la nube | Mejor calidad | Viola offline |

## Decisión: A en el MVP, con estas reglas (parámetros en el `style.json`)

| Decisión | Regla | Motivo guardado |
|---|---|---|
| Cortes | Silencios (umbral, mínimo, colchón del estilo); muletillas (lista del estilo); tomas repetidas: se conserva la última toma completa | `silence 0.82s`, `filler "este"`, `retake` |
| Gancho | Puntuar cada frase con las 5 heurísticas de `hookscore.py` **adaptadas al español** (lista de palabras y unidades en español; pesos iguales a los originales hasta medir); proponer las 3 mejores; en Automático usar la n.º 1 como texto en pantalla los primeros ~2 s (duración del estilo). Solo palabras dichas en el video, sin agregar promesas | `hook score 74 (rank 1/3)` |
| Resaltados | Marcas y `keep_case` del estilo, números, palabras de `keywords` del estilo; máximo N por frase; apagable por estilo | `highlight brand` |
| Sonidos | Reglas del estilo: `on_overlay_in`, `on_reveal`, `on_punch_in`, `every` (periodo), o `none`; ganancia del estilo; nunca SFX sobre una palabra resaltada si el estilo lo prohíbe | `sfx on_overlay_in pop` |
| Zoom | Patrón en ciclo del formato | `zoom 1.15` |

Calidad del gancho en español: **NO DISPONIBLE** → métrica "% de veces que Job elige la n.º 1" en los primeros 10 videos. Si es baja, se ajustan pesos o se adelanta B.

**B** entra en una fase posterior solo si una medición previa (10 transcripciones reales, comparación a ciegas contra la elección de Job) lo justifica. Gobierno de IA (`app-ai-governance`): **advisory**. Salida JSON validada; cada sugerencia cita índices de palabra existentes; sin acceso a archivos ni red; aplicar requiere un clic.

## Consecuencias
- Toda decisión automática es reversible en el Editor y aparece en la Revisión con su motivo.
- `hookscore.py` se copia y adapta dentro del motor (origen anotado); la versión de las skills no se toca.
