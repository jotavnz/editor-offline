import type { UiSettings, WorkspaceItem } from '../../shared/ipc'

export type Accent = 'agency' | 'fcb'
/** Agency = turquoise, FCB office = amber (body[data-ws]). */
export const accentFor = (kind: 'agency' | 'office' | null): Accent => (kind === 'office' ? 'fcb' : 'agency')

export interface Boot {
  open: string | null
  missing: UiSettings['last_workspace']
}

/** At startup: open the remembered workspace only if the engine still lists it; if it vanished (folder gone), say so. */
export function resolveBoot(list: readonly WorkspaceItem[], ui: UiSettings): Boot {
  const last = ui.last_workspace
  if (!ui.remember || !last) return { open: null, missing: null }
  const hit = list.find((w) => w.workspace_id === last.workspace_id)
  if (hit && hit.available !== false) return { open: last.workspace_id, missing: null }
  return { open: null, missing: hit ? null : last } // a registered but offline workspace shows its own not-found card
}
