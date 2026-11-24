# ADR-010: Gráficos diseñados (VS, bracket, contador, título de unboxing)

- Estado: Aceptada · 2026-11-23 · Fuera del MVP

| Opción | A favor | En contra |
|---|---|---|
| **A. Plantillas PNG/SVG con huecos de texto que rellena el motor (Pillow) + superposición con la lógica de `recortes_frascos.py`** | Offline, rápido, determinista; los gráficos de Gabriel "solo aparecen" (sin animación) | Menos flexible que HTML |
| B. HyperFrames por video | Diseño HTML rico | Chrome headless + Node por render; lento; más piezas |
| C. Editor de gráficos dentro de la app | Control total | Mucho alcance |

**Decisión: A** en la fase de formatos con gráficos. HyperFrames sigue disponible para que `video-strategist` diseñe una plantilla una sola vez y la guarde como PNG en el paquete de estilo. El recorte de fondo de frascos (rembg/onnxruntime) no está instalado: entra solo tras aduana y medición.
