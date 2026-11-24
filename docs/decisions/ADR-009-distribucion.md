# ADR-009: Distribución — desde el código con lanzador en el MVP; instalador después

- Estado: Aceptada · 2026-11-23

| Opción | A favor | En contra |
|---|---|---|
| **A. MVP: repo local + `Abrir Editor.bat` que arranca Electron y el venv del motor** | Sin firma de código ni instalador; igual que `Abrir Oficina.bat`; actualizar = Job ordena un pull | Requiere Node y Python en la PC (ya están en la de Job) |
| B. Instalador NSIS (electron-builder) + motor congelado (PyInstaller) | Instalación de un clic en otras PCs | Los antivirus suelen marcar binarios sin firmar; certificado de firma con costo (precio NO DISPONIBLE, cotizar) |
| C. Mac: .dmg firmado y notarizado | Experiencia normal en Mac | Apple Developer Program US$99/año; requiere una Mac para compilar |

**Decisión:** A para el MVP en la PC de Job. B cuando otra PC lo necesite. C en la fase Mac, con la alternativa gratuita (abrir sin firmar con clic derecho → Abrir) para que Job decida entonces.

Venv del motor: uno propio de la app (`%LOCALAPPDATA%/bmedit/venv`), no el del sistema ni `venv-dml`, con versiones fijadas. Reutiliza por ruta la caché de modelos existente (no se vuelve a descargar).
