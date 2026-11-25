import { useEffect, useRef, useState } from 'react'
import { isReferenceResult, type BmEvent, type OpenedWorkspace, type ReferenceResult, type StyleItem } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { clipRefusal } from './NewVideo'

const confidence: Record<string, string> = { high: 'Alta', medium: 'Media', low: 'Baja', none: 'Valor por defecto' }

export function StyleCatalog({ styles }: { styles: StyleItem[] }) {
  if (!styles.length) return <p className="muted">No hay estilos disponibles para esta selección.</p>
  return <div className="style-grid" data-testid="style-catalog">
    {styles.map((s) => <article className="card cardp" key={s.style_id}>
      <h2 className="sh">{s.name}</h2>
      <p className="muted">{s.origin === 'app' ? 'Incluido con el programa' : 'Del espacio'} · v{s.version}</p>
      {s.reviewed === false ? <span className="chip warn">Sin revisar</span> : null}
      <ul className="plain">{s.formats.map((f) => <li key={f.format}>{f.label}</li>)}</ul>
    </article>)}
  </div>
}

export function ReferenceFields({ draft }: { draft: ReferenceResult }) {
  return <div className="spaced">
    <h3>Valores del borrador</h3>
    {draft.warnings.map((w, i) => <p className="muted" key={i}>{w}</p>)}
    <div className="table-scroll"><table className="perf-table">
      <caption className="sr">Mediciones del ejemplo y su confianza</caption>
      <thead><tr><th>Campo</th><th>Valor</th><th>Confianza y evidencia</th></tr></thead>
      <tbody>{draft.fields.map((f) => <tr key={f.path}>
        <th scope="row">{f.path}</th>
        <td>{f.value == null ? 'No disponible' : typeof f.value === 'string' ? f.value : JSON.stringify(f.value)}</td>
        <td><b>{confidence[f.confidence] ?? f.confidence}</b><br />{f.evidence}</td>
      </tr>)}</tbody>
    </table></div>
  </div>
}

// Stays subscribed while another screen is open, so a completed analysis is available when the person returns.
export function StylesScreen({ workspace, active }: { workspace: OpenedWorkspace; active: boolean }) {
  const [owner, setOwner] = useState(workspace.kind === 'office' ? workspace.owners[0] ?? '' : '')
  const [styles, setStyles] = useState<StyleItem[] | null>(null)
  const [revision, setRevision] = useState(0)
  const [catalogError, setCatalogError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState<{ pct: number; label: string } | null>(null)
  const [draft, setDraft] = useState<ReferenceResult | null>(null)
  const [saved, setSaved] = useState('')
  const job = useRef<string | null>(null)
  const starting = useRef(false)
  const early = useRef(new Map<string, BmEvent>())
  const alive = useRef(true)
  useEffect(() => {
    if (!active) return
    let current = true
    setCatalogError('')
    setStyles(null)
    void window.bmedit.stylesList(owner || undefined).then((r) => {
      if (current) {
        if (r.ok) setStyles(r.value.styles)
        else setCatalogError(r.error.message)
      }
    })
    return () => { current = false }
  }, [active, owner, revision])

  function receive(e: BmEvent) {
    if (e.type === 'engine') {
      if (e.status.state === 'restarting' || e.status.state === 'down') {
        if (job.current) {
          job.current = null
          setBusy(false)
          setProgress(null)
          setError('El motor se detuvo durante el análisis. Puedes volver a elegir el ejemplo.')
        }
      }
      return
    }
    if (job.current !== e.job) {
      // A very short job can finish before the invoke response supplies its ID.
      if (starting.current && early.current.size < 50) early.current.set(e.job, e)
      return
    }
    if (e.type === 'progress') return setProgress({ pct: e.pct, label: e.label })
    job.current = null
    setBusy(false)
    setProgress(null)
    if (e.type === 'job.done') {
      if (isReferenceResult(e.result)) setDraft(e.result)
      else setError('El motor devolvió un resultado que no corresponde al análisis del ejemplo.')
    }
    if (e.type === 'job.error') setError(e.error.message)
    if (e.type === 'job.cancelled') setError('Se canceló el análisis del ejemplo.')
  }
  useEffect(() => {
    alive.current = true
    const off = window.bmedit.onEvent(receive)
    return () => { alive.current = false; off() }
  }, [])

  async function analyze() {
    setBusy(true)
    setError('')
    const api = window.bmedit
    const r = await api.pickClips()
    if (!alive.current) return
    if (!r.ok) { setError(r.error.message); setBusy(false); return }
    const { clips, rejected } = r.value
    if (clips.length !== 1 || rejected.length) {
      await Promise.all(clips.map((c) => api.forgetClip(c.clip_id)))
      if (rejected.length) setError(clipRefusal(rejected[0]!))
      else if (clips.length > 1) setError('Elige un solo video de ejemplo por análisis.')
      setBusy(false)
      return
    }
    starting.current = true
    early.current.clear()
    const clip = clips[0]!
    const run = await api.styleFromReference({ clip_id: clip.clip_id, owner: owner || undefined })
    if (!run.ok) void api.forgetClip(clip.clip_id)
    starting.current = false
    if (!alive.current) return
    if (!run.ok) { setBusy(false); setError(run.error.message); return }
    job.current = run.value.job_id
    setSaved('')
    setDraft(null)
    setProgress({ pct: 0, label: 'Ejemplo en cola' })
    const queued = early.current.get(run.value.job_id)
    if (queued) receive(queued)
    early.current.clear()
  }
  async function save() {
    if (!draft) return
    setBusy(true)
    setError('')
    const r = await window.bmedit.styleSaveDraft({ style_id: draft.style_id, owner: owner || undefined })
    if (!alive.current) return
    setBusy(false)
    if (!r.ok) return setError(r.error.message)
    setSaved(r.value.location)
    setRevision((n) => n + 1)
  }
  if (!active) return null
  return <div className="pad" data-testid="screen-styles">
    <div className="head"><div><h1 tabIndex={-1} data-testid="screen-title">Estilos</h1>
      <p>Estilos disponibles en {workspace.label}</p></div></div>
    <label className="owner-select">{workspace.kind === 'office' ? 'Marca' : 'Cliente'}
      <select value={owner} disabled={busy} onChange={(e) => { setOwner(e.target.value); setDraft(null); setSaved(''); setError('') }}>
        {workspace.kind === 'agency' ? <option value="">Todo el espacio</option> : null}
        {workspace.owners.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
    {catalogError ? <Notice tone="bad" title="No se pudieron cargar los estilos" actions={<button className="btn sm" onClick={() => setRevision((n) => n + 1)}>Reintentar</button>}>{catalogError}</Notice>
      : styles ? <StyleCatalog styles={styles} /> : <p role="status">Cargando estilos…</p>}
    <section className="card cardp spaced">
      <h2 className="sh">Crear estilo desde un ejemplo</h2>
      <p className="muted">Elige un video para medir sus cortes, textos, sonido y color. Puedes revisar las mediciones antes de guardar el borrador.</p>
      <div className="acts"><button className="btn pri" disabled={busy || (workspace.kind === 'office' && !owner)} onClick={() => void analyze()} data-testid="reference-pick">Elegir video de ejemplo</button>
        {job.current ? <button className="btn" data-testid="reference-cancel" onClick={() => { if (job.current) void window.bmedit.cancelJob(job.current).then((r) => { if (!r.ok && alive.current) setError(r.error.message) }) }}>Cancelar análisis</button> : null}
      </div>
      {progress ? <div role="status"><label htmlFor="reference-progress">{progress.label} · {progress.pct} %</label><progress id="reference-progress" max="100" value={progress.pct} /></div> : null}
      {error ? <Notice alert tone="warn" title="Análisis del ejemplo">{error}</Notice> : null}
      {draft ? <>
        <div className="acts">{saved ? <p role="status" data-testid="reference-saved">Estilo guardado sin revisar en {saved}.</p>
          : <button className="btn" disabled={busy} data-testid="reference-save" onClick={() => void save()}>Guardar borrador sin revisar</button>}</div>
        <ReferenceFields draft={draft} />
      </> : null}
    </section>
  </div>
}
