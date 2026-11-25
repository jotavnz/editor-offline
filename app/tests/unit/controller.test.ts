import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { Controller, handleRendererCall, redactPaths, type ExportAsk } from '../../src/main/controller'
import { EngineError, type EngineClient, type EngineEvent } from '../../src/main/engine'
import { buildEngineSpec } from '../../src/main/engine-config'
import { MediaRegistry } from '../../src/main/media'
import type { BmEvent, UiSettings } from '../../src/shared/ipc'

const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'
const BSL = String.fromCharCode(92)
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

function setup(o: { picked?: string[]; approve?: boolean } = {}) {
  const engine = new FakeEngine()
  const asks: ExportAsk[] = []
  const media = new MediaRegistry()
  const events: BmEvent[] = []
  const ui = { value: { remember: true, last_workspace: null } as UiSettings, get() { return this.value }, set(p: Partial<UiSettings>) { this.value = { ...this.value, ...p } } }
  const c = new Controller({
    engine: engine as unknown as EngineClient,
    media,
    ui,
    emit: (e) => events.push(e),
    pickFiles: async () => o.picked ?? [],
    confirmExport: async (ask) => {
      asks.push(ask)
      return o.approve === true
    }
  })
  return { engine, media, events, c, ui, asks }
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
  it('ui.get / ui.set read and patch the local settings without touching the engine for them', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'Agencia', root, owners: [] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    const before = engine.calls.length
    expect(await handleRendererCall(c, 'ui.get', {})).toEqual({ ok: true, value: { remember: true, last_workspace: null } })
    expect(await handleRendererCall(c, 'ui.set', { last_workspace: ws })).toEqual({ ok: true, value: { remember: true, last_workspace: ws } })
    expect(await handleRendererCall(c, 'ui.set', { remember: false })).toMatchObject({ ok: true, value: { remember: false, last_workspace: null } }) // N-2: not remembering means not keeping the brand
    expect(engine.calls.length).toBe(before)
  })
  it('N-2: last_workspace is accepted only if null or the OPEN workspace, and kind/label come from the engine, not the page', async () => {
    const { engine, c, ui } = setup()
    // nothing open: a made-up workspace is ignored
    await handleRendererCall(c, 'ui.set', { last_workspace: ws })
    expect(ui.value.last_workspace).toBeNull()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'Etiqueta real', root, owners: [] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    await handleRendererCall(c, 'ui.set', { last_workspace: { workspace_id: 'otro-espacio', kind: 'office', label: 'Falso' } })
    expect(ui.value.last_workspace).toBeNull() // not the open one
    await handleRendererCall(c, 'ui.set', { last_workspace: { workspace_id: 'agencia-test', kind: 'office', label: 'Etiqueta falsa de la pagina' } })
    expect(ui.value.last_workspace).toEqual({ workspace_id: 'agencia-test', kind: 'agency', label: 'Etiqueta real' })
    await handleRendererCall(c, 'ui.set', { last_workspace: null })
    expect(ui.value.last_workspace).toBeNull()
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
    expect(await handleRendererCall(c, 'project.export', { project_id: UUID, approve: true })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } }) // S-3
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
      keep: [1, 2], cuts: [1], proposals: [], checks: [{ check: 'media', status: 'warn', detail: draft }], warnings: [draft], fallbacks: [draft], timings: {},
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
    expect(v['checks'][0].detail).toBe('draft.mp4')
    expect(v['warnings']).toEqual(['draft.mp4'])
    expect(v['fallbacks']).toEqual(['draft.mp4'])
    expect(JSON.stringify(v)).not.toContain(base.replace(/\\/g, '\\\\'))
    expect(JSON.stringify(v)).not.toContain(base)
  })

  it('job.startAuto always asks the engine for the test clip, with approve-free params', async () => {
    const { engine, c } = setup()
    engine.answers.set('job.start', { job_id: 'j1', state: 'running' })
    await handleRendererCall(c, 'job.startAuto', { source: 'test_clip', owner: 'a', name: 'p', style: 's', format: 'hablado' })
    expect(engine.calls[0]).toEqual({ method: 'job.start', params: { kind: 'auto', source: { kind: 'test_clip' }, owner: 'a', name: 'p', style: 's', format: 'hablado' } })
  })

  it('job.startAuto with the test clip never carries a path; an unknown clip_id is refused', async () => {
    const { engine, c } = setup()
    engine.answers.set('job.start', { job_id: 'j1', state: 'running' })
    expect(await handleRendererCall(c, 'job.startAuto', { clip_id: '0123456789abcdef01234567', owner: 'a', name: 'p', style: 's', format: 'h' })).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
    expect(await handleRendererCall(c, 'job.startAuto', { clip_id: '0123456789abcdef01234567', source: 'test_clip', owner: 'a', name: 'p', style: 's', format: 'h' })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
    expect(await handleRendererCall(c, 'job.startAuto', { owner: 'a', name: 'p', style: 's', format: 'h' })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
    expect(engine.calls).toEqual([])
  })
}) // end Controller (part 1)

describe('S-3: the export approval is a native confirmation of the main process', () => {
  const open = async (c: Controller, engine: FakeEngine) => {
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'A', root, owners: [] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    engine.answers.set('project.get', {
      project_id: UUID, owner: 'a', slug: 'mi-video', format: 'hablado', status: 'draft', style: { pack: 'b', version: '1' }, created: '2026-11-25',
      keep: [], cuts: [], proposals: [], checks: [], warnings: [], timings: {},
      files: { draft: { rel: 'clientes/a/videos/261125-mi-video/work/draft.mp4', abs: path.join(root, 'clientes', 'a', 'work', 'draft.mp4') }, report: null, final: null }
    })
    engine.answers.set('project.export', {
      final: { rel: 'clientes/a/work/draft.mp4', abs: path.join(root, 'clientes', 'a', 'work', 'draft.mp4') },
      package: { rel: 'clientes/a/videos/261125-mi-video/final/mi-video-paquete', abs: path.join(root, 'x') }
    })
    engine.calls.length = 0
  }
  const exported = (engine: FakeEngine) => engine.calls.filter((x) => x.method === 'project.export')

  it('declined (or dialog closed): the engine NEVER receives project.export', async () => {
    const { engine, c, asks } = setup({ approve: false })
    await open(c, engine)
    const r = await handleRendererCall(c, 'project.export', { project_id: UUID })
    expect(r).toMatchObject({ ok: false, error: { code: 'E_APPROVAL_REQUIRED' } })
    expect(asks).toHaveLength(1)
    expect(exported(engine)).toHaveLength(0)
  })

  it('no way for the page to approve: approve flags are refused by the schema, and the dialog is asked on every export', async () => {
    const { engine, c, asks } = setup({ approve: false })
    await open(c, engine)
    for (const approve of [true, false, 'yes', 1]) {
      expect(await handleRendererCall(c, 'project.export', { project_id: UUID, approve })).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
    }
    expect(asks).toHaveLength(0)
    expect(exported(engine)).toHaveLength(0)
  })

  it('confirmed: shows the real destination (slug, folder, final/) and only then sends approve:true', async () => {
    const { engine, c, asks } = setup({ approve: true })
    await open(c, engine)
    const r = await handleRendererCall(c, 'project.export', { project_id: UUID })
    expect(asks[0]).toMatchObject({ slug: 'mi-video', owner: 'a', replaces: false })
    expect(asks[0]!.destination).toBe(path.join(root, 'clientes', 'a', 'videos', '261125-mi-video', 'final', 'mi-video.mp4'))
    expect(exported(engine)).toEqual([{ method: 'project.export', params: { project_id: UUID, approve: true } }])
    expect(r).toMatchObject({ ok: true, value: { package: { rel: 'clientes/a/videos/261125-mi-video/final/mi-video-paquete' } } })
    expect(JSON.stringify(r)).not.toContain(base) // the absolute destination stays in the native dialog
  })

  it('a project that is not a draft or reviewed never reaches the dialog; two confirmations cannot overlap', async () => {
    const { engine, c, asks } = setup({ approve: true })
    await open(c, engine)
    engine.answers.set('project.get', { ...(engine.answers.get('project.get') as object), status: 'processing' })
    expect(await handleRendererCall(c, 'project.export', { project_id: UUID })).toMatchObject({ ok: false, error: { code: 'E_EXPORT' } })
    expect(asks).toHaveLength(0)
    expect(exported(engine)).toHaveLength(0)
  })

  it('keeps the workspace and the destination fixed until the export finishes', async () => {
    const { c, engine, asks } = setup({ approve: true })
    await open(c, engine)
    let finish!: (result: unknown) => void
    const result = engine.answers.get('project.export')
    engine.answers.set('project.export', new Promise(resolve => { finish = resolve }))
    const first = handleRendererCall(c, 'project.export', { project_id: UUID, profile: 'draft', resolution: '720', fps: 24 })
    await expect.poll(() => exported(engine).length).toBe(1)
    expect(await handleRendererCall(c, 'workspace.open', { workspace_id: 'otro' })).toMatchObject({ ok: false, error: { code: 'E_BUSY' } })
    expect(await handleRendererCall(c, 'project.export', { project_id: UUID })).toMatchObject({ ok: false, error: { code: 'E_BUSY' } })
    expect(asks).toHaveLength(1)
    expect(exported(engine)[0]?.params).toEqual({ project_id: UUID, approve: true, profile: 'draft', resolution: '720', fps: 24 })
    finish(result)
    expect((await first).ok).toBe(true)
  })

  it('a dialog that never answers true (e.g. closed with Esc, throws) does not export', async () => {
    const engine = new FakeEngine()
    const media = new MediaRegistry()
    const ui = { get: () => ({ remember: true, last_workspace: null }) as UiSettings, set: () => undefined }
    const c = new Controller({ engine: engine as unknown as EngineClient, media, ui, emit: () => undefined, pickFiles: async () => [], confirmExport: async () => { throw new Error('dialog failed') } })
    await open(c, engine)
    expect(await handleRendererCall(c, 'project.export', { project_id: UUID })).toMatchObject({ ok: false })
    expect(exported(engine)).toHaveLength(0)
  })
})

describe('clip intake (S-1 condition: the path comes from the native dialog or a real drop, validated by the engine allow-list)', () => {
  const info = { name: 'mi clip.mp4', size_bytes: 1234, duration: 8.2, w: 360, h: 640, fps: 30, has_audio: true }
  const clipPath = 'C:' + BSL + 'Videos' + BSL + 'mi clip.mp4'

  it('clips.pick: the dialog result is checked by the engine; the page gets an opaque id and no path', async () => {
    const { engine, c } = setup({ picked: [clipPath] })
    engine.answers.set('clip.check', info)
    const r = await handleRendererCall(c, 'clips.pick', {})
    expect(engine.calls).toEqual([{ method: 'clip.check', params: { path: clipPath } }])
    expect(r).toMatchObject({ ok: true, value: { canceled: false, rejected: [], clips: [{ name: 'mi clip.mp4', duration: 8.2, w: 360, h: 640, has_audio: true }] } })
    const clip = (r as { ok: true; value: { clips: Array<{ clip_id: string }> } }).value.clips[0]!
    expect(clip.clip_id).toMatch(/^[a-f0-9]{24}$/)
    expect(JSON.stringify(r)).not.toContain('Videos')
  })

  it('clips.pick cancelled: nothing staged, canceled=true', async () => {
    const { engine, c } = setup({ picked: [] })
    expect(await handleRendererCall(c, 'clips.pick', {})).toEqual({ ok: true, value: { clips: [], rejected: [], canceled: true } })
    expect(engine.calls).toEqual([])
  })

  it('clips.drop: hostile paths are refused in main BEFORE the engine; engine refusals come back without folders', async () => {
    const { engine, c } = setup()
    engine.answers.set('clip.check', new EngineError('E_MEDIA', 'El archivo no es un video: ' + clipPath))
    const hostile = [BSL + BSL + '?' + BSL + 'UNC' + BSL + 'h' + BSL + 's' + BSL + 'a.mp4', '//h/s/a.mp4', 'a.mp4', 'C:a.mp4', 'C:' + BSL + 'x' + BSL + BSL + 'a.mp4', 'C:' + BSL + 'a.mp4:s']
    const r = (await handleRendererCall(c, 'clips.drop', { paths: [...hostile, clipPath], unreadable: 1 })) as { ok: true; value: { clips: unknown[]; rejected: Array<{ name: string; error: { code: string; message: string } }> } }
    expect(engine.calls).toHaveLength(1) // only the well-formed path went to the engine
    expect(r.value.clips).toEqual([])
    expect(r.value.rejected).toHaveLength(hostile.length + 2)
    for (const x of r.value.rejected) expect(JSON.stringify(x)).not.toMatch(/[A-Za-z]:[\\/]/)
    expect(r.value.rejected.at(-2)).toMatchObject({ name: 'mi clip.mp4', error: { code: 'E_MEDIA' } })
    expect(r.value.rejected.at(-1)!.error.code).toBe('E_PATH') // a File without a disk path (unreadable)
  })

  it('startAuto with a staged clip sends the path only to the engine, forgets the id, and tracks the job', async () => {
    const { engine, c, events } = setup({ picked: [clipPath] })
    engine.answers.set('clip.check', info)
    engine.answers.set('job.start', { job_id: 'j7', state: 'queued' })
    const id = ((await handleRendererCall(c, 'clips.pick', {})) as { ok: true; value: { clips: Array<{ clip_id: string }> } }).value.clips[0]!.clip_id
    const r = await handleRendererCall(c, 'job.startAuto', { clip_id: id, owner: 'a', name: 'p', style: 's', format: 'h', mode: 'auto' })
    expect(r).toEqual({ ok: true, value: { job_id: 'j7', state: 'queued' } })
    expect(engine.calls.at(-1)).toEqual({ method: 'job.start', params: { kind: 'auto', owner: 'a', name: 'p', style: 's', format: 'h', mode: 'auto', source: { kind: 'file', path: clipPath } } })
    // the id is single use
    expect(await handleRendererCall(c, 'job.startAuto', { clip_id: id, owner: 'a', name: 'p2', style: 's', format: 'h' })).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
    // S-10.1: a job that was only queued also gets its error if the engine dies
    engine.die()
    expect(events).toEqual([{ type: 'job.error', job: 'j7', error: { code: 'E_ENGINE_DOWN', message: expect.any(String) } }])
  })

  it('clips.forget releases the id', async () => {
    const { engine, c } = setup({ picked: [clipPath] })
    engine.answers.set('clip.check', info)
    const id = ((await handleRendererCall(c, 'clips.pick', {})) as { ok: true; value: { clips: Array<{ clip_id: string }> } }).value.clips[0]!.clip_id
    expect(await handleRendererCall(c, 'clips.forget', { clip_id: id })).toEqual({ ok: true, value: { forgotten: true } })
    expect(await handleRendererCall(c, 'clips.forget', { clip_id: id })).toEqual({ ok: true, value: { forgotten: false } })
  })

  it('the same file staged twice gives the same id (no duplicates)', async () => {
    const { engine, c } = setup({ picked: [clipPath, clipPath.toLowerCase()] })
    engine.answers.set('clip.check', info)
    const r = (await handleRendererCall(c, 'clips.pick', {})) as { ok: true; value: { clips: Array<{ clip_id: string }> } }
    expect(r.value.clips[0]!.clip_id).toBe(r.value.clips[1]!.clip_id)
  })
})

describe('S-5 / N-4: no absolute paths reach the renderer in messages', () => {
  it('redactPaths keeps the file name and drops the folders (drive and UNC)', () => {
    expect(redactPaths('falta C:' + BSL + 'Users' + BSL + 'Job' + BSL + 'clientes' + BSL + 'acme' + BSL + 'x.mp4')).toBe('falta x.mp4')
    expect(redactPaths('no se pudo abrir ' + BSL + BSL + 'srv' + BSL + 'share' + BSL + 'a.mp4')).toBe('no se pudo abrir a.mp4')
    expect(redactPaths('sin rutas')).toBe('sin rutas')
  })

  it('engine errors (call and job.error event) are redacted a second time in main', async () => {
    const { engine, c, events } = setup()
    engine.answers.set('styles.list', new EngineError('E_NOT_FOUND', 'no existe C:' + BSL + 'Users' + BSL + 'Job' + BSL + 'espacio' + BSL + 'clientes' + BSL + 'acme'))
    const r = await handleRendererCall(c, 'styles.list', {})
    expect(JSON.stringify(r)).not.toMatch(/Users|espacio/)
    engine.fire('job.error', { job: 'j1', error: { code: 'E_TOOL', message: 'ffmpeg fallo en C:' + BSL + 'Users' + BSL + 'Job' + BSL + 'cliente' + BSL + 'raw' + BSL + 'a.mp4' } })
    expect(JSON.stringify(events)).not.toMatch(/Users|cliente/)
    expect(JSON.stringify(events)).toContain('a.mp4')
  })

  it('project.list maps the poster to a media url and never lists a path', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'agencia-test', kind: 'agency', label: 'A', root, owners: [] })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'agencia-test' })
    const poster = path.join(root, 'clientes', 'a', 'work', 'draft.mp4') // .mp4 is allowed by the registry; any served file works for the mapping
    engine.answers.set('project.list', {
      projects: [
        { project_id: UUID, owner: 'a', slug: 'x', format: 'h', status: 'draft', created: '2026', style: 's', poster: { rel: 'clientes/a/work/draft.mp4', abs: poster }, duration: 6.5 },
        { project_id: UUID, owner: 'a', slug: 'y', format: 'h', status: 'new', created: '2026', style: 's', poster: { rel: '../afuera.mp4', abs: path.join(base, 'afuera.mp4') } }
      ]
    })
    const r = (await handleRendererCall(c, 'project.list', {})) as { ok: true; value: { projects: Array<{ poster_url: string | null; duration: number | null }> } }
    expect(r.value.projects[0]!.poster_url).toMatch(/^bmedit-media:\/\/[a-z0-9]{24}$/)
    expect(r.value.projects[0]!.duration).toBe(6.5)
    expect(r.value.projects[1]!.poster_url).toBeNull() // outside the workspace
    expect(JSON.stringify(r)).not.toContain(base)
  })
})

describe('Controller (part 2)', () => {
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
    // packaged: the install tree (R8 layout), never %LOCALAPPDATA%
    const inst = path.join(base, 'Program Files', 'BMEdit')
    const res = path.join(inst, 'resources')
    mkdirSync(path.join(res, 'python'), { recursive: true })
    mkdirSync(path.join(res, 'bin'), { recursive: true })
    mkdirSync(path.join(res, 'motor'), { recursive: true })
    writeFileSync(path.join(res, 'python', 'python.exe'), '')
    writeFileSync(path.join(res, 'bin', 'ffmpeg.exe'), '')
    writeFileSync(path.join(res, 'motor', 'bmedit_cli.py'), '')
    mkdirSync(path.join(res, 'installer'), { recursive: true })
    writeFileSync(path.join(res, 'installer', 'layout.json'), JSON.stringify({ schema: 'bmedit.layout/1', data: 'programdata' }))
    const pd = path.join(base, 'ProgramData')
    const prod = buildEngineSpec({ localAppData: lad, appPath: path.join(res, 'app.asar'), packaged: true, env: { ...env, PROGRAMDATA: pd }, resourcesPath: res })
    expect(prod.args).not.toContain('--dev')
    expect(prod.env['BMEDIT_IPC_FAKE_ASR']).toBeUndefined() // the test backend can never be switched on in a packaged app
    expect(prod.command).toBe(path.join(res, 'python', 'python.exe'))
    expect(prod.args.slice(0, 2)).toEqual(['-I', path.join(res, 'motor', 'bmedit_cli.py')])
    expect(prod.args[prod.args.indexOf('--ffmpeg') + 1]).toBe(path.join(res, 'bin', 'ffmpeg.exe'))
    expect(prod.cwd).toBe(path.join(res, 'motor'))
    expect(prod.env['BMEDIT_WHISPER_CPP']).toBe(path.join(res, 'bin', 'whisper-vulkan'))
    expect(prod.env['BMEDIT_DEEPFILTER']).toBe(path.join(res, 'bin', 'deep-filter-0.5.6-x86_64-pc-windows-msvc.exe'))
    // models and the shared library: read-only data folder in ProgramData (ADR-017), shared by every version
    expect(prod.env['BMEDIT_WHISPER_MODEL']).toBe(path.join(pd, 'BMEdit', 'models', 'ggml-medium.bin'))
    expect(prod.env['BMEDIT_FASTER_WHISPER_DIR']).toBe(path.join(pd, 'BMEdit', 'models'))
    expect(prod.env['BMEDIT_LIBRARY']).toBe(path.join(pd, 'BMEdit', 'library'))
    // optional max-quality tools ship inside resources\bin (covered by the firewall group)
    expect(prod.env['BMEDIT_REALESRGAN']).toBe(path.join(res, 'bin', 'realesrgan'))
    expect(prod.env['BMEDIT_RIFE']).toBe(path.join(res, 'bin', 'rife'))
    // per-user test build: data next to the install, never ProgramData
    writeFileSync(path.join(res, 'installer', 'layout.json'), JSON.stringify({ schema: 'bmedit.layout/1', data: 'install' }))
    const user = buildEngineSpec({ localAppData: lad, appPath: path.join(res, 'app.asar'), packaged: true, env: { ...env, PROGRAMDATA: pd }, resourcesPath: res })
    expect(user.env['BMEDIT_LIBRARY']).toBe(path.join(inst, 'data', 'library'))
    expect(prod.env['PATH']).toBeUndefined()
    expect([prod.command, prod.cwd, ...prod.args, ...Object.entries(prod.env).filter(([k]) => k.startsWith('BMEDIT_')).map(([, v]) => v)].some((v) => v.startsWith(lad))).toBe(false) // nothing from the developer layout
    expect(dev.env['BMEDIT_LIBRARY']).toBeUndefined() // dev never gets the packaged variables
  })

  it('packaged: refuses a missing or relative resources folder and a missing piece of the install', () => {
    expect(() => buildEngineSpec({ localAppData: undefined, appPath: base, packaged: true, env: {} })).toThrow(/recursos/)
    expect(() => buildEngineSpec({ localAppData: undefined, appPath: base, packaged: true, env: {}, resourcesPath: 'resources' })).toThrow(/recursos/)
    expect(() => buildEngineSpec({ localAppData: undefined, appPath: base, packaged: true, env: {}, resourcesPath: path.join(base, 'no-instalado') })).toThrow(/falta/)
  })

  it('packaged: refuses a missing, unknown or tampered layout and a relative ProgramData', () => {
    const res = path.join(base, 'layout-test', 'resources')
    mkdirSync(path.join(res, 'installer'), { recursive: true })
    const go = (env: Record<string, string>): unknown => buildEngineSpec({ localAppData: undefined, appPath: base, packaged: true, env, resourcesPath: res })
    const pd = path.join(base, 'ProgramData')
    expect(() => go({ PROGRAMDATA: pd })).toThrow(/distribucion/)
    for (const bad of ['{', JSON.stringify({ schema: 'bmedit.layout/1', data: path.join(base, 'otra') }), JSON.stringify({ data: 'programdata' })]) {
      writeFileSync(path.join(res, 'installer', 'layout.json'), bad)
      expect(() => go({ PROGRAMDATA: pd })).toThrow(/distribucion/)
    }
    writeFileSync(path.join(res, 'installer', 'layout.json'), JSON.stringify({ schema: 'bmedit.layout/1', data: 'programdata' }))
    expect(() => go({ PROGRAMDATA: 'ProgramData' })).toThrow(/ProgramData/)
  })

  it('fails loudly when a piece is missing or LOCALAPPDATA is not absolute', () => {
    expect(() => buildEngineSpec({ localAppData: undefined, appPath: base, packaged: false, env: {} })).toThrow()
    expect(() => buildEngineSpec({ localAppData: 'relative', appPath: base, packaged: false, env: {} })).toThrow()
    expect(() => buildEngineSpec({ localAppData: path.join(base, 'nada'), appPath: base, packaged: false, env: {} })).toThrow(/falta/)
  })
})
