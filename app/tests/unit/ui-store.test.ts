import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { MAX_UI_FILE_BYTES, UiStore } from '../../src/main/ui-store'

let dir: string
beforeAll(() => {
  dir = mkdtempSync(path.join(tmpdir(), 'bmedit-ui-'))
})
afterAll(() => rmSync(dir, { recursive: true, force: true }))

const ws = { workspace_id: 'agencia-test', kind: 'agency' as const, label: 'Agencia de prueba' }

describe('UiStore (local UI settings: last workspace + remember)', () => {
  it('starts with defaults when the file does not exist', () => {
    const s = new UiStore(path.join(dir, 'a.json'))
    expect(s.get()).toEqual({ remember: true, last_workspace: null })
  })

  it('persists a patch and survives a new instance', () => {
    const f = path.join(dir, 'b.json')
    new UiStore(f).set({ last_workspace: ws })
    expect(new UiStore(f).get()).toEqual({ remember: true, last_workspace: ws })
    new UiStore(f).set({ remember: false })
    expect(new UiStore(f).get()).toEqual({ remember: false, last_workspace: ws })
    expect(JSON.parse(readFileSync(f, 'utf8'))).toEqual({ remember: false, last_workspace: ws })
  })

  it('clears the last workspace with null', () => {
    const s = new UiStore(path.join(dir, 'c.json'))
    s.set({ last_workspace: ws })
    s.set({ last_workspace: null })
    expect(s.get().last_workspace).toBeNull()
  })

  it('ignores a corrupt or hostile file and never throws', () => {
    const f = path.join(dir, 'd.json')
    writeFileSync(f, '{not json')
    expect(new UiStore(f).get()).toEqual({ remember: true, last_workspace: null })
    writeFileSync(f, JSON.stringify({ remember: 'yes', last_workspace: { workspace_id: '../x', kind: 'agency', label: 'x' }, extra: 1 }))
    expect(new UiStore(f).get()).toEqual({ remember: true, last_workspace: null })
  })

  it('N-1: ignores a settings file bigger than 16 KB without reading it', () => {
    const f = path.join(dir, 'big.json')
    const valid = JSON.stringify({ remember: false, last_workspace: ws })
    writeFileSync(f, valid + ' '.repeat(MAX_UI_FILE_BYTES)) // valid JSON, but too big to be ours
    expect(new UiStore(f).get()).toEqual({ remember: true, last_workspace: null })
    writeFileSync(f, valid)
    expect(new UiStore(f).get()).toEqual({ remember: false, last_workspace: ws })
  })

  it('does not throw when the file cannot be written (kept in memory for this run)', () => {
    const s = new UiStore(path.join(dir, 'no', 'such', 'folder', 'x.json'))
    s.set({ remember: false })
    expect(s.get().remember).toBe(false)
  })
})
