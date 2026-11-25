// Style from a reference (R5 / ADR-011), app side: contract, main-process wiring (clip id -> path in main only) and the job events.
import { describe, expect, it } from 'vitest'
import { Controller, handleRendererCall } from '../../src/main/controller'
import type { EngineClient, EngineEvent } from '../../src/main/engine'
import { MediaRegistry } from '../../src/main/media'
import { jobsReducer } from '../../src/renderer/lib/jobs'
import { ENGINE_EVENT, ENGINE_RESULT, RENDERER_PARAMS, isReferenceResult, type BmEvent, type UiSettings } from '../../src/shared/ipc'
import { check } from '../../src/shared/validate'

const BSL = String.fromCharCode(92)
const refPath = 'C:' + BSL + 'Referencias' + BSL + 'cliente secreto' + BSL + 'reel.mp4'
const info = { name: 'reel.mp4', size_bytes: 10, duration: 12, w: 540, h: 960, fps: 30, has_audio: true }
const refDone = {
  kind: 'reference',
  style_id: 'ref-reel-0a1b2c3d',
  draft_dir: 'referencias/borradores/ref-reel-0a1b2c3d',
  fields: [
    { path: 'rules.avg_shot_s', value: 1.0, confidence: 'high', score: 0.9, evidence: 'PySceneDetect: 11 cortes' },
    { path: 'subtitles.font', value: null, confidence: 'NO DISPONIBLE', score: 0, evidence: 'no medible' }
  ],
  warnings: [],
  elapsed_s: 17.2
}

class FakeEngine {
  calls: Array<{ method: string; params: Record<string, unknown> }> = []
  answers = new Map<string, unknown>()
  private ev: Array<(e: EngineEvent) => void> = []
  onStatus() {}
  onEvent(cb: (e: EngineEvent) => void) { this.ev.push(cb) }
  onCrash() {}
  onReady() {}
  status() { return { state: 'ready', protocol: 'bmedit.ipc/1', engine: 'fake', dev: true, restarts: 0 } }
  async request(method: string, params: Record<string, unknown> = {}) {
    this.calls.push({ method, params })
    return this.answers.get(method)
  }
  fire(name: EngineEvent['name'], data: Record<string, unknown>) { this.ev.forEach((c) => c({ name, data })) }
}

function setup() {
  const engine = new FakeEngine()
  const events: BmEvent[] = []
  const ui = { value: { remember: true, last_workspace: null } as UiSettings, get() { return this.value }, set() {} }
  const c = new Controller({ engine: engine as unknown as EngineClient, media: new MediaRegistry(), ui, emit: (e) => events.push(e), pickFiles: async () => [refPath], confirmExport: async () => false })
  return { engine, c, events }
}

describe('contract', () => {
  it('renderer params are closed: a clip id (never a path) and an optional owner', () => {
    expect(check(RENDERER_PARAMS['style.fromReference'], { clip_id: '0123456789abcdef01234567' }).ok).toBe(true)
    expect(check(RENDERER_PARAMS['style.fromReference'], { clip_id: '0123456789abcdef01234567', owner: 'cliente-demo' }).ok).toBe(true)
    expect(check(RENDERER_PARAMS['style.fromReference'], { path: refPath }).ok).toBe(false)
    expect(check(RENDERER_PARAMS['style.fromReference'], { clip_id: '0123456789abcdef01234567', path: refPath }).ok).toBe(false)
    expect(check(RENDERER_PARAMS['style.saveDraft'], { style_id: 'ref-reel-0a1b2c3d' }).ok).toBe(true)
    expect(check(RENDERER_PARAMS['style.saveDraft'], { style_id: '../estilos' }).ok).toBe(false)
    expect(check(RENDERER_PARAMS['style.saveDraft'], { style_id: 'ref-x', approve: true }).ok).toBe(false)
  })
  it('job.done carries either a project summary or a reference result', () => {
    const r = check(ENGINE_EVENT['job.done'], { event: 'job.done', job: 'j4', result: refDone })
    expect(r.ok).toBe(true)
    if (r.ok) expect(isReferenceResult(r.value.result)).toBe(true)
    expect(check(ENGINE_EVENT['job.done'], { event: 'job.done', job: 'j4', result: { ...refDone, style_id: '../x' } }).ok).toBe(false)
    expect(check(ENGINE_EVENT['job.done'], { event: 'job.done', job: 'j4', result: { ...refDone, fields: Array(201).fill(refDone.fields[0]) } }).ok).toBe(false)
    expect(check(ENGINE_RESULT['style.saveDraft'], { style_id: 'ref-reel-0a1b2c3d', name: 'Borrador', reviewed: false, location: 'estilos-video/ref-reel-0a1b2c3d' }).ok).toBe(true)
    expect(check(ENGINE_RESULT['styles.list'], { styles: [{ style_id: 'a', name: 'A', version: '1', scope: 'agency', origin: 'workspace', reviewed: false, formats: [] }] }).ok).toBe(true)
    expect(check(ENGINE_RESULT['styles.list'], { styles: [{ style_id: 'a', name: 'A', version: '1', scope: 'agency', origin: 'internet', formats: [] }] }).ok).toBe(false)
  })
})

describe('main process', () => {
  it('resolves the staged clip to its path in main, starts the job, forgets the clip; the page never sees the path', async () => {
    const { engine, c } = setup()
    engine.answers.set('clip.check', info)
    engine.answers.set('style.fromReference', { job_id: 'j7', state: 'queued' })
    const picked = (await handleRendererCall(c, 'clips.pick', {})) as { ok: true; value: { clips: Array<{ clip_id: string }> } }
    const id = picked.value.clips[0]!.clip_id
    const r = await handleRendererCall(c, 'style.fromReference', { clip_id: id, owner: 'cliente-demo' })
    expect(r).toEqual({ ok: true, value: { job_id: 'j7', state: 'queued' } })
    expect(engine.calls.at(-1)).toEqual({ method: 'style.fromReference', params: { path: refPath, owner: 'cliente-demo' } })
    expect(JSON.stringify([picked, r])).not.toContain('secreto')
    // the clip id is single use
    expect(await handleRendererCall(c, 'style.fromReference', { clip_id: id })).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
  })
  it('an unknown clip id is refused without calling the engine', async () => {
    const { engine, c } = setup()
    expect(await handleRendererCall(c, 'style.fromReference', { clip_id: 'ffffffffffffffffffffffff' })).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
    expect(engine.calls).toEqual([])
  })
  it('style.saveDraft goes to the engine as is', async () => {
    const { engine, c } = setup()
    engine.answers.set('style.saveDraft', { style_id: 'ref-reel-0a1b2c3d', name: 'B', reviewed: false, location: 'estilos-video/ref-reel-0a1b2c3d' })
    expect(await handleRendererCall(c, 'style.saveDraft', { style_id: 'ref-reel-0a1b2c3d' })).toMatchObject({ ok: true, value: { reviewed: false } })
    expect(engine.calls).toEqual([{ method: 'style.saveDraft', params: { style_id: 'ref-reel-0a1b2c3d' } }])
  })
  it('progress and job.done of the reference job reach the renderer', () => {
    const { engine, events } = setup()
    engine.fire('progress', { event: 'progress', job: 'j7', step: 'shots', label: 'Midiendo el ritmo de cortes', pct: 10, elapsed_s: 1 })
    engine.fire('job.done', { event: 'job.done', job: 'j7', result: refDone })
    expect(events.map((e) => e.type)).toEqual(['progress', 'job.done'])
  })
})

describe('renderer job list', () => {
  it('a reference result never becomes a video job', () => {
    const s = jobsReducer([], { type: 'event', e: { type: 'job.done', job: 'j7', result: refDone as never } })
    expect(s).toEqual([])
  })
})
