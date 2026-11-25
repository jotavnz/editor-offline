import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { TopBar } from '../../src/renderer/components/TopBar'
import { LibraryView } from '../../src/renderer/screens/Library'
import { SpacesScreen } from '../../src/renderer/screens/Spaces'
import type { ProjectItem, WorkspaceItem } from '../../src/shared/ipc'

const noop = () => undefined
const agency: WorkspaceItem = { workspace_id: 'agencia', kind: 'agency', label: 'Barketing Media' }
const office: WorkspaceItem = { workspace_id: 'fcb', kind: 'office', label: 'Oficina FCB' }
const proj = (n: number, over: Partial<ProjectItem> = {}): ProjectItem => ({
  project_id: `00000000-0000-4000-8000-00000000000${n}`,
  owner: 'marca-a',
  slug: `video-${n}`,
  format: 'hablado',
  status: 'draft',
  created: '2026-11-23T10:00:00',
  style: 'base-barketing',
  ...over
})
const none = { q: '', owner: '', status: '', days: 0 }
const lib = (over: Record<string, unknown> = {}) =>
  renderToStaticMarkup(
    <LibraryView workspace={agency} projects={[proj(1), proj(2, { owner: 'marca-b' })]} error={null} filters={none} onFilters={noop} onRetry={noop} {...over} />
  )

describe('TopBar', () => {
  it('shows the workspace chip, the offline badge and marks the current section', () => {
    const html = renderToStaticMarkup(<TopBar workspace={agency} route={{ name: 'library' }} onShortcuts={noop} />)
    expect(html).toContain('Barketing Media')
    expect(html).toContain('href="#/espacios"')
    expect(html).toContain('Sin internet: todo en esta PC')
    expect(html).toMatch(/href="#\/biblioteca"[^>]*aria-current="page"/)
    expect(html).not.toMatch(/href="#\/nuevo"[^>]*aria-current/)
    expect(html).toContain('data-testid="workspace-chip"')
    expect(html).toContain('aria-label="Ver atajos de teclado"')
  })
  it('without a workspace there is no navigation, only the picker chip', () => {
    const html = renderToStaticMarkup(<TopBar workspace={null} route={{ name: 'spaces' }} onShortcuts={noop} />)
    expect(html).toContain('Elegir espacio')
    expect(html).not.toContain('href="#/biblioteca"')
  })
})

describe('SpacesScreen (picker)', () => {
  const base = { workspaces: [agency, office], missing: null, remember: true, busy: null, error: null, onOpen: noop, onRemember: noop, onRetry: noop }
  it('lists both workspaces with their own accent and an open button each', () => {
    const html = renderToStaticMarkup(<SpacesScreen {...base} />)
    expect(html).toContain('¿En qué espacio vas a trabajar?')
    expect(html).toContain('data-testid="ws-card-agencia"')
    expect(html).toContain('data-testid="ws-card-fcb"')
    expect(html).toContain('Abrir Barketing Media')
    expect(html).toContain('Abrir Oficina FCB')
    expect(html).toContain('data-accent="agency"')
    expect(html).toContain('data-accent="fcb"')
    expect(html).toContain('Separación por diseño')
    expect(html).toContain('Recordar el último espacio')
  })
  it('shows the not-found state inside the card, with a disabled open button', () => {
    const html = renderToStaticMarkup(<SpacesScreen {...base} workspaces={[agency]} missing={office} />)
    expect(html).toContain('No se encuentra la carpeta de este espacio')
    expect(html).toContain('role="alert"')
    expect(html).toContain('No se borró nada')
    expect(html).toMatch(/<button[^>]*disabled[^>]*>Abrir Oficina FCB/)
    expect(html).toContain('data-testid="ws-card-fcb"')
  })
  it('explains an empty list (no workspaces configured) and an engine error, without inline styles', () => {
    const empty = renderToStaticMarkup(<SpacesScreen {...base} workspaces={[]} />)
    expect(empty).toContain('No hay espacios de trabajo configurados')
    // First run of the installed app: there is no launcher in the install and no add-folder button yet (Phase 3).
    expect(empty).toContain('workspaces.json')
    expect(empty).toContain('Fase 3')
    const err = renderToStaticMarkup(<SpacesScreen {...base} workspaces={[]} error={{ code: 'E_ENGINE_DOWN', message: 'x' }} />)
    expect(err).toContain('El motor todavía no responde')
    expect(err).toContain('Reintentar')
    for (const h of [empty, err]) expect(h).not.toContain(' style=')
  })
})

describe('LibraryView', () => {
  it('lists projects as links to their route, grouped by owner, with a status chip', () => {
    const html = lib()
    expect(html).toContain('<h1')
    expect(html).toContain('Biblioteca')
    expect(html).toContain('href="#/proyecto/00000000-0000-4000-8000-000000000001"')
    expect(html).toContain('marca-a')
    expect(html).toContain('marca-b')
    expect(html).toContain('Borrador')
    expect(html).toContain('2 videos en Barketing Media')
    expect(html).toContain('href="#/nuevo"')
    expect(html).toContain('Nuevo video')
  })
  it('uses the right word for the group: Cliente in the agency, Marca in the office', () => {
    expect(lib()).toContain('aria-label="Cliente"')
    expect(lib({ workspace: office })).toContain('aria-label="Marca"')
  })
  it('empty library: friendly state with the four steps and a way to start', () => {
    const html = lib({ projects: [] })
    expect(html).toContain('Aquí aparecerán tus videos')
    expect(html).toContain('Crear mi primer video')
    expect(html).toContain('Tus clips originales se copian y nunca se modifican')
    expect(html).not.toContain('class="vid"')
  })
  it('no results with filters: says so and offers to clear them', () => {
    const html = lib({ filters: { ...none, q: 'zzz' } })
    expect(html).toContain('No hay videos con esos filtros')
    expect(html).toContain('Quitar filtros')
  })
  it('loading and engine error are states inside the block', () => {
    expect(lib({ projects: null, error: null })).toContain('Cargando videos')
    const err = lib({ projects: null, error: { code: 'E_ENGINE_DOWN', message: 'el motor no esta disponible' } })
    expect(err).toContain('role="alert"')
    expect(err).toContain('No se pudo leer la biblioteca')
    expect(err).toContain('Reintentar')
  })
  it('renders hostile names as text, never as HTML', () => {
    const html = lib({ projects: [proj(1, { slug: '<img src=x onerror=alert(1)>', owner: '<b>x</b>' })] })
    expect(html).not.toContain('<img')
    expect(html).not.toContain('<b>x</b>')
    expect(html).toContain('&lt;img')
  })
  it('never uses inline style attributes (CSP style-src self)', () => {
    expect(lib()).not.toContain(' style=')
  })
})

describe('N-3: while a workspace is opening, every open button is disabled', () => {
  it('the other card cannot be opened during the wait', () => {
    const html = renderToStaticMarkup(
      <SpacesScreen workspaces={[agency, office]} missing={null} remember busy="agencia" error={null} onOpen={noop} onRemember={noop} onRetry={noop} />
    )
    expect(html.match(/<button[^>]*disabled[^>]*>Abrir/g)).toHaveLength(2)
  })
})
