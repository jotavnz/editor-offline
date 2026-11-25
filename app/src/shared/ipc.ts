// IPC contract, all of it in one place and with NO Electron imports (unit tested in plain Node).
//   renderer --window.bmedit.<fn>--> preload --ipcRenderer.invoke('bm:<name>')--> main --validated--> bmedit serve (stdin/stdout)
// Three layers of validators: (1) RENDERER_PARAMS: what the renderer may ask, closed objects; (2) ENGINE_RESULT: what the engine
// may answer (checked before anything reaches the renderer); (3) ENGINE_EVENT: engine events. The renderer handles ids, never paths.
import { CLIP_ID, JOB_ID, ROOT_ID, SLUG, UUID, ValidationError, anyJson, arr, bool, int, lit, nullable, num, obj, oneOf, opt, rec, str, type V } from './validate'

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
// Task 3.W1: a workspace name. No control, format (bidi) or surrogate characters; the engine checks it again (workspaces.check_label).
export const WS_LABEL_MAX = 60
const wsLabel = str({ min: 1, max: WS_LABEL_MAX, pattern: /^[^\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Zl}\p{Zp}]+$/u })
const kind = oneOf(KINDS)
// Phase 3 (3.2): one edit of the transcript. Closed: words.cut / words.restore take a range, word.text a word and its new text.
const wordIdx = int({ min: 0, max: 200_000 })
const secs = (x: unknown, p = '$'): number => {
  const n = num(x, p)
  if (n < 0 || n > 100_000) throw new ValidationError(`${p}: valor fuera de rango`)
  return n
}
const exactDur = (x: unknown, p = '$'): number => {
  const n = num(x, p)
  if (n < 0.2 || n > 5) throw new ValidationError(`${p}: entre 0,2 y 5 segundos`)
  return n
}
export const QUALITY_IDS = ['exposure', 'white_balance', 'denoise', 'sharpen', 'stabilize', 'lut', 'voice_denoise', 'highpass', 'dehum', 'deesser', 'level_match'] as const
export const SFX_ON = ['hook', 'cut', 'keyword', 'number', 'periodic'] as const
const editOp: V<EditOp> = (x, p = '$') => {
  const op = typeof x === 'object' && x !== null ? (x as { op?: unknown }).op : undefined
  switch (op) {
    case 'words.cut':
    case 'words.restore':
      return obj({ op: oneOf(['words.cut', 'words.restore'] as const), from: wordIdx, to: wordIdx })(x, p)
    case 'word.text':
      return obj({ op: lit('word.text'), i: wordIdx, text: str({ min: 1, max: 60, pattern: /^[^\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Zl}\p{Zp}]+$/u }) })(x, p)
    case 'span.restore':
    case 'span.cut':
      return obj({ op: oneOf(['span.restore', 'span.cut'] as const), start: secs, end: secs })(x, p)
    case 'sfx.remove':
    case 'sfx.restore':
      return obj({ op: oneOf(['sfx.remove', 'sfx.restore'] as const), on: oneOf(SFX_ON), t: secs })(x, p)
    case 'sfx.move':
      return obj({ op: lit('sfx.move'), on: oneOf(SFX_ON), t: secs, to: secs })(x, p)
    case 'quality.set':
      return obj({ op: lit('quality.set'), id: oneOf(QUALITY_IDS), on: bool })(x, p)
  }
  throw new ValidationError(`${p}: cambio desconocido`)
}
const editOps = (x: unknown, p = '$') => {
  const list = arr(editOp, 200)(x, p)
  if (list.length === 0) throw new ValidationError(`${p}: se esperaba al menos un cambio`)
  return list
}
export const PROPOSAL_STATUS = ['proposed', 'accepted', 'rejected'] as const
export type ProposalStatus = (typeof PROPOSAL_STATUS)[number]

// ---------------------------------------------------------------- (1) renderer -> main
const exportFps: V<24 | 30> = (x, p) => x === 24 ? 24 : lit(30)(x, p)
const qualityOptions = { upscale: opt(bool), interpolate: opt(bool) }

export const RENDERER_PARAMS = {
  'engine.status': obj({}),
  'system.info': obj({}),
  'settings.get': obj({}),
  'perf.table': obj({ mode: oneOf(MODES) }),
  'settings.set': obj({ ...qualityOptions, performance_mode: opt(oneOf(MODES)), parallel_videos: opt(int({ min: 1, max: 3 })) }),
  'workspace.list': obj({}),
  'workspace.open': obj({ workspace_id: slug }),
  // Task 3.W1: register, rename, remove. The folder is chosen in a NATIVE dialog of the main process (pickRoot) and checked by the
  // engine; the page only gets an opaque root_id and the folder's name. Removing asks a native confirmation and never deletes a folder.
  'workspace.pickRoot': obj({ kind }),
  'workspace.add': obj({ root_id: str({ pattern: ROOT_ID }), kind, label: wsLabel }),
  'workspace.rename': obj({ workspace_id: slug, label: wsLabel }),
  'workspace.remove': obj({ workspace_id: slug }),
  // Local UI settings (answered by the main process, never by the engine): remember the last workspace.
  'ui.get': obj({}),
  'ui.set': obj({
    remember: opt(bool),
    last_workspace: opt(nullable(obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80) })))
  }),
  'styles.list': obj({ owner: opt(slug) }),
  // Phase 3 (3.2): the corrector editor. The engine owns the edits; ops are closed objects, ranges checked by the engine.
  'edit.get': obj({ project_id: projectId }),
  'edit.apply': obj({ project_id: projectId, base_rev: int({ min: 0, max: 1_000_000_000 }), ops: editOps }),
  'edit.undo': obj({ project_id: projectId }),
  'edit.redo': obj({ project_id: projectId }),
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
    mode: opt(oneOf(MODES)),
    // Phase 3 (3.6): Assisted mode, fillers and retakes are only proposed (the person decides in the editor)
    assist: opt(bool)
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
  // Task 2.4: the 540p proxy for the review preview (built once by the engine) and choosing one of the 3 hook candidates.
  'project.proxy': obj({ project_id: projectId }),
  'project.hook': obj({ project_id: projectId, choice: int({ min: 0, max: 9 }) }),
  // Phase 3 (3.4): exact view, up to 5 s of the output rendered by the engine with the current edits (the draft is not touched)
  'project.exact': obj({ project_id: projectId, start: secs, duration: opt(exactDur) }),
  // S-3: NO approval flag. The approval is a native confirmation shown by the main process (Controller.confirmExport); a renderer that
  // sends `approve` (true or not) is refused by the closed schema.
  'project.export': obj({ project_id: projectId, profile: opt(oneOf(['draft', 'final'])), resolution: opt(oneOf(['source', '720'])), fps: opt(exportFps) }),
  // Style from a reference (R5 / ADR-011): the reference is a clip staged like any other (native dialog -> clip_id); the draft is
  // saved into the workspace only when the person asks (style.saveDraft), marked "sin revisar".
  'style.fromReference': obj({ clip_id: str({ pattern: CLIP_ID }), owner: opt(slug) }),
  'style.saveDraft': obj({ style_id: slug, owner: opt(slug) })
} as const
export type RendererMethod = keyof typeof RENDERER_PARAMS
export type RendererParams<M extends RendererMethod> = ReturnType<(typeof RENDERER_PARAMS)[M]>
export const RENDERER_METHODS = Object.keys(RENDERER_PARAMS) as RendererMethod[]

// ---------------------------------------------------------------- (2) engine -> main (responses)
const lenient = { strict: false }
const file = obj({ rel: text(500), abs: text(1000) }, lenient)
const check = obj({ check: text(80), status: oneOf(['ok', 'warn', 'fail']), detail: opt(text(500)) }, lenient)
const settings = obj({ ...qualityOptions, performance_mode: oneOf(MODES), parallel_videos: int({ min: 1, max: 3 }) }, lenient)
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
const hookCandidate = obj({ text: text(300), score: num, reason: opt(nullable(text(300))), start: opt(num), end: opt(num) }, lenient)
// Older projects can contain placeholder entries. Match project.hook's index in the list of candidates with text.
const hookCandidates: V<Array<ReturnType<typeof hookCandidate>>> = (raw, path) =>
  arr(anyJson, 10)(raw, path)
    .filter((value): value is Record<string, unknown> => typeof value === 'object' && value !== null && typeof (value as { text?: unknown }).text === 'string')
    .map((value, index) => hookCandidate(value, `${path}[${index}]`))
const hookObj = obj({ source: opt(nullable(text(20))), text: opt(nullable(text(300))), candidates: opt(hookCandidates) }, lenient)
export const WORD_STATES = ['kept', 'cut', 'cut_manual', 'proposed', 'restored'] as const
export type WordState = (typeof WORD_STATES)[number]
const editView = obj(
    {
      rev: int({ min: 0 }),
      dirty: bool,
      can_undo: bool,
      can_redo: bool,
      needs_render: bool,
      keep: arr(obj({ start: num, end: num }, lenient), 5000),
      words: arr(obj({ i: int({ min: 0 }), text: text(80), start: num, end: num, state: oneOf(WORD_STATES), edited: bool }, lenient), 200_000),
      panels: obj(
        {
          cuts: arr(obj({ kind: oneOf(['auto', 'manual', 'proposal'] as const), id: opt(nullable(text(20))), start: num, end: num, reason: text(200), restored: bool, status: opt(nullable(text(20))) }, lenient), 5000),
          sfx: arr(obj({ on: text(20), t: num, sound: text(80), source: text(120), gain_db: opt(nullable(num)), reason: text(200), state: oneOf(['on', 'removed', 'moved'] as const), to: nullable(num) }, lenient), 500),
          quality: arr(obj({ id: text(40), label: text(80), applied: bool, reason: text(200), off: bool }, lenient), 50)
        },
        lenient
      )
    },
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
  'perf.table': obj({
    rows: arr(obj({ task: text(80), label: text(100), device: text(80), backend: text(100), note: text(500), measured: nullable(text(200)), measured_rtf: opt(nullable(num)) }, lenient), 64),
    quality: obj({ upscale: bool, interpolate: bool, gpu: nullable(text(200)), estimate_upscale_s: num, estimate_interpolate_s: num, estimate_both_s: num })
  }, lenient),
  'settings.get': obj({ settings, modes }, lenient),
  'settings.set': obj({ settings, modes }, lenient),
  'workspace.list': obj({ workspaces: arr(obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80), available: opt(bool) }, lenient), 100) }, lenient),
  'workspace.check': obj({ name: text(200), owners: int({ min: 0 }), suggested_label: text(80) }, lenient),
  'workspace.add': obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80) }, lenient),
  'workspace.rename': obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80) }, lenient),
  'workspace.remove': obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80), closed: bool }, lenient),
  'workspace.open': obj({ workspace_id: slug, kind: oneOf(KINDS), label: text(80), root: text(1000), owners: arr(slug, 500), recovered: opt(int({ min: 0 })) }, lenient),
  'styles.list': obj(
    {
      styles: arr(
        obj(
          {
            style_id: slug,
            name: text(80),
            version: text(40),
            scope: text(40),
            origin: opt(oneOf(['app', 'workspace'])),
            reviewed: opt(bool),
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
      hook: opt(nullable(hookObj)),
      hook_on_screen: opt(bool),
      sources: opt(arr(obj({ id: opt(text(40)), duration: opt(nullable(num)), w: opt(nullable(int())), h: opt(nullable(int())), fps: opt(nullable(num)), has_audio: opt(nullable(bool)) }, lenient), 20)),
      decisions: opt(arr(decision, 500)),
      duration_in: opt(nullable(num)),
      duration_out: opt(nullable(num)),
      routing: opt(obj({ mode: opt(nullable(text(20))), label: opt(nullable(text(60))), devices: opt(rec(nullable(text(20)), 16)) }, lenient)),
      contact_sheet: opt(arr(obj({ t: num, file }, lenient), 60)),
      needs_render: opt(bool),
      fallbacks: opt(arr(text(200), 20)),
      files: obj({ draft: nullable(file), report: nullable(file), final: nullable(file), poster: opt(nullable(file)), proxy: opt(nullable(file)) }, lenient)
    },
    lenient
  ),
  'project.proxy': obj(
    { proxy: file, duration: num, w: nullable(int()), h: nullable(int()), fps: nullable(num), reused: bool, elapsed_s: num, keep: arr(anyJson, 5000) },
    lenient
  ),
  'project.hook': obj({ hook: hookObj, needs_render: bool }, lenient),
  'project.exact': obj({ file, start: num, duration: num, encoder: text(60), elapsed_s: num }, lenient),
  'clip.check': obj(
    { name: text(200), size_bytes: num, duration: num, w: nullable(int()), h: nullable(int()), fps: opt(nullable(num)), has_audio: bool },
    lenient
  ),
  'project.decide': obj({ proposals: arr(proposal, 500), needs_render: bool }, lenient),
  'project.rerender': obj({ job_id: str({ pattern: JOB_ID }), state: oneOf(['queued', 'running']) }, lenient),
  'report.path': file,
  'project.export': obj({ final: file, package: file }, lenient),
  'style.fromReference': obj({ job_id: str({ pattern: JOB_ID }), state: oneOf(['queued', 'running']) }, lenient),
  'edit.get': editView,
  'edit.apply': editView,
  'edit.undo': editView,
  'edit.redo': editView,
  'style.saveDraft': obj({ style_id: slug, name: text(80), reviewed: bool, location: text(300) }, lenient)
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
/** job.done of a style-from-reference job: the draft's id, where it was written (workspace-relative) and every field with its confidence. */
const refField = obj({ path: text(120), value: anyJson, confidence: text(20), score: num, evidence: text(300) }, lenient)
const refResult = obj(
  { kind: lit('reference'), style_id: slug, draft_dir: text(300), fields: arr(refField, 200), warnings: arr(text(300), 50), elapsed_s: opt(nullable(num)) },
  lenient
)
const jobResult: V<Out<typeof summary> | Out<typeof refResult>> = (x, p) =>
  typeof x === 'object' && x !== null && (x as { kind?: unknown }).kind === 'reference' ? refResult(x, p) : summary(x, p)
const errorObj = obj({ code: text(40), message: text(500) })
export const ENGINE_EVENT = {
  progress: obj(
    { event: lit('progress'), job: str({ pattern: JOB_ID }), step: text(40), label: text(80), pct: int({ min: 0, max: 100 }), elapsed_s: num, device: opt(text(20)) },
    lenient
  ),
  'job.done': obj({ event: lit('job.done'), job: str({ pattern: JOB_ID }), result: jobResult }, lenient),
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
export type ReferenceResult = Out<typeof refResult>
export type ReferenceField = Out<typeof refField>
export const isReferenceResult = (r: JobSummary | ReferenceResult): r is ReferenceResult => (r as { kind?: unknown }).kind === 'reference'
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
export type HookCandidate = Out<typeof hookCandidate>
export interface Span {
  start: number
  end: number
}
export interface ProxyView {
  media_url: string
  duration: number
  w: number | null
  h: number | null
  fps: number | null
  reused: boolean
  elapsed_s: number
}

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

/** Task 3.W1: a folder chosen in the native dialog and accepted by the engine. `root_id` is opaque; the path never leaves main. */
export type PickedRoot =
  | { canceled: true }
  | { canceled: false; root_id: string; kind: 'agency' | 'office'; name: string; owners: number; suggested_label: string }
export interface WorkspaceRef {
  workspace_id: string
  kind: 'agency' | 'office'
  label: string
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
  hook: { source: string | null; text: string | null; candidates: HookCandidate[] } | null
  hook_on_screen: boolean
  /** What the draft keeps (source time), from the engine. */
  keep: Span[]
  source: { duration: number | null; fps: number | null; w: number | null; h: number | null } | null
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
  /** Phase 3 (3.6): projects left half-done by a close, recovered when the workspace opened. */
  recovered?: number
}

export type BmEvent =
  | { type: 'engine'; status: EngineStatus }
  | { type: 'progress'; job: string; step: string; label: string; pct: number; elapsed_s: number; device?: string }
  | { type: 'job.done'; job: string; result: JobSummary | ReferenceResult }
  | { type: 'job.error'; job: string; error: { code: string; message: string } }
  | { type: 'job.cancelled'; job: string }

export type EditView = Out<typeof editView>
export type EditWord = EditView['words'][number]
export type EditPanels = EditView['panels']
export type EditOp =
  | { op: 'words.cut' | 'words.restore'; from: number; to: number }
  | { op: 'word.text'; i: number; text: string }
  | { op: 'span.restore' | 'span.cut'; start: number; end: number }
  | { op: 'sfx.remove' | 'sfx.restore'; on: (typeof SFX_ON)[number]; t: number }
  | { op: 'sfx.move'; on: (typeof SFX_ON)[number]; t: number; to: number }
  | { op: 'quality.set'; id: (typeof QUALITY_IDS)[number]; on: boolean }

export interface ExactView {
  media_url: string
  start: number
  duration: number
  elapsed_s: number
}

export type ExportOptions = Omit<RendererParams<'project.export'>, 'project_id'>
export type PerformanceTable = Out<(typeof ENGINE_RESULT)['perf.table']>

export interface BmeditApi {
  ping: () => Promise<{ pong: true; appVersion: string }>
  engineStatus: () => Promise<Result<EngineStatus>>
  systemInfo: () => Promise<Result<SystemInfo>>
  settingsGet: () => Promise<Result<SettingsView>>
  perfTable: (mode: Mode) => Promise<Result<PerformanceTable>>
  settingsSet: (p: RendererParams<'settings.set'>) => Promise<Result<SettingsView>>
  workspacesList: () => Promise<Result<{ workspaces: WorkspaceItem[] }>>
  workspaceOpen: (workspaceId: string) => Promise<Result<OpenedWorkspace>>
  /** Task 3.W1: native folder dialog (main) + engine check. The page gets a root_id and the folder's name, never the path. */
  workspacePickRoot: (kind: 'agency' | 'office') => Promise<Result<PickedRoot>>
  workspaceAdd: (p: { root_id: string; kind: 'agency' | 'office'; label: string }) => Promise<Result<WorkspaceRef>>
  workspaceRename: (workspaceId: string, label: string) => Promise<Result<WorkspaceRef>>
  /** Native confirmation in main; removing only forgets the entry, the folder is never touched. */
  workspaceRemove: (workspaceId: string) => Promise<Result<{ removed: boolean; closed: boolean }>>
  uiGet: () => Promise<Result<UiSettings>>
  uiSet: (p: { remember?: boolean; last_workspace?: UiSettings['last_workspace'] }) => Promise<Result<UiSettings>>
  stylesList: (owner?: string) => Promise<Result<{ styles: StyleItem[] }>>
  startAutoTestClip: (p: { owner: string; name: string; style: string; format: string; hook_text?: string; gpu?: boolean; mode?: Mode; assist?: boolean }) => Promise<Result<{ job_id: string; state: string }>>
  /** Opens the native file dialog (main process) and stages the chosen clips. */
  pickClips: () => Promise<Result<ClipsResult>>
  /** Dropped File objects: the preload turns them into paths (webUtils) and hands them to main; the page only gets clip ids back. */
  dropClips: (files: File[]) => Promise<Result<ClipsResult>>
  forgetClip: (clipId: string) => Promise<Result<{ forgotten: boolean }>>
  startAuto: (p: { clip_id: string; owner: string; name: string; style: string; format: string; hook_text?: string; gpu?: boolean; mode?: Mode; assist?: boolean }) => Promise<Result<{ job_id: string; state: string }>>
  decideProposals: (projectId: string, decisions: Array<{ id: string; status: ProposalStatus }>) => Promise<Result<{ proposals: ProposalItem[]; needs_render: boolean }>>
  rerenderProject: (projectId: string) => Promise<Result<{ job_id: string; state: string }>>
  /** The 540p proxy of the source for the review preview (the engine builds it once). */
  projectProxy: (projectId: string) => Promise<Result<ProxyView>>
  /** Choose one of the hook candidates (index); the draft changes on the next re-render. */
  chooseHook: (projectId: string, choice: number) => Promise<Result<{ hook: { source: string | null; text: string | null }; needs_render: boolean }>>
  cancelJob: (jobId: string) => Promise<Result<{ job_id: string; state: string }>>
  projectsList: () => Promise<Result<{ projects: ProjectItem[] }>>
  projectGet: (projectId: string) => Promise<Result<ProjectView>>
  reportPath: (projectId: string) => Promise<Result<{ rel: string }>>
  /** Exports to final/. The main process asks the person with a native confirmation first; declining returns E_APPROVAL_REQUIRED. */
  exportProject: (projectId: string, options?: ExportOptions) => Promise<Result<{ final: { rel: string; media_url: string }; package: { rel: string } }>>
  /** Starts the style-from-reference job on a staged clip (pickClips). Progress and the result arrive as job events. */
  styleFromReference: (p: { clip_id: string; owner?: string }) => Promise<Result<{ job_id: string; state: string }>>
  /** Copies the draft into the workspace's styles, marked "sin revisar". */
  styleSaveDraft: (p: { style_id: string; owner?: string }) => Promise<Result<{ style_id: string; name: string; reviewed: boolean; location: string }>>
  /** Phase 3 (3.4): render up to 5 s of the output exactly (real engine, current edits) without touching the draft. */
  projectExact: (projectId: string, start: number, duration?: number) => Promise<Result<ExactView>>
  /** Phase 3 (3.2): the corrector editor. Every change is saved by the engine at once; base_rev detects a stale view. */
  editGet: (projectId: string) => Promise<Result<EditView>>
  editApply: (projectId: string, baseRev: number, ops: EditOp[]) => Promise<Result<EditView>>
  editUndo: (projectId: string) => Promise<Result<EditView>>
  editRedo: (projectId: string) => Promise<Result<EditView>>
  /** Single event channel. Returns the unsubscribe function. The event object of Electron never reaches the page. */
  onEvent: (cb: (e: BmEvent) => void) => () => void
}
