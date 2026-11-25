// Phase 3, task 3.2: the corrector editor (mockup screen 05). The engine owns the edits (edit.get/apply/undo/redo, task 3.1); this
// screen mirrors its answer. Click a word to cut it (or bring it back), Shift+click cuts a range, the inspector corrects the selected
// word without moving its times, I/O mark a stretch on the preview and "Cortar tramo" removes the words inside it. Every change is
// saved by the engine at once (atomic); the draft is rebuilt on request.
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import type { EditOp, EditView, EditWord, ExactView, ProjectView, ProposalStatus, ProxyView } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { CutsPanel, FixesPanel, SoundsPanel } from './EditorPanels'
import { PreviewPlayer } from '../components/PreviewPlayer'
import { VirtualTimeline, vclock as clock } from '../lib/timeline'
import { wordsInRange, wordClass, WORD_STATE_LABEL } from '../lib/editor'

type Err = { code: string; message: string } | null
type Tab = 'word' | 'cuts' | 'sfx' | 'fixes'
const TABS: Array<[Tab, string]> = [['word', 'Palabra'], ['cuts', 'Cortes'], ['sfx', 'Sonidos'], ['fixes', 'Arreglos']]

export function EditorScreen(p: { projectId: string; tick: number; onRerendered: (projectId: string, slug: string, jobId: string) => void; onReview: () => void }) {
  const [project, setProject] = useState<ProjectView | null>(null)
  const [view, setView] = useState<EditView | null>(null)
  const [proxy, setProxy] = useState<ProxyView | null>(null)
  const [error, setError] = useState<Err>(null)
  const [busy, setBusy] = useState(false)
  const [sel, setSel] = useState<number | null>(null)
  const [anchor, setAnchor] = useState<{ i: number } | null>(null)
  const [fix, setFix] = useState('')
  const [fixErr, setFixErr] = useState<string | null>(null)
  const [seek, setSeek] = useState<{ t: number; nonce: number } | null>(null)
  const [now, setNow] = useState(0)
  const [mark, setMark] = useState<{ in: number | null; out: number | null }>({ in: null, out: null })
  const [saved, setSaved] = useState<string>('Sin cambios')
  const [tab, setTab] = useState<Tab>('word')
  const [exact, setExact] = useState<ExactView | null>(null)
  const [exactBusy, setExactBusy] = useState(false)

  const load = useCallback(async () => {
    const [g, e] = await Promise.all([window.bmedit.projectGet(p.projectId), window.bmedit.editGet(p.projectId)])
    if (!g.ok) return setError(g.error)
    if (!e.ok) return setError(e.error)
    setProject(g.value)
    setView(e.value)
    setError(null)
  }, [p.projectId])

  useEffect(() => {
    void load()
  }, [load, p.tick])
  useEffect(() => {
    void window.bmedit.projectProxy(p.projectId).then((r) => (r.ok ? setProxy(r.value) : setError(r.error)))
  }, [p.projectId])

  // Changes go to the engine one after another, each with the latest revision: a quick second click is queued, never lost.
  const rev = useRef<number | null>(null)
  const latest = useRef<EditView | null>(null)
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  useEffect(() => {
    if (view) {
      rev.current = view.rev
      latest.current = view
    }
  }, [view])
  const send = useCallback(
    (what: EditOp[] | ((v: EditView) => EditOp[])): Promise<boolean> => {
      const run = async (): Promise<boolean> => {
        if (rev.current === null || !latest.current) return false
        const ops = typeof what === 'function' ? what(latest.current) : what   // decided on the newest state, not on a stale click
        setBusy(true)
        const r = await window.bmedit.editApply(p.projectId, rev.current, ops)
        setBusy(false)
        if (!r.ok) {
          if (r.error.code === 'E_CONFLICT') void load()
          setError(r.error)
          return false
        }
        rev.current = r.value.rev
        latest.current = r.value
        setError(null)
        setView(r.value)
        setSaved('Guardado automáticamente')
        return true
      }
      const next = queue.current.then(run, run)
      queue.current = next
      return next
    },
    [p.projectId, load]
  )
  const step = useCallback(
    (dir: 'undo' | 'redo'): Promise<unknown> => {
      const run = async () => {
        const r = dir === 'undo' ? await window.bmedit.editUndo(p.projectId) : await window.bmedit.editRedo(p.projectId)
        if (!r.ok) return setError(r.error)
        rev.current = r.value.rev
        latest.current = r.value
        setError(null)
        setView(r.value)
        setSaved(dir === 'undo' ? 'Deshecho y guardado' : 'Rehecho y guardado')
      }
      const next = queue.current.then(run, run)
      queue.current = next
      return next
    },
    [p.projectId]
  )

  const words = view?.words ?? []
  const selWord = sel !== null ? words[sel] ?? null : null
  useEffect(() => {
    setFix(selWord?.text ?? '')
    setFixErr(null)
  }, [selWord?.i, selWord?.text])

  const isCut = (w: EditWord) => w.state === 'cut' || w.state === 'cut_manual'
  const onWord = (w: EditWord, shift: boolean) => {
    setSel(w.i)
    setSeek({ t: w.start, nonce: Date.now() })
    if (shift && anchor !== null) {
      // the range takes the state the anchor word got with its own click
      const a = anchor
      void send((v) => [{ op: isCut(v.words[a.i]!) ? 'words.cut' : 'words.restore', from: Math.min(a.i, w.i), to: Math.max(a.i, w.i) }])
      setAnchor(null)
      return
    }
    setAnchor({ i: w.i })
    void send((v) => [{ op: isCut(v.words[w.i]!) ? 'words.restore' : 'words.cut', from: w.i, to: w.i }])
  }
  const correct = async (e: FormEvent) => {
    e.preventDefault()
    if (!selWord) return
    const t = fix.trim()
    if (!t || t.length > 60) return setFixErr('La palabra debe tener entre 1 y 60 caracteres.')
    if (/\s/.test(t)) return setFixErr('Escribe una sola palabra; para cambiar una frase, corrige palabra por palabra.')
    if (await send([{ op: 'word.text', i: selWord.i, text: t }])) setFixErr(null)
  }
  const cutMarked = () => {
    if (mark.in === null || mark.out === null) return
    const r = wordsInRange(words, Math.min(mark.in, mark.out), Math.max(mark.in, mark.out))
    if (!r) return setError({ code: 'E_EDIT', message: 'No hay palabras entre la entrada y la salida marcadas.' })
    void send([{ op: 'words.cut', from: r[0], to: r[1] }]).then((ok) => ok && setMark({ in: null, out: null }))
  }

  // keyboard: Ctrl+Z / Ctrl+Y (or Ctrl+Shift+Z), I and O mark on the preview, Supr cuts the selected word
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')) return
      const k = e.key.toLowerCase()
      if ((e.ctrlKey || e.metaKey) && k === 'z') {
        e.preventDefault()
        void step(e.shiftKey ? 'redo' : 'undo')
      } else if ((e.ctrlKey || e.metaKey) && k === 'y') {
        e.preventDefault()
        void step('redo')
      } else if (!e.ctrlKey && !e.metaKey && !e.altKey && k === 'i') setMark((m) => ({ ...m, in: now }))
      else if (!e.ctrlKey && !e.metaKey && !e.altKey && k === 'o') setMark((m) => ({ ...m, out: now }))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [step, now])

  const decide = async (id: string, status: ProposalStatus) => {
    const r = await window.bmedit.decideProposals(p.projectId, [{ id, status }])
    if (!r.ok) return setError(r.error)
    await load()
    setSaved('Guardado automáticamente')
  }

  // 3.4: render 5 s of the OUTPUT from where the preview is, with the real engine and the current edits (the draft is not touched)
  const seeExact = async () => {
    if (!view) return
    const at = new VirtualTimeline(view.keep).toVirtual(now)
    setExactBusy(true)
    setExact(null)
    const r = await window.bmedit.projectExact(p.projectId, Math.max(0, at), 5)
    setExactBusy(false)
    if (!r.ok) return setError(r.error)
    setError(null)
    setExact(r.value)
  }

  const rerender = async () => {
    if (!project) return
    setBusy(true)
    const r = await window.bmedit.rerenderProject(project.project_id)
    setBusy(false)
    if (!r.ok) return setError(r.error)
    p.onRerendered(project.project_id, project.slug, r.value.job_id)
  }

  const keep = useMemo(() => (view ? view.keep : []), [view])
  const cutCount = words.filter((w) => w.state === 'cut_manual').length
  if (!project || !view)
    return (
      <div className="pad">
        <h1 tabIndex={-1} data-testid="screen-title">
          Editor
        </h1>
        {error ? (
          <Notice tone="bad" alert title="No se pudo abrir el editor" testId="editor-error">
            {error.message}
          </Notice>
        ) : (
          <div className="loading" role="status">
            <span className="spin" aria-hidden="true" />
            Abriendo el proyecto…
          </div>
        )}
      </div>
    )
  const editable = ['draft', 'reviewed', 'exported'].includes(project.status)
  const duration = proxy?.duration ?? project.source?.duration ?? 0
  return (
    <div className="editor" data-testid="screen-editor">
      <div className="ed-bar">
        <button type="button" className="btn ghost sm" onClick={p.onReview} data-testid="editor-back">
          ← Revisión
        </button>
        <h1 tabIndex={-1} data-testid="screen-title" className="ed-title">
          Editor · <span className="mono">{project.slug}</span>
        </h1>
        <span className="chip warn">{project.status === 'exported' ? 'Exportado' : 'Borrador'}</span>
        <span className="sp" />
        <span className="faint" role="status" data-testid="editor-saved">
          {busy ? 'Guardando…' : saved}
        </span>
        <button type="button" className="btn sm" disabled={!view.can_undo || busy} onClick={() => void step('undo')} data-testid="editor-undo" title="Deshacer (Ctrl+Z)">
          ↶ Deshacer
        </button>
        <button type="button" className="btn sm" disabled={!view.can_redo || busy} onClick={() => void step('redo')} data-testid="editor-redo" title="Rehacer (Ctrl+Y)">
          ↷ Rehacer
        </button>
        {view.needs_render ? (
          <button type="button" className="btn pri sm" disabled={busy || !editable} onClick={() => void rerender()} data-testid="editor-rerender">
            Rearmar el borrador
          </button>
        ) : (
          <button type="button" className="btn pri sm" onClick={p.onReview} data-testid="editor-review">
            Revisar y exportar →
          </button>
        )}
      </div>
      {error ? (
        <div className="ed-msg">
          <Notice tone="bad" alert title={error.code === 'E_CONFLICT' ? 'El proyecto cambió' : 'No se pudo hacer ese cambio'} testId="editor-error">
            {error.message}
          </Notice>
        </div>
      ) : null}
      {!editable ? (
        <div className="ed-msg">
          <Notice tone="warn" title="Este video se está procesando">
            Espera a que termine para editarlo.
          </Notice>
        </div>
      ) : null}
      <div className="ed-grid">
        <section className="ed-text" aria-labelledby="ed-text-h">
          <h2 id="ed-text-h" className="sh">
            Transcripción
          </h2>
          <div className="ed-legend" aria-hidden="true">
            <span className="w cut_manual">este</span> cortada <span className="w proposed">eh</span> dudosa <span className="w restored">sol</span> recuperada
          </div>
          <p className="note">Clic en una palabra la corta; otro clic la recupera. Mayús+clic corta un tramo. Ctrl+Z deshace.</p>
          {words.length === 0 ? (
            <p className="muted">Este video no tiene transcripción para editar.</p>
          ) : (
            <div className="ed-words" data-testid="editor-words">
              {words.map((w) => (
                <button
                  key={w.i}
                  type="button"
                  className={wordClass(w, sel === w.i)}
                  disabled={!editable}
                  aria-pressed={isCut(w)}
                  aria-label={`${w.text}, ${WORD_STATE_LABEL[w.state]}${w.edited ? ', corregida' : ''}`}
                  title={`${clock(w.start)} · ${WORD_STATE_LABEL[w.state]}`}
                  onClick={(e) => onWord(w, e.shiftKey)}
                  data-testid={`word-${w.i}`}
                  data-state={w.state}
                >
                  {w.text}
                </button>
              ))}
            </div>
          )}
        </section>
        <section className="ed-stage" aria-label="Vista previa">
          {proxy ? (
            <PreviewPlayer proxyUrl={proxy.media_url} draftUrl={null} keep={keep} draftKeep={keep} sourceDuration={duration} fps={proxy.fps ?? 30} label="Vista previa del editor" seek={seek} onTime={setNow} />
          ) : (
            <div className="loading" role="status">
              <span className="spin" aria-hidden="true" />
              Preparando la vista previa…
            </div>
          )}
          <div className="ed-marks">
            <span className="chip">
              Entrada <b className="mono" data-testid="mark-in">{mark.in === null ? '—' : clock(mark.in)}</b>
            </span>
            <span className="chip">
              Salida <b className="mono" data-testid="mark-out">{mark.out === null ? '—' : clock(mark.out)}</b>
            </span>
            <button type="button" className="btn sm" disabled={mark.in === null || mark.out === null || busy || !editable} onClick={cutMarked} data-testid="cut-marked">
              Cortar tramo
            </button>
            <span className="faint">
              <kbd>I</kbd> <kbd>O</kbd> marcan entrada y salida
            </span>
            <button type="button" className="btn sm" disabled={exactBusy || !editable} aria-busy={exactBusy || undefined} onClick={() => void seeExact()} data-testid="see-exact">
              {exactBusy ? 'Renderizando 5 s…' : 'Ver exacto (5 s)'}
            </button>
          </div>
          {exact ? (
            <div className="exact card" data-testid="exact-panel">
              <div className="row2">
                <b>
                  Vista exacta · <span className="mono">{clock(exact.start)}–{clock(exact.start + exact.duration)}</span>
                </b>
                <button type="button" className="btn ghost sm" onClick={() => setExact(null)} data-testid="exact-close">
                  Cerrar
                </button>
              </div>
              <video className="player" controls autoPlay playsInline src={exact.media_url} aria-label="Vista exacta de 5 segundos" data-testid="exact-video" />
              <div className="note">Renderizada por el motor con tus cambios en {exact.elapsed_s.toFixed(1)} s. El borrador no cambió.</div>
            </div>
          ) : null}
        </section>
        <aside className="ed-side" aria-label="Inspector">
          <div className="tabs" role="tablist" aria-label="Paneles del inspector">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" role="tab" id={`tab-${id}`} aria-selected={tab === id} aria-controls={`tp-${id}`} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)} data-testid={`tab-${id}`}>
                {label}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`tp-${tab}`} aria-labelledby={`tab-${tab}`} className="tp">
            {tab === 'word' ? (
              <>
          {selWord ? (
            <form onSubmit={(e) => void correct(e)} data-testid="word-fix-form">
              <span className="chip acc">
                Palabra {selWord.i + 1} · {clock(selWord.start)} → {clock(selWord.end)}
              </span>
              <label htmlFor="word-fix" className="mt">
                Corregir la palabra (los tiempos no cambian)
              </label>
              <input id="word-fix" value={fix} maxLength={60} onChange={(e) => setFix(e.target.value)} aria-invalid={fixErr ? true : undefined} disabled={!editable} data-testid="word-fix" />
              {fixErr ? <div className="err">{fixErr}</div> : <div className="note">Para marcas mal escuchadas: «rasasi» → «Rasasi».</div>}
              <div className="acts">
                <button type="submit" className="btn sm" disabled={busy || !editable || fix.trim() === selWord.text} data-testid="word-fix-save">
                  Guardar corrección
                </button>
              </div>
            </form>
          ) : (
            <p className="muted">Elige una palabra de la transcripción para corregirla.</p>
          )}
          <dl className="kv ed-kv">
            <dt>Cortes tuyos</dt>
            <dd data-testid="editor-manual-count">{cutCount} palabra(s)</dd>
            <dt>Duración con cortes</dt>
            <dd className="mono" data-testid="editor-duration">{clock(keep.reduce((s, k) => s + (k.end - k.start), 0))}</dd>
            <dt>Borrador</dt>
            <dd data-testid="editor-render-state">{view.needs_render ? 'Falta rearmar con tus cambios' : 'Al día'}</dd>
          </dl>
              </>
            ) : tab === 'cuts' ? (
              <CutsPanel panels={view.panels} editable={editable} busy={busy} send={send} onSeek={(t) => setSeek({ t, nonce: Date.now() })} onDecide={(id, st) => void decide(id, st)} />
            ) : tab === 'sfx' ? (
              <SoundsPanel panels={view.panels} editable={editable} busy={busy} send={send} outDuration={keep.reduce((s2, k) => s2 + (k.end - k.start), 0)} />
            ) : (
              <FixesPanel panels={view.panels} editable={editable} busy={busy} send={send} />
            )}
          </div>
        </aside>
      </div>
    </div>
  )
}
