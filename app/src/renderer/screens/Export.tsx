import { useEffect, useRef, useState } from 'react'
import type { ExportOptions, ProjectView } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { Stepper } from '../components/Stepper'
import { fmtDuration } from '../lib/wizard'

type Err = { code: string; message: string } | null
export interface Exported {
  final: { rel: string; media_url: string }
  package: { rel: string }
}

/** Plain-language outcome of a failed or declined export. */
export function exportProblem(e: { code: string; message: string }): { tone: 'warn' | 'bad'; title: string; text: string } {
  switch (e.code) {
    case 'E_APPROVAL_REQUIRED':
      return { tone: 'warn', title: 'No se exportó nada', text: 'La exportación necesita que confirmes en el cuadro del programa. Cuando quieras, vuelve a pulsar «Exportar ahora».' }
    case 'E_DISK_FULL':
      return { tone: 'bad', title: 'No hay espacio en el disco para exportar', text: 'Libera espacio en el disco donde está el espacio de trabajo y vuelve a intentarlo. El borrador no se perdió.' }
    case 'E_BUSY':
      return { tone: 'warn', title: 'Ya hay una confirmación abierta', text: 'Responde el cuadro que está abierto y vuelve a intentarlo.' }
    default:
      return { tone: 'bad', title: 'No se pudo exportar', text: e.message }
  }
}

const PACKAGE_FILES = ['cortes.json', 'cortes.txt', 'subtitulos.srt', 'subtitulos.ass', 'edicion.otio']

export function ExportView(p: { project: ProjectView; phase: 'idle' | 'working' | 'done'; error: Err; result: Exported | null; onExport: (options: ExportOptions) => void }) {
  const v = p.project
  const [profile, setProfile] = useState<ExportOptions['profile']>('final')
  const [resolution, setResolution] = useState<ExportOptions['resolution']>('source')
  const [fps, setFps] = useState<ExportOptions['fps']>(30)
  const ready = !v.needs_render && !v.checks.some((c) => c.status === 'fail') && (v.status === 'draft' || v.status === 'reviewed')
  const dest = v.draft ? `${v.draft.rel.replace(/\/work\/draft\.mp4$/, '')}/final/`.replace(/\//g, '\\') : ''
  const prob = p.error ? exportProblem(p.error) : null
  return (
    <div className="pad narrow" data-testid="screen-export" data-phase={p.phase}>
      <div className="head">
        <div>
          <h1 id="t-export" tabIndex={-1} data-testid="screen-title">
            Exportar
          </h1>
          <p>
            {v.slug} · {v.status === 'exported' ? 'exportado' : v.status === 'reviewed' ? 'revisado' : 'borrador'}
          </p>
        </div>
        <span className="sp" />
        <a className="btn" href={`#/proyecto/${v.project_id}`}>
          ← Volver a la revisión
        </a>
      </div>
      <Stepper current={4} />

      {prob ? (
        <Notice tone={prob.tone} alert title={prob.title} testId="export-problem">
          {prob.text}
        </Notice>
      ) : null}
      {!ready && p.phase !== 'done' ? (
        <Notice tone="warn" title="Este video no está listo para exportar" testId="export-not-ready">
          Solo se exporta un borrador revisado. Estado actual: {v.status}.
        </Notice>
      ) : null}

      {p.phase === 'done' && p.result ? (
        <div className="card cardp" data-testid="export-done">
          <h2 className="sh">Listo: el video está en la carpeta final</h2>
          <dl className="kv">
            <dt>Video</dt>
            <dd className="mono" data-testid="export-file">
              {p.result.final.rel.replace(/\//g, '\\')}
            </dd>
            <dt>Paquete de edición</dt>
            <dd className="mono">{p.result.package.rel.replace(/\//g, '\\')}</dd>
          </dl>
          <video className="player" controls preload="metadata" src={p.result.final.media_url} aria-label="Video exportado" data-testid="final-player" />
          <h3 className="sh">Qué sigue</h3>
          <ul className="plain">
            <li>Revisa el video final y súbelo tú donde corresponda: el programa no publica nada.</li>
            <li>Si quieres cambiar algo, vuelve a la revisión y arma el borrador otra vez; la versión anterior queda en final\_anteriores.</li>
          </ul>
          <div className="acts">
            <a className="btn pri" href="#/biblioteca" data-testid="back-library">
              Ir a la biblioteca
            </a>
            <a className="btn" href="#/nuevo">
              Otro video
            </a>
          </div>
        </div>
      ) : (
        <div className="exp">
          <div className="card form">
            <div>
              <div className="lbl">Destino</div>
              <div className="pathbox mono" data-testid="export-dest">
                {dest ? `…\\${dest}` : '—'}
              </div>
              <div className="note">El programa te pide confirmar en un cuadro propio antes de escribir ahí.</div>
            </div>
            <fieldset disabled={p.phase === 'working'} className="export-options">
              <legend>Formato del video</legend>
              <label>Perfil
                <select value={profile} data-testid="export-profile" onChange={(e) => setProfile(e.target.value === 'draft' ? 'draft' : 'final')}>
                  <option value="draft">Borrador</option><option value="final">Final</option>
                </select>
              </label>
              <label>Resolución
                <select value={resolution} data-testid="export-resolution" onChange={(e) => setResolution(e.target.value === '720' ? '720' : 'source')}>
                  <option value="source">Mantener resolución del borrador</option><option value="720">720p</option>
                </select>
              </label>
              <label>Cuadros por segundo
                <select value={fps} data-testid="export-fps" onChange={(e) => setFps(e.target.value === '24' ? 24 : 30)}>
                  <option value="24">24 fps</option><option value="30">30 fps</option>
                </select>
              </label>
            </fieldset>
            <div className="chk">
              <span aria-hidden="true">✓</span>
              <div>
                Crear paquete de edición
                <div className="note">Lista de cortes, subtítulos .srt y .ass y la línea de tiempo OpenTimelineIO (.otio) para terminar en Premiere o DaVinci Resolve.</div>
              </div>
            </div>
          </div>
          <div>
            <div className="card cardp">
              <h2 className="sh">Se creará</h2>
              <dl className="kv">
                <dt>Video</dt>
                <dd className="mono">{v.slug}.mp4</dd>
                <dt>Duración</dt>
                <dd className="mono">{v.duration_out !== null ? fmtDuration(v.duration_out) : '—'}</dd>
                <dt>Paquete</dt>
                <dd className="mono">{PACKAGE_FILES.join(' · ')}</dd>
              </dl>
            </div>
            <button type="button" className="btn pri lg wide" disabled={!ready || p.phase === 'working'} aria-busy={p.phase === 'working' || undefined} onClick={() => p.onExport({ profile, resolution, fps })} data-testid="export-now">
              {p.phase === 'working' ? 'Esperando tu confirmación…' : 'Exportar ahora'}
            </button>
            {p.phase === 'working' ? (
              <div className="loading" role="status" data-testid="export-working">
                <progress aria-label="Exportación en curso" />
                Confirma en el cuadro del programa. La exportación termina cuando el video y el paquete estén en la carpeta final.
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  )
}

export function ExportScreen(p: { projectId: string }) {
  const [view, setView] = useState<ProjectView | null>(null)
  const [loadError, setLoadError] = useState<Err>(null)
  const [phase, setPhase] = useState<'idle' | 'working' | 'done'>('idle')
  const [error, setError] = useState<Err>(null)
  const [result, setResult] = useState<Exported | null>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    void window.bmedit.projectGet(p.projectId).then((r) => alive.current && (r.ok ? setView(r.value) : setLoadError(r.error)))
    return () => {
      alive.current = false
    }
  }, [p.projectId])

  const run = async (options: ExportOptions) => {
    setPhase('working')
    setError(null)
    const r = await window.bmedit.exportProject(p.projectId, options) // the main process asks the person first (native dialog)
    if (!alive.current) return
    if (r.ok) {
      setResult(r.value)
      setPhase('done')
    } else {
      setError(r.error)
      setPhase('idle')
    }
  }

  if (!view)
    return (
      <div className="pad narrow">
        <h1 tabIndex={-1} data-testid="screen-title">
          Exportar
        </h1>
        {loadError ? (
          <Notice tone="bad" alert title="No se pudo abrir este video" testId="export-load-error">
            {loadError.message}
          </Notice>
        ) : (
          <div className="loading" role="status">
            <span className="spin" aria-hidden="true" />
            Abriendo el video…
          </div>
        )}
      </div>
    )
  return <ExportView project={view} phase={phase} error={error} result={result} onExport={(options) => void run(options)} />
}
