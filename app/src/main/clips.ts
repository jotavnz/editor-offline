// Clip intake, main-process side. A clip reaches the engine only after (1) the person chose it through a native dialog or a real drop
// (the preload reads the path), (2) this module repeats the format check, and (3) the engine's allow-list accepted it (clip.check:
// S-1 rules, ffprobe container check). The renderer then holds an opaque clip_id; the path stays here. No Electron imports (unit tested).
import { randomBytes } from 'node:crypto'
import path from 'node:path'
import type { ClipView } from '../shared/ipc'

export const MAX_STAGED_CLIPS = 20

/** Second barrier (the engine is the authority): a local drive path, no NT/UNC/device prefixes, no NUL, no doubled separators. */
export function looksLikeLocalPath(p: unknown): p is string {
  if (typeof p !== 'string' || p.length === 0 || p.length > 1024 || p.includes('\0')) return false
  if (!/^[A-Za-z]:[\\/]/.test(p)) return false
  if (/[\\/]{2}/.test(p.slice(3))) return false
  if (p.slice(2).includes(':')) return false
  return true
}

/** File name only (what the person sees), never the folder. */
export const baseName = (p: string): string => path.win32.basename(String(p)).slice(0, 200) || 'archivo'

interface Staged {
  path: string
  view: ClipView
}

export class ClipStage {
  private byId = new Map<string, Staged>()

  /** Returns the existing view when the same file is staged again. */
  stage(file: string, info: Omit<ClipView, 'clip_id'>): ClipView {
    const key = file.toLowerCase()
    for (const s of this.byId.values()) if (s.path.toLowerCase() === key) return s.view
    if (this.byId.size >= MAX_STAGED_CLIPS) {
      const oldest = this.byId.keys().next().value as string
      this.byId.delete(oldest)
    }
    const view: ClipView = { clip_id: randomBytes(12).toString('hex'), ...info }
    this.byId.set(view.clip_id, { path: file, view })
    return view
  }

  resolve(id: string): string | null {
    return this.byId.get(id)?.path ?? null
  }

  forget(id: string): boolean {
    return this.byId.delete(id)
  }

  clear(): void {
    this.byId.clear()
  }

  get size(): number {
    return this.byId.size
  }
}
