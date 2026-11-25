// IPC contract, all of it in one place and with NO Electron imports (unit tested in plain Node).
//   renderer --window.bmedit.<fn>--> preload --ipcRenderer.invoke('bm:<name>')--> main --validated--> bmedit serve (stdin/stdout)
// Three layers of validators: (1) RENDERER_PARAMS: what the renderer may ask, closed objects; (2) ENGINE_RESULT: what the engine
// may answer (checked before anything reaches the renderer); (3) ENGINE_EVENT: engine events. The renderer handles ids, never paths.
import { JOB_ID, SLUG, UUID, anyJson, arr, bool, int, lit, nullable, num, obj, oneOf, opt, rec, str, type V } from './validate'

export const PROTOCOL = 'bmedit.ipc/1'
export const MAX_LINE = 1_000_000
export const MODES = ['auto', 'split', 'gpu_first', 'cpu_only'] as const
export type Mode = (typeof MODES)[number]
const KINDS = ['agency', 'office'] as const

const slug = str({ pattern: SLUG })
const projectId = str({ pattern: UUID })
const text = (max = 300) => str({ max })

// ---------------------------------------------------------------- (1) renderer -> main
export const RENDERER_PARAMS = {
  'engine.status': obj({}),
  'system.info': obj({}),
  'settings.get': obj({}),
  'settings.set': obj({ performance_mode: opt(oneOf(MODES)), parallel_videos: opt(int({ min: 1, max: 3 })) }),
  'workspace.list': obj({}),
  'workspace.open': obj({ workspace_id: slug }),
  // Local UI settings (answered by the main process, never by the engine): remember the last workspace.
  'ui.get': obj({}),
  'ui.set': obj({
    remember: opt(bool),
    last_workspace: opt(nullable(obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80) })))
  }),
  'styles.list': obj({ owner: opt(slug) }),
  // The renderer can only ask for the built-in test clip for now; dropping a real file arrives with task 2.3 (path only via preload).
  'job.startAuto': obj({
    source: lit('test_clip'),
    owner: slug,
    name: slug,
    style: slug,
    format: slug,
    hook_text: opt(str({ max: 200 })),
    gpu: opt(bool),
    mode: opt(oneOf(MODES))
  }),
  'job.cancel': obj({ job_id: str({ pattern: JOB_ID }) }),
  'project.list': obj({}),
  'project.get': obj({ project_id: projectId }),
  'report.path': obj({ project_id: projectId }),
  'project.export': obj({ project_id: projectId, approve: lit(true) })
} as const
export type RendererMethod = keyof typeof RENDERER_PARAMS
export type RendererParams<M extends RendererMethod> = ReturnType<(typeof RENDERER_PARAMS)[M]>
export const RENDERER_METHODS = Object.keys(RENDERER_PARAMS) as RendererMethod[]

// ---------------------------------------------------------------- (2) engine -> main (responses)
const lenient = { strict: false }
const file = obj({ rel: text(500), abs: text(1000) }, lenient)
const check = obj({ check: text(80), status: oneOf(['ok', 'warn', 'fail']), detail: opt(text(500)) }, lenient)
const settings = obj({ performance_mode: oneOf(MODES), parallel_videos: int({ min: 1, max: 3 }) }, lenient)
const modes = arr(obj({ id: oneOf(MODES), label: text(60) }, lenient), 8)
const route = obj({ task: text(40), mode: text(20), wanted: text(20), device: text(20), backend: text(60), note: text(400) }, lenient)

export const ENGINE_RESULT = {
  hello: obj({ protocol: lit(PROTOCOL), engine: text(80), methods: arr(text(60), 64), dev: bool, max_line: int() }, lenient),
  'system.info': obj(
    {
      hardware: obj(
        {
          cpu: obj({ name: text(200), threads: nullable(int()) }, lenient),
          ram_gb: nullable(num),
          gpus: arr(text(200), 16),
          encoders: arr(text(60), 16),
          backends: rec(bool, 32)
        },
        lenient
      ),
      settings,
      modes,
      routes: rec(route, 16),
      speeds: rec(anyJson, 64)
    },
    lenient
  ),
  'settings.get': obj({ settings, modes }, lenient),
  'settings.set': obj({ settings, modes }, lenient),
  'workspace.list': obj({ workspaces: arr(obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80) }, lenient), 100) }, lenient),
  'workspace.open': obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80), root: text(1000), owners: arr(slug, 500) }, lenient),
  'styles.list': obj(
    {
      styles: arr(
        obj(
          {
            style_id: slug,
            name: text(80),
            version: text(40),
            scope: text(40),
            formats: arr(obj({ format: slug, label: text(80) }, lenient), 50)
          },
          lenient
        ),
        200
      )
    },
    lenient
  ),
  'job.start': obj({ job_id: str({ pattern: JOB_ID }), state: oneOf(['queued', 'running']) }, lenient),
  'job.cancel': obj({ job_id: str({ pattern: JOB_ID }), state: oneOf(['cancelled', 'cancelling']) }, lenient),
  'project.list': obj(
    {
      projects: arr(
        obj({ project_id: projectId, owner: slug, slug, format: slug, status: text(20), created: text(40), style: slug }, lenient),
        500
      )
    },
    lenient
  ),
  'project.get': obj(
    {
      project_id: projectId,
      owner: slug,
      slug,
      format: slug,
      status: text(20),
      style: obj({ pack: slug, version: text(40) }, lenient),
      created: text(40),
      keep: arr(anyJson, 5000),
      cuts: arr(anyJson, 5000),
      proposals: arr(anyJson, 5000),
      checks: arr(check, 100),
      warnings: arr(text(500), 200),
      timings: rec(anyJson, 64),
      files: obj({ draft: nullable(file), report: nullable(file), final: nullable(file) }, lenient)
    },
    lenient
  ),
  'report.path': file,
  'project.export': obj({ final: file, package: file }, lenient)
} as const

// ---------------------------------------------------------------- (3) engine events
const summary = obj(
  {
    project_id: projectId,
    status: text(20),
    owner: slug,
    slug,
    report: nullable(text(500)),
    draft: text(500),
    checks: arr(check, 100),
    warnings: arr(text(500), 200),
    duration_in: num,
    duration_out: num,
    mode: text(20)
  },
  lenient
)
const errorObj = obj({ code: text(40), message: text(500) })
export const ENGINE_EVENT = {
  progress: obj(
    { event: lit('progress'), job: str({ pattern: JOB_ID }), step: text(40), label: text(80), pct: int({ min: 0, max: 100 }), elapsed_s: num, device: opt(text(20)) },
    lenient
  ),
  'job.done': obj({ event: lit('job.done'), job: str({ pattern: JOB_ID }), result: summary }, lenient),
  'job.error': obj({ event: lit('job.error'), job: str({ pattern: JOB_ID }), error: errorObj }, lenient),
  'job.cancelled': obj({ event: lit('job.cancelled'), job: str({ pattern: JOB_ID }) }, lenient)
} as const
export type EngineEventName = keyof typeof ENGINE_EVENT

// ---------------------------------------------------------------- what the renderer receives
export type Result<T> = { ok: true; value: T } | { ok: false; error: { code: string; message: string } }
export type EngineState = 'starting' | 'ready' | 'restarting' | 'down'
export interface EngineStatus {
  state: EngineState
  protocol: string | null
  engine: string | null
  dev: boolean
  restarts: number
}
export type Out<T> = T extends V<infer U> ? U : never
export type JobSummary = Out<typeof summary>
export type SystemInfo = Out<(typeof ENGINE_RESULT)['system.info']>
export type SettingsView = Out<(typeof ENGINE_RESULT)['settings.get']>
export type WorkspaceItem = Out<(typeof ENGINE_RESULT)['workspace.list']>['workspaces'][number]
export type StyleItem = Out<(typeof ENGINE_RESULT)['styles.list']>['styles'][number]
export type ProjectItem = Out<(typeof ENGINE_RESULT)['project.list']>['projects'][number]

export interface UiSettings {
  remember: boolean
  last_workspace: { workspace_id: string; kind: 'agency' | 'office'; label: string } | null
}

/** A project as the renderer sees it: no absolute paths; videos come as bmedit-media:// URLs, the report as a workspace-relative path. */
export interface ProjectView {
  project_id: string
  owner: string
  slug: string
  format: string
  status: string
  style: { pack: string; version: string }
  created: string
  keep_count: number
  cut_count: number
  proposal_count: number
  checks: Out<typeof check>[]
  warnings: string[]
  timings: Record<string, unknown>
  draft: { rel: string; media_url: string } | null
  final: { rel: string; media_url: string } | null
  report: { rel: string } | null
}
export interface OpenedWorkspace {
  workspace_id: string
  kind: 'agency' | 'office'
  label: string
  owners: string[]
}

export type BmEvent =
  | { type: 'engine'; status: EngineStatus }
  | { type: 'progress'; job: string; step: string; label: string; pct: number; elapsed_s: number; device?: string }
  | { type: 'job.done'; job: string; result: JobSummary }
  | { type: 'job.error'; job: string; error: { code: string; message: string } }
  | { type: 'job.cancelled'; job: string }

export interface BmeditApi {
  ping: () => Promise<{ pong: true; appVersion: string }>
  engineStatus: () => Promise<Result<EngineStatus>>
  systemInfo: () => Promise<Result<SystemInfo>>
  settingsGet: () => Promise<Result<SettingsView>>
  settingsSet: (p: { performance_mode?: Mode; parallel_videos?: number }) => Promise<Result<SettingsView>>
  workspacesList: () => Promise<Result<{ workspaces: WorkspaceItem[] }>>
  workspaceOpen: (workspaceId: string) => Promise<Result<OpenedWorkspace>>
  uiGet: () => Promise<Result<UiSettings>>
  uiSet: (p: { remember?: boolean; last_workspace?: UiSettings['last_workspace'] }) => Promise<Result<UiSettings>>
  stylesList: (owner?: string) => Promise<Result<{ styles: StyleItem[] }>>
  startAutoTestClip: (p: { owner: string; name: string; style: string; format: string; hook_text?: string; gpu?: boolean; mode?: Mode }) => Promise<Result<{ job_id: string; state: string }>>
  cancelJob: (jobId: string) => Promise<Result<{ job_id: string; state: string }>>
  projectsList: () => Promise<Result<{ projects: ProjectItem[] }>>
  projectGet: (projectId: string) => Promise<Result<ProjectView>>
  reportPath: (projectId: string) => Promise<Result<{ rel: string }>>
  exportProject: (projectId: string) => Promise<Result<{ final: { rel: string; media_url: string }; package: { rel: string } }>>
  /** Single event channel. Returns the unsubscribe function. The event object of Electron never reaches the page. */
  onEvent: (cb: (e: BmEvent) => void) => () => void
}
