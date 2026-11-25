// IPC contract, all of it in one place and with NO Electron imports (unit tested in plain Node).
//   renderer --window.bmedit.<fn>--> preload --ipcRenderer.invoke('bm:<name>')--> main --validated--> bmedit serve (stdin/stdout)
// Three layers of validators: (1) RENDERER_PARAMS: what the renderer may ask, closed objects; (2) ENGINE_RESULT: what the engine
// may answer (checked before anything reaches the renderer); (3) ENGINE_EVENT: engine events. The renderer handles ids, never paths.
import { CLIP_ID, JOB_ID, SLUG, UUID, anyJson, arr, bool, int, lit, nullable, num, obj, oneOf, opt, rec, str, type V } from './validate'

export const PROTOCOL = 'bmedit.ipc/1'
export const MAX_LINE = 1_000_000
export const MODES = ['auto', 'split', 'gpu_first', 'cpu_only'] as const
export type Mode = (typeof MODES)[number]
const KINDS = ['agency', 'office'] as const

const slug = str({ pattern: SLUG })
const projectId = str({ pattern: UUID })
const text = (max = 300) => str({ max })
// S-9: no control characters and no lone surrogates in the hook text (it ends up in an .ass file and in project.json)
const hookText = str({ max: 200, pattern: /^[^\x00-\x08\x0b-\x1f\ud800-\udfff]*$/u })
export const PROPOSAL_STATUS = ['proposed', 'accepted', 'rejected'] as const
export type ProposalStatus = (typeof PROPOSAL_STATUS)[number]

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
  // Clip intake (task 2.3). The renderer never holds a path: a native dialog (main) or a drop (the preload reads the path with
  // webUtils and sends it straight to main) STAGES the clip after the engine's allow-list accepted it, and the renderer gets an
  // opaque clip_id. `job.startAuto` takes that id (or the dev-only test clip), never a path.
  'clips.pick': obj({}),
  'clips.drop': obj({ paths: arr(str({ min: 1, max: 1024 }), 20), unreadable: opt(int({ min: 0, max: 20 })) }),
  'clips.forget': obj({ clip_id: str({ pattern: CLIP_ID }) }),
  'job.startAuto': obj({
    source: opt(lit('test_clip')),
    clip_id: opt(str({ pattern: CLIP_ID })),
    owner: slug,
    name: slug,
    style: slug,
    format: slug,
    hook_text: opt(hookText),
    gpu: opt(bool),
    mode: opt(oneOf(MODES))
  }),
  'job.cancel': obj({ job_id: str({ pattern: JOB_ID }) }),
  'project.list': obj({}),
  'project.get': obj({ project_id: projectId }),
  'report.path': obj({ project_id: projectId }),
  'project.decide': obj({
    project_id: projectId,
    decisions: arr(obj({ id: str({ pattern: /^p[0-9]{1,6}$/ }), status: oneOf(PROPOSAL_STATUS) }), 200)
  }),
  'project.rerender': obj({ project_id: projectId }),
  // S-3: NO approval flag. The approval is a native confirmation shown by the main process (Controller.confirmExport); a renderer that
  // sends `approve` (true or not) is refused by the closed schema.
  'project.export': obj({ project_id: projectId })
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
const proposal = obj(
  { id: text(20), kind: opt(nullable(text(40))), start: num, end: num, reason: text(200), confidence: num, status: oneOf(PROPOSAL_STATUS) },
  lenient
)
const cutItem = obj({ id: opt(text(20)), start: num, end: num, reason: text(200), confidence: opt(num), status: opt(text(20)) }, lenient)
const decision = obj(
  { stage: text(20), kind: opt(nullable(text(40))), start: opt(num), end: opt(num), reason: opt(text(300)), confidence: opt(num), status: text(20) },
  lenient
)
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
        obj(
          { project_id: projectId, owner: slug, slug, format: slug, status: text(20), created: text(40), style: slug, poster: opt(nullable(file)), duration: opt(nullable(num)) },
          lenient
        ),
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
      cuts: arr(cutItem, 5000),
      proposals: arr(proposal, 500),
      checks: arr(check, 100),
      warnings: arr(text(500), 200),
      timings: rec(anyJson, 64),
      hook: opt(nullable(obj({ source: opt(nullable(text(20))), text: opt(nullable(text(300))) }, lenient))),
      decisions: opt(arr(decision, 500)),
      duration_in: opt(nullable(num)),
      duration_out: opt(nullable(num)),
      routing: opt(obj({ mode: opt(nullable(text(20))), label: opt(nullable(text(60))), devices: opt(rec(nullable(text(20)), 16)) }, lenient)),
      contact_sheet: opt(arr(obj({ t: num, file }, lenient), 60)),
      needs_render: opt(bool),
      fallbacks: opt(arr(text(200), 20)),
      files: obj({ draft: nullable(file), report: nullable(file), final: nullable(file), poster: opt(nullable(file)) }, lenient)
    },
    lenient
  ),
  'clip.check': obj(
    { name: text(200), size_bytes: num, duration: num, w: nullable(int()), h: nullable(int()), fps: opt(nullable(num)), has_audio: bool },
    lenient
  ),
  'project.decide': obj({ proposals: arr(proposal, 500), needs_render: bool }, lenient),
  'project.rerender': obj({ job_id: str({ pattern: JOB_ID }), state: oneOf(['queued', 'running']) }, lenient),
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
    mode: text(20),
    fallbacks: opt(arr(text(200), 20))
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
type EngineProjectItem = Out<(typeof ENGINE_RESULT)['project.list']>['projects'][number]
/** A project of the library as the renderer sees it: the engine's file reference becomes a media URL (poster) in main. */
export type ProjectItem = Omit<EngineProjectItem, 'poster' | 'duration'> & { poster_url?: string | null; duration?: number | null }
export type CheckItem = Out<typeof check>
export type ProposalItem = Out<typeof proposal>
export type DecisionItem = Out<typeof decision>
export type CutItem = Out<typeof cutItem>

/** A clip the person chose, accepted by the engine's allow-list. `clip_id` is opaque; the path never leaves main. */
export interface ClipView {
  clip_id: string
  name: string
  size_bytes: number
  duration: number
  w: number | null
  h: number | null
  has_audio: boolean
}
export interface ClipRejected {
  name: string
  error: { code: string; message: string }
}
export interface ClipsResult {
  clips: ClipView[]
  rejected: ClipRejected[]
  canceled: boolean
}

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
  poster_url: string | null
  duration_in: number | null
  duration_out: number | null
  needs_render: boolean
  fallbacks: string[]
  routing: { mode: string | null; label: string | null; devices: Record<string, string | null> } | null
  hook: { source: string | null; text: string | null } | null
  decisions: DecisionItem[]
  proposals: ProposalItem[]
  cuts: CutItem[]
  contact_sheet: Array<{ t: number; media_url: string }>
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
  /** Opens the native file dialog (main process) and stages the chosen clips. */
  pickClips: () => Promise<Result<ClipsResult>>
  /** Dropped File objects: the preload turns them into paths (webUtils) and hands them to main; the page only gets clip ids back. */
  dropClips: (files: File[]) => Promise<Result<ClipsResult>>
  forgetClip: (clipId: string) => Promise<Result<{ forgotten: boolean }>>
  startAuto: (p: { clip_id: string; owner: string; name: string; style: string; format: string; hook_text?: string; gpu?: boolean; mode?: Mode }) => Promise<Result<{ job_id: string; state: string }>>
  decideProposals: (projectId: string, decisions: Array<{ id: string; status: ProposalStatus }>) => Promise<Result<{ proposals: ProposalItem[]; needs_render: boolean }>>
  rerenderProject: (projectId: string) => Promise<Result<{ job_id: string; state: string }>>
  cancelJob: (jobId: string) => Promise<Result<{ job_id: string; state: string }>>
  projectsList: () => Promise<Result<{ projects: ProjectItem[] }>>
  projectGet: (projectId: string) => Promise<Result<ProjectView>>
  reportPath: (projectId: string) => Promise<Result<{ rel: string }>>
  /** Exports to final/. The main process asks the person with a native confirmation first; declining returns E_APPROVAL_REQUIRED. */
  exportProject: (projectId: string) => Promise<Result<{ final: { rel: string; media_url: string }; package: { rel: string } }>>
  /** Single event channel. Returns the unsubscribe function. The event object of Electron never reaches the page. */
  onEvent: (cb: (e: BmEvent) => void) => () => void
}
