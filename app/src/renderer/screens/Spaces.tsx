import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { PickedRoot, UiSettings, WorkspaceItem, WorkspaceRef } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { accentFor } from '../lib/workspace'
import { checkWsLabel, sentence } from '../lib/spaces'

type Err = { code: string; message: string } | null
type Kind = 'agency' | 'office'
const BLURB = {
  agency: ['Agencia y sus clientes', 'Los clientes y videos de la agencia', 'Los estilos de la agencia'],
  office: ['Marcas de la oficina', 'Las marcas y videos de la oficina', 'Los estilos propios de la oficina']
} as const
const KIND_TEXT = {
  agency: { name: 'Agencia', color: 'turquesa', marker: 'clientes', owners: (n: number) => (n === 1 ? '1 cliente' : `${n} clientes`) },
  office: { name: 'Oficina FCB', color: 'ámbar', marker: 'marcas', owners: (n: number) => (n === 1 ? '1 marca' : `${n} marcas`) }
} as const

// ---------------------------------------------------------------- one workspace card
function Card(p: {
  w: WorkspaceItem
  last: boolean
  missing: boolean
  busy: boolean
  anyBusy: boolean
  manage: boolean
  onOpen: (id: string) => void
  onRetry: () => void
  onRename?: (id: string, label: string) => Promise<Err>
  onRemove?: (id: string) => void
}) {
  const [what, l1, l2] = BLURB[p.w.kind]
  const id = `wc-${p.w.workspace_id}`
  const [editing, setEditing] = useState(false)
  const [label, setLabel] = useState(p.w.label)
  const [err, setErr] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (editing) input.current?.focus()
  }, [editing])
  const stop = () => {
    setEditing(false)
    setLabel(p.w.label)
    setErr(null)
  }
  const save = async (e: FormEvent) => {
    e.preventDefault()
    const local = checkWsLabel(label)
    if (local) return setErr(local)
    if (!p.onRename) return
    setSaving(true)
    const r = await p.onRename(p.w.workspace_id, label.trim())
    setSaving(false)
    if (r) setErr(sentence(r.message))
    else {
      setEditing(false)
      setErr(null)
    }
  }
  return (
    <article className={`wscard${p.missing ? ' off' : ''}`} data-accent={accentFor(p.w.kind)} data-testid={`ws-card-${p.w.workspace_id}`} aria-labelledby={id}>
      {p.last ? <span className="chip acc">Último espacio usado</span> : null}
      {editing ? (
        <form className="wsrename" onSubmit={(e) => void save(e)} data-testid={`ws-rename-form-${p.w.workspace_id}`}>
          <label htmlFor={`${id}-label`}>Nombre del espacio</label>
          <input
            id={`${id}-label`}
            ref={input}
            value={label}
            maxLength={60}
            aria-invalid={err ? true : undefined}
            aria-describedby={err ? `${id}-err` : undefined}
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') stop()
            }}
            data-testid={`ws-rename-input-${p.w.workspace_id}`}
          />
          {err ? (
            <div className="err" id={`${id}-err`} role="alert">
              {err}
            </div>
          ) : null}
          <div className="acts">
            <button type="submit" className="btn pri sm" disabled={saving} data-testid={`ws-rename-save-${p.w.workspace_id}`}>
              Guardar nombre
            </button>
            <button type="button" className="btn ghost sm" onClick={stop}>
              Cancelar
            </button>
          </div>
        </form>
      ) : (
        <h2 id={id}>{p.w.label}</h2>
      )}
      <div className="muted">{what}</div>
      {p.missing ? (
        <Notice tone="bad" alert title="No se encuentra la carpeta de este espacio" testId={`ws-missing-${p.w.workspace_id}`}>
          ¿Está conectado el disco? Conéctalo y vuelve a intentarlo. No se borró nada.
        </Notice>
      ) : null}
      <ul>
        <li>{l1}</li>
        <li>{l2}</li>
      </ul>
      <div className="acts">
        <button type="button" className="btn pri" disabled={p.missing || p.busy || p.anyBusy} aria-busy={p.busy || undefined} onClick={() => p.onOpen(p.w.workspace_id)} data-testid={`open-${p.w.workspace_id}`}>
          Abrir {p.w.label}
        </button>
        {p.missing ? (
          <button type="button" className="btn sm" onClick={p.onRetry} data-testid={`retry-${p.w.workspace_id}`}>
            Reintentar
          </button>
        ) : null}
        {p.manage && !editing ? (
          <span className="wsmanage">
            {p.onRename ? (
              <button type="button" className="btn ghost sm" disabled={p.anyBusy} onClick={() => setEditing(true)} aria-label={`Cambiar el nombre de ${p.w.label}`} data-testid={`ws-rename-${p.w.workspace_id}`}>
                Cambiar nombre
              </button>
            ) : null}
            {p.onRemove ? (
              <button type="button" className="btn ghost sm" disabled={p.anyBusy} onClick={() => p.onRemove!(p.w.workspace_id)} aria-label={`Quitar ${p.w.label} de la lista`} data-testid={`ws-remove-${p.w.workspace_id}`}>
                Quitar…
              </button>
            ) : null}
          </span>
        ) : null}
      </div>
    </article>
  )
}

// ---------------------------------------------------------------- add a workspace (task 3.W1)
export function AddSpaceForm(p: { first: boolean; onAdded: (w: WorkspaceRef) => void; onCancel?: () => void }) {
  const [kind, setKind] = useState<Kind>('agency')
  const [picked, setPicked] = useState<Extract<PickedRoot, { canceled: false }> | null>(null)
  const [label, setLabel] = useState('')
  const [touched, setTouched] = useState(false)
  const [pickErr, setPickErr] = useState<string | null>(null)
  const [saveErr, setSaveErr] = useState<string | null>(null)
  const [busy, setBusy] = useState<'pick' | 'save' | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (!p.first) heading.current?.focus()
  }, [p.first])

  const changeKind = (k: Kind) => {
    if (k === kind) return
    setKind(k)
    setPicked(null) // the folder was checked for the other type: choose it again
    setPickErr(null)
    setSaveErr(null)
    if (!touched) setLabel('')
  }
  const pick = async () => {
    setBusy('pick')
    setPickErr(null)
    setSaveErr(null)
    const r = await window.bmedit.workspacePickRoot(kind)
    setBusy(null)
    if (!r.ok) {
      setPicked(null)
      setPickErr(sentence(r.error.message))
      return
    }
    if (r.value.canceled) return
    setPicked(r.value)
    if (!touched || !label.trim()) setLabel(r.value.suggested_label)
  }
  const labelErr = touched ? checkWsLabel(label) : null
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setTouched(true)
    if (!picked || checkWsLabel(label)) return
    setBusy('save')
    setSaveErr(null)
    const r = await window.bmedit.workspaceAdd({ root_id: picked.root_id, kind, label: label.trim() })
    setBusy(null)
    if (!r.ok) {
      if (r.error.code === 'E_NOT_FOUND') setPicked(null)
      setSaveErr(sentence(r.error.message))
      return
    }
    p.onAdded(r.value)
  }
  const t = KIND_TEXT[kind]
  return (
    <form className="card cardp addws" data-accent={accentFor(kind)} onSubmit={(e) => void submit(e)} data-testid="add-space-form" aria-labelledby="t-addws" noValidate>
      <h2 id="t-addws" ref={heading} tabIndex={-1}>
        {p.first ? 'Agrega tu primer espacio de trabajo' : 'Agregar un espacio de trabajo'}
      </h2>
      <p className="muted">
        Un espacio es una carpeta de esta PC. La de la agencia tiene la carpeta <span className="mono">clientes</span>; la de la oficina FCB tiene{' '}
        <span className="mono">marcas</span>. No se copia ni se borra nada: el programa solo recuerda dónde está.
      </p>
      <fieldset className="mode-picker" disabled={busy !== null}>
        <legend className="lbl">1 · Tipo de espacio</legend>
        <div className="mode-grid kinds">
          {(['agency', 'office'] as const).map((k) => (
            <label key={k} className={`mode-card kind${kind === k ? ' on' : ''}`} data-accent={accentFor(k)}>
              <input type="radio" name="ws-kind" checked={kind === k} onChange={() => changeKind(k)} data-testid={`add-kind-${k}`} />
              <span>
                <b>
                  <i className="dot" aria-hidden="true" />
                  {KIND_TEXT[k].name} <small className="faint">({KIND_TEXT[k].color})</small>
                </b>
                <small>La carpeta tiene {KIND_TEXT[k].marker}/</small>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="addrow">
        <div className="lbl" id="addws-folder">
          2 · Carpeta
        </div>
        <div className="folderpick">
          <button type="button" className="btn" onClick={() => void pick()} disabled={busy !== null} aria-describedby="addws-folder" aria-busy={busy === 'pick' || undefined} data-testid="add-pick-folder">
            {picked ? 'Elegir otra carpeta…' : 'Elegir carpeta…'}
          </button>
          {picked ? (
            <span className="picked" data-testid="add-picked">
              <span className="chip ok">✓ {picked.name}</span>
              <span className="faint">{t.owners(picked.owners)}</span>
            </span>
          ) : (
            <span className="faint">Se abre la ventana de carpetas de Windows.</span>
          )}
        </div>
        {pickErr ? (
          <Notice tone="bad" alert title="Esa carpeta no se puede usar" testId="add-pick-error">
            {pickErr}
          </Notice>
        ) : null}
      </div>
      <div className="addrow">
        <label htmlFor="addws-label">3 · Nombre del espacio</label>
        <input
          id="addws-label"
          value={label}
          maxLength={60}
          placeholder={kind === 'agency' ? 'Barketing Media' : 'Oficina FCB'}
          onChange={(e) => {
            setLabel(e.target.value)
            setTouched(true)
          }}
          aria-invalid={labelErr ? true : undefined}
          aria-describedby={labelErr ? 'addws-label-err' : 'addws-label-note'}
          data-testid="add-label"
        />
        {labelErr ? (
          <div className="err" id="addws-label-err">
            {labelErr}
          </div>
        ) : (
          <div className="note" id="addws-label-note">
            Así aparece en la barra superior. Puedes cambiarlo después.
          </div>
        )}
      </div>
      {saveErr ? (
        <Notice tone="bad" alert title="No se agregó el espacio" testId="add-save-error">
          {saveErr}
        </Notice>
      ) : null}
      <div className="acts">
        <button type="submit" className="btn pri" disabled={!picked || busy !== null} aria-busy={busy === 'save' || undefined} data-testid="add-save">
          Agregar espacio
        </button>
        {p.onCancel ? (
          <button type="button" className="btn ghost" onClick={p.onCancel} disabled={busy !== null} data-testid="add-cancel">
            Cancelar
          </button>
        ) : null}
      </div>
    </form>
  )
}

// ---------------------------------------------------------------- the screen
export function SpacesScreen(p: {
  workspaces: WorkspaceItem[]
  missing: UiSettings['last_workspace']
  remember: boolean
  busy: string | null
  error: Err
  lastId?: string | null
  notice?: string | null
  onOpen: (id: string) => void
  onRemember: (v: boolean) => void
  onRetry: () => void
  onAdded?: (w: WorkspaceRef) => void
  onRename?: (id: string, label: string) => Promise<Err>
  onRemove?: (id: string) => void
}) {
  const [adding, setAdding] = useState(false)
  const engineDown = p.error?.code === 'E_ENGINE_DOWN' || p.error?.code === 'E_TIMEOUT'
  const gone = p.missing && !p.workspaces.some((w) => w.workspace_id === p.missing!.workspace_id) ? p.missing : null
  const cards: Array<{ w: WorkspaceItem; missing: boolean }> = [
    ...p.workspaces.map((w) => ({ w, missing: w.available === false })),
    ...(gone ? [{ w: gone, missing: true }] : [])
  ]
  const manage = !!p.onAdded
  const showForm = manage && !engineDown && (adding || (cards.length === 0 && !p.error))
  const retry = (
    <button type="button" className="btn sm" onClick={p.onRetry} data-testid="retry-engine">
      Reintentar
    </button>
  )
  return (
    <div className="pad" data-testid="screen-spaces">
      <h1 id="t-spaces" tabIndex={-1} data-testid="screen-title">
        ¿En qué espacio vas a trabajar?
      </h1>
      <p className="muted">Se abre un espacio a la vez. Solo verás los clientes, estilos y videos de ese espacio.</p>
      {p.notice ? (
        <div className="stub">
          <Notice tone="ok" title={p.notice} testId="spaces-notice" />
        </div>
      ) : null}
      {p.error ? (
        <div className="stub">
          {engineDown ? (
            <Notice tone="warn" alert title="El motor todavía no responde" actions={retry}>
              Si acaba de abrir el programa, espere unos segundos. Todo el trabajo corre en esta PC.
            </Notice>
          ) : (
            <Notice tone="bad" alert title="No se pudo abrir el espacio" testId="open-error">
              {p.error.message}
            </Notice>
          )}
        </div>
      ) : null}
      {cards.length === 0 && !p.error && !manage ? (
        <div className="stub">
          <Notice tone="warn" title="No hay espacios de trabajo configurados" actions={retry}>
            Agrega la carpeta de la agencia o de la oficina desde esta pantalla.
          </Notice>
        </div>
      ) : null}
      {cards.length > 0 ? (
        <div className="pick">
          {cards.map(({ w, missing }) => (
            <Card
              key={w.workspace_id}
              w={w}
              missing={missing}
              last={p.lastId === w.workspace_id}
              busy={p.busy === w.workspace_id}
              anyBusy={p.busy !== null}
              manage={manage && p.workspaces.some((x) => x.workspace_id === w.workspace_id)}
              onOpen={p.onOpen}
              onRetry={p.onRetry}
              {...(p.onRename ? { onRename: p.onRename } : {})}
              {...(p.onRemove ? { onRemove: p.onRemove } : {})}
            />
          ))}
        </div>
      ) : null}
      {showForm ? (
        <div className="addwrap">
          <AddSpaceForm
            first={cards.length === 0}
            onAdded={(w) => {
              setAdding(false)
              p.onAdded!(w)
            }}
            {...(cards.length > 0 ? { onCancel: () => setAdding(false) } : {})}
          />
        </div>
      ) : manage && !engineDown && !p.error ? (
        <div className="addbar">
          <button type="button" className="btn" onClick={() => setAdding(true)} disabled={p.busy !== null} data-testid="add-space">
            + Agregar espacio
          </button>
          <span className="faint">La carpeta de la agencia (con clientes) o la de la oficina FCB (con marcas).</span>
        </div>
      ) : null}
      <div className="lock">
        <b>Separación por diseño.</b> Nada de la oficina FCB aparece en la agencia, ni al revés. Una carpeta no puede ser de los dos espacios, ni quedar dentro de otro. Copiar un estilo de un espacio a otro exige una confirmación aparte.
      </div>
      <label className="chk" htmlFor="remember-ws">
        <input id="remember-ws" type="checkbox" checked={p.remember} onChange={(e) => p.onRemember(e.target.checked)} data-testid="remember-ws" />
        <span>Recordar el último espacio al abrir el programa</span>
      </label>
    </div>
  )
}
