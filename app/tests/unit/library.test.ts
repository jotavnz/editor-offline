import { describe, expect, it } from 'vitest'
import { filterProjects, groupByOwner, hasActiveFilters, nextAction, shortDate, statusInfo, type LibraryFilters } from '../../src/renderer/lib/library'
import { accentFor, resolveBoot } from '../../src/renderer/lib/workspace'
import type { ProjectItem } from '../../src/shared/ipc'

const NOW = Date.parse('2026-11-24T12:00:00Z')
const p = (n: number, over: Partial<ProjectItem> = {}): ProjectItem => ({
  project_id: `00000000-0000-4000-8000-00000000000${n}`,
  owner: 'marca-a',
  slug: `video-${n}`,
  format: 'hablado',
  status: 'draft',
  created: '2026-11-23T10:00:00',
  style: 'base-barketing',
  ...over
})
const none: LibraryFilters = { q: '', owner: '', status: '', days: 0 }

describe('library filtering', () => {
  const items = [
    p(1, { slug: 'resena-frasco', owner: 'marca-a', status: 'draft' }),
    p(2, { slug: 'clones-vs', owner: 'marca-b', status: 'exported', created: '2026-10-01T10:00:00' }),
    p(3, { slug: 'Torneo-Final', owner: 'marca-a', status: 'new' })
  ]
  it('returns everything without filters', () => {
    expect(filterProjects(items, none, NOW)).toHaveLength(3)
    expect(hasActiveFilters(none)).toBe(false)
  })
  it('searches by name ignoring case and accents', () => {
    expect(filterProjects(items, { ...none, q: 'torneo' }, NOW).map((x) => x.slug)).toEqual(['Torneo-Final'])
    expect(filterProjects([p(4, { slug: 'reseña-uno' })], { ...none, q: 'resena' }, NOW)).toHaveLength(1)
    expect(hasActiveFilters({ ...none, q: 'x' })).toBe(true)
  })
  it('filters by owner, status and recent days', () => {
    expect(filterProjects(items, { ...none, owner: 'marca-b' }, NOW).map((x) => x.slug)).toEqual(['clones-vs'])
    expect(filterProjects(items, { ...none, status: 'new' }, NOW)).toHaveLength(1)
    expect(filterProjects(items, { ...none, days: 7 }, NOW).map((x) => x.slug)).toEqual(['resena-frasco', 'Torneo-Final'])
  })
  it('combines filters with AND and never mutates the input', () => {
    const copy = [...items]
    expect(filterProjects(items, { ...none, owner: 'marca-a', status: 'draft' }, NOW)).toHaveLength(1)
    expect(items).toEqual(copy)
  })
  it('tolerates unparsable dates (kept without a date filter, hidden with one)', () => {
    const odd = [p(5, { created: 'ayer' })]
    expect(filterProjects(odd, none, NOW)).toHaveLength(1)
    expect(filterProjects(odd, { ...none, days: 7 }, NOW)).toHaveLength(0)
  })
})

describe('grouping and status', () => {
  it('groups by owner sorted, newest first inside each group', () => {
    const g = groupByOwner([p(1, { owner: 'zeta', created: '2026-11-01' }), p(2, { owner: 'alfa', created: '2026-11-02' }), p(3, { owner: 'zeta', created: '2026-11-05' })])
    expect(g.map((x) => x.owner)).toEqual(['alfa', 'zeta'])
    expect(g[1]!.items.map((x) => x.slug)).toEqual(['video-3', 'video-1'])
  })
  it('names the next step per status, like the mockup', () => {
    expect(["new", "processing", "draft", "reviewed", "exported", "otro"].map(nextAction)).toEqual(['Editar', 'Ver progreso', 'Revisar', 'Exportar', 'Abrir', 'Abrir'])
  })
  it('maps engine statuses to Spanish labels with a tone, and keeps unknown ones as text', () => {
    expect(statusInfo('new')).toEqual({ label: 'Sin editar', tone: 'neutral' })
    expect(statusInfo('processing').label).toBe('Procesando')
    expect(statusInfo('draft').label).toBe('Borrador')
    expect(statusInfo('reviewed').label).toBe('Revisado')
    expect(statusInfo('exported')).toEqual({ label: 'Exportado', tone: 'ok' })
    expect(statusInfo('rarisimo')).toEqual({ label: 'rarisimo', tone: 'neutral' })
  })
})

describe('workspace helpers', () => {
  it('maps the kind to the accent', () => {
    expect(accentFor('agency')).toBe('agency')
    expect(accentFor('office')).toBe('fcb')
    expect(accentFor(null)).toBe('agency')
  })
  const list = [
    { workspace_id: 'agencia', kind: 'agency' as const, label: 'Barketing Media' },
    { workspace_id: 'fcb', kind: 'office' as const, label: 'Oficina FCB' }
  ]
  it('auto-opens only the remembered workspace that still exists', () => {
    expect(resolveBoot(list, { remember: true, last_workspace: list[1]! })).toEqual({ open: 'fcb', missing: null })
    expect(resolveBoot(list, { remember: false, last_workspace: list[1]! })).toEqual({ open: null, missing: null })
    // task 3.W1: a registered workspace whose disk is offline is not opened; its own card shows the not-found state
    const offline = list.map((w, i) => (i === 1 ? { ...w, available: false } : w))
    expect(resolveBoot(offline, { remember: true, last_workspace: list[1]! })).toEqual({ open: null, missing: null })
    expect(resolveBoot(list, { remember: true, last_workspace: null })).toEqual({ open: null, missing: null })
  })
  it('reports a remembered workspace that is no longer listed (folder missing) and does not open it', () => {
    const gone = { workspace_id: 'viejo', kind: 'office' as const, label: 'Oficina vieja' }
    expect(resolveBoot(list, { remember: true, last_workspace: gone })).toEqual({ open: null, missing: gone })
  })
})

describe('shortDate', () => {
  it('a date-only value is a calendar day in any time zone (no day-before shift)', () => {
    expect(shortDate('2026-11-25')).toMatch(/^25 nov/)
    expect(shortDate('2026-01-01')).toMatch(/^1 ene/)
    expect(shortDate('no es fecha')).toBe('no es fecha')
  })
})
