# ADR-018: Editor de estilos en la app y paquetes de estilo compartibles (`.bmstyle`)

- Estado: Aceptada por `app-architect` por delegación de Job (2026-11-25).
- Contexto: Job quiere (1) crear, duplicar y ajustar estilos sin tocar código; (2) importar y exportar un estilo como **un solo archivo** para compartirlo entre la agencia y la oficina FCB y entre PCs, validado, sin ejecutar código, firmado o con hash; (3) mantener "estilo desde ejemplo" (ADR-011, Fase 5). Base existente: esquema cerrado `bmedit.style/1` en `motor/bmedit/schemas/style.schema.json` (`additionalProperties: false`, rangos, enumeraciones; S-02, S-10), paquetes en `styles/`, separación por espacios (ADR-006, S-07) y recursos compartidos entre oficinas (ADR-015).

## Decisión

### 1. Editor de estilos (pantalla nueva dentro de "Estilos")

- **Formulario generado desde el esquema** `bmedit.style/1`: cada campo con su control (deslizador con el rango del esquema, selector de color `#RRGGBB`, listas con largo máximo, interruptores), agrupado en secciones con lenguaje sencillo: *Cortes*, *Subtítulos*, *Gancho*, *Resaltados*, *Sonidos*, *Luz, color y audio*, *Formatos* (una pestaña por formato A-I). Fuentes, sonidos y LUTs se eligen de la **biblioteca compartida** (con el estado de licencia visible), no se escriben rutas.
- **Vista previa en vivo**: cuadro de muestra con subtítulos y gancho dibujados encima (como la Revisión) y botón **"Ver exacto"** que renderiza 5 s con el motor real sobre un clip de muestra incluido o un clip del proyecto elegido.
- **El motor valida, la UI no decide**: métodos nuevos `style.save` (con `base_rev` para conflictos), `style.duplicate`, `style.export`, `style.import_preview`, `style.import`; `style.validate` ya existe. Un valor fuera de rango se rechaza con un mensaje claro en el campo; nunca se "ajusta" en silencio.
- **Versiones**: cada guardado sube la versión (`1.2.0` → `1.2.1`) y guarda la anterior en `historial/` del paquete; botón "Volver a esta versión". "Duplicar" crea un id nuevo y anota el origen.
- **Dónde se guarda**: en el espacio abierto (agencia: `estilos-video/` o carpeta del cliente; oficina: `marcas/<marca>/estilo-video/`). Los estilos genéricos de la app (`styles/base-barketing`) no se editan: se duplican.
- **Estilo desde ejemplo** (Fase 5) entrega su borrador **abierto en este editor**, marcado "sin revisar", con la confianza de cada valor visible al lado del campo.

### 2. Archivo de estilo compartible: `.bmstyle`

**Contenido** (ZIP, solo datos):
```
manifest.json      formato "bmedit.stylepack/1", id, nombre, versión, fecha, creado en (agencia/oficina, sin nombres de clientes en metadatos),
                   lista de archivos con tamaño y SHA-256, huella del paquete
style.json         validado contra bmedit.style/1
assets/            solo .png, .ttf, .otf, .wav, .cube (logos, fuentes, sonidos propios, LUTs propias)
historial/         opcional
```
- Los sonidos, LUTs y fuentes de la **biblioteca compartida** no se copian: se referencian por id + SHA-256 (paquete pequeño). Al importar se comprueba que la biblioteca de esa PC los tenga; si falta alguno, se avisa cuál y el estilo usa la alternativa o queda incompleto (no se descarga nada).
- Recursos con licencia `unknown` o con permiso pendiente no se pueden exportar dentro del paquete (P6, ADR-012).
- Videos de referencia nunca van dentro (REQ-092).

**Validación al importar (sin ejecutar nada):**
- Tamaño total y por archivo con tope (valores iniciales: 50 MB total, 200 archivos; a ajustar con paquetes reales), rechazo de rutas absolutas, `..`, enlaces y nombres reservados de Windows (zip-slip, S-03).
- Solo las extensiones permitidas, con comprobación de "firma de archivo" (bytes iniciales) además de la extensión; **sin SVG, HTML, JS, Python ni ejecutables**.
- `style.json` contra el esquema cerrado; listas de texto con `re.escape` y largo máximo (S-10); `.cube` con el parser propio (S-10); fuentes validadas con un parser antes de usarse (p. ej. fontTools, MIT, a pasar por aduana); WAV leído por ffprobe con la lista de formatos permitidos (S-01).
- Cada archivo coincide con su SHA-256 del manifiesto.

**Integridad y "firma":**
- v1: **hash obligatorio** + **huella corta** del paquete (p. ej. `BMS-7F3A-91C2`) visible al exportar y al importar, para comparar por WhatsApp o en persona. El hash dentro del archivo detecta daños; la huella comparada por otro canal detecta manipulación.
- v2 (si se pide): firma Ed25519 por oficina (una clave por oficina, clave pública registrada en la otra) con la misma verificación que el actualizador (ADR-017). No es necesaria para empezar.

**Flujo de importación (pantalla de vista previa):** qué trae (formatos, fuentes, sonidos, LUTs, logos), la huella, avisos y botón Importar. Reglas:
- Un estilo que trae **logos o nombres de una marca** y se importa en el otro espacio (p. ej. un estilo de Caché en la agencia) muestra un aviso claro y pide confirmación (S-07; los recursos de edición se comparten, los datos de marca no por defecto). Al exportar hay una casilla "Quitar logos y datos de marca" para compartir solo la receta.
- El estilo importado entra **desactivado ("sin revisar")** hasta que la persona lo abre y lo guarda.
- Mismo id con contenido distinto: importar como versión nueva o como copia (nunca se sobrescribe sin preguntar).

**Exportar:** desde la lista de Estilos, "Exportar como archivo…" con el diálogo de guardar del sistema (la ruta la maneja el proceso principal; el renderer no ve rutas).

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Editar `style.json` a mano | Job no programa; errores fuera de rango |
| Formulario escrito a mano campo por campo | Se desincroniza del esquema; generarlo del esquema mantiene una sola fuente |
| Compartir la carpeta del estilo suelta | Varios archivos, sin verificación, fácil de mezclar |
| Firma obligatoria desde v1 | Manejo de claves en dos oficinas para un riesgo bajo; la huella cubre el caso real |
| Permitir SVG o HTML en el paquete | Pueden llevar código |

## Consecuencias
- Pruebas de seguridad del import: zip-slip, symlink, archivo de 1 GB, `.cube` gigante, fuente corrupta, extensión cambiada (`.png` que es un `.exe`), `fillers` con expresión regular maliciosa, id duplicado; todos rechazados sin cargar.
- El esquema puede crecer (formatos B-I); `bmedit.stylepack/1` lleva la versión del esquema de estilo y el import convierte versiones viejas cuando haga falta.
- `security-guardian` firma la importación antes de usarla entre oficinas.
