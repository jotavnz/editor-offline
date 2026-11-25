import { describe, expect, it } from 'vitest'
import { ClipStage, MAX_STAGED_CLIPS, baseName, looksLikeLocalPath } from '../../src/main/clips'
import { currentJob, jobsReducer, stageViews, type JobRec, type JobsAction } from '../../src/renderer/lib/jobs'
import { checkLabel, decisionStatus, mark, summarize, toneOf, verdict } from '../../src/renderer/lib/review'
import { parseRoute, routeHash, routeTitle, type Route } from '../../src/renderer/lib/routes'
import { fmtDuration, fmtSize, folderName, nameProblem, slugify, videoNames } from '../../src/renderer/lib/wizard'
import type { BmEvent } from '../../src/shared/ipc'

const BS = String.fromCharCode(92)
const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'

describe('clip path pre-check in main (second barrier, the engine decides)', () => {
  it('accepts plain local drive paths', () => {
    expect(looksLikeLocalPath('C:' + BS + 'Videos' + BS + 'mi clip.mp4')).toBe(true)
    expect(looksLikeLocalPath('D:/Grabaciones/a.mov')).toBe(true)
  })
  it('refuses NT/UNC/device/relative/stream/doubled-separator/NUL/too long', () => {
    const bad = [
      BS + BS + '?' + BS + 'C:' + BS + 'a.mp4',
      BS + '??' + BS + 'UNC' + BS + 'h' + BS + 's' + BS + 'a.mp4',
      BS + BS + '.' + BS + 'C:' + BS + 'a.mp4',
      '//h/s/a.mp4',
      'a.mp4',
      'C:a.mp4',
      'C:' + BS + 'x' + BS + BS + 'a.mp4',
      'C:' + BS + 'a.mp4:Zone.Identifier',
      'C:' + BS + 'a' + String.fromCharCode(0) + '.mp4',
      '',
      'C:' + BS + 'a'.repeat(1100),
      42,
      null
    ]
    for (const b of bad) expect(looksLikeLocalPath(b), String(b)).toBe(false)
  })
  it('baseName never returns folders', () => {
    expect(baseName('C:' + BS + 'Users' + BS + 'Job' + BS + 'secreto' + BS + 'x.mp4')).toBe('x.mp4')
    expect(baseName('D:/a/b/c.mov')).toBe('c.mov')
  })
})

describe('ClipStage', () => {
  const info = { name: 'a.mp4', size_bytes: 1, duration: 1, w: 1, h: 1, has_audio: true }
  it('stages with opaque ids, resolves and forgets', () => {
    const s = new ClipStage()
    const v = s.stage('C:/a.mp4', info)
    expect(v.clip_id).toMatch(/^[a-f0-9]{24}$/)
    expect(s.resolve(v.clip_id)).toBe('C:/a.mp4')
    expect(s.resolve('x')).toBeNull()
    expect(s.forget(v.clip_id)).toBe(true)
    expect(s.resolve(v.clip_id)).toBeNull()
  })
  it('is capped: the oldest staged clip is dropped past the limit', () => {
    const s = new ClipStage()
    const first = s.stage('C:/0.mp4', info)
    for (let i = 1; i <= MAX_STAGED_CLIPS; i++) s.stage(`C:/${i}.mp4`, info)
    expect(s.size).toBe(MAX_STAGED_CLIPS)
    expect(s.resolve(first.clip_id)).toBeNull()
  })
})

describe('wizard helpers', () => {
  it('slugify gives a valid engine slug', () => {
    expect(slugify('Reseña Producto 01')).toBe('resena-producto-01')
    expect(slugify('  ¡Hola, Mundo!  ')).toBe('hola-mundo')
    expect(slugify('ñandú__x')).toBe('nandu-x')
    expect(slugify('<img src=x onerror=alert(1)>')).toBe('img-src-x-onerror-alert-1')
    expect(slugify('....')).toBe('')
    const long = slugify('a'.repeat(100))
    expect(long.length).toBeLessThanOrEqual(56)
    expect(/^[a-z0-9][a-z0-9-]{0,62}$/.test(slugify('Video Nuevo 2'))).toBe(true)
  })
  it('validates the name and builds the folder and per-clip names', () => {
    expect(nameProblem('')).toMatch(/nombre/)
    expect(nameProblem('!!!')).toMatch(/letra/)
    expect(nameProblem('x'.repeat(81))).toMatch(/largo/)
    expect(nameProblem('Mi video')).toBeNull()
    expect(folderName('mi-video', new Date(2026, 10, 25))).toBe('261125-mi-video')
    expect(videoNames('mi-video', 1)).toEqual(['mi-video'])
    expect(videoNames('mi-video', 3)).toEqual(['mi-video-01', 'mi-video-02', 'mi-video-03'])
    for (const n of videoNames(slugify('a'.repeat(100)), 12)) expect(n.length).toBeLessThanOrEqual(63)
  })
  it('formats duration and size', () => {
    expect(fmtDuration(124)).toBe('2:04')
    expect(fmtDuration(3723)).toBe('1:02:03')
    expect(fmtSize(500)).toBe('1 KB')
    expect(fmtSize(5 * 1024 * 1024)).toBe('5,0 MB')
  })
})

const prog = (job: string, step: string, pct: number, elapsed: number, device?: string): BmEvent => ({ type: 'progress', job, step, label: step, pct, elapsed_s: elapsed, ...(device ? { device } : {}) })
const run = (events: JobsAction[]): JobRec[] => events.reduce(jobsReducer, [] as JobRec[])
const done: BmEvent = {
  type: 'job.done',
  job: 'j1',
  result: { project_id: UUID, status: 'draft', owner: 'a', slug: 'mi-video', report: null, draft: 'x', checks: [], warnings: [], duration_in: 8, duration_out: 6, mode: 'auto', fallbacks: ['render: x fallo; se repitio en CPU (libx264)'] }
}

describe('jobs reducer (progress as the engine emits it)', () => {
  it('follows stages, device and elapsed time; stage rows are done / run / wait', () => {
    const jobs = run([
      { type: 'add', job: { job_id: 'j1', slug: 'mi-video', kind: 'new' } },
      { type: 'event', e: prog('j1', 'import', 2, 0.1) },
      { type: 'event', e: prog('j1', 'transcribe', 8, 1.5, 'gpu') },
      { type: 'event', e: prog('j1', 'cuts', 45, 6.5) }
    ])
    const j = jobs[0]!
    expect(j).toMatchObject({ state: 'running', step: 'cuts', pct: 45, elapsed_s: 6.5, device: 'gpu', slug: 'mi-video' })
    const st = stageViews(j)
    expect(st.map((s) => s.status)).toEqual(['done', 'done', 'run', 'wait', 'wait', 'wait', 'wait'])
    expect(st[1]).toMatchObject({ seconds: 5, device: 'gpu' }) // transcribe: 1.5 -> 6.5
  })
  it('an event that outruns the answer of job.start creates the job; add then names it', () => {
    const jobs = run([{ type: 'event', e: prog('j9', 'import', 2, 0) }, { type: 'add', job: { job_id: 'j9', slug: 'x', kind: 'new' } }])
    expect(jobs).toHaveLength(1)
    expect(jobs[0]).toMatchObject({ slug: 'x', state: 'running' })
  })
  it('done carries the project id and the GPU->CPU notice; percent never goes backwards', () => {
    const jobs = run([{ type: 'event', e: prog('j1', 'render', 60, 10) }, { type: 'event', e: prog('j1', 'transcribe', 8, 11) }, { type: 'event', e: done }])
    expect(jobs[0]).toMatchObject({ state: 'done', pct: 100, project_id: UUID, gpuFallback: true, slug: 'mi-video' })
    expect(stageViews(jobs[0]!).every((s) => s.status === 'done')).toBe(true)
  })
  it('error marks the running stage as failed; cancelled keeps the stage waiting', () => {
    const e = run([{ type: 'event', e: prog('j1', 'transcribe', 8, 1) }, { type: 'event', e: { type: 'job.error', job: 'j1', error: { code: 'E_DISK_FULL', message: 'sin espacio' } } }])[0]!
    expect(e.state).toBe('error')
    expect(stageViews(e).find((s) => s.step === 'transcribe')!.status).toBe('fail')
    const c = run([{ type: 'event', e: prog('j1', 'cuts', 45, 1) }, { type: 'event', e: { type: 'job.cancelled', job: 'j1' } }])[0]!
    expect(c.state).toBe('cancelled')
    expect(stageViews(c).find((s) => s.step === 'cuts')!.status).toBe('wait')
  })
  it('ignores engine status events, dismisses a job, and picks the job to follow', () => {
    expect(jobsReducer([], { type: 'event', e: { type: 'engine', status: { state: 'ready', protocol: null, engine: null, dev: false, restarts: 0 } } })).toEqual([])
    const jobs = run([{ type: 'event', e: prog('j1', 'import', 2, 0) }, { type: 'event', e: { type: 'job.done', job: 'j2', result: done.type === 'job.done' ? done.result : (undefined as never) } }])
    expect(currentJob(jobs)!.job_id).toBe('j1') // the running one
    expect(currentJob(jobs, 'j2')!.job_id).toBe('j2') // explicit choice
    expect(jobsReducer(jobs, { type: 'dismiss', job_id: 'j1' }).map((j) => j.job_id)).toEqual(['j2'])
    expect(currentJob([])).toBeNull()
  })
})

describe('review logic', () => {
  it('verdict: red blocks, yellow warns, green is ready', () => {
    expect(verdict([{ check: 'a', status: 'ok' }]).tone).toBe('ok')
    const w = verdict([{ check: 'a', status: 'ok' }, { check: 'b', status: 'warn' }])
    expect(w).toMatchObject({ tone: 'warn', blocks: false })
    expect(w.title).toBe('Listo para exportar, con 1 advertencia')
    expect(verdict([{ check: 'a', status: 'fail' }, { check: 'b', status: 'warn' }])).toMatchObject({ tone: 'bad', blocks: true })
    expect(verdict([]).blocks).toBe(false)
  })
  it('labels and tones come from fixed tables (unknown ids fall back, no prototype keys)', () => {
    expect(checkLabel('loudness')).toBe('Volumen')
    expect(checkLabel('algo-nuevo')).toBe('algo-nuevo')
    expect(checkLabel('constructor')).toBe('constructor')
    expect(toneOf('fail')).toBe('bad')
    expect(toneOf('__proto__')).toBe('warn')
    expect(decisionStatus('applied')).toBe('Aplicado')
    expect(mark(3.46)).toBe('0:03,5')
    expect(mark(undefined)).toBe('')
  })
  it('summarizes what the program did', () => {
    const s = summarize([
      { stage: 'cuts', status: 'applied' },
      { stage: 'cuts', status: 'applied' },
      { stage: 'cuts', status: 'proposed' },
      { stage: 'cuts', status: 'rejected' },
      { stage: 'highlights', status: 'applied' },
      { stage: 'sfx', status: 'applied' },
      { stage: 'quality', status: 'applied' },
      { stage: 'quality', status: 'not needed' }
    ])
    expect(s).toEqual({ cuts: 2, proposed: 1, highlights: 1, sfx: 1, corrections: 1 })
  })
})

describe('routes of the flow', () => {
  it('parses processing and export, refuses bad ids', () => {
    expect(parseRoute('#/procesando')).toEqual({ name: 'processing' })
    expect(parseRoute(`#/proyecto/${UUID}/exportar`)).toEqual({ name: 'export', id: UUID })
    expect(parseRoute('#/proyecto/../x/exportar')).toEqual({ name: 'library' })
    expect(parseRoute(`#/proyecto/${UUID}/otra`)).toEqual({ name: 'library' })
    const all: Route[] = [{ name: 'processing' }, { name: 'export', id: UUID }]
    for (const r of all) {
      expect(parseRoute(routeHash(r))).toEqual(r)
      expect(routeTitle(r)).toMatch(/ · Editor de video$/)
    }
  })
})
