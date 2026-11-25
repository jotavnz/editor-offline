import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ClipRejected, ClipView, OpenedWorkspace, StyleItem, SystemInfo } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { Stepper } from '../components/Stepper'
import { fmtDuration, fmtSize, folderName, nameProblem, slugify, videoNames } from '../lib/wizard'

type Err = { code: string; message: string } | null
export interface StartedJob {
  job_id: string
  slug: string
}

/** Why a clip was refused, in words a person can act on. */
export function clipRefusal(r: ClipRejected): string {
  if (r.error.code === 'E_MEDIA' || r.error.code === 'E_TOOL') return 'Este archivo no es un video que el editor pueda leer. Prueba con un mp4, mov, mkv o webm.'
  if (r.error.code === 'E_NOT_FOUND') return 'No se encontró el archivo. ¿Se movió o se borró?'
  return r.error.message
}

const FORMAT_HINT: Record<string, string> = {
  hablado: 'Persona frente a cámara'
}

/** Reference drafts must be reviewed before they can be used for a new video. */
export function usableStyles(styles: StyleItem[]): StyleItem[] {
  return styles.filter((s) => s.reviewed !== false)
}

function Phone() {
  return (
    <svg viewBox="0 0 60 70" aria-hidden="true" focusable="false">
      <rect x="18" y="4" width="24" height="62" rx="5" fill="none" stroke="currentColor" strokeWidth="2" />
      <circle cx="30" cy="22" r="5" fill="currentColor" opacity=".5" />
      <rect x="23" y="38" width="14" height="4" rx="2" fill="var(--hook)" />
    </svg>
  )
}

export function NewVideoScreen(p: {
  workspace: OpenedWorkspace
  onStart: (jobs: StartedJob[]) => void
  now?: () => Date
}) {
  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [clips, setClips] = useState<ClipView[]>([])
  const [rejected, setRejected] = useState<ClipRejected[]>([])
  const [checking, setChecking] = useState(false)
  const [over, setOver] = useState(false)
  const [name, setName] = useState('')
  const [touched, setTouched] = useState(false)
  const [owner, setOwner] = useState(p.workspace.owners[0] ?? '')
  const [styles, setStyles] = useState<StyleItem[] | null>(null)
  const [stylesError, setStylesError] = useState<Err>(null)
  const [styleId, setStyleId] = useState('')
  const [format, setFormat] = useState('')
  const [system, setSystem] = useState<SystemInfo | null>(null)
  const [mode, setMode] = useState('')
  const [assist, setAssist] = useState(false)
  const [starting, setStarting] = useState(false)
  const [startError, setStartError] = useState<Err>(null)
  const ownerWord = p.workspace.kind === 'office' ? 'Marca' : 'Cliente'

  useEffect(() => {
    let alive = true
    void window.bmedit.systemInfo().then((r) => {
      if (!alive || !r.ok) return
      setSystem(r.value)
      setMode((m) => m || r.value.settings.performance_mode)
    })
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    if (!owner) return
    let alive = true
    setStyles(null)
    setStylesError(null)
    setStyleId('')
    setFormat('')
    void window.bmedit.stylesList(owner).then((r) => {
      if (!alive) return
      if (!r.ok) return setStylesError(r.error), setStyles([])
      const available = usableStyles(r.value.styles)
      setStyles(available)
      setStyleId(available[0]?.style_id ?? '')
    })
    return () => {
      alive = false
    }
  }, [owner])

  const style = styles?.find((s) => s.style_id === styleId)
  useEffect(() => {
    if (style && !style.formats.some((f) => f.format === format)) setFormat(style.formats[0]?.format ?? '')
  }, [style, format])

  const intake = useCallback(async (run: () => Promise<{ ok: true; value: { clips: ClipView[]; rejected: ClipRejected[]; canceled: boolean } } | { ok: false; error: { code: string; message: string } }>) => {
    setChecking(true)
    const r = await run()
    setChecking(false)
    if (!r.ok) return setRejected((x) => [...x, { name: 'archivo', error: r.error }])
    setRejected(r.value.rejected)
    if (r.value.clips.length) setClips((cur) => [...cur, ...r.value.clips.filter((c) => !cur.some((k) => k.clip_id === c.clip_id))])
  }, [])

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setOver(false)
    const files = Array.from(e.dataTransfer?.files ?? [])
    if (files.length) void intake(() => window.bmedit.dropClips(files))
  }

  const remove = (c: ClipView) => {
    setClips((cur) => cur.filter((k) => k.clip_id !== c.clip_id))
    void window.bmedit.forgetClip(c.clip_id)
  }

  const slug = slugify(name)
  const nameErr = touched ? nameProblem(name) : null
  const noModel = system ? system.hardware.backends['faster-whisper-cpu'] === false && system.hardware.backends['whisper-cpp-vulkan'] !== true : false
  const why = useMemo(() => {
    if (clips.length === 0) return 'Falta al menos un clip.'
    if (nameProblem(name)) return 'Falta el nombre del video.'
    if (!owner) return `Falta elegir ${ownerWord === 'Marca' ? 'la marca' : 'el cliente'}.`
    if (!style || !style.formats.some((f) => f.format === format)) return 'Falta elegir el estilo y el formato.'
    if (noModel) return 'Falta el modelo de transcripción en esta PC.'
    return null
  }, [clips.length, name, owner, ownerWord, style, format, noModel])

  const start = async () => {
    setTouched(true)
    if (why) {
      setStep(clips.length === 0 ? 1 : nameProblem(name) || !owner ? 2 : 3)
      return
    }
    setStarting(true)
    setStartError(null)
    const names = videoNames(slug, clips.length)
    const started: StartedJob[] = []
    for (const [i, c] of clips.entries()) {
      const r = await window.bmedit.startAuto({ clip_id: c.clip_id, owner, name: names[i]!, style: styleId, format, ...(mode ? { mode: mode as never } : {}), ...(assist ? { assist: true } : {}) })
      if (!r.ok) {
        setStartError(r.error)
        break
      }
      started.push({ job_id: r.value.job_id, slug: names[i]! })
      setClips((cur) => cur.filter((k) => k.clip_id !== c.clip_id))
    }
    setStarting(false)
    if (started.length) p.onStart(started)
  }

  const stepBtn = (n: 1 | 2 | 3, label: string, ready: boolean) => (
    <li key={n}>
      <button type="button" className={`wstep${step === n ? ' on' : ready ? ' done' : ''}`} aria-current={step === n ? 'step' : undefined} onClick={() => setStep(n)} data-testid={`wstep-${n}`}>
        <b aria-hidden="true">{ready && step !== n ? '✓' : n}</b>
        {label}
      </button>
    </li>
  )

  const today = (p.now ?? (() => new Date()))()
  return (
    <div className="pad narrow" data-testid="screen-new">
      <div className="head">
        <div>
          <h1 id="t-new" tabIndex={-1} data-testid="screen-title">
            Nuevo video
          </h1>
          <p>Suelta tus clips y pulsa un botón: el programa edita con el estilo y tú revisas.</p>
        </div>
      </div>
      <Stepper current={1} />
      <ol className="wsteps" aria-label="Pasos del asistente">
        {stepBtn(1, 'Tus clips', clips.length > 0)}
        {stepBtn(2, `${ownerWord} y nombre`, !nameProblem(name) && !!owner)}
        {stepBtn(3, 'Estilo y modo', !!styleId && !!format)}
      </ol>

      {noModel ? (
        <Notice tone="warn" title="Falta el modelo de transcripción" testId="model-missing">
          Esta PC no tiene el modelo que convierte la voz en texto y sin internet no se puede bajar. Cópialo a la carpeta del motor (ver Ajustes → Rendimiento) y vuelve a abrir el programa.
        </Notice>
      ) : null}

      {step === 1 ? (
        <section aria-label="Tus clips" data-testid="wpane-clips">
          <div
            className={`drop${over ? ' over' : ''}`}
            data-testid="dropzone"
            onDragOver={(e) => {
              e.preventDefault()
              setOver(true)
            }}
            onDragLeave={() => setOver(false)}
            onDrop={onDrop}
          >
            <div className="big">Suelta aquí tus clips</div>
            <div>o elígelos en tu PC. Acepta mp4, mov, mkv y webm.</div>
            <div className="acts">
              <button type="button" className="btn" disabled={checking} onClick={() => void intake(() => window.bmedit.pickClips())} data-testid="pick-clips">
                Elegir archivos…
              </button>
            </div>
            {checking ? (
              <div className="loading" role="status" data-testid="clips-checking">
                <span className="spin" aria-hidden="true" />
                Revisando el archivo…
              </div>
            ) : null}
          </div>
          {rejected.map((r, i) => (
            <Notice
              key={`${r.name}-${i}`}
              tone="bad"
              alert
              title={`No se pudo usar «${r.name}»`}
              testId="clip-rejected"
              actions={
                <button type="button" className="btn sm" onClick={() => setRejected((x) => x.filter((_, k) => k !== i))}>
                  Entendido
                </button>
              }
            >
              {clipRefusal(r)}
            </Notice>
          ))}
          <ul className="clips" aria-label="Clips elegidos">
            {clips.map((c) => (
              <li key={c.clip_id} className="clipitem" data-testid="clip-item">
                <span className="ic" aria-hidden="true" />
                <div>
                  <div className="mono nm">{c.name}</div>
                  <div className="faint">
                    {fmtDuration(c.duration)} · {c.w && c.h ? `${c.w}×${c.h}` : 'sin imagen'} · {fmtSize(c.size_bytes)}
                    {c.has_audio ? '' : ' · sin audio'}
                  </div>
                </div>
                <span className="chip ok">✓ Listo</span>
                <button type="button" className="btn ghost sm" onClick={() => remove(c)} aria-label={`Quitar ${c.name}`} data-testid="clip-remove">
                  Quitar
                </button>
              </li>
            ))}
          </ul>
          <p className="note">Los clips se copian a la carpeta del video (raw) y nunca se modifican. {clips.length > 1 ? 'Cada clip se edita como un video aparte.' : ''}</p>
        </section>
      ) : null}

      {step === 2 ? (
        <section aria-label={`${ownerWord} y nombre`} className="twocol" data-testid="wpane-name">
          <div>
            <label htmlFor="owner">{ownerWord}</label>
            <select id="owner" value={owner} onChange={(e) => { setStyles(null); setStyleId(''); setFormat(''); setOwner(e.target.value) }} data-testid="owner-select">
              {p.workspace.owners.length === 0 ? <option value="">Sin {ownerWord === 'Marca' ? 'marcas' : 'clientes'}</option> : null}
              {p.workspace.owners.map((o) => (
                <option key={o} value={o}>
                  {o}
                </option>
              ))}
            </select>
            {p.workspace.owners.length === 0 ? <div className="err">Este espacio no tiene {ownerWord === 'Marca' ? 'marcas' : 'clientes'}: créalos primero con sus datos reales.</div> : null}
          </div>
          <div>
            <label htmlFor="vname">Nombre del video</label>
            <input
              id="vname"
              type="text"
              value={name}
              autoComplete="off"
              maxLength={80}
              aria-invalid={nameErr ? true : undefined}
              aria-describedby="name-help"
              onChange={(e) => setName(e.target.value)}
              onBlur={() => setTouched(true)}
              data-testid="name-input"
            />
            {nameErr ? (
              <div className="err" id="name-help" data-testid="name-error">
                {nameErr}
              </div>
            ) : (
              <div className="note" id="name-help" data-testid="folder-preview">
                Carpeta: <span className="mono">{slug ? folderName(slug, today) : '…'}</span>
              </div>
            )}
          </div>
        </section>
      ) : null}

      {step === 3 ? (
        <section aria-label="Estilo y modo" data-testid="wpane-style">
          {stylesError ? (
            <Notice tone="bad" alert title="No se pudieron leer los estilos" testId="styles-error">
              {stylesError.message}
            </Notice>
          ) : null}
          <fieldset>
            <legend>Formato del video</legend>
            <div className="fmts" role="radiogroup" aria-label="Formato del video">
              {(style?.formats ?? []).map((f) => (
                <button key={f.format} type="button" role="radio" aria-checked={format === f.format} tabIndex={format === f.format ? 0 : -1} className="fmt" onClick={() => setFormat(f.format)} data-testid={`format-${f.format}`}>
                  <Phone />
                  <b>{f.label}</b>
                  <span className="faint">{FORMAT_HINT[f.format] ?? 'Formato del estilo'}</span>
                </button>
              ))}
            </div>
          </fieldset>
          <div className="twocol">
            <div>
              <label htmlFor="style">Estilo</label>
              <select id="style" value={styleId} onChange={(e) => setStyleId(e.target.value)} data-testid="style-select">
                {!styles?.length ? <option value="">{styles === null ? 'Cargando estilos…' : 'Sin estilos disponibles'}</option> : null}
                {(styles ?? []).map((s) => (
                  <option key={s.style_id} value={s.style_id}>
                    {s.name}
                  </option>
                ))}
              </select>
              {styles?.length === 0 && !stylesError ? <div className="note">Los borradores sin revisar aparecen en Estilos y aún no se pueden usar para editar.</div> : null}
            </div>
            <div>
              <label htmlFor="mode">Rendimiento</label>
              <select id="mode" value={mode} onChange={(e) => setMode(e.target.value)} data-testid="mode-select" disabled={!system}>
                {(system?.modes ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
              <div className="note">Cambia si se usa la tarjeta de video o el procesador. Puedes dejarlo como está.</div>
            </div>
          </div>
          <fieldset className="modes" aria-label="Cómo trabajar">
            <label className={`mode${assist ? '' : ' on'}`} data-testid="mode-auto">
              <input type="radio" name="edit-mode" className="sr" checked={!assist} onChange={() => setAssist(false)} data-testid="mode-auto-radio" />
              <b>Automático · recomendado</b>
              <span className="muted">El programa edita con las reglas del estilo y te entrega un borrador. La revisión final siempre es tuya.</span>
            </label>
            <label className={`mode${assist ? ' on' : ''}`} data-testid="mode-assisted">
              <input type="radio" name="edit-mode" className="sr" checked={assist} onChange={() => setAssist(true)} data-testid="mode-assisted-radio" />
              <b>Asistido</b>
              <span className="muted">Tú decides los cortes leyendo la transcripción: muletillas y repeticiones quedan marcadas como dudosas en el editor; los silencios sí se quitan.</span>
            </label>
          </fieldset>
        </section>
      ) : null}

      {startError ? (
        <Notice tone="bad" alert title="No se pudo empezar" testId="start-error">
          {startError.code === 'E_EXISTS' ? 'Ya existe un video con ese nombre hoy. Cambia el nombre.' : startError.message}
        </Notice>
      ) : null}

      <div className="wfoot">
        <button type="button" className="btn ghost" disabled={step === 1} onClick={() => setStep((s) => (s === 1 ? 1 : ((s - 1) as 1 | 2)))} data-testid="wizard-back">
          Atrás
        </button>
        <span className="sp" />
        {why ? (
          <span className="why" id="why" data-testid="start-why">
            {why}
          </span>
        ) : null}
        {step < 3 ? (
          <button type="button" className="btn" onClick={() => setStep((s) => (s === 3 ? 3 : ((s + 1) as 2 | 3)))} data-testid="wizard-next">
            Siguiente
          </button>
        ) : null}
        <button type="button" className="btn pri lg" aria-disabled={why ? true : undefined} aria-describedby={why ? 'why' : undefined} disabled={starting} onClick={() => void start()} data-testid="start-auto">
          {starting ? 'Empezando…' : 'Editar automáticamente'}
        </button>
      </div>
    </div>
  )
}
