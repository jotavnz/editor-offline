# ADR-001: Plataforma de escritorio — Electron + UI web + motor Python

- Estado: Aceptada (decidida por app-architect por delegación de Job, 2026-11-23)
- Contexto: app de escritorio offline, Windows primero y portable a Mac. Quien la mantiene: agentes de Claude (`app-developer`, `web-designer`) bajo la supervisión de Job, que no programa. El conocimiento de edición ya está en Python (scripts del estilo Gabriel, `deadair.py`, faster-whisper). `web-designer` trabaja en HTML/CSS/JS. En la PC hay Node 24 y Python 3.11; **no** hay Rust.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A. Electron + React/TS + motor Python (proceso hijo)** | Node ya instalado; UI web (encaja con web-designer); Chromium reproduce H.264 igual en Windows y Mac; ecosistema y documentación enormes; el motor reutiliza el Python existente | Instalador grande (incluye Chromium); hay que endurecer Electron (sandbox, CSP); dos lenguajes |
| B. Tauri 2 + React/TS + motor Python | Binario pequeño; seguro por defecto | Exige instalar Rust + MSVC Build Tools; WebView2 (Windows) y WKWebView (Mac) difieren en códecs y en `<video>`; los agentes son menos fluidos en Rust |
| C. Python puro con PySide6 (Qt) | Un solo lenguaje | La capa visual no la puede llevar web-designer; UI moderna más costosa; QtMultimedia varía por plataforma |
| D. Web local (servidor Python + navegador) | Lo más simple | Abre un puerto local; no se siente como app; diálogos de archivo limitados; el navegador puede intentar salir a internet |

## Decisión

**A.** La interfaz es web pura (React + TypeScript + Vite) para que, si la Fase 0 encontrara un problema serio con Electron, se pueda pasar a Tauri cambiando solo el contenedor.

## Consecuencias

- Instalar Electron y las dependencias de npm requiere OK de Job y pasar la aduana (versiones exactas, lockfile).
- Endurecimiento obligatorio (ADR-008).
- Tamaño del instalador: NO DISPONIBLE hasta empaquetar (Electron suele ocupar decenas a cientos de MB); irrelevante en la PC de Job.
