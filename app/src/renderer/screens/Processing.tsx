import { useEffect, useRef, useState } from 'react'
import { Notice } from '../components/Notice'
import { Stepper } from '../components/Stepper'
import { clock, currentJob, deviceLabel, isActive, stageViews, type JobRec } from '../lib/jobs'

const STATE_WORD: Record<JobRec['state'], string> = { queued: 'En espera', running: 'En curso', done: 'Listo', error: 'Falló', cancelled: 'Cancelado' }
const STAGE_WORD = { done: 'Hecho', run: 'En curso', wait: 'En espera', fail: 'Falló' } as const
const ICON = { done: '✓', run: '●', wait: '○', fail: '✕' } as const

/** Plain-language title for an engine error code. */
export function errorTitle(code: string): string {
  switch (code) {
    case 'E_DISK_FULL':
      return 'No hay espacio en el disco'
    case 'E_MEDIA':
    case 'E_TOOL':
      return 'El archivo no se pudo leer como video'
    case 'E_ENGINE_DOWN':
      return 'El motor se detuvo'
    case 'E_EXISTS':
      return 'Ya existe un video con ese nombre'
    default:
      return 'Falló el procesamiento'
  }
}

export function ProcessingView(p: {
  jobs: JobRec[]
  selected: string | null
  onSelect: (id: string) => void
  onCancel: (id: string) => Promise<void>
  onDismiss: (id: string) => void
  now?: () => number
}) {
  const job = currentJob(p.jobs, p.selected)
  const dlg = useRef<HTMLDialogElement>(null)
  const [cancelling, setCancelling] = useState(false)
  const [, tick] = useState(0)
  const seen = useRef<{ id: string; elapsed: number; at: number } | null>(null)
  const nowMs = p.now ?? Date.now

  // Live clock between engine events: the engine reports elapsed time at each stage change, the screen keeps counting.
  if (job && (!seen.current || seen.current.id !== job.job_id || seen.current.elapsed !== job.elapsed_s)) seen.current = { id: job.job_id, elapsed: job.elapsed_s, at: nowMs() }
  useEffect(() => {
    if (!job || !isActive(job)) return
    const t = setInterval(() => tick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [job])
  const elapsed = job ? (job.state === 'running' && seen.current ? job.elapsed_s + (nowMs() - seen.current.at) / 1000 : job.elapsed_s) : 0

  if (!job) {
    return (
      <div className="pad" data-testid="screen-processing">
        <h1 tabIndex={-1} data-testid="screen-title">
          Procesando
        </h1>
        <div className="empty" data-testid="processing-empty">
          <h2>No hay videos en proceso</h2>
          <p>Cuando empieces un video desde «Nuevo video», aquí verás cada etapa.</p>
          <a className="btn pri" href="#/nuevo">
            Nuevo video
          </a>
        </div>
      </div>
    )
  }

  const stages = stageViews(job)
  const active = isActive(job)
  const confirmCancel = async () => {
    dlg.current?.close()
    setCancelling(true)
    await p.onCancel(job.job_id)
    setCancelling(false)
  }

  return (
    <div className="pad" data-testid="screen-processing" data-job-state={job.state}>
      <div className="head">
        <div>
          <h1 id="t-proc" tabIndex={-1} data-testid="screen-title">
            {job.kind === 'rerender' ? 'Volviendo a armar' : 'Procesando'} {job.slug}
          </h1>
          <p>{active ? 'Puedes seguir trabajando en otra cosa; el programa avisa cuando esté listo.' : job.state === 'done' ? 'El borrador está listo para revisar.' : 'Este video no terminó.'}</p>
        </div>
        <span className="sp" />
        {active ? (
          <button type="button" className="btn" onClick={() => dlg.current?.showModal()} disabled={cancelling} data-testid="cancel-job">
            {cancelling ? 'Cancelando…' : 'Cancelar'}
          </button>
        ) : null}
        {job.state === 'done' && job.project_id ? (
          <>
            <a className="btn" href={`#/proyecto/${job.project_id}/editar`} data-testid="view-editor">
              Corregir en el editor
            </a>
            <a className="btn pri" href={`#/proyecto/${job.project_id}`} data-testid="view-review">
              Ver revisión
            </a>
          </>
        ) : null}
      </div>
      <Stepper current={job.state === 'done' ? 3 : 2} />

      {job.gpuFallback ? (
        <Notice tone="warn" title="La tarjeta de video falló en una etapa: se usó el procesador" testId="gpu-fallback">
          El video sigue bien; solo tarda un poco más. {job.result?.fallbacks?.[0] ?? ''}
        </Notice>
      ) : null}

      <div className="proc">
        <div className="card" role="list" aria-label="Etapas">
          {stages.map((s) => (
            <div key={s.step} role="listitem" className={`pstep ${s.status}`} data-testid={`stage-${s.step}`} data-status={s.status}>
              <span className="pico" aria-hidden="true">
                {ICON[s.status]}
              </span>
              <div>
                <div>{s.label}</div>
                {s.status === 'run' || s.status === 'fail' ? (
                  <progress className="bar" max={100} value={job.pct} aria-label={s.label} data-testid="stage-progress" />
                ) : (
                  <progress className="bar" max={100} value={s.status === 'done' ? 100 : 0} aria-label={s.label} />
                )}
              </div>
              <span className="state mono">
                {STAGE_WORD[s.status]}
                {s.seconds !== null ? ` · ${clock(s.seconds)}` : ''}
                {s.status === 'run' && s.device ? ` · ${deviceLabel(s.device)}` : ''}
              </span>
            </div>
          ))}
          {job.state === 'error' && job.error ? (
            <div className="errbox" role="alert" data-testid="job-error">
              <div className="t">{errorTitle(job.error.code)}</div>
              <p className="muted">{job.error.message}</p>
              <p className="faint">El clip original no se tocó. Puedes volver a intentarlo.</p>
              <div className="acts">
                <a className="btn sm" href="#/nuevo">
                  Empezar de nuevo
                </a>
                <button type="button" className="btn ghost sm" onClick={() => p.onDismiss(job.job_id)}>
                  Quitar de la lista
                </button>
              </div>
            </div>
          ) : null}
          {job.state === 'cancelled' ? (
            <div className="errbox" data-testid="job-cancelled">
              <div className="t">Cancelado</div>
              <p className="muted">El video quedó sin editar y no se borró nada: el clip original sigue copiado en su carpeta.</p>
              <div className="acts">
                <a className="btn sm" href="#/biblioteca">
                  Ir a la biblioteca
                </a>
              </div>
            </div>
          ) : null}
        </div>

        <div className="sidecol">
          <div className="card cardp">
            <h2 className="sh">Esta PC</h2>
            <dl className="kv">
              <dt>Tiempo</dt>
              <dd className="mono" data-testid="elapsed" aria-live="off">
                {clock(elapsed)}
              </dd>
              <dt>Trabajando con</dt>
              <dd data-testid="device">{deviceLabel(job.device)}</dd>
              <dt>Etapa</dt>
              <dd>{stages.find((s) => s.status === 'run')?.label ?? STATE_WORD[job.state]}</dd>
            </dl>
            <p className="note">Todo se calcula en esta PC, sin internet. Las velocidades reales se miden en Ajustes → Rendimiento.</p>
          </div>
          <div className="card cardp">
            <h2 className="sh">Cola de trabajos</h2>
            <div role="list" aria-label="Cola de trabajos">
              {p.jobs.map((j) => (
                <div key={j.job_id} role="listitem" className="qrow" data-testid="queue-row" data-state={j.state}>
                  <button type="button" className="btn ghost sm" aria-current={j.job_id === job.job_id ? 'true' : undefined} onClick={() => p.onSelect(j.job_id)}>
                    {j.slug || j.job_id}
                  </button>
                  <span className={`chip ${j.state === 'done' ? 'ok' : j.state === 'error' ? 'bad' : j.state === 'running' ? 'acc' : ''}`}>{STATE_WORD[j.state]}</span>
                </div>
              ))}
            </div>
          </div>
          <span className="offline" title="Este programa no necesita internet para editar">
            <b aria-hidden="true" />
            Todo en esta PC, sin internet
          </span>
        </div>
      </div>

      <dialog ref={dlg} aria-labelledby="cancel-title" data-testid="cancel-dialog">
        <h2 id="cancel-title">¿Cancelar este video?</h2>
        <p className="muted">Se detiene el procesamiento. El clip original no se toca y no se borra nada.</p>
        <div className="acts">
          <button type="button" className="btn" onClick={() => dlg.current?.close()} autoFocus data-testid="cancel-keep">
            Seguir procesando
          </button>
          <button type="button" className="btn danger" onClick={() => void confirmCancel()} data-testid="cancel-confirm">
            Sí, cancelar
          </button>
        </div>
      </dialog>
    </div>
  )
}
