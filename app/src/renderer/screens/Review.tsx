import { useEffect, useMemo, useRef, useState } from 'react'
import type { ProjectView, ProposalItem, ProxyView } from '../../shared/ipc'
import { PreviewPlayer } from '../components/PreviewPlayer'
import { previewKeep, VirtualTimeline } from '../lib/timeline'
import { Notice } from '../components/Notice'
import { Stepper } from '../components/Stepper'
import { deviceLabel } from '../lib/jobs'
import { RESULT_WORD, checkLabel, decisionStatus, mark, proposalState, stageLabel, summarize, toneOf, verdict } from '../lib/review'
import { fmtDuration } from '../lib/wizard'

type Err = { code: string; message: string } | null
const ICON = { ok: '✓', warn: '!', bad: '✕' } as const
const WAITING = ['new', 'processing']

export function ReviewView(p: {
  project: ProjectView
  busy: boolean
  error: Err
  onDecide: (id: string, status: ProposalItem['status']) => void
  onHook?: (choice: number) => void
  onRerender: () => void
}) {
  const v = p.project
  const player = useRef<HTMLVideoElement>(null)
  const [preview, setPreview] = useState(false)
  const [proxy, setProxy] = useState<ProxyView | null>(null)
  const [proxyError, setProxyError] = useState<Err>(null)
  const [seekTo, setSeekTo] = useState<{ t: number; nonce: number } | null>(null)
  const duration = proxy?.duration ?? v.duration_in ?? 0
  const timeline = useMemo(() => new VirtualTimeline(v.keep), [v.keep])
  const spans = useMemo(() => previewKeep(v.keep, v.proposals, duration), [v.keep, v.proposals, duration])
  useEffect(() => {
    if (!preview || proxy) return
    let active = true
    setProxyError(null)
    void window.bmedit.projectProxy(v.project_id).then((r) => {
      if (active) {
        if (r.ok) setProxy(r.value)
        else setProxyError(r.error)
      }
    })
    return () => { active = false }
  }, [v.project_id, preview, proxy])
  const sum = summarize(v.decisions)
  const verd = verdict(v.checks)
  const exportable = v.status === 'draft' || v.status === 'reviewed'
  const seek = (t: number) => {
    const el = player.current
    if (preview) setSeekTo((previous) => ({ t: timeline.toSource(t), nonce: (previous?.nonce ?? 0) + 1 }))
    else if (el) el.currentTime = t
  }
  const device = v.routing?.devices?.['export'] ?? v.routing?.devices?.['transcribe'] ?? null

  return (
    <div className="pad" data-testid="screen-review" data-status={v.status}>
      <div className="head">
        <div>
          <h1 id="t-review" tabIndex={-1} data-testid="screen-title">
            Revisión antes de exportar
          </h1>
          <p>
            <span data-testid="review-slug">{v.slug}</span> · {v.owner}
            {v.duration_out !== null ? (
              <>
                {' '}
                · duración final <span className="mono" data-testid="review-duration">{mark(v.duration_out)}</span>
              </>
            ) : null}
          </p>
        </div>
        <span className="sp" />
        {exportable ? (
          verd.blocks || v.needs_render ? (
            <button type="button" className="btn pri" disabled aria-describedby="approve-why" data-testid="approve">
              Aprobar y exportar
            </button>
          ) : (
            <a className="btn pri" href={`#/proyecto/${v.project_id}/exportar`} data-testid="approve">
              Aprobar y exportar
            </a>
          )
        ) : null}
      </div>
      <Stepper current={3} />

      {p.error ? (
        <Notice tone="bad" alert title="No se pudo completar la acción" testId="review-error">
          {p.error.message}
        </Notice>
      ) : null}

      {WAITING.includes(v.status) ? (
        <Notice tone="warn" title={v.status === 'processing' ? 'Este video todavía se está procesando' : 'Este video todavía no tiene borrador'} testId="review-waiting" actions={<a className="btn sm" href={v.status === 'processing' ? '#/procesando' : '#/nuevo'}>{v.status === 'processing' ? 'Ver progreso' : 'Nuevo video'}</a>}>
          {v.status === 'processing' ? 'Cuando termine, la revisión aparece aquí.' : 'Se creó la carpeta pero el procesamiento no terminó. El clip original sigue copiado.'}
        </Notice>
      ) : null}

      {v.fallbacks.length ? (
        <Notice tone="warn" title="La tarjeta de video falló en una etapa: se usó el procesador" testId="gpu-fallback">
          {v.fallbacks[0]}
        </Notice>
      ) : null}

      {v.draft ? (
        <>
          <div className={`verdict ${verd.tone}`} role="status" data-testid="verdict" data-tone={verd.tone}>
            <span className={`lt ${verd.tone}`} aria-hidden="true">
              {ICON[verd.tone]}
            </span>
            <div id="approve-why">
              <div className="t">{v.needs_render ? 'Hay decisiones nuevas sin aplicar' : verd.title}</div>
              <div className="faint">{v.needs_render ? 'Vuelve a armar el borrador para que el video y las reglas reflejen tus decisiones.' : verd.detail}</div>
            </div>
          </div>

          <div className="rev">
            <div>
              <div className="card">
                <div className="preview-heading pad-h">
                  <h2 className="sh">{preview ? 'Vista previa de cortes' : 'Borrador'}</h2>
                  <a className="btn sm" href={`#/proyecto/${v.project_id}/editar`} data-testid="open-editor">
                    Corregir en el editor
                  </a>
                  <button type="button" className="btn sm" aria-pressed={preview} onClick={() => setPreview(!preview)} data-testid="preview-toggle">
                    {preview ? 'Ver borrador renderizado' : 'Vista previa de cortes'}
                  </button>
                </div>
                {preview ? proxy ? (
                  <PreviewPlayer proxyUrl={proxy.media_url} draftUrl={v.draft.media_url} keep={spans} draftKeep={v.keep} sourceDuration={duration} fps={proxy.fps ?? 30} label="Vista previa de cortes" seek={seekTo} />
                ) : proxyError ? (
                  <Notice tone="warn" title="Vista previa no disponible">{proxyError.message}</Notice>
                ) : <div className="loading" role="status">Preparando el video de vista previa…</div> : (
                <div className="playerbox">
                  <video ref={player} className="player" controls preload="metadata" playsInline src={v.draft.media_url} poster={v.poster_url ?? undefined} aria-label="Borrador del video" data-testid="draft-player" />
                </div>)}
              </div>

              <div className="card spaced">
                <h2 className="sh pad-h">Hoja de contactos · una imagen cada 3 s</h2>
                {v.contact_sheet.length ? (
                  <div className="sheet" data-testid="contact-sheet">
                    {v.contact_sheet.map((c) => (
                      <button key={c.t} type="button" className="f" onClick={() => seek(c.t)} aria-label={`Ir al segundo ${c.t} del borrador`} data-testid="contact-frame">
                        <img src={c.media_url} alt="" />
                        <small>{fmtDuration(c.t)}</small>
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="muted pad-h" data-testid="no-sheet">
                    No se pudo generar la hoja de contactos.
                  </p>
                )}
              </div>
            </div>

            <div>
              <div className="card" role="list" aria-label="Reglas del estilo">
                <h2 className="sh pad-h">
                  Reglas del estilo{' '}
                  {verd.tone !== 'ok' ? (
                    <span className={`chip ${verd.tone}`}>{verd.tone === 'bad' ? 'Error' : 'Por resolver'}</span>
                  ) : null}
                </h2>
                {v.checks.map((c) => {
                  const tone = toneOf(c.status)
                  return (
                    <div key={c.check} role="listitem" className="rule" data-testid="rule" data-status={c.status}>
                      <span className={`lt ${tone}`} aria-hidden="true">
                        {ICON[tone]}
                      </span>
                      <div>
                        <div>{checkLabel(c.check)}</div>
                        {c.detail ? <div className="faint">{c.detail}</div> : null}
                      </div>
                      <span className={`res ${tone}`}>{RESULT_WORD[tone]}</span>
                    </div>
                  )
                })}
                <p className="note pad-h">Amarillo no bloquea. Rojo bloquea la exportación hasta que se corrija.</p>
              </div>

              <div className="card spaced" data-testid="proposals">
                <h2 className="sh pad-h">
                  Cortes dudosos <span className="chip">{v.proposals.length}</span>
                </h2>
                {v.proposals.length === 0 ? (
                  <p className="muted pad-h">No hubo cortes dudosos: todo lo que se cortó estaba claro.</p>
                ) : (
                  <ul className="props">
                    {v.proposals.map((x) => (
                      <li key={x.id} className="prop" data-testid="proposal" data-status={x.status}>
                        <div>
                          <b className="mono">{mark(x.start)}</b>
                          <span className="faint"> a </span>
                          <b className="mono">{mark(x.end)}</b>
                          <span className="chip">{Math.round(x.confidence * 100)} % seguro</span>
                          <span className={`chip ${x.status === 'accepted' ? 'ok' : x.status === 'rejected' ? 'bad' : 'warn'}`} data-testid="proposal-state">
                            {proposalState(x)}
                          </span>
                        </div>
                        <div className="faint">{x.reason}</div>
                        <div className="acts" role="group" aria-label={`Decidir el corte ${x.id}`}>
                          <button type="button" className="btn sm" aria-pressed={x.status === 'accepted'} disabled={p.busy} onClick={() => p.onDecide(x.id, x.status === 'accepted' ? 'proposed' : 'accepted')} data-testid="proposal-accept">
                            Aceptar corte
                          </button>
                          <button type="button" className="btn sm" aria-pressed={x.status === 'rejected'} disabled={p.busy} onClick={() => p.onDecide(x.id, x.status === 'rejected' ? 'proposed' : 'rejected')} data-testid="proposal-reject">
                            Rechazar
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
                {v.needs_render ? (
                  <div className="pad-h rerender">
                    <p className="muted">Aceptar quita ese tramo; rechazar lo deja. El borrador se arma de nuevo con tus decisiones.</p>
                    <button type="button" className="btn pri" disabled={p.busy} onClick={p.onRerender} data-testid="rerender">
                      Aplicar y volver a armar
                    </button>
                  </div>
                ) : null}
              </div>

              {v.hook_on_screen && v.hook?.candidates.length ? (
                <section className="card cardp spaced" aria-label="Ganchos propuestos">
                  <h2 className="sh">Gancho de apertura</h2>
                  <div className="hook-list">
                    {v.hook.candidates.slice(0, 3).map((candidate, i) => (
                      <button className="btn" type="button" key={i} data-testid="hook-choice" aria-pressed={candidate.text === v.hook?.text}
                        disabled={p.busy || (!exportable && v.status !== 'exported')} onClick={() => p.onHook?.(i)}>
                        <b>{candidate.text}</b>{candidate.reason ? <small>{candidate.reason}</small> : null}
                      </button>
                    ))}
                  </div>
                </section>
              ) : null}
              <div className="card spaced">
                <h2 className="sh pad-h">Lo que hizo el programa</h2>
                <ul className="decisions" data-testid="summary">
                  <li>
                    <b>{sum.cuts} {sum.cuts === 1 ? 'corte' : 'cortes'}</b> aplicados (silencios, muletillas, tomas repetidas)
                  </li>
                  <li>
                    <b>{sum.proposed} por decidir</b> arriba
                  </li>
                  {v.hook?.text ? (
                    <li>
                      <b>Gancho</b> {v.hook.source === 'manual' ? 'escrito por ti' : v.hook.source === 'chosen' ? 'elegido por ti' : 'elegido por el programa'}: <span data-testid="hook-text">{v.hook.text}</span>
                    </li>
                  ) : null}
                  <li>
                    <b>{sum.highlights} {sum.highlights === 1 ? 'resaltado' : 'resaltados'}</b> de palabras clave, {sum.sfx} {sum.sfx === 1 ? 'sonido' : 'sonidos'}, {sum.corrections} {sum.corrections === 1 ? 'corrección' : 'correcciones'} de imagen o voz
                  </li>
                  {device ? (
                    <li>
                      <b>Trabajó con</b> {deviceLabel(device)}
                      {v.routing?.label ? ` (modo ${v.routing.label})` : ''}
                    </li>
                  ) : null}
                </ul>
                <details className="det pad-h">
                  <summary>Ver cada decisión ({v.decisions.length})</summary>
                  <ul className="plain" data-testid="decisions">
                    {v.decisions.map((d, i) => (
                      <li key={i} data-testid="decision">
                        <span className="chip">{stageLabel(d.stage)}</span> {d.start !== undefined ? <span className="mono">{mark(d.start)} </span> : null}
                        <span>{d.reason ?? d.kind ?? ''}</span> <span className="faint">· {decisionStatus(d.status)}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              </div>
            </div>
          </div>
          {v.warnings.length ? (
            <div className="card spaced" data-testid="warnings">
              <h2 className="sh pad-h">Avisos</h2>
              <ul className="plain pad-h">
                {v.warnings.map((w, i) => (
                  <li key={i} className="faint">
                    {w}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  )
}

/** Container: loads the project (and again when a re-render of it finishes), applies decisions and starts the re-render. */
export function ReviewScreen(p: { projectId: string; tick: number; onRerendered: (projectId: string, slug: string, jobId: string) => void }) {
  const [view, setView] = useState<ProjectView | null>(null)
  const [error, setError] = useState<Err>(null)
  const [busy, setBusy] = useState(false)
  const seq = useRef(0)

  useEffect(() => {
    const my = ++seq.current
    setError(null)
    void window.bmedit.projectGet(p.projectId).then((r) => {
      if (my !== seq.current) return
      if (r.ok) setView(r.value)
      else setError(r.error)
    })
  }, [p.projectId, p.tick])

  const decide = async (id: string, status: ProposalItem['status']) => {
    if (!view) return
    setBusy(true)
    setError(null)
    const r = await window.bmedit.decideProposals(view.project_id, [{ id, status }])
    if (r.ok) setView((cur) => (cur ? { ...cur, proposals: r.value.proposals, needs_render: r.value.needs_render } : cur))
    else setError(r.error)
    setBusy(false)
  }
  const chooseHook = async (choice: number) => {
    if (!view) return
    setBusy(true)
    setError(null)
    const r = await window.bmedit.chooseHook(view.project_id, choice)
    if (r.ok) setView((cur) => cur && cur.hook ? { ...cur, hook: { ...cur.hook, ...r.value.hook }, needs_render: r.value.needs_render } : cur)
    else setError(r.error)
    setBusy(false)
  }
  const rerender = async () => {
    if (!view) return
    setBusy(true)
    setError(null)
    const r = await window.bmedit.rerenderProject(view.project_id)
    setBusy(false)
    if (r.ok) p.onRerendered(view.project_id, view.slug, r.value.job_id)
    else setError(r.error)
  }

  if (!view)
    return (
      <div className="pad" data-testid="screen-review-loading">
        <h1 tabIndex={-1} data-testid="screen-title">
          Revisión antes de exportar
        </h1>
        {error ? (
          <Notice tone="bad" alert title="No se pudo abrir este video" testId="review-load-error" actions={<a className="btn sm" href="#/biblioteca">Volver a la biblioteca</a>}>
            {error.message}
          </Notice>
        ) : (
          <div className="loading" role="status">
            <span className="spin" aria-hidden="true" />
            Abriendo el video…
          </div>
        )}
      </div>
    )
  return <ReviewView project={view} busy={busy} error={error} onDecide={(id, s) => void decide(id, s)} onHook={(choice) => void chooseHook(choice)} onRerender={() => void rerender()} />
}
