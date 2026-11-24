# ADR-008: Sin internet primero, internet solo opcional; endurecimiento

- Estado: Aceptada · 2026-11-23 · v0.2: "offline first, online optional" (Job)

## Decisión
1. **Sin internet primero.** Todo flujo (automático, asistido, revisión, exportación, estilo desde ejemplo, mejora de calidad) funciona sin conexión. En el MVP no existe ninguna función en línea.
2. **Internet solo como extra opcional y futuro** (p. ej. un gestor para bajar modelos o sonidos verificados): módulo separado, apagado por defecto, se activa por acción explícita cada vez, muestra a qué dirección se conecta, y ningún flujo depende de él. Cada extra pasa por la aduana y el OK de Job antes de existir.
3. **Cero red en el resto de la app**: CSP con `connect-src 'none'`; bloqueo de `http(s)`/`ws(s)` en `session.webRequest`; sin autoactualización ni telemetría; fuentes y scripts empaquetados.
4. **Electron endurecido**: `contextIsolation`, `sandbox`, sin `nodeIntegration`; preload mínimo con canales en lista blanca; navegación y ventanas nuevas bloqueadas; protocolo propio restringido a la carpeta del proyecto para los videos.
5. **Motor**: `HF_HUB_OFFLINE=1`; modelos y binarios (whisper.cpp, Real-ESRGAN, RIFE si se aprueban) por ruta local con SHA-256 en `models.json`; subprocess con lista de argumentos; confinamiento de rutas; escritura atómica.
6. **Lo que se descarga** (modelos, binarios, sonidos) se prepara cuando hay internet, por una carpeta local ("paquete de modelos"), tras la aduana de `dev-security-rules.md` y el OK de Job.
7. **Repo privado** de Job; `.gitignore` con `.env*`, claves, `node_modules/`, builds, `raw/`, `work/`, `final/`, `referencias/` y modelos.

## Alternativas descartadas
Red permitida "solo para actualizar" en la app principal (rompe la garantía); Ollama como servicio residente (ADR-004).

## Revisión
`security-guardian` revisa el plan antes de la Fase 2 y firma antes de dar el MVP por terminado.
