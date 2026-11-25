import { useEffect, useRef, useState } from 'react'
import type { ProjectItem, WorkspaceItem } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { fmtDuration } from '../lib/wizard'
import { NO_FILTERS, STATUS_OPTIONS, filterProjects, groupByOwner, hasActiveFilters, nextAction, shortDate, statusInfo, type LibraryFilters } from '../lib/library'

type Err = { code: string; message: string } | null

const hue = (s: string): number => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % 6
const plural = (n: number): string => (n === 1 ? '1 video' : `${n} videos`)

export function LibraryView(p: {
  workspace: Pick<WorkspaceItem, 'label' | 'kind'> & { recovered?: number }
  projects: ProjectItem[] | null
  error: Err
  filters: LibraryFilters
  onFilters: (f: LibraryFilters) => void
  onRetry: () => void
  now?: number
  searchRef?: React.Ref<HTMLInputElement>
}) {
  const ownerWord = p.workspace.kind === 'office' ? 'Marca' : 'Cliente'
  const all = p.projects ?? []
  const shown = filterProjects(all, p.filters, p.now ?? Date.now())
  const owners = [...new Set(all.map((x) => x.owner))].sort((a, b) => a.localeCompare(b))
  const active = hasActiveFilters(p.filters)
  const set = (patch: Partial<LibraryFilters>) => p.onFilters({ ...p.filters, ...patch })
  const empty = p.projects !== null && all.length === 0

  return (
    <div className="pad" data-testid="screen-library">
      <div className="head">
        <div>
          <h1 id="t-library" tabIndex={-1} data-testid="screen-title">
            Biblioteca
          </h1>
          <p data-testid="library-count">{p.projects ? `${plural(all.length)} en ${p.workspace.label}` : p.workspace.label}</p>
        </div>
        <span className="sp" />
        <a className="btn pri" href="#/nuevo" data-testid="new-video">
          + Nuevo video
        </a>
      </div>

      {p.workspace.recovered ? (
        <Notice tone="warn" title={`Se recuperaron ${p.workspace.recovered} video(s) que quedaron a medias`} testId="library-recovered">
          El programa se cerró mientras trabajaba. Volvió el último borrador y tus ediciones siguen guardadas; ábrelos para revisarlos.
        </Notice>
      ) : null}
      {p.error ? (
        <Notice
          tone="bad"
          alert
          title="No se pudo leer la biblioteca"
          testId="library-error"
          actions={
            <button type="button" className="btn sm" onClick={p.onRetry} data-testid="library-retry">
              Reintentar
            </button>
          }
        >
          {p.error.message}
        </Notice>
      ) : null}

      {p.projects === null && !p.error ? (
        <div className="loading" role="status" data-testid="library-loading">
          <span className="spin" aria-hidden="true" />
          Cargando videos…
        </div>
      ) : null}

      {p.projects !== null && !empty ? (
        <div className="filters" role="search">
          <input type="search" className="search" ref={p.searchRef} value={p.filters.q} onChange={(e) => set({ q: e.target.value })} placeholder="Buscar por nombre…" aria-label="Buscar video por nombre" data-testid="filter-q" />
          <select aria-label={ownerWord} value={p.filters.owner} onChange={(e) => set({ owner: e.target.value })} data-testid="filter-owner">
            <option value="">{ownerWord === 'Marca' ? 'Todas las marcas' : 'Todos los clientes'}</option>
            {owners.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
          <select aria-label="Estado" value={p.filters.status} onChange={(e) => set({ status: e.target.value })} data-testid="filter-status">
            <option value="">Cualquier estado</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
          <select aria-label="Fecha" value={String(p.filters.days)} onChange={(e) => set({ days: Number(e.target.value) })} data-testid="filter-days">
            <option value="0">Cualquier fecha</option>
            <option value="7">Últimos 7 días</option>
            <option value="30">Últimos 30 días</option>
          </select>
          {active ? (
            <button type="button" className="btn ghost sm" onClick={() => p.onFilters(NO_FILTERS)} data-testid="filter-clear">
              Quitar filtros
            </button>
          ) : null}
        </div>
      ) : null}

      {empty ? (
        <div className="empty" data-testid="library-empty">
          <h2>Aquí aparecerán tus videos</h2>
          <p>Todavía no hay ningún video en este espacio. Empieza con un clip y el programa hace el primer borrador solo.</p>
          <ol>
            <li>
              <b>1.</b> Suelta un clip
            </li>
            <li>
              <b>2.</b> El programa edita
            </li>
            <li>
              <b>3.</b> Tú revisas
            </li>
            <li>
              <b>4.</b> Exportas
            </li>
          </ol>
          <a className="btn pri lg" href="#/nuevo" data-testid="first-video">
            Crear mi primer video
          </a>
          <p className="faint">Tus clips originales se copian y nunca se modifican.</p>
        </div>
      ) : null}

      {p.projects !== null && !empty && shown.length === 0 ? (
        <div className="empty" data-testid="library-none">
          <h2>No hay videos con esos filtros</h2>
          <p>Prueba con otro nombre o quita los filtros.</p>
          <button type="button" className="btn" onClick={() => p.onFilters(NO_FILTERS)}>
            Quitar filtros
          </button>
        </div>
      ) : null}

      <div aria-live="polite">
        {groupByOwner(shown).map((g, gi) => (
          <section key={g.owner} aria-labelledby={`g-${g.owner}`} data-testid={`group-${g.owner}`}>
            <div className="grp">
              <h2 id={`g-${g.owner}`}>{g.owner}</h2>
              <span className="muted">{plural(g.items.length)}</span>
            </div>
            <div className="grid">
              {g.items.map((v) => {
                const st = statusInfo(v.status)
                return (
                  <a key={v.project_id} className="vid" href={`#/proyecto/${v.project_id}`} data-testid="project-card" data-status={v.status} aria-label={`${v.slug}, ${st.label}. ${nextAction(v.status)}`}>
                    <span className={`thumb g${hue(v.project_id)}`} aria-hidden="true">
                      {v.poster_url ? <img src={v.poster_url} alt="" loading="lazy" data-testid="poster" /> : null}
                      {typeof v.duration === 'number' ? <span className="dur mono">{fmtDuration(v.duration)}</span> : null}
                    </span>
                    <span className="nm">{v.slug}</span>
                    <span className="mt">
                      {v.format} · {shortDate(v.created)}
                    </span>
                    <span className={`chip ${st.tone === 'neutral' ? '' : st.tone}`}>{st.label}</span>
                    <span className="nx" aria-hidden="true">
                      {nextAction(v.status)} →
                    </span>
                  </a>
                )
              })}
              {gi === 0 && !active ? (
                <a className="vid add" href="#/nuevo" data-testid="add-tile">
                  <span>
                    <span className="plus" aria-hidden="true">
                      +
                    </span>
                    <span>Nuevo video</span>
                  </span>
                </a>
              ) : null}
            </div>
          </section>
        ))}
      </div>
    </div>
  )
}

/** Container: owns the filters and the "/" shortcut; the data comes from the app (already tagged with its workspace). */
export function LibraryScreen(p: { workspace: WorkspaceItem & { recovered?: number }; projects: ProjectItem[] | null; error: Err; onRetry: () => void }) {
  const [filters, setFilters] = useState<LibraryFilters>(NO_FILTERS)
  const search = useRef<HTMLInputElement>(null)
  useEffect(() => setFilters(NO_FILTERS), [p.workspace.workspace_id])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return
      if (t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
      if (search.current) {
        e.preventDefault()
        search.current.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  return <LibraryView workspace={p.workspace} projects={p.projects} error={p.error} filters={filters} onFilters={setFilters} onRetry={p.onRetry} searchRef={search} />
}
