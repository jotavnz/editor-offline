// Pure state of the jobs the person started (new videos and re-renders), built from the engine's events. The percentage the engine
// sends is where a stage STARTS (a stage has no inner progress), so the bar shows stages, not a made-up smooth number.
import { isReferenceResult, type BmEvent, type JobSummary } from '../../shared/ipc'

export const STAGES = [
  { step: 'import', label: 'Importar el clip y copiarlo al proyecto' },
  { step: 'transcribe', label: 'Escuchar y transcribir' },
  { step: 'cuts', label: 'Buscar silencios y muletillas' },
  { step: 'quality', label: 'Medir luz, color y voz' },
  { step: 'render', label: 'Armar el borrador' },
  { step: 'review', label: 'Revisar el borrador' },
  { step: 'report', label: 'Escribir el informe' }
] as const

export type JobState = 'queued' | 'running' | 'done' | 'error' | 'cancelled'
export interface JobRec {
  job_id: string
  slug: string
  kind: 'new' | 'rerender'
  project_id: string | null
  state: JobState
  step: string | null
  pct: number
  elapsed_s: number
  stageStart: Record<string, number>
  device: string | null
  devices: Record<string, string>
  error: { code: string; message: string } | null
  result: JobSummary | null
  gpuFallback: boolean
}

export type JobsAction =
  | { type: 'add'; job: { job_id: string; slug: string; kind: 'new' | 'rerender'; project_id?: string | null } }
  | { type: 'event'; e: BmEvent }
  | { type: 'dismiss'; job_id: string }

const blank = (job_id: string): JobRec => ({
  job_id,
  slug: '',
  kind: 'new',
  project_id: null,
  state: 'queued',
  step: null,
  pct: 0,
  elapsed_s: 0,
  stageStart: {},
  device: null,
  devices: {},
  error: null,
  result: null,
  gpuFallback: false
})

const MAX_JOBS = 50

function patch(list: JobRec[], id: string, f: (j: JobRec) => JobRec): JobRec[] {
  const i = list.findIndex((j) => j.job_id === id)
  if (i < 0) return [...list, f(blank(id))].slice(-MAX_JOBS) // an event can outrun the answer to job.start
  return list.map((j, k) => (k === i ? f(j) : j))
}

export function jobsReducer(state: JobRec[], a: JobsAction): JobRec[] {
  if (a.type === 'dismiss') return state.filter((j) => j.job_id !== a.job_id)
  if (a.type === 'add') return patch(state, a.job.job_id, (j) => ({ ...j, slug: a.job.slug, kind: a.job.kind, project_id: a.job.project_id ?? j.project_id }))
  const e = a.e
  switch (e.type) {
    case 'progress':
      // Reference analysis has its own stages and is followed in Styles.
      if (!STAGES.some(stage => stage.step === e.step)) return state
      return patch(state, e.job, (j) => ({
        ...j,
        state: 'running',
        step: e.step,
        pct: Math.max(j.pct, e.pct),
        elapsed_s: e.elapsed_s,
        stageStart: j.stageStart[e.step] === undefined ? { ...j.stageStart, [e.step]: e.elapsed_s } : j.stageStart,
        device: e.device ?? j.device,
        devices: e.device ? { ...j.devices, [e.step]: e.device } : j.devices
      }))
    case 'job.done': {
      const res = e.result
      if (isReferenceResult(res)) return state // style-from-reference jobs are followed by the Styles screen, not here
      return patch(state, e.job, (j) => ({
        ...j,
        state: 'done',
        pct: 100,
        step: 'report',
        result: res,
        project_id: res.project_id,
        slug: j.slug || res.slug,
        gpuFallback: (res.fallbacks ?? []).length > 0
      }))
    }
    case 'job.error':
      return patch(state, e.job, (j) => ({ ...j, state: 'error', error: e.error }))
    case 'job.cancelled':
      return patch(state, e.job, (j) => ({ ...j, state: 'cancelled' }))
    default:
      return state
  }
}

export type StageStatus = 'done' | 'run' | 'wait' | 'fail'
export interface StageView {
  step: string
  label: string
  status: StageStatus
  seconds: number | null
  device: string | null
}

/** One row per stage: done before the current one, running, waiting after; on error the running stage is the failed one. */
export function stageViews(j: JobRec): StageView[] {
  const cur = j.step ? STAGES.findIndex((s) => s.step === j.step) : -1
  return STAGES.map((s, i) => {
    let status: StageStatus = 'wait'
    if (j.state === 'done') status = 'done'
    else if (cur >= 0 && i < cur) status = 'done'
    else if (i === cur) status = j.state === 'error' ? 'fail' : j.state === 'cancelled' ? 'wait' : 'run'
    const start = j.stageStart[s.step]
    const next = STAGES[i + 1] ? j.stageStart[STAGES[i + 1]!.step] : undefined
    const end = status === 'done' ? (next ?? (j.state === 'done' ? j.elapsed_s : undefined)) : undefined
    return { step: s.step, label: s.label, status, seconds: start !== undefined && end !== undefined ? Math.max(0, end - start) : null, device: j.devices[s.step] ?? null }
  })
}

export const isActive = (j: JobRec): boolean => j.state === 'queued' || j.state === 'running'

/** The job the Processing screen follows: the one running, else the first queued, else the most recent. */
export function currentJob(list: readonly JobRec[], preferred?: string | null): JobRec | null {
  if (preferred) {
    const p = list.find((j) => j.job_id === preferred)
    if (p) return p
  }
  return list.find((j) => j.state === 'running') ?? list.find((j) => j.state === 'queued') ?? list[list.length - 1] ?? null
}

export const deviceLabel = (d: string | null | undefined): string =>
  d === 'gpu' ? 'Tarjeta de video' : d === 'cpu+gpu' ? 'Procesador y tarjeta de video' : d === 'cpu' ? 'Procesador' : '—'

/** m:ss for elapsed time. */
export function clock(s: number): string {
  const t = Math.max(0, Math.round(s))
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`
}
