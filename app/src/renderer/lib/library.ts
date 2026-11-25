// Pure library logic: filtering, grouping, status labels. Everything comes from the engine's project.list; nothing is invented.
import type { ProjectItem } from '../../shared/ipc'

export interface LibraryFilters {
  q: string
  owner: string
  status: string
  days: number // 0 = any date
}
export const NO_FILTERS: LibraryFilters = { q: '', owner: '', status: '', days: 0 }

export type Tone = 'neutral' | 'ok' | 'warn' | 'acc'
const STATUS: Record<string, { label: string; tone: Tone }> = {
  new: { label: 'Sin editar', tone: 'neutral' },
  processing: { label: 'Procesando', tone: 'acc' },
  draft: { label: 'Borrador', tone: 'warn' },
  reviewed: { label: 'Revisado', tone: 'acc' },
  exported: { label: 'Exportado', tone: 'ok' }
}
/** The next step for a video, as in the mockup ("Revisar →"). */
const NEXT: Record<string, string> = { new: 'Editar', processing: 'Ver progreso', draft: 'Revisar', reviewed: 'Exportar', exported: 'Abrir' }
export const nextAction = (status: string): string => (Object.prototype.hasOwnProperty.call(NEXT, status) ? NEXT[status]! : 'Abrir')

export const STATUS_OPTIONS = Object.entries(STATUS).map(([value, v]) => ({ value, label: v.label }))

export function statusInfo(status: string): { label: string; tone: Tone } {
  return Object.prototype.hasOwnProperty.call(STATUS, status) ? STATUS[status]! : { label: status, tone: 'neutral' }
}

const fold = (s: string): string => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
const DAY = 86_400_000

export const hasActiveFilters = (f: LibraryFilters): boolean => f.q.trim() !== '' || f.owner !== '' || f.status !== '' || f.days > 0

export function filterProjects(items: readonly ProjectItem[], f: LibraryFilters, now: number): ProjectItem[] {
  const q = fold(f.q.trim())
  return items.filter((p) => {
    if (q && !fold(p.slug).includes(q)) return false
    if (f.owner && p.owner !== f.owner) return false
    if (f.status && p.status !== f.status) return false
    if (f.days > 0) {
      const t = Date.parse(p.created)
      if (!Number.isFinite(t) || now - t > f.days * DAY) return false
    }
    return true
  })
}

const time = (p: ProjectItem): number => {
  const t = Date.parse(p.created)
  return Number.isFinite(t) ? t : 0
}

export function groupByOwner(items: readonly ProjectItem[]): Array<{ owner: string; items: ProjectItem[] }> {
  const map = new Map<string, ProjectItem[]>()
  for (const p of items) map.set(p.owner, [...(map.get(p.owner) ?? []), p])
  return [...map.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([owner, list]) => ({ owner, items: [...list].sort((a, b) => time(b) - time(a)) }))
}

/** "23 nov" style date for cards; falls back to the raw text when it cannot be parsed. */
export function shortDate(created: string): string {
  // A date-only value ("2026-11-25") is a calendar day, not a UTC instant: parsing it as UTC showed the day before west of Greenwich.
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(created)
  const t = day ? new Date(Number(day[1]), Number(day[2]) - 1, Number(day[3])).getTime() : Date.parse(created)
  if (!Number.isFinite(t)) return created
  return new Date(t).toLocaleDateString('es', { day: 'numeric', month: 'short' }).replace('.', '')
}
