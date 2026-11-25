// Local UI settings of the app (not engine state): "remember the last workspace". No Electron imports: unit tested.
// The file lives in the app's own userData folder; it holds ids and labels only, never paths. A corrupt or hostile
// file is ignored (defaults), and a write failure never breaks the app (the value stays in memory for this run).
import { mkdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { SLUG } from '../shared/validate'
import type { UiSettings } from '../shared/ipc'

const DEFAULTS: UiSettings = { remember: true, last_workspace: null }
export const MAX_UI_FILE_BYTES = 16_384 // N-1: a settings file bigger than this is not ours: ignored without reading it

function sanitize(x: unknown): UiSettings {
  const out: UiSettings = { ...DEFAULTS }
  if (typeof x !== 'object' || x === null) return out
  const o = x as Record<string, unknown>
  if (typeof o['remember'] === 'boolean') out.remember = o['remember']
  const w = o['last_workspace']
  if (typeof w === 'object' && w !== null) {
    const r = w as Record<string, unknown>
    const id = r['workspace_id']
    const kind = r['kind']
    const label = r['label']
    if (typeof id === 'string' && SLUG.test(id) && (kind === 'agency' || kind === 'office') && typeof label === 'string' && label.length <= 80) {
      out.last_workspace = { workspace_id: id, kind, label }
    }
  }
  return out
}

export class UiStore {
  private value: UiSettings

  constructor(private readonly file: string) {
    try {
      if (statSync(file).size > MAX_UI_FILE_BYTES) throw new Error('too big')
      this.value = sanitize(JSON.parse(readFileSync(file, 'utf8')))
    } catch {
      this.value = { ...DEFAULTS }
    }
  }

  get(): UiSettings {
    return { remember: this.value.remember, last_workspace: this.value.last_workspace ? { ...this.value.last_workspace } : null }
  }

  set(patch: Partial<UiSettings>): void {
    this.value = sanitize({ ...this.value, ...patch })
    try {
      mkdirSync(path.dirname(this.file), { recursive: true })
      const tmp = `${this.file}.tmp`
      writeFileSync(tmp, JSON.stringify(this.value), 'utf8')
      renameSync(tmp, this.file)
    } catch {
      /* settings are a convenience: keep going */
    }
  }
}
