// The only place that turns a validated renderer request into engine calls and shapes the answer for the renderer.
// No Electron imports. The renderer never sees an absolute path: the engine reports files, we map videos to media ids.
import { EngineError, type EngineClient } from './engine'
import { MediaRegistry } from './media'
import {
  RENDERER_PARAMS,
  type BmEvent,
  type EngineStatus,
  type OpenedWorkspace,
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

export interface ControllerDeps {
  engine: EngineClient
  ui: UiSettingsStore
  media: MediaRegistry
  emit: (e: BmEvent) => void
}

export function toError(e: unknown): { code: string; message: string } {
  if (e instanceof EngineError) return { code: e.code, message: e.message }
  if (e instanceof ValidationError) return { code: 'E_INVALID_PARAMS', message: e.message }
  return { code: 'E_INTERNAL', message: 'error interno de la aplicacion' }
}

export class Controller {
  private openWorkspace: string | null = null
  private running = new Set<string>()

  constructor(private readonly d: ControllerDeps) {
    d.engine.onStatus((status) => d.emit({ type: 'engine', status }))
    d.engine.onEvent((ev) => this.onEngineEvent(ev.name, ev.data))
    d.engine.onCrash(() => {
      // jobs that were running died with the engine: tell the renderer so the panel does not wait forever
      for (const job of this.running) d.emit({ type: 'job.error', job, error: { code: 'E_ENGINE_DOWN', message: 'el motor se detuvo; el trabajo se perdio' } })
      this.running.clear()
    })
    d.engine.onReady(() => {
      // after a restart the engine has no open workspace: reopen the one the person had
      if (this.openWorkspace) void this.d.engine.request('workspace.open', { workspace_id: this.openWorkspace }).catch(() => undefined)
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
      this.d.emit({ type: 'job.error', job: data['job'], error: data['error'] })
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
      case 'ui.set': {
        this.d.ui.set(params as Partial<UiSettings>)
        return this.d.ui.get()
      }
      case 'system.info':
      case 'settings.get':
      case 'workspace.list':
      case 'project.list':
        return e.request(method, {}, 60_000)
      case 'settings.set':
      case 'styles.list':
      case 'job.cancel':
        return e.request(method, params)
      case 'project.get':
        return this.projectView(await e.request('project.get', params))
      case 'workspace.open': {
        const r = (await e.request('workspace.open', params)) as Obj
        this.openWorkspace = r['workspace_id']
        this.d.media.setRoot(r['root']) // the root stays in main; the renderer gets ids only
        const view: OpenedWorkspace = { workspace_id: r['workspace_id'], kind: r['kind'], label: r['label'], owners: r['owners'] }
        return view
      }
      case 'job.startAuto':
        return e.request('job.start', { kind: 'auto', ...params, source: { kind: 'test_clip' } })
      case 'report.path': {
        const r = (await e.request('report.path', params)) as Obj
        return { rel: r['rel'] }
      }
      case 'project.export': {
        const r = (await e.request('project.export', { project_id: params['project_id'], approve: true }, 300_000)) as Obj
        return { final: await this.mediaRef(r['final']), package: { rel: r['package'].rel } }
      }
    }
  }

  private async mediaRef(f: { rel: string; abs: string } | null): Promise<{ rel: string; media_url: string } | null> {
    if (!f) return null
    const id = await this.d.media.register(f.abs)
    return id ? { rel: f.rel, media_url: `bmedit-media://${id}` } : null
  }

  private async projectView(r: unknown): Promise<ProjectView> {
    const p = r as Obj
    return {
      project_id: p['project_id'],
      owner: p['owner'],
      slug: p['slug'],
      format: p['format'],
      status: p['status'],
      style: p['style'],
      created: p['created'],
      keep_count: p['keep'].length,
      cut_count: p['cuts'].length,
      proposal_count: p['proposals'].length,
      checks: p['checks'],
      warnings: p['warnings'],
      timings: p['timings'],
      draft: await this.mediaRef(p['files'].draft),
      final: await this.mediaRef(p['files'].final),
      report: p['files'].report ? { rel: p['files'].report.rel } : null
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

