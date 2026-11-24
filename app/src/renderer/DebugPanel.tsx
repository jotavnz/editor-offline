import { useCallback, useEffect, useRef, useState } from 'react'
import type { BmEvent, EngineStatus, JobSummary, OpenedWorkspace, ProjectView, StyleItem, SystemInfo, WorkspaceItem } from '../shared/ipc'

// Debug panel for task 2.1 (NOT the final UI): proves the pipe renderer -> main -> engine -> events -> renderer.
// Strings come from the engine (labels) or are static; everything is rendered as React text nodes, never as HTML.

const ENGINE_TEXT: Record<EngineStatus['state'], string> = {
  starting: 'iniciando',
  ready: 'listo',
  restarting: 'reiniciando',
  down: 'detenido'
}

type JobState =
  | { kind: 'idle' }
  | { kind: 'running'; job: string; step: string; label: string; pct: number; device?: string }
  | { kind: 'done'; job: string; result: JobSummary }
  | { kind: 'cancelled'; job: string }
  | { kind: 'error'; job: string; code: string; message: string }

export function DebugPanel() {
  const [engine, setEngine] = useState<EngineStatus | null>(null)
  const [hw, setHw] = useState<SystemInfo | null>(null)
  const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([])
  const [ws, setWs] = useState<OpenedWorkspace | null>(null)
  const [styles, setStyles] = useState<StyleItem[]>([])
  const [job, setJob] = useState<JobState>({ kind: 'idle' })
  const [project, setProject] = useState<ProjectView | null>(null)
  const [exported, setExported] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const jobId = useRef<string | null>(null)

  const fail = useCallback((e: { code: string; message: string }) => setError(`${e.code}: ${e.message}`), [])

  useEffect(() => {
    const off = window.bmedit.onEvent((e: BmEvent) => {
      if (e.type === 'engine') {
        setEngine(e.status)
        return
      }
      if (e.job !== jobId.current) return
      if (e.type === 'progress') {
        setJob({ kind: 'running', job: e.job, step: e.step, label: e.label, pct: e.pct, ...(e.device ? { device: e.device } : {}) })
      } else if (e.type === 'job.done') {
        setJob({ kind: 'done', job: e.job, result: e.result })
        void window.bmedit.projectGet(e.result.project_id).then((r) => (r.ok ? setProject(r.value) : fail(r.error)))
      } else if (e.type === 'job.cancelled') {
        setJob({ kind: 'cancelled', job: e.job })
      } else {
        setJob({ kind: 'error', job: e.job, code: e.error.code, message: e.error.message })
      }
    })
    void window.bmedit.engineStatus().then((r) => r.ok && setEngine(r.value))
    return off
  }, [fail])

  const readHardware = async () => {
    setError(null)
    const r = await window.bmedit.systemInfo()
    if (r.ok) setHw(r.value)
    else fail(r.error)
  }
  const listWorkspaces = async () => {
    setError(null)
    const r = await window.bmedit.workspacesList()
    if (r.ok) setWorkspaces(r.value.workspaces)
    else fail(r.error)
  }
  const openWorkspace = async (id: string) => {
    setError(null)
    const r = await window.bmedit.workspaceOpen(id)
    if (!r.ok) return fail(r.error)
    setWs(r.value)
    const s = await window.bmedit.stylesList()
    if (s.ok) setStyles(s.value.styles)
    else fail(s.error)
  }
  const runTest = async () => {
    if (!ws || ws.owners.length === 0 || styles.length === 0) return
    const style = styles.find((s) => s.style_id === 'base-barketing') ?? styles[0]!
    const format = style.formats.find((f) => f.format === 'hablado') ?? style.formats[0]!
    setError(null)
    setProject(null)
    setExported(null)
    jobId.current = null
    setJob({ kind: 'running', job: '', step: 'queued', label: 'En cola', pct: 0 })
    const r = await window.bmedit.startAutoTestClip({
      owner: ws.owners[0]!,
      name: `prueba-${Date.now().toString(36)}`,
      style: style.style_id,
      format: format.format
    })
    if (!r.ok) {
      setJob({ kind: 'idle' })
      return fail(r.error)
    }
    jobId.current = r.value.job_id
  }
  const cancel = async () => {
    if (jobId.current) {
      const r = await window.bmedit.cancelJob(jobId.current)
      if (!r.ok) fail(r.error)
    }
  }
  const approveAndExport = async () => {
    if (!project) return
    const r = await window.bmedit.exportProject(project.project_id)
    if (r.ok) {
      setExported(r.value.final.rel)
      const p = await window.bmedit.projectGet(project.project_id)
      if (p.ok) setProject(p.value)
    } else fail(r.error)
  }

  const running = job.kind === 'running'
  return (
    <section className="debug" aria-label="Panel de depuracion del motor" data-testid="debug-panel">
      <h2>Motor (depuracion, no es la pantalla final)</h2>
      <p data-testid="engine-state" data-state={engine?.state ?? 'unknown'}>
        Motor: <strong>{engine ? ENGINE_TEXT[engine.state] : 'comprobando'}</strong>
        {engine?.protocol ? (
          <span className="mono faint">
            {' '}
            {engine.protocol} · {engine.engine}
          </span>
        ) : null}
        {engine && engine.restarts > 0 ? <span className="faint"> (reinicios: {engine.restarts})</span> : null}
      </p>

      <div className="row">
        <button type="button" onClick={() => void readHardware()} data-testid="btn-hardware">
          Leer hardware
        </button>
        <button type="button" onClick={() => void listWorkspaces()} data-testid="btn-workspaces">
          Espacios
        </button>
      </div>

      {hw ? (
        <dl className="kv" data-testid="hardware">
          <dt>CPU</dt>
          <dd data-testid="hw-cpu">
            {hw.hardware.cpu.name} ({hw.hardware.cpu.threads ?? '?'} hilos)
          </dd>
          <dt>RAM</dt>
          <dd>{hw.hardware.ram_gb ?? '?'} GB</dd>
          <dt>GPU</dt>
          <dd>{hw.hardware.gpus.join(', ') || 'ninguna detectada'}</dd>
          <dt>Codificadores</dt>
          <dd>{hw.hardware.encoders.join(', ') || 'solo CPU'}</dd>
          <dt>Modo</dt>
          <dd>
            {hw.settings.performance_mode} · videos a la vez: {hw.settings.parallel_videos}
          </dd>
          <dt>Tareas</dt>
          <dd>
            {Object.entries(hw.routes)
              .map(([t, r]) => `${t}: ${r.device}`)
              .join(' · ')}
          </dd>
        </dl>
      ) : null}

      {workspaces.length > 0 && !ws ? (
        <ul className="plain" data-testid="workspace-list">
          {workspaces.map((w) => (
            <li key={w.workspace_id}>
              <button type="button" onClick={() => void openWorkspace(w.workspace_id)} data-testid={`open-ws-${w.workspace_id}`}>
                Abrir: {w.label} ({w.kind})
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      {ws ? (
        <p data-testid="workspace-open">
          Espacio abierto: <strong>{ws.label}</strong> · clientes o marcas: {ws.owners.join(', ') || 'ninguno'} · estilos:{' '}
          {styles.map((s) => s.style_id).join(', ') || 'ninguno'}
        </p>
      ) : null}

      <div className="row">
        <button type="button" className="primary" onClick={() => void runTest()} disabled={!ws || running || ws.owners.length === 0} data-testid="run-test-clip">
          Probar con clip de prueba
        </button>
        <button type="button" onClick={() => void cancel()} disabled={!running} data-testid="btn-cancel">
          Cancelar
        </button>
      </div>

      {job.kind !== 'idle' ? (
        <div data-testid="job-status" data-state={job.kind}>
          {job.kind === 'running' ? (
            <>
              <div
                className="bar"
                role="progressbar"
                aria-label="Progreso de la pasada automatica"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={job.pct}
                data-testid="job-progress"
              >
                <div className="bar-fill" style={{ width: `${job.pct}%` }} />
              </div>
              <p data-testid="job-step" data-step={job.step}>
                {job.label} · {job.pct}%{job.device ? ` · ${job.device}` : ''}
              </p>
            </>
          ) : null}
          {job.kind === 'done' ? (
            <>
              <p data-testid="job-done">
                Listo: borrador {job.result.status}, {job.result.duration_in.toFixed(1)} s a {job.result.duration_out.toFixed(1)} s
              </p>
              <p className="mono" data-testid="report-path">
                {job.result.report ?? 'sin informe'}
              </p>
              <ul className="plain" data-testid="checks">
                {job.result.checks.map((c) => (
                  <li key={c.check} data-status={c.status}>
                    {c.status}: {c.check}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          {job.kind === 'cancelled' ? <p data-testid="job-cancelled">Cancelado.</p> : null}
          {job.kind === 'error' ? (
            <p role="alert" data-testid="job-error">
              {job.code}: {job.message}
            </p>
          ) : null}
        </div>
      ) : null}

      {project?.draft ? (
        <div>
          <video className="draft" controls muted src={project.draft.media_url} data-testid="draft-video" />
          <div className="row">
            <button type="button" onClick={() => void approveAndExport()} disabled={project.status === 'exported'} data-testid="btn-export">
              Aprobar y exportar a final/
            </button>
            {exported ? (
              <span className="mono" data-testid="export-path">
                {exported}
              </span>
            ) : null}
          </div>
        </div>
      ) : null}

      {error ? (
        <p role="alert" className="err" data-testid="panel-error">
          {error}
        </p>
      ) : null}
    </section>
  )
}
