# Revisión UI/UX de la maqueta (2026-11-23)

Alcance: las 11 pantallas y la variante de la Oficina FCB (acento ámbar). Reglas: `design-taste-frontend/references/app-screens.md`, `ui-ux-pro-max` (quick-reference), `design-refine/references/hardening.md`. Todo lo de abajo está **corregido en la maqueta** salvo lo que figura en "Pendiente".

## Hallazgos y correcciones

| Pantalla | Problema | Regla / fuente | Gravedad | Corrección |
|---|---|---|---|---|
| Todas | Bordes de controles (#363c47) con 1,6:1 contra el fondo | WCAG 1.4.11 (3:1), ui-ux `color-contrast` | Alto | Borde de controles `--ctl` #6d7686: 3,6 a 4,1:1 |
| Todas | Sin enlace "saltar al contenido", sin foco movido al cambiar de pantalla, título de pestaña fijo | ui-ux `skip-links`, `keyboard-nav` | Medio | Skip link, foco al h1 de cada pantalla, `document.title` por pantalla |
| Todas | Radios/segmentados sin flechas ni tabindex (formatos, modos, perfil, fps, rendimiento) | ui-ux `keyboard-nav`, ARIA radiogroup | Alto | `role=radiogroup/radio`, tabindex móvil, flechas, Inicio/Fin; marca "✓" visible (no solo color) |
| Todas | Encabezados h3 en mayúsculas con tracking, tamaños 10-11 px, 10 radios distintos | app-screens §13, §9.4 | Bajo | Encabezados en frase, mínimo 11-12 px, escala de texto/espacio y 3 radios (6/8/12) en variables |
| Todas | Estados de error/vacío inexistentes | hardening §4, app-screens §11 | Alto | Estados dentro del bloque: biblioteca vacía, sin resultados, archivo no válido, falta modelo, disco lleno, falló procesamiento, GPU→CPU, revisión con error, carpeta del espacio no encontrada (selector "Estado de ejemplo") |
| 1 Espacio | Tarjeta = botón que contiene h2 y lista (semántica rota) | ARIA | Medio | `article` con botón real; toda la tarjeta sigue siendo clicable |
| 2 Biblioteca | Filtros decorativos, sin vacío ni "sin resultados"; tarjeta sin siguiente paso | app-screens §11; flujo automático | Alto | Filtros funcionales, contadores según la vista, estados vacío y sin resultados, "Procesar/Revisar/Exportar/Abrir →" por estado |
| 3 Nuevo video | El clip (lo primero que hace Job) era el paso 3; modo Automático escondido | REQ-010, flujo automático | Alto | Paso 1 = clips (soltar/elegir, quitar, error). Botón primario "Editar automáticamente" en todos los pasos; Siguiente es secundario. Motivo visible si está deshabilitado |
| 3 Nuevo video | Nombre sin validación; carpeta no reflejaba el nombre | hardening §5 | Medio | Error en línea (`aria-invalid`), carpeta con nombre limpio en vivo |
| 4 Procesando | "Ver borrador" llevaba al editor y no a Revisión; Cancelar sin confirmar; barras sin rol | REQ-012, ui-ux `escape-routes` | Alto | Lleva a Revisión; diálogo de confirmación; `progressbar` con valores; Pausar/Reanudar real; error y GPU→CPU dentro del bloque |
| 5 Editor | Cabezal en 0:26 con reloj en 0:41; sin teclado en línea de tiempo, palabras ni cortes; sin atajos | ergonomía de editor | Alto | Estado único de tiempo; regla como slider; clips como botones con etiqueta; J/K/L, Espacio, I/O, Ctrl+Z/Mayús+Z/S, flechas; leyenda fija y diálogo con `?` |
| 5 Editor | Franja vacía de 46 px bajo la línea de tiempo; botones Guardar/Exportar saltaban la revisión | app-screens §10 (`panel-void`), REQ-060 | Medio | La franja ahora es la leyenda de atajos; un solo primario "Revisar y exportar"; autoguardado visible |
| 5 Editor | Leyenda de color al final de la transcripción; palabras de 20 px de alto | color-not-only, `web-target-size` | Medio | Leyenda arriba, muletilla con subrayado ondulado, cortada tachada, palabras ≥26 px |
| 5/6 Editor | Cortes: "Aceptar/✕" ambiguos, estado solo por opacidad | color-not-only | Alto | "Aplicado ✓ / No aplicado ✕" con botón Rechazar/Aplicar, resumen y duración final recalculados, A/R con teclado |
| 5 Editor | Datos de la agencia en la variante FCB | coherencia | Bajo | Proyecto, carpeta y archivo por espacio |
| 7 Subtítulos | Unir/Separar/Corregir activos sin selección | `error-feedback` | Bajo | Deshabilitados hasta elegir una palabra |
| 8 Revisión | Semáforo con "✓"/"!" y "OK" mono; sin veredicto global; sin estado rojo | color-not-only | Alto | Veredicto arriba; icono con forma distinta (círculo/triángulo/cuadrado) + texto Cumple/Atención/Error; estado "bloquea" con Aprobar deshabilitado; cuadro marcado clicable |
| 9 Exportar | Perfil/fps como `aria-pressed` y labels sin control; exportar no daba progreso | `loading-buttons` | Medio | Radiogroups, progreso, botón deshabilitado, resultado con próximos pasos; disco lleno deshabilitado |
| 10 Estilos | "Editar valores" activo en un estilo del programa; estilo en preparación utilizable | affordance | Medio | Deshabilitado con explicación |
| 11 Ajustes | Columna de acción sin encabezado; sin estado de modelo faltante | WCAG, hardening | Medio | Encabezado oculto accesible, fila "Falta" con instrucción sin internet, aviso GPU→CPU. Se conserva el contenido y los números medidos de Rendimiento |
| Chrome | Pastilla "Sin internet" ambigua; sin ayuda de atajos | copy claro | Bajo | Botón "?" en la barra superior |

## Contraste medido (`herramientas/contraste.py`, lee los tokens del CSS)

Texto (mínimo 4,5:1): ink 14,2-16,4; ink2 7,5-8,7; ink3 5,2-6,0; acento turquesa 6,0-8,5; botón primario 7,7; ok 7,4-8,0; warn 9,6-10,4; bad 5,9-6,3; palabra cortada 5,0; muletilla 6,6; icono semáforo 6,4-10,5; clips 5,95-8,3. Antes fallaba el clip de texto (4,36:1; ahora 5,95).
No texto (mínimo 3:1): foco 7,4-8,5; borde de control 3,6-4,1 (antes 1,6).
Variante FCB (ámbar) se mide con el mismo script: 0 fallas en ambos espacios.

## Recorrido de teclado (`herramientas/teclado.mjs`, Edge + CDP): 34/34 correctas

Espacio/J/K/L, flechas y Mayús en la regla, Inicio/Fin, I/O, flechas entre palabras y líneas, Enter corta, Ctrl+Z / Ctrl+Mayús+Z, pestañas con flechas, A/R en cortes, flechas entre clips, `?` y Esc, radiogroups de Rendimiento/Exportar/Modo, validación del asistente, foco con contorno. Sin errores de consola en 25 capturas ni en el recorrido.

## Pendiente (para la app real)

- Zoom de la línea de tiempo y arrastrar clips (la maqueta no los tiene; no es un editor multipista general).
- Vincular el rechazo de un corte con su tramo rayado en la línea de tiempo (en la maqueta solo cambia la lista y la duración).
- Ventana mínima 1100×700 (diseñado para escritorio; no hay versión de teléfono).
- Prueba con lector de pantalla real (NVDA) y con 200 % de zoom; en la maqueta solo se verificó la semántica por código.
- Velocidad de transcripción en GPU sigue sin medir (⚠), igual que antes; los valores de procesamiento son de ejemplo.
- La mezcla acento en cromo (pestañas, pasos) contradice la regla genérica "acento solo en datos" de app-screens; se mantiene porque Job aprobó el acento por espacio.
