import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import type { EngineStatus, OpenedWorkspace, ProjectItem, UiSettings, WorkspaceItem, WorkspaceRef } from '../shared/ipc'
import { DebugPanel } from './DebugPanel'
import { Shortcuts } from './components/Shortcuts'
import { TopBar } from './components/TopBar'
import { jobsReducer } from './lib/jobs'
import { parseRoute, routeHash, routeTitle, type Route } from './lib/routes'
import { accentFor, resolveBoot } from './lib/workspace'
import { EditorScreen } from './screens/Editor'
import { ExportScreen } from './screens/Export'
import { LibraryScreen } from './screens/Library'
import { NewVideoScreen, type StartedJob } from './screens/NewVideo'
import { ProcessingView } from './screens/Processing'
import { ReviewScreen } from './screens/Review'
import { SpacesScreen } from './screens/Spaces'
import { StylesScreen } from './screens/Styles'
import { PerformanceScreen } from './screens/Performance'
import { StubScreen } from './screens/Stub'

type Err = { code: string; message: string } | null
interface ProjectsState {
  ws: string // the workspace these projects belong to: never shown under another one (P4)
  items: ProjectItem[] | null
  error: Err
}

export function App() {
  const [route, setRoute] = useState<Route>(() => parseRoute(location.hash))
  const [engine, setEngine] = useState<EngineStatus | null>(null)
  const [workspaces, setWorkspaces] = useState<WorkspaceItem[] | null>(null)
  const [ui, setUi] = useState<UiSettings>({ remember: true, last_workspace: null })
  const [missing, setMissing] = useState<UiSettings['last_workspace']>(null)
  const [listError, setListError] = useState<Err>(null)
  const [current, setCurrent] = useState<OpenedWorkspace | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [openError, setOpenError] = useState<Err>(null)
  const [spacesNotice, setSpacesNotice] = useState<string | null>(null)
  const [projects, setProjects] = useState<ProjectsState | null>(null)
  const [help, setHelp] = useState(false)
  const [jobs, dispatch] = useReducer(jobsReducer, [])
  const [selectedJob, setSelectedJob] = useState<string | null>(null)
  const [doneTick, setDoneTick] = useState(0)
  const booted = useRef(false)
  const loadSeq = useRef(0)

  const navigate = useCallback((r: Route) => {
    const h = routeHash(r)
    if (location.hash !== h) location.hash = h
    else setRoute(r)
  }, [])

  useEffect(() => {
    const onHash = () => setRoute(parseRoute(location.hash))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  // ---- workspaces
  const openWorkspace = useCallback(
    async (id: string, list: WorkspaceItem[] | null) => {
      setBusy(id)
      setOpenError(null)
      setSpacesNotice(null)
      loadSeq.current++ // N-3: any list in flight belongs to the workspace we are leaving: invalidate it before the answer
      setProjects(null)
      const r = await window.bmedit.workspaceOpen(id)
      setBusy(null)
      if (!r.ok) {
        const item = list?.find((w) => w.workspace_id === id)
        if (r.error.code === 'E_NOT_FOUND' && item) {
          setMissing({ workspace_id: item.workspace_id, kind: item.kind, label: item.label })
          setWorkspaces((w) => (w ? w.filter((x) => x.workspace_id !== id) : w))
        } else setOpenError(r.error)
        return false
      }
      loadSeq.current++
      setCurrent(r.value)
      setMissing(null)
      const last = { workspace_id: r.value.workspace_id, kind: r.value.kind, label: r.value.label }
      void window.bmedit.uiSet({ last_workspace: last }).then((u) => u.ok && setUi(u.value))
      navigate({ name: 'library' })
      return true
    },
    [navigate]
  )

  const load = useCallback(async () => {
    setListError(null)
    const [u, l] = await Promise.all([window.bmedit.uiGet(), window.bmedit.workspacesList()])
    const settings = u.ok ? u.value : { remember: true, last_workspace: null }
    setUi(settings)
    if (!l.ok) {
      setListError(l.error)
      setWorkspaces([])
      return
    }
    const list = l.value.workspaces
    const boot = resolveBoot(list, settings)
    setWorkspaces(list)
    setMissing(boot.missing)
    if (!booted.current) {
      booted.current = true
      if (boot.open && location.hash === '') await openWorkspace(boot.open, list)
      else if (location.hash === '' || parseRoute(location.hash).name !== 'debug') navigate({ name: 'spaces' })
    }
  }, [navigate, openWorkspace])

  useEffect(() => {
    void load()
    const off = window.bmedit.onEvent((e) => {
      if (e.type === 'engine') setEngine(e.status)
      else {
        dispatch({ type: 'event', e })
        if (e.type !== 'progress') setDoneTick((n) => n + 1)
      }
    })
    void window.bmedit.engineStatus().then((r) => r.ok && setEngine(r.value))
    return off
  }, [load])

  // The engine can still be starting when the window opens: retry when it reports ready.
  useEffect(() => {
    if (engine?.state === 'ready' && listError) void load()
  }, [engine?.state, listError, load])

  // ---- projects of the open workspace
  const loadProjects = useCallback(async (ws: string) => {
    const seq = ++loadSeq.current
    setProjects({ ws, items: null, error: null })
    const r = await window.bmedit.projectsList()
    if (seq !== loadSeq.current) return // a newer load (or a workspace switch) superseded this one
    setProjects(r.ok ? { ws, items: r.value.projects, error: null } : { ws, items: null, error: r.error })
  }, [])
  const wsId = current?.workspace_id ?? null
  const needsProjects = route.name === 'library'
  useEffect(() => {
    if (wsId && needsProjects) void loadProjects(wsId)
  }, [wsId, needsProjects, loadProjects])

  // ---- page chrome: accent per workspace, title and focus per screen, "?" help
  const gate = !workspaces ? 'boot' : route.name !== 'spaces' && route.name !== 'debug' && !current ? 'spaces' : route.name
  const screenKey = gate === 'project' || gate === 'export' || gate === 'editor' ? `${gate}-${(route as { id: string }).id}` : gate
  useEffect(() => {
    document.body.dataset['ws'] = accentFor(current?.kind ?? null)
  }, [current?.kind])
  useEffect(() => {
    const r: Route = gate === 'spaces' ? { name: 'spaces' } : route
    document.title = gate === 'boot' ? 'Iniciando · Editor de video' : routeTitle(r)
    if (gate !== 'boot') document.querySelector<HTMLElement>('main h1')?.focus({ preventScroll: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- focus once per screen, not on every re-render
  }, [screenKey])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (e.key !== '?' || (t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA'))) return
      setHelp(true)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // ---- task 3.W1: add, rename and remove workspaces (paths stay in the main process; the engine validates and writes)
  const onAdded = (w: WorkspaceRef) => {
    setSpacesNotice(`Se agregó «${w.label}». Ya puedes abrirlo.`)
    setOpenError(null)
    void load()
  }
  const onRename = async (id: string, label: string): Promise<Err> => {
    const r = await window.bmedit.workspaceRename(id, label)
    if (!r.ok) return r.error
    setWorkspaces((list) => (list ? list.map((x) => (x.workspace_id === id ? { ...x, label: r.value.label } : x)) : list))
    setCurrent((c) => (c && c.workspace_id === id ? { ...c, label: r.value.label } : c))
    setUi((u) => (u.last_workspace?.workspace_id === id ? { ...u, last_workspace: { ...u.last_workspace, label: r.value.label } } : u))
    setSpacesNotice(`El espacio ahora se llama «${r.value.label}».`)
    return null
  }
  const onRemove = async (id: string) => {
    const label = workspaces?.find((w) => w.workspace_id === id)?.label ?? ''
    const r = await window.bmedit.workspaceRemove(id)
    if (!r.ok) {
      setOpenError(r.error)
      return
    }
    if (!r.value.removed) return
    if (r.value.closed || current?.workspace_id === id) {
      loadSeq.current++
      setCurrent(null)
      setProjects(null)
    }
    if (missing?.workspace_id === id) setMissing(null)
    setSpacesNotice(`Se quitó «${label}» de la lista. La carpeta y sus archivos siguen en el disco.`)
    void load()
  }

  const rememberChanged = (v: boolean) => {
    setUi((u) => ({ ...u, remember: v }))
    void window.bmedit.uiSet({ remember: v }).then((u) => u.ok && setUi(u.value))
  }

  // ---- jobs the person started
  const onStarted = (started: StartedJob[]) => {
    for (const s of started) dispatch({ type: 'add', job: { job_id: s.job_id, slug: s.slug, kind: 'new' } })
    setSelectedJob(started[0]?.job_id ?? null)
    navigate({ name: 'processing' })
  }
  const onRerendered = (projectId: string, slug: string, jobId: string) => {
    dispatch({ type: 'add', job: { job_id: jobId, slug, kind: 'rerender', project_id: projectId } })
    setSelectedJob(jobId)
    navigate({ name: 'processing' })
  }
  const cancelJob = async (id: string) => {
    await window.bmedit.cancelJob(id)
  }

  const screen = () => {
    if (gate === 'boot')
      return (
        <div className="pad" data-testid="screen-boot">
          <h1 tabIndex={-1} data-testid="screen-title">
            Iniciando el motor…
          </h1>
          <div className="loading" role="status">
            <span className="spin" aria-hidden="true" />
            Todo corre en esta PC, sin internet.
          </div>
        </div>
      )
    if (gate === 'spaces')
      return (
        <SpacesScreen
          workspaces={workspaces ?? []}
          missing={missing}
          remember={ui.remember}
          busy={busy}
          error={openError ?? listError}
          lastId={ui.last_workspace?.workspace_id ?? null}
          onOpen={(id) => void openWorkspace(id, workspaces)}
          onRemember={rememberChanged}
          notice={spacesNotice}
          onAdded={onAdded}
          onRename={onRename}
          onRemove={(id) => void onRemove(id)}
          onRetry={() => {
            setOpenError(null)
            void load()
          }}
        />
      )
    if (route.name === 'debug') {
      if (!engine?.dev) return <StubScreen title="No disponible" task="—" text="La depuración del motor solo existe en la versión de desarrollo." />
      return (
        <div className="pad narrow">
          <h1 tabIndex={-1} data-testid="screen-title">
            Depuración del motor
          </h1>
          <p className="muted">Solo desarrollo. Abrir un espacio aquí cambia el espacio activo del motor.</p>
          <DebugPanel />
        </div>
      )
    }
    if (!current) return null
    switch (route.name) {
      case 'library': {
        const mine = projects && projects.ws === current.workspace_id ? projects : null
        return <LibraryScreen workspace={current} projects={mine?.items ?? null} error={mine?.error ?? null} onRetry={() => void loadProjects(current.workspace_id)} />
      }
      case 'project':
        return <ReviewScreen key={route.id} projectId={route.id} tick={doneTick} onRerendered={onRerendered} />
      case 'export':
        return <ExportScreen key={route.id} projectId={route.id} />
      case 'editor': {
        const id = route.id
        return <EditorScreen key={id} projectId={id} tick={doneTick} onRerendered={onRerendered} onReview={() => navigate({ name: 'project', id })} />
      }
      case 'new':
        return <NewVideoScreen workspace={current} onStart={onStarted} />
      case 'processing':
        return <ProcessingView jobs={jobs.filter((job) => job.slug || job.step)} selected={selectedJob} onSelect={setSelectedJob} onCancel={cancelJob} onDismiss={(id) => dispatch({ type: 'dismiss', job_id: id })} />
      case 'styles':
        return null
      case 'settings':
        return <PerformanceScreen />
      default:
        return null
    }
  }

  return (
    <>
      <a
        className="skip"
        href="#main"
        data-testid="skip-link"
        onClick={(e) => {
          e.preventDefault()
          document.getElementById('main')?.focus()
        }}
      >
        Saltar al contenido
      </a>
      <TopBar workspace={current} route={gate === 'spaces' ? { name: 'spaces' } : route} onShortcuts={() => setHelp(true)} />
      <main id="main" tabIndex={-1} data-testid="main">
        {screen()}
        {current ? <StylesScreen key={current.workspace_id} workspace={current} active={gate === 'styles'} /> : null}
      </main>
      <Shortcuts open={help} onClose={() => setHelp(false)} />
    </>
  )
}
