// The only place that turns a validated renderer request into engine calls and shapes the answer for the renderer.
// No Electron imports. The renderer never sees an absolute path: the engine reports files, we map videos to media ids,
// and clips are staged here by opaque id (clips.ts). The export approval is a native confirmation asked HERE (S-3).
import path from 'node:path'
import { baseName, looksLikeLocalPath, ClipStage } from './clips'
import { EngineError, type EngineClient } from './engine'
import { MediaRegistry } from './media'
import {
  RENDERER_PARAMS,
  type BmEvent,
  type ClipsResult,
  type EngineStatus,
  type OpenedWorkspace,
  type ProjectItem,
  type ProjectView,
  type RendererMethod,
  type Result,
  type UiSettings
} from '../shared/ipc'
import { ValidationError, type V } from '../shared/validate'

type Obj = Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any -- engine results are validated by ENGINE_RESULT before use

export interface UiSettingsStore {
  get(): UiSettings
  set(patch: Partial<UiSettings>): void
}

export interface ExportAsk {
  slug: string
  owner: string
  /** Absolute destination: shown only in the native dialog of the main process, never sent to the page. */
  destination: string
  replaces: boolean
}

export interface ControllerDeps {
  engine: EngineClient
  ui: UiSettingsStore
  media: MediaRegistry
  emit: (e: BmEvent) => void
  /** Native file dialog (main process). Returns the chosen paths, [] when cancelled. */
  pickFiles: () => Promise<string[]>
  /** Native confirmation (main process). true only when the person pressed "Exportar". */
  confirmExport: (ask: ExportAsk) => Promise<boolean>
  clips?: ClipStage
}

/** S-5 / N-4 second barrier: any absolute path that reaches a message becomes its file name. */
export function redactPaths(msg: string): string {
  return msg.replace(/(?:[A-Za-z]:[\\/]|\\\\|\/\/)[^'"\r\n]*/g, (m) => baseName(m.replace(/[\\/]+$/, '')))
}

export function toError(e: unknown): { code: string; message: string } {
  if (e instanceof EngineError) return { code: e.code, message: redactPaths(e.message) }
  if (e instanceof ValidationError) return { code: 'E_INVALID_PARAMS', message: e.message }
  return { code: 'E_INTERNAL', message: 'error interno de la aplicacion' }
}

const isString = (s: unknown): s is string => typeof s === 'string'

export class Controller {
  private openWorkspace: OpenedWorkspace | null = null
  private running = new Set<string>()
  private exportPending = false
  private readonly clips: ClipStage

  constructor(private readonly d: ControllerDeps) {
    this.clips = d.clips ?? new ClipStage()
    d.engine.onStatus((status) => d.emit({ type: 'engine', status }))
    d.engine.onEvent((ev) => this.onEngineEvent(ev.name, ev.data))
    d.engine.onCrash(() => {
      // jobs that were running (or queued) died with the engine: tell the renderer so the panel does not wait forever
      for (const job of this.running) d.emit({ type: 'job.error', job, error: { code: 'E_ENGINE_DOWN', message: 'el motor se detuvo; el trabajo se perdio' } })
      this.running.clear()
    })
    d.engine.onReady(() => {
      // after a restart the engine has no open workspace: reopen the one the person had
      if (this.openWorkspace) void this.d.engine.request('workspace.open', { workspace_id: this.openWorkspace.workspace_id }).catch(() => undefined)
    })
  }

  private onEngineEvent(name: string, data: Obj): void {
    if (name === 'progress') {
      this.running.add(data['job'])
      this.d.emit({ type: 'progress', job: data['job'], step: data['step'], label: data['label'], pct: data['pct'], elapsed_s: data['elapsed_s'], ...(data['device'] ? { device: data['device'] } : {}) })
    } else if (name === 'job.done') {
      this.running.delete(data['job'])
      this.d.emit({ type: 'job.done', job: data['job'], result: data['result'] })
    } else if (name === 'job.error') {
      this.running.delete(data['job'])
      this.d.emit({ type: 'job.error', job: data['job'], error: { code: data['error'].code, message: redactPaths(String(data['error'].message ?? '')) } })
    } else if (name === 'job.cancelled') {
      this.running.delete(data['job'])
      this.d.emit({ type: 'job.cancelled', job: data['job'] })
    }
  }

  status(): EngineStatus {
    return this.d.engine.status()
  }

  /** Entry for every renderer call. `params` is already validated by RENDERER_PARAMS. */
  async call(method: RendererMethod, params: Obj): Promise<unknown> {
    const e = this.d.engine
    switch (method) {
      case 'engine.status':
        return this.status()
      case 'ui.get':
        return this.d.ui.get()
      case 'ui.set':
        return this.uiSet(params)
      case 'system.info':
      case 'settings.get':
      case 'workspace.list':
        return e.request(method, {}, 60_000)
      case 'project.list':
        return this.projectList(await e.request('project.list', {}, 60_000))
      case 'settings.set':
      case 'styles.list':
      case 'job.cancel':
      case 'project.decide':
        return e.request(method, params)
      case 'project.get':
        return this.projectView(await e.request('project.get', params))
      case 'workspace.open': {
        const r = (await e.request('workspace.open', params)) as Obj
        this.openWorkspace = { workspace_id: r['workspace_id'], kind: r['kind'], label: r['label'], owners: r['owners'] }
        this.d.media.setRoot(r['root']) // the root stays in main; the renderer gets ids only
        return { ...this.openWorkspace }
      }
      case 'clips.pick':
        return this.stageMany(await this.d.pickFiles(), 0, true)
      case 'clips.drop':
        return this.stageMany(params['paths'], params['unreadable'] ?? 0, false)
      case 'clips.forget':
        return { forgotten: this.clips.forget(params['clip_id']) }
      case 'job.startAuto':
        return this.startAuto(params)
      case 'project.rerender': {
        const r = (await e.request('project.rerender', params)) as Obj
        this.running.add(r['job_id'])
        return r
      }
      case 'report.path': {
        const r = (await e.request('report.path', params)) as Obj
        return { rel: r['rel'] }
      }
      case 'project.export':
        return this.exportProject(params['project_id'])
    }
  }

  // ---------------------------------------------------------------- ui settings (N-2)
  private uiSet(params: Obj): UiSettings {
    const patch: Partial<UiSettings> = {}
    if (params['remember'] !== undefined) patch.remember = params['remember']
    if ('last_workspace' in params) {
      const lw = params['last_workspace'] as UiSettings['last_workspace']
      // only null, or the workspace that is actually open; kind and label come from the engine's answer, not from the page
      if (lw === null) patch.last_workspace = null
      else if (this.openWorkspace && lw.workspace_id === this.openWorkspace.workspace_id)
        patch.last_workspace = { workspace_id: this.openWorkspace.workspace_id, kind: this.openWorkspace.kind, label: this.openWorkspace.label }
    }
    const remember = patch.remember ?? this.d.ui.get().remember
    if (!remember) patch.last_workspace = null // asked not to be remembered: do not keep which brand was used
    this.d.ui.set(patch)
    return this.d.ui.get()
  }

  // ---------------------------------------------------------------- clip intake
  private async stageMany(paths: string[], unreadable: number, isDialog: boolean): Promise<ClipsResult> {
    const out: ClipsResult = { clips: [], rejected: [], canceled: isDialog && paths.length === 0 }
    for (const p of paths) {
      if (!looksLikeLocalPath(p)) {
        out.rejected.push({ name: baseName(p), error: { code: 'E_PATH', message: 'Solo se aceptan archivos de una unidad local de esta PC (no rutas de red ni de dispositivo).' } })
        continue
      }
      try {
        const info = (await this.d.engine.request('clip.check', { path: p }, 60_000)) as Obj
        out.clips.push(
          this.clips.stage(p, { name: info['name'], size_bytes: info['size_bytes'], duration: info['duration'], w: info['w'] ?? null, h: info['h'] ?? null, has_audio: !!info['has_audio'] })
        )
      } catch (err) {
        out.rejected.push({ name: baseName(p), error: toError(err) })
      }
    }
    for (let i = 0; i < unreadable; i++)
      out.rejected.push({ name: 'archivo', error: { code: 'E_PATH', message: 'No se pudo leer este archivo desde la ventana: suelte un archivo de su PC o use «Elegir archivos…».' } })
    return out
  }

  private async startAuto(params: Obj): Promise<unknown> {
    const { clip_id: clipId, source, ...rest } = params
    if ((clipId === undefined) === (source === undefined)) throw new ValidationError('$: indique clip_id o source, no ambos')
    let src: Obj
    if (clipId !== undefined) {
      const file = this.clips.resolve(clipId)
      if (!file) throw new EngineError('E_NOT_FOUND', 'El clip ya no esta disponible: vuelva a elegirlo.')
      src = { kind: 'file', path: file }
    } else src = { kind: 'test_clip' }
    const r = (await this.d.engine.request('job.start', { kind: 'auto', ...rest, source: src })) as Obj
    this.running.add(r['job_id']) // S-10.1: a queued job also needs its error if the engine dies
    if (clipId !== undefined) this.clips.forget(clipId)
    return r
  }

  // ---------------------------------------------------------------- export: the approval is HERE, never a flag from the page (S-3)
  private async exportProject(projectId: string): Promise<unknown> {
    if (this.exportPending) throw new EngineError('E_BUSY', 'Ya hay una confirmacion de exportacion abierta.')
    const proj = (await this.d.engine.request('project.get', { project_id: projectId })) as Obj
    if (proj['status'] !== 'draft' && proj['status'] !== 'reviewed') throw new EngineError('E_EXPORT', `Este video esta en estado «${proj['status']}»: solo se exporta un borrador revisado.`)
    const draft = proj['files']?.draft as { rel: string } | null | undefined
    const root = this.d.media.activeRoot
    if (!draft || !root) throw new EngineError('E_NOT_FOUND', 'Este video todavia no tiene borrador.')
    const projDir = path.posix.dirname(path.posix.dirname(draft.rel.replace(/\\/g, '/')))
    const destination = path.join(root, ...projDir.split('/'), 'final', `${proj['slug']}.mp4`)
    this.exportPending = true
    let approved = false
    try {
      approved = await this.d.confirmExport({ slug: proj['slug'], owner: proj['owner'], destination, replaces: !!proj['files']?.final })
    } finally {
      this.exportPending = false
    }
    if (approved !== true) throw new EngineError('E_APPROVAL_REQUIRED', 'No se exporto nada: la exportacion necesita tu confirmacion.')
    const r = (await this.d.engine.request('project.export', { project_id: projectId, approve: true }, 300_000)) as Obj
    return { final: await this.mediaRef(r['final']), package: { rel: r['package'].rel } }
  }

  // ---------------------------------------------------------------- shaping answers for the renderer
  private async mediaRef(f: { rel: string; abs: string } | null | undefined): Promise<{ rel: string; media_url: string } | null> {
    if (!f) return null
    const id = await this.d.media.register(f.abs)
    return id ? { rel: f.rel, media_url: `bmedit-media://${id}` } : null
  }

  private async mediaUrl(f: { rel: string; abs: string } | null | undefined): Promise<string | null> {
    return (await this.mediaRef(f))?.media_url ?? null
  }

  private async projectList(r: unknown): Promise<{ projects: ProjectItem[] }> {
    const list = ((r as Obj)['projects'] ?? []) as Obj[]
    const projects = await Promise.all(
      list.map(
        async (p): Promise<ProjectItem> => ({
          project_id: p['project_id'],
          owner: p['owner'],
          slug: p['slug'],
          format: p['format'],
          status: p['status'],
          created: p['created'],
          style: p['style'],
          poster_url: await this.mediaUrl(p['poster']),
          duration: typeof p['duration'] === 'number' ? p['duration'] : null
        })
      )
    )
    return { projects }
  }

  private async projectView(r: unknown): Promise<ProjectView> {
    const p = r as Obj
    const files = p['files'] ?? {}
    const sheet = await Promise.all(((p['contact_sheet'] ?? []) as Obj[]).map(async (c) => ({ t: c['t'] as number, url: await this.mediaUrl(c['file']) })))
    const routing = p['routing']
    return {
      project_id: p['project_id'],
      owner: p['owner'],
      slug: p['slug'],
      format: p['format'],
      status: p['status'],
      style: p['style'],
      created: p['created'],
      keep_count: (p['keep'] ?? []).length,
      cut_count: (p['cuts'] ?? []).length,
      proposal_count: (p['proposals'] ?? []).length,
      checks: p['checks'] ?? [],
      warnings: p['warnings'] ?? [],
      timings: p['timings'] ?? {},
      draft: await this.mediaRef(files.draft),
      final: await this.mediaRef(files.final),
      report: files.report ? { rel: files.report.rel } : null,
      poster_url: await this.mediaUrl(files.poster),
      duration_in: typeof p['duration_in'] === 'number' ? p['duration_in'] : null,
      duration_out: typeof p['duration_out'] === 'number' ? p['duration_out'] : null,
      needs_render: p['needs_render'] === true,
      fallbacks: p['fallbacks'] ?? [],
      routing: routing ? { mode: routing.mode ?? null, label: routing.label ?? null, devices: routing.devices ?? {} } : null,
      hook: p['hook'] ? { source: p['hook'].source ?? null, text: p['hook'].text ?? null } : null,
      decisions: p['decisions'] ?? [],
      proposals: p['proposals'] ?? [],
      cuts: p['cuts'] ?? [],
      contact_sheet: sheet.filter((c): c is { t: number; url: string } => isString(c.url)).map((c) => ({ t: c.t, media_url: c.url }))
    }
  }
}

/** Validates a renderer call and runs it; never throws: the renderer receives a Result. */
export async function handleRendererCall(c: Controller, method: string, raw: unknown): Promise<Result<unknown>> {
  if (!Object.prototype.hasOwnProperty.call(RENDERER_PARAMS, method)) return { ok: false, error: { code: 'E_UNKNOWN_METHOD', message: 'metodo desconocido' } }
  const m = method as RendererMethod
  try {
    const params = (RENDERER_PARAMS[m] as V<Obj>)(raw ?? {})
    return { ok: true, value: await c.call(m, params) }
  } catch (e) {
    return { ok: false, error: toError(e) }
  }
}
