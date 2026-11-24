# ADR-007: Comunicación interfaz ↔ motor — JSON-RPC por stdio

- Estado: Aceptada · 2026-11-23

| Opción | A favor | En contra |
|---|---|---|
| **A. JSON Lines por stdin/stdout del proceso hijo** | Sin puertos ni avisos del firewall; ningún otro programa puede hablar con el motor; fácil de probar | Separar logs (a stderr o archivo) de los mensajes |
| B. HTTP local (FastAPI en 127.0.0.1) | Herramientas conocidas | Abre un puerto: otro proceso local o una página web podría llamarlo |
| C. Named pipes / sockets de dominio | Sin puerto TCP | Distinto en Windows y Mac |

**Decisión: A.** El proceso main de Electron es el único cliente y valida esquemas en ambos sentidos. La CLI llama a las mismas funciones sin pasar por RPC.
