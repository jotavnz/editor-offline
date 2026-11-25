import type { UiSettings, WorkspaceItem } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { accentFor } from '../lib/workspace'

type Err = { code: string; message: string } | null
const BLURB = {
  agency: ['Agencia y sus clientes', 'Los clientes y videos de la agencia', 'Los estilos de la agencia'],
  office: ['Marcas de la oficina', 'Las marcas y videos de la oficina', 'Los estilos propios de la oficina']
} as const

function Card(p: { w: WorkspaceItem; last: boolean; missing: boolean; busy: boolean; anyBusy: boolean; onOpen: (id: string) => void; onRetry: () => void }) {
  const [what, l1, l2] = BLURB[p.w.kind]
  const id = `wc-${p.w.workspace_id}`
  return (
    <article className={`wscard${p.missing ? ' off' : ''}`} data-accent={accentFor(p.w.kind)} data-testid={`ws-card-${p.w.workspace_id}`} aria-labelledby={id}>
      {p.last ? <span className="chip acc">Último espacio usado</span> : null}
      <h2 id={id}>{p.w.label}</h2>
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
      </div>
    </article>
  )
}

export function SpacesScreen(p: {
  workspaces: WorkspaceItem[]
  missing: UiSettings['last_workspace']
  remember: boolean
  busy: string | null
  error: Err
  lastId?: string | null
  onOpen: (id: string) => void
  onRemember: (v: boolean) => void
  onRetry: () => void
}) {
  const engineDown = p.error?.code === 'E_ENGINE_DOWN' || p.error?.code === 'E_TIMEOUT'
  const gone = p.missing && !p.workspaces.some((w) => w.workspace_id === p.missing!.workspace_id) ? p.missing : null
  const cards: Array<{ w: WorkspaceItem; missing: boolean }> = [...p.workspaces.map((w) => ({ w, missing: false })), ...(gone ? [{ w: gone, missing: true }] : [])]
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
      {cards.length === 0 && !p.error ? (
        <div className="stub">
          <Notice tone="warn" title="No hay espacios de trabajo configurados" actions={retry}>
            Agregar una carpeta desde la app llega en la Fase 3. Por ahora se registra en
            %LOCALAPPDATA%\bmedit\workspaces.json (o con «Editar automatico.bat» en la copia de desarrollo); luego pulsa Reintentar.
          </Notice>
        </div>
      ) : (
        <div className="pick">
          {cards.map(({ w, missing }) => (
            <Card key={w.workspace_id} w={w} missing={missing} last={p.lastId === w.workspace_id} busy={p.busy === w.workspace_id} anyBusy={p.busy !== null} onOpen={p.onOpen} onRetry={p.onRetry} />
          ))}
        </div>
      )}
      <div className="lock">
        <b>Separación por diseño.</b> Nada de la oficina FCB aparece en la agencia, ni al revés. Copiar un estilo de un espacio a otro exige una confirmación aparte.
      </div>
      <label className="chk" htmlFor="remember-ws">
        <input id="remember-ws" type="checkbox" checked={p.remember} onChange={(e) => p.onRemember(e.target.checked)} data-testid="remember-ws" />
        <span>Recordar el último espacio al abrir el programa</span>
      </label>
    </div>
  )
}
