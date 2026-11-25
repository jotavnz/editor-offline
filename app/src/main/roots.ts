// Task 3.W1: a workspace folder chosen in the native dialog stays HERE (main process); the page holds an opaque root_id until it
// asks to register it. Few entries, short-lived, single use. No Electron imports (unit tested).
import { randomBytes } from 'node:crypto'

type Kind = 'agency' | 'office'

export const MAX_STAGED_ROOTS = 5
export const ROOT_TTL_MS = 10 * 60_000

export class RootStage {
  private byId = new Map<string, { path: string; kind: Kind; at: number }>()

  constructor(private readonly now: () => number = Date.now) {}

  /** W1-06: the type the engine checked travels with the folder; add() must ask for the same type. */
  stage(folder: string, kind: Kind = 'agency'): string {
    this.prune()
    while (this.byId.size >= MAX_STAGED_ROOTS) this.byId.delete(this.byId.keys().next().value as string)
    const id = randomBytes(12).toString('hex')
    this.byId.set(id, { path: folder, kind, at: this.now() })
    return id
  }

  resolve(id: string, kind?: Kind): string | null {
    this.prune()
    const hit = this.byId.get(id)
    if (!hit || (kind !== undefined && hit.kind !== kind)) return null
    return hit.path
  }

  forget(id: string): void {
    this.byId.delete(id)
  }

  clear(): void {
    this.byId.clear()
  }

  private prune(): void {
    const t = this.now()
    for (const [id, v] of this.byId) if (t - v.at > ROOT_TTL_MS) this.byId.delete(id)
  }
}
