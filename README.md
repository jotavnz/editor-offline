# editor-offline (bmedit)

Offline desktop editor for short vertical video. Automatic-first: give it the footage and it cuts silences, fillers and retakes, picks a hook, places word-by-word captions with keyword highlights and SFX, corrects light/colour/audio only where measured, and exports to `final/` after human review. Applies Barketing Media's style packs; serves the agency workspace (turquoise) and the FCB Group office workspace (amber: Caché, Zimaxx), kept separate.

Status 2026-11-25: Phase 1 engine (`motor/`) and Phase 2.0-2.6 app (`app/`, Electron) built and tested locally; 2.7 (Windows installer) pending. Private remote `jotavnz/editor-offline`. **Before resuming work, read the shared log [docs/CONTINUIDAD.md](docs/CONTINUIDAD.md)** (who is on what, last verified test run).

Docs (Spanish):
- `docs/vision.md` — what it does, a day of use, styles, sounds, quality, performance, screens
- `docs/requirements.md` — numbered requirements (v0.2)
- `docs/design.md` — architecture, data, device routing, diagrams
- `docs/decisions/ADR-001..014` — decisions with alternatives
- `docs/plan/fases.md` — Phase 0 (measure), MVP phases 1-3 (first automatic pass in Phase 1), later phases 4-8

Agency project card: `Agenc.IA - v1/docs/desarrollo/proyectos/editor-video-offline.md`.
