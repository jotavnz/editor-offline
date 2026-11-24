import { useEffect, useRef, useState } from 'react'
import { DebugPanel } from './DebugPanel'

// Empty shell for task 2.0: no product screens yet (2.2+). Strings are Spanish, data-testid on controls.
export function App() {
  const h1 = useRef<HTMLHeadingElement>(null)
  const [ping, setPing] = useState<string>('comprobando...')

  useEffect(() => {
    h1.current?.focus()
    window.bmedit
      .ping()
      .then((r) => setPing(r.pong ? `listo (v${r.appVersion})` : 'sin respuesta'))
      .catch(() => setPing('sin respuesta'))
  }, [])

  return (
    <>
      <a className="skip" href="#main" data-testid="skip-link">
        Saltar al contenido
      </a>
      <header className="topbar">
        <strong className="brand">Editor de video</strong>
        <span className="pill" data-testid="offline-pill">
          Sin internet
        </span>
      </header>
      <main id="main" className="main">
        <h1 ref={h1} tabIndex={-1} data-testid="screen-title">
          Armazón listo
        </h1>
        <p className="muted">Todavía no hay pantallas. Este armazón corre sin conexión y sin acceso a la red.</p>
        <p className="mono faint" data-testid="ipc-status">
          Motor de la app: {ping}
        </p>
        <DebugPanel />
      </main>
    </>
  )
}
