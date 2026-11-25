import { describe, expect, it } from 'vitest'
import { ENGINE_EVENT, ENGINE_RESULT, RENDERER_METHODS, RENDERER_PARAMS } from '../../src/shared/ipc'
import { ValidationError, check } from '../../src/shared/validate'

const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'
const start = { source: 'test_clip', owner: 'cliente-demo', name: 'prueba', style: 'base-barketing', format: 'hablado' }

describe('renderer -> main validation (closed objects)', () => {
  it('has exactly the concrete methods and no generic one', () => {
    expect(RENDERER_METHODS.sort()).toEqual(
      ['engine.status', 'job.cancel', 'job.startAuto', 'project.export', 'project.get', 'project.list', 'report.path', 'settings.get', 'settings.set', 'styles.list', 'system.info', 'ui.get', 'ui.set', 'workspace.list', 'workspace.open'].sort()
    )
  })

  it('accepts valid calls', () => {
    expect(check(RENDERER_PARAMS['job.startAuto'], start).ok).toBe(true)
    expect(check(RENDERER_PARAMS['job.startAuto'], { ...start, hook_text: 'Hola', gpu: true, mode: 'cpu_only' }).ok).toBe(true)
    expect(check(RENDERER_PARAMS['project.export'], { project_id: UUID, approve: true }).ok).toBe(true)
    expect(check(RENDERER_PARAMS['settings.set'], { parallel_videos: 3 }).ok).toBe(true)
  })

  it('rejects paths, traversal, wrong types, unknown fields and prototype tricks', () => {
    const bad: Array<[keyof typeof RENDERER_PARAMS, unknown]> = [
      ['job.startAuto', { ...start, source: 'C:\\clip.mp4' }],
      ['job.startAuto', { ...start, source: { kind: 'file', path: 'C:\\x.mp4' } }],
      ['job.startAuto', { ...start, owner: '../x' }],
      ['job.startAuto', { ...start, owner: 'ab\n' }],
      ['job.startAuto', { ...start, name: 'A B' }],
      ['job.startAuto', { ...start, path: 'C:\\x' }],
      ['job.startAuto', { ...start, hook_text: 'x'.repeat(201) }],
      ['job.startAuto', { ...start, mode: 'turbo' }],
      ['job.startAuto', { ...start, gpu: 'yes' }],
      ['job.startAuto', null],
      ['job.startAuto', []],
      ['job.startAuto', JSON.parse('{"__proto__": {"x": 1}, "source":"test_clip","owner":"a","name":"b","style":"c","format":"d"}')],
      ['project.export', { project_id: UUID, approve: false }],
      ['project.export', { project_id: UUID, approve: 'true' }],
      ['project.export', { project_id: UUID }],
      ['project.get', { project_id: '../../etc/passwd' }],
      ['project.get', { project_id: UUID + '\n' }],
      ['project.get', { project_id: UUID, extra: 1 }],
      ['job.cancel', { job_id: 'j1; rm' }],
      ['job.cancel', { job_id: 1 }],
      ['workspace.open', { workspace_id: 'C:\\' }],
      ['workspace.open', { workspace_id: '' }],
      ['settings.set', { parallel_videos: 4 }],
      ['settings.set', { parallel_videos: 1.5 }],
      ['settings.set', { performance_mode: 'x' }],
      ['system.info', { anything: 1 }]
    ]
    for (const [m, input] of bad) expect(check(RENDERER_PARAMS[m], input).ok, `${m} ${JSON.stringify(input)}`).toBe(false)
  })

  it('rebuilds objects from declared keys only', () => {
    const r = check(RENDERER_PARAMS['workspace.open'], { workspace_id: 'agencia-test' })
    expect(r).toEqual({ ok: true, value: { workspace_id: 'agencia-test' } })
    expect(() => RENDERER_PARAMS['workspace.open']({ workspace_id: 'a', constructor: 1 })).toThrow(ValidationError)
  })
})

describe('engine -> main validation', () => {
  const file = { rel: 'clientes/a/videos/x/informe.html', abs: 'C:/w/clientes/a/videos/x/informe.html' }
  it('accepts a real-shaped project.get and a job.done event', () => {
    const p = {
      project_id: UUID, owner: 'a', slug: 'x', format: 'hablado', status: 'draft', style: { pack: 'base', version: '1.0.0' }, created: '2026-11-24',
      keep: [{}], cuts: [], proposals: [], checks: [{ check: 'duration', status: 'ok', detail: 'bien' }], warnings: [], timings: { total_s: 1.2 },
      files: { draft: file, report: file, final: null }
    }
    expect(check(ENGINE_RESULT['project.get'], p).ok).toBe(true)
    const ev = { event: 'job.done', job: 'j1', result: { project_id: UUID, status: 'draft', owner: 'a', slug: 'x', report: 'a/b.html', draft: 'a/d.mp4', checks: [], warnings: [], duration_in: 8, duration_out: 6.5, mode: 'auto' } }
    expect(check(ENGINE_EVENT['job.done'], ev).ok).toBe(true)
  })

  it('rejects malformed engine output', () => {
    expect(check(ENGINE_RESULT['report.path'], { rel: 5 }).ok).toBe(false)
    expect(check(ENGINE_RESULT['job.start'], { job_id: 'x', state: 'queued' }).ok).toBe(false)
    expect(check(ENGINE_RESULT['hello'], { protocol: 'bmedit.ipc/2', engine: 'x', methods: [], dev: false, max_line: 1 }).ok).toBe(false)
    expect(check(ENGINE_EVENT['progress'], { event: 'progress', job: 'j1', step: 'a', label: 'b', pct: 101, elapsed_s: 1 }).ok).toBe(false)
    expect(check(ENGINE_EVENT['progress'], { event: 'progress', job: 'j1', step: 'a', label: 'b', pct: 1.5, elapsed_s: 1 }).ok).toBe(false)
  })

  it('refuses prototype-polluting keys in maps coming from the engine', () => {
    const base = { hardware: { cpu: { name: 'x', threads: 8 }, ram_gb: 16, gpus: [], encoders: [], backends: {} }, settings: { performance_mode: 'auto', parallel_videos: 1 }, modes: [], routes: {}, speeds: {} }
    expect(check(ENGINE_RESULT['system.info'], base).ok).toBe(true)
    const evil = JSON.parse('{"hardware":{"cpu":{"name":"x","threads":8},"ram_gb":16,"gpus":[],"encoders":[],"backends":{"__proto__":true}},"settings":{"performance_mode":"auto","parallel_videos":1},"modes":[],"routes":{},"speeds":{}}')
    expect(check(ENGINE_RESULT['system.info'], evil).ok).toBe(false)
  })
})
