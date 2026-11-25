import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { Controller, handleRendererCall } from '../../src/main/controller'
import { EngineError, type EngineClient, type EngineEvent } from '../../src/main/engine'
import { buildEngineSpec } from '../../src/main/engine-config'
import { MediaRegistry } from '../../src/main/media'
import type { BmEvent, UiSettings } from '../../src/shared/ipc'

const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'
let base: string
let root: string

class FakeEngine {
  calls: Array<{ method: string; params: Record<string, unknown> }> = []
  answers = new Map<string, unknown>()
  private ev: Array<(e: EngineEvent) => void> = []
  private crash: Array<() => void> = []
  private ready: Array<() => void> = []
  private st: Array<(s: never) => void> = []
  onStatus(cb: (s: never) => void) { this.st.push(cb) }
  onEvent(cb: (e: EngineEvent) => void) { this.ev.push(cb) }
  onCrash(cb: () => void) { this.crash.push(cb) }
  onReady(cb: () => void) { this.ready.push(cb) }
  status() { return { state: 'ready', protocol: 'bmedit.ipc/1', engine: 'fake', dev: true, restarts: 0 } }
  async request(method: string, params: Record<string, unknown> = {}) {
    this.calls.push({ method, params })
    const a = this.answers.get(method)
    if (a instanceof Error) throw a
    return a
  }
  fire(name: EngineEvent['name'], data: Record<string, unknown>) { this.ev.forEach((c) => c({ name, data })) }
  die() { this.crash.forEach((c) => c()) }
  becomeReady() { this.ready.forEach((c) => c()) }
}

function setup() {
  const engine = new FakeEngine()
  const media = new MediaRegistry()
  const events: BmEvent[] = []
  const ui = { value: { remember: true, last_workspace: null } as UiSettings, get() { return this.value }, set(p: Partial<UiSettings>) { this.value = { ...this.value, ...p } } }
  const c = new Controller({ engine: engine as unknown as EngineClient, media, ui, emit: (e) => events.push(e) })
  return { engine, media, events, c, ui }
}

beforeAll(() => {
  base = mkdtempSync(path.join(tmpdir(), 'bmedit-ctl-'))
  root = path.join(base, 'espacio')
  mkdirSync(path.join(root, 'clientes', 'a', 'work'), { recursive: true })
  writeFileSync(path.join(root, 'clientes', 'a', 'work', 'draft.mp4'), 'video')
  writeFileSync(path.join(base, 'afuera.mp4'), 'video')
})
afterAll(() => rmSync(base, { recursive: true, force: true }))

describe('ui settings (main only, never the engine)', () => {
  const ws = { workspace_id: 'agencia-test', kind: 'agency', label: 'Agencia' }
  it('ui.get / ui.set read and patch the local settings without touching the engine', async () => {
    const { engine, c } = setup()
    expect(await handleRendererCall(c, 'ui.get', {})).toEqual({ ok: true, value: { remember: true, last_workspace: null } })
    expect(await handleRendererCall(c, 'ui.set', { last_workspace: ws })).toEqual({ ok: true, value: { remember: true, last_workspace: ws } })
    expect(await handleRendererCall(c, 'ui.set', { remember: false })).toMatchObject({ ok: true, value: { remember: false, last_workspace: ws } })
    expect(engine.calls).toEqual([])
  })
  it('rejects bad shapes (path-like ids, unknown keys)', async () => {
    const { c } = setup()
    expect(await handleRendererCall(c, 'ui.set', { last_workspace: { ...ws, workspace_id: '../x' } })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
    expect(await handleRendererCall(c, 'ui.set', { remember: true, path: 'x' })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
  })
})

describe('handleRendererCall', () => {
  it('rejects unknown methods and invalid params without touching the engine', async () => {
    const { engine, c } = setup()
    expect(await handleRendererCall(c, 'fs.readFile', {})).toMatchObject({ ok: false, error: { code: 'E_UNKNOWN_METHOD' } })
    expect(await handleRendererCall(c, 'constructor', {})).toMatchObject({ ok: false, error: { code: 'E_UNKNOWN_METHOD' } })
    expect(await handleRendererCall(c, '__proto__', {})).toMatchObject({ ok: false, error: { code: 'E_UNKNOWN_METHOD' } })
    expect(await handleRendererCall(c, 'project.export', { project_id: UUID, approve: false })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
    expect(await handleRendererCall(c, 'job.startAuto', { source: 'C:\\x.mp4' })).toMatchObject({ ok: false })
    expect(engine.calls).toEqual([])
  })

  it('turns engine errors into a Result and hides internal failures', async () => {
    const { engine, c } = setup()
    engine.answers.set('styles.list', new EngineError('E_NO_WORKSPACE', 'abra un espacio'))
    expect(await handleRendererCall(c, 'styles.list', {})).toEqual({ ok: false, error: { code: 'E_NO_WORKSPACE', message: 'abra un espacio' } })
    engine.answers.set('settings.get', new TypeError('C:\\Users\\Job\\secret.txt boom'))
    const r = await handleRendererCall(c, 'settings.get', {})
    expect(r).toEqual({ ok: false, error: { code: 'E_INTERNAL', message: 'error interno de la aplicacion' } })
  })
})

describe('Controller', () => {
  it('workspace.open keeps the root in main (media confinement) and never returns it', async () => {
    const { engine, media, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'Agencia', root, owners: ['a'] })
    const r = await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    expect(r).toEqual({ ok: true, value: { workspace_id: 'agencia-test', kind: 'agency', label: 'Agencia', owners: ['a'] } })
    expect(JSON.stringify(r)).not.toContain(base)
    expect(media.activeRoot).toBe(path.resolve(root))
  })

  it('project.get returns media ids for videos inside the workspace and no absolute path at all', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'A', root, owners: ['a'] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    const draft = path.join(root, 'clientes', 'a', 'work', 'draft.mp4')
    engine.answers.set('project.get', {
      project_id: UUID, owner: 'a', slug: 'x', format: 'hablado', status: 'draft', style: { pack: 'b', version: '1' }, created: '2026-11-24',
      keep: [1, 2], cuts: [1], proposals: [], checks: [], warnings: [], timings: {},
      files: {
        draft: { rel: 'clientes/a/work/draft.mp4', abs: draft },
        report: { rel: 'clientes/a/informe.html', abs: path.join(root, 'clientes', 'a', 'informe.html') },
        final: { rel: '../afuera.mp4', abs: path.join(base, 'afuera.mp4') } // a hostile/buggy engine pointing outside the workspace
      }
    })
    const r = await handleRendererCall(c, 'project.get', { project_id: UUID })
    expect(r.ok).toBe(true)
    const v = (r as { ok: true; value: Record<string, any> }).value
    expect(v['draft'].media_url).toMatch(/^bmedit-media:\/\/[a-z0-9]{24}$/)
    expect(v['final']).toBeNull() // outside the root: never exposed
    expect(v['report']).toEqual({ rel: 'clientes/a/informe.html' })
    expect(v['keep_count']).toBe(2)
    expect(JSON.stringify(v)).not.toContain(base.replace(/\\/g, '\\\\'))
    expect(JSON.stringify(v)).not.toContain(base)
  })

  it('job.startAuto always asks the engine for the test clip, with approve-free params', async () => {
    const { engine, c } = setup()
    engine.answers.set('job.start', { job_id: 'j1', state: 'running' })
    await handleRendererCall(c, 'job.startAuto', { source: 'test_clip', owner: 'a', name: 'p', style: 's', format: 'hablado' })
    expect(engine.calls[0]).toEqual({ method: 'job.start', params: { kind: 'auto', source: { kind: 'test_clip' }, owner: 'a', name: 'p', style: 's', format: 'hablado' } })
  })

  it('project.export sends approve:true only through the explicit export call', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'A', root, owners: [] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    engine.answers.set('project.export', {
      final: { rel: 'clientes/a/work/draft.mp4', abs: path.join(root, 'clientes', 'a', 'work', 'draft.mp4') },
      package: { rel: 'clientes/a/final/x-paquete', abs: path.join(root, 'clientes', 'a', 'final', 'x-paquete') }
    })
    const r = await handleRendererCall(c, 'project.export', { project_id: UUID, approve: true })
    expect(engine.calls.at(-1)).toEqual({ method: 'project.export', params: { project_id: UUID, approve: true } })
    expect(r).toMatchObject({ ok: true, value: { package: { rel: 'clientes/a/final/x-paquete' } } })
    expect(JSON.stringify(r)).not.toContain(base)
  })

  it('forwards validated events, and tells the renderer when a running job dies with the engine', () => {
    const { engine, events } = setup()
    engine.fire('progress', { job: 'j1', step: 'transcribe', label: 'Transcribiendo', pct: 8, elapsed_s: 1, device: 'cpu' })
    engine.fire('progress', { job: 'j2', step: 'import', label: 'Importando', pct: 2, elapsed_s: 0 })
    engine.fire('job.done', { job: 'j2', result: { project_id: UUID } })
    engine.die()
    expect(events.map((e) => e.type)).toEqual(['progress', 'progress', 'job.done', 'job.error'])
    expect(events.at(-1)).toMatchObject({ type: 'job.error', job: 'j1', error: { code: 'E_ENGINE_DOWN' } })
    engine.die() // nothing left running: no more errors
    expect(events).toHaveLength(4)
  })

  it('reopens the workspace after the engine restarts', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'A', root, owners: [] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    engine.becomeReady()
    await new Promise((r) => setTimeout(r, 10))
    expect(engine.calls.filter((x) => x.method === 'workspace.open')).toHaveLength(2)
  })
})

describe('buildEngineSpec', () => {
  it('builds absolute pinned paths, -I, no shell string, minimal env, --dev only unpackaged', () => {
    const lad = path.join(base, 'lad')
    mkdirSync(path.join(lad, 'bmedit', 'venv', 'Scripts'), { recursive: true })
    mkdirSync(path.join(lad, 'bmedit', 'bin'), { recursive: true })
    writeFileSync(path.join(lad, 'bmedit', 'venv', 'Scripts', 'python.exe'), '')
    writeFileSync(path.join(lad, 'bmedit', 'bin', 'ffmpeg.exe'), '')
    mkdirSync(path.join(base, 'repo', 'app'), { recursive: true })
    mkdirSync(path.join(base, 'repo', 'motor'), { recursive: true })
    writeFileSync(path.join(base, 'repo', 'motor', 'bmedit_cli.py'), '')
    const env = { LOCALAPPDATA: lad, PATH: 'C:\\evil', NODE_OPTIONS: '--x', BMEDIT_IPC_FAKE_ASR: '1', SYSTEMROOT: 'C:\\Windows' }
    const dev = buildEngineSpec({ localAppData: lad, appPath: path.join(base, 'repo', 'app'), packaged: false, env })
    expect(path.isAbsolute(dev.command)).toBe(true)
    expect(dev.args[0]).toBe('-I')
    expect(dev.args).toContain('serve')
    expect(dev.args).toContain('--dev')
    expect(dev.args.slice(dev.args.indexOf('--ffmpeg'), dev.args.indexOf('--ffmpeg') + 2)[1]).toBe(path.join(lad, 'bmedit', 'bin', 'ffmpeg.exe'))
    expect(dev.env['BMEDIT_IPC_FAKE_ASR']).toBe('1')
    expect(dev.env['PATH']).toBeUndefined()
    expect(dev.env['NODE_OPTIONS']).toBeUndefined()
    const prod = buildEngineSpec({ localAppData: lad, appPath: path.join(base, 'repo', 'app'), packaged: true, env })
    expect(prod.args).not.toContain('--dev')
    expect(prod.env['BMEDIT_IPC_FAKE_ASR']).toBeUndefined() // the test backend can never be switched on in a packaged app
  })

  it('fails loudly when a piece is missing or LOCALAPPDATA is not absolute', () => {
    expect(() => buildEngineSpec({ localAppData: undefined, appPath: base, packaged: false, env: {} })).toThrow()
    expect(() => buildEngineSpec({ localAppData: 'relative', appPath: base, packaged: false, env: {} })).toThrow()
    expect(() => buildEngineSpec({ localAppData: path.join(base, 'nada'), appPath: base, packaged: false, env: {} })).toThrow(/falta/)
  })
})
