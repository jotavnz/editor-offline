// Phase 3, task 3.3: the inspector panels of the editor (mockup screens 05-07). Cuts (bring back an automatic cut, even a silence with
// no words; accept or reject a doubtful one), sounds placed by the style (remove, bring back, move; with where each one comes from)
// and the per-clip fixes (turn one off for this clip). The engine validates and saves every change; the draft changes on the rebuild.
import { useState } from 'react'
import type { EditOp, EditPanels, ProposalStatus } from '../../shared/ipc'
import { vclock as clock } from '../lib/timeline'

type Send = (ops: EditOp[]) => Promise<boolean>
const SFX_RULE: Record<string, string> = { hook: 'al aparecer el gancho', cut: 'en un corte', keyword: 'palabra clave', number: 'número', periodic: 'tic periódico' }
const KIND: Record<string, string> = { auto: 'Automático', manual: 'Tuyo', proposal: 'Dudoso' }

function sourceLabel(src: string): string {
  if (src.startsWith('library')) return 'Biblioteca compartida'
  if (src.startsWith('pack') || src.startsWith('style')) return 'Del estilo'
  return src ? 'Del estilo' : '—'
}

export function CutsPanel(p: { panels: EditPanels; editable: boolean; busy: boolean; send: Send; onSeek: (t: number) => void; onDecide: (id: string, s: ProposalStatus) => void }) {
  const cuts = p.panels.cuts
  const removed = cuts.filter((c) => c.kind !== 'proposal' && !c.restored).reduce((s, c) => s + (c.end - c.start), 0)
  return (
    <div data-testid="panel-cuts">
      <p className="cutsum">
        <b>{cuts.filter((c) => c.kind !== 'proposal').length}</b> cortes · <span className="mono">{removed.toFixed(1)} s</span> quitados
      </p>
      {cuts.length === 0 ? <p className="muted">Este borrador no tiene cortes.</p> : null}
      <ul className="cutlist">
        {cuts.map((c, k) => (
          <li key={`${c.kind}-${c.start}-${k}`} className={c.restored ? 'restored' : ''} data-testid={`cut-${k}`} data-kind={c.kind}>
            <button type="button" className="ts mono" onClick={() => p.onSeek(Math.max(0, c.start - 0.5))} aria-label={`Ir a ${clock(c.start)}`}>
              {clock(c.start)}–{clock(c.end)}
            </button>
            <span className={`chip ${c.kind === 'proposal' ? 'warn' : c.kind === 'manual' ? 'acc' : ''}`}>{KIND[c.kind]}</span>
            <div className="why">{c.reason}</div>
            <div className="acts">
              {c.kind === 'proposal' ? (
                <>
                  <button type="button" className="btn sm" aria-pressed={c.status === 'accepted'} disabled={!p.editable || p.busy} onClick={() => c.id && p.onDecide(c.id, 'accepted')} data-testid={`cut-accept-${k}`}>
                    Cortar
                  </button>
                  <button type="button" className="btn sm" aria-pressed={c.status === 'rejected'} disabled={!p.editable || p.busy} onClick={() => c.id && p.onDecide(c.id, 'rejected')} data-testid={`cut-reject-${k}`}>
                    Dejar
                  </button>
                </>
              ) : c.restored ? (
                <button type="button" className="btn sm" disabled={!p.editable || p.busy} onClick={() => void p.send([{ op: 'span.cut', start: c.start, end: c.end }])} data-testid={`cut-again-${k}`}>
                  Volver a cortar
                </button>
              ) : (
                <button type="button" className="btn sm" disabled={!p.editable || p.busy} onClick={() => void p.send([{ op: 'span.restore', start: c.start, end: c.end }])} data-testid={`cut-restore-${k}`}>
                  Recuperar
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function SoundsPanel(p: { panels: EditPanels; editable: boolean; busy: boolean; send: Send; outDuration: number }) {
  const [moveTo, setMoveTo] = useState<Record<number, string>>({})
  const sounds = p.panels.sfx
  return (
    <div data-testid="panel-sfx">
      {sounds.length === 0 ? <p className="muted">El estilo no colocó sonidos en este video.</p> : null}
      <ul className="cutlist">
        {sounds.map((s, k) => {
          const val = moveTo[k] ?? (s.to ?? s.t).toFixed(1)
          const n = Number(val.replace(',', '.'))
          const okMove = Number.isFinite(n) && n >= 0 && n <= Math.max(0, p.outDuration - 0.05)
          return (
            <li key={`${s.on}-${s.t}`} className={s.state === 'removed' ? 'restored' : ''} data-testid={`sfx-${k}`} data-state={s.state}>
              <span className="mono">{clock(s.to ?? s.t)}</span>
              <b>{s.sound}</b>
              <span className="chip">{sourceLabel(s.source)}</span>
              {s.state !== 'on' ? <span className="chip warn">{s.state === 'removed' ? 'Quitado' : 'Movido'}</span> : null}
              <div className="why">
                {SFX_RULE[s.on] ?? s.on}
                {s.gain_db !== null && s.gain_db !== undefined ? ` · ${s.gain_db} dB` : ''}
              </div>
              <div className="acts">
                {s.state === 'removed' ? (
                  <button type="button" className="btn sm" disabled={!p.editable || p.busy} onClick={() => void p.send([{ op: 'sfx.restore', on: s.on as never, t: s.t }])} data-testid={`sfx-restore-${k}`}>
                    Recuperar
                  </button>
                ) : (
                  <>
                    <button type="button" className="btn sm" disabled={!p.editable || p.busy} onClick={() => void p.send([{ op: 'sfx.remove', on: s.on as never, t: s.t }])} data-testid={`sfx-remove-${k}`}>
                      Quitar
                    </button>
                    <label className="sr" htmlFor={`sfx-to-${k}`}>
                      Mover a (segundos del video)
                    </label>
                    <input id={`sfx-to-${k}`} className="mono num" inputMode="decimal" value={val} onChange={(e) => setMoveTo({ ...moveTo, [k]: e.target.value })} aria-invalid={okMove ? undefined : true} data-testid={`sfx-to-${k}`} />
                    <button type="button" className="btn sm" disabled={!p.editable || p.busy || !okMove} onClick={() => void p.send([{ op: 'sfx.move', on: s.on as never, t: s.t, to: n }])} data-testid={`sfx-move-${k}`}>
                      Mover
                    </button>
                  </>
                )}
              </div>
            </li>
          )
        })}
      </ul>
      <p className="note">Solo se usan sonidos con licencia verificada de la biblioteca compartida o del estilo.</p>
    </div>
  )
}

export function FixesPanel(p: { panels: EditPanels; editable: boolean; busy: boolean; send: Send }) {
  const items = p.panels.quality
  return (
    <div data-testid="panel-fixes">
      {items.length === 0 ? <p className="muted">Este borrador no tiene mediciones de luz, color ni voz.</p> : null}
      <ul className="cutlist">
        {items.map((q) => (
          <li key={q.id} data-testid={`fix-${q.id}`}>
            <label className="chk">
              <input
                type="checkbox"
                checked={!q.off}
                disabled={!p.editable || p.busy}
                onChange={(e) => void p.send([{ op: 'quality.set', id: q.id as never, on: e.target.checked }])}
                data-testid={`fix-toggle-${q.id}`}
              />
              <span>
                <b>{q.label}</b> <span className={`chip ${q.applied && !q.off ? 'ok' : ''}`}>{q.off ? 'Apagado en este clip' : q.applied ? 'Aplicado' : 'No hacía falta'}</span>
                <span className="why">{q.reason}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  )
}
