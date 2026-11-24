# ADR-006: Espacios de trabajo separados y paquetes de estilo por espacio (inventario)

- Estado: Aceptada · 2026-11-23 · v0.2: colores aprobados por Job; inventario de todos los estilos

## Contexto
La app sirve a la agencia (`Agenc.IA - v1`, clientes en `clientes/<cliente>/`) y a la oficina FCB (`Oficina - IA - Cache Zimaxx/agenc-ia-main`, marcas en `marcas/<marca>/`). Caché y Zimaxx no se trabajan en el repo de la agencia; los datos de clientes no se mezclan.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Un espacio abierto a la vez; cada espacio = una carpeta raíz; estilos y proyectos solo dentro de su raíz; la app solo trae estilos genéricos sin datos de clientes** | Separación por construcción; coincide con las carpetas actuales | Cambiar de espacio requiere un paso |
| B. Biblioteca central con todos los estilos | Cómodo | Mezcla datos de las dos oficinas |
| C. Dos instalaciones | Separación total | Doble mantenimiento |

## Decisión: A

- Colores (aprobados por Job): **turquesa** = Barketing Media; **ámbar** = Oficina FCB. Siempre visibles en la barra superior.
- Rutas: `<app>/styles/<pack>/` (genéricos) · `Agenc.IA - v1/estilos-video/<pack>/` · `Agenc.IA - v1/clientes/<cliente>/estilo-video/<pack>/` · `agenc-ia-main/marcas/<marca>/estilo-video/<pack>/`.
- Registro de espacios en el perfil del usuario, fuera de los repos.

## Inventario de estilos → paquetes

| Paquete (id) | Espacio | Fuente | Qué define | Estado de los datos | Fase |
|---|---|---|---|---|---|
| `base-barketing` | App (genérico) | Scripts de `cache-gabriel-edit-style` sin reglas de marca | Silencios (-32 dB, 0.28 s), subtítulos palabra por palabra en minúscula, gancho fijo, -14 LUFS, zona segura Meta | Parámetros de los scripts (medidos para Gabriel, genéricos aquí) | 1 |
| `limpieza-yt-edit` | App (genérico) | `yt-edit` (`deadair.py`) | Aire muerto recortado por el centro (deja respiración), muletillas, repeticiones; sin gráficos; vertical u horizontal | Lógica existente; umbrales del script | 2 |
| `reel-guionizado` | Agencia | `ig-reel` (forma del reel, `beats.py`, `hooks.json`) | Gancho 0-2 s con texto distinto de lo hablado; "lo que está en juego" hasta ~7 s; un cambio de plano por idea; cierre y bucle; 15-45 s | Estructura documentada; tiempos por beat aproximados del skill | 2 |
| `clip-video-largo` | Agencia | `yt-shorts` + `yt-edit` | Tramos de 20-55 s que se sostienen solos, gancho nuevo en pantalla, punto de bucle, reencuadre 16:9 → 9:16 | Criterios cualitativos; selección automática del tramo requiere reglas o IA (ADR-004) | 4 |
| `cabeza-parlante-tarjetas` | Agencia | `talking-head-recut` (10 estilos de tarjeta: academic, audit, editorial, geom, minimal, spotlight, swiss, terminal, whiteboard, xhs) | Tarjetas gráficas sobre el clip que se reproduce completo | Requiere HyperFrames + Chrome local (Node ya está); fuentes Caveat, Virgil y LXGW por verificar licencia (ADR-012) | 4 |
| `<cliente>` (p. ej. `randomplayer`) | Agencia, carpeta del cliente | Guías de marca del cliente | Lo que defina la marca | Sin referencias de edición: NO DISPONIBLE | Cuando haya referencias |
| `gabriel-cache` | Oficina, `marcas/cache/` | `cache-gabriel-edit-style` (`formatos.md`, 11 videos de referencia) | 9 formatos A-I: alturas, ritmos, zooms, textos, contador, marcas, cierre B/N, logo CACHÉ | Medido con niveles de confianza; fuente, gráficos, sonidos y música reales de Gabriel NO DISPONIBLES | A, E, F: 1-2 · B, C, D, G, H, I: 4 |
| `cache-ediciones-agencia` | Oficina, `marcas/cache/` | Finales de noviembre: Dime quién eres (HyperFrames, subtítulos, frascos), Tu nariz no sirve (música Mixkit 1140 y "Classique"), Perfumes a ciegas P2 (1080x1920, pops en revelaciones, cama CC0) | Lo que la agencia ya hizo y Job aprobó | Parámetros sin medir: se miden con "Estilo desde ejemplo" (ADR-011) | 5 |
| `zimaxx` | Oficina, `marcas/zimaxx/` | — | — | Sin referencias: NO DISPONIBLE | Cuando haya referencias |

Fuera del editor: `product-launch-video` y `general-video` (HyperFrames) **crean** video desde un brief o una URL; no editan material grabado. El editor puede importar su render como clip; no se convierten en paquete.

## Consecuencias
- Prueba automática P4: ningún proyecto ni estilo se resuelve fuera de la raíz del espacio activo.
- Los paquetes son JSON + assets pequeños y pueden ir en git; videos y referencias no.
- Copiar un estilo entre espacios es explícito y con aviso.
- Crear `estilos-video/` y `estilo-video/` en los repos se hace en la Fase 1; el commit lo ordena Job.
