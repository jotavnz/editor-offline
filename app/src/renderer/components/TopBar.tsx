import type { WorkspaceItem } from '../../shared/ipc'
import { accentFor } from '../lib/workspace'
import { routeHash, type Route } from '../lib/routes'

const NAV: Array<{ label: string; route: Route; testId: string }> = [
  { label: 'Biblioteca', route: { name: 'library' }, testId: 'nav-library' },
  { label: 'Nuevo video', route: { name: 'new' }, testId: 'nav-new' },
  { label: 'Estilos', route: { name: 'styles' }, testId: 'nav-styles' },
  { label: 'Ajustes', route: { name: 'settings' }, testId: 'nav-settings' }
]

export function TopBar(p: { workspace: Pick<WorkspaceItem, 'label' | 'kind'> | null; route: Route; onShortcuts: () => void }) {
  const current = p.route.name === 'project' || p.route.name === 'export' || p.route.name === 'processing' ? 'library' : p.route.name
  return (
    <header className="top" data-testid="topbar">
      <div className="mark" aria-hidden="true">
        BE
      </div>
      <span className="brand">Editor Offline</span>
      <a className="ws" href="#/espacios" data-testid="workspace-chip" data-accent={accentFor(p.workspace?.kind ?? null)} title="Cambiar de espacio de trabajo">
        <i aria-hidden="true" />
        {p.workspace ? (
          <>
            <span data-testid="workspace-name">{p.workspace.label}</span> <small>· cambiar</small>
          </>
        ) : (
          <span>Elegir espacio</span>
        )}
      </a>
      {p.workspace ? (
        <nav className="topnav" aria-label="Principal">
          {NAV.map((n) => (
            <a key={n.route.name} href={routeHash(n.route)} aria-current={current === n.route.name ? 'page' : undefined} data-testid={n.testId}>
              {n.label}
            </a>
          ))}
        </nav>
      ) : null}
      <span className="sp" />
      <span className="offline" data-testid="offline-pill" title="Este programa no necesita internet para editar">
        <b aria-hidden="true" />
        Sin internet: todo en esta PC
      </span>
      <button type="button" className="iconbtn" onClick={p.onShortcuts} aria-label="Ver atajos de teclado" title="Atajos de teclado (?)" data-testid="shortcuts-btn">
        ?
      </button>
    </header>
  )
}
