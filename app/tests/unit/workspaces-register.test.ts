// Task 3.W1: register, rename and remove workspaces from the app. The renderer never holds a path: the folder comes from a native
// dialog of the main process, the engine validates it, and the page gets an opaque root_id. Removing asks a native confirmation.
import { describe, expect, it } from 'vitest'
import { Controller, handleRendererCall } from '../../src/main/controller'
import { EngineError, type EngineClient, type EngineEvent } from '../../src/main/engine'
import { MediaRegistry } from '../../src/main/media'
import { RootStage } from '../../src/main/roots'
import type { BmEvent, UiSettings } from '../../src/shared/ipc'

const BSL = String.fromCharCode(92)
const FOLDER = ['C:', 'Users', 'Job', 'Documents', 'Agencia Barketing'].join(BSL)

class FakeEngine {
  calls: Array<{ method: string; params: Record<string, unknown> }> = []
  answers = new Map<string, unknown>()
  onStatus() {}
  onEvent(_cb: (e: EngineEvent) => void) {}
  onCrash() {}
  onReady() {}
  status() {
    return { state: 'ready', protocol: 'bmedit.ipc/1', engine: 'fake', dev: true, restarts: 0 }
  }
  async request(method: string, params: Record<string, unknown> = {}) {
    this.calls.push({ method, params })
    const a = this.answers.get(method)
    if (a instanceof Error) throw a
    return typeof a === 'function' ? (a as (p: unknown) => unknown)(params) : a
  }
}

function setup(o: { folder?: string | null; confirm?: boolean } = {}) {
  const engine = new FakeEngine()
  const media = new MediaRegistry()
  const events: BmEvent[] = []
  const kinds: string[] = []
  const asks: Array<{ label: string; kind: string; open: boolean }> = []
  const ui = {
    value: { remember: true, last_workspace: null } as UiSettings,
    get() {
      return this.value
    },
    set(p: Partial<UiSettings>) {
      this.value = { ...this.value, ...p }
    }
  }
  const c = new Controller({
    engine: engine as unknown as EngineClient,
    media,
    ui,
    emit: (e) => events.push(e),
    pickFiles: async () => [],
    confirmExport: async () => false,
    pickFolder: async (kind) => {
      kinds.push(kind)
      return o.folder === undefined ? FOLDER : o.folder
    },
    confirmRemoveWorkspace: async (ask) => {
      asks.push(ask)
      return o.confirm === true
    }
  })
  return { engine, media, c, ui, kinds, asks }
}

const checked = { name: 'Agencia Barketing', owners: 3, suggested_label: 'Agencia Barketing' }
type PickOk = { ok: true; value: { canceled: false; root_id: string; name: string; owners: number; suggested_label: string; kind: string } }

describe('workspace.pickRoot: the folder comes from the native dialog and is checked by the engine', () => {
  it('returns an opaque root_id, the folder NAME and the owner count, never the path', async () => {
    const { engine, c, kinds } = setup()
    engine.answers.set('workspace.check', checked)
    const r = (await handleRendererCall(c, 'workspace.pickRoot', { kind: 'agency' })) as PickOk
    expect(kinds).toEqual(['agency'])
    expect(engine.calls).toEqual([{ method: 'workspace.check', params: { kind: 'agency', root: FOLDER } }])
    expect(r.ok).toBe(true)
    expect(r.value).toMatchObject({ canceled: false, kind: 'agency', name: 'Agencia Barketing', owners: 3, suggested_label: 'Agencia Barketing' })
    expect(r.value.root_id).toMatch(/^[a-f0-9]{24}$/)
    expect(JSON.stringify(r)).not.toContain('Documents')
  })

  it('cancelled dialog: nothing reaches the engine', async () => {
    const { engine, c } = setup({ folder: null })
    expect(await handleRendererCall(c, 'workspace.pickRoot', { kind: 'office' })).toEqual({ ok: true, value: { canceled: true } })
    expect(engine.calls).toEqual([])
  })

  it('network, device and relative folders are refused in main BEFORE the engine', async () => {
    for (const bad of [BSL + BSL + 'servidor' + BSL + 'recurso', '//servidor/recurso', BSL + BSL + '?' + BSL + 'C:' + BSL + 'x', 'relativa', 'C:' + BSL + 'a:b']) {
      const { engine, c } = setup({ folder: bad })
      const r = await handleRendererCall(c, 'workspace.pickRoot', { kind: 'agency' })
      expect(r).toMatchObject({ ok: false, error: { code: 'E_PATH' } })
      expect(engine.calls).toEqual([])
    }
  })

  it('engine refusals come back as errors without folders', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.check', new EngineError('E_WORKSPACE', `esta carpeta no tiene marcas/ (${FOLDER})`))
    const r = await handleRendererCall(c, 'workspace.pickRoot', { kind: 'office' })
    expect(r).toMatchObject({ ok: false, error: { code: 'E_WORKSPACE' } })
    expect(JSON.stringify(r)).not.toContain('Documents')
  })

  it('closed schema: no path, no extra keys, only the two kinds', async () => {
    const { engine, c } = setup()
    for (const bad of [{}, { kind: 'both' }, { kind: 'agency', root: FOLDER }, { kind: 'agency', path: FOLDER }]) {
      expect(await handleRendererCall(c, 'workspace.pickRoot', bad)).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
    }
    expect(engine.calls).toEqual([])
  })
})

describe('workspace.add: only a staged root_id, validated again by the engine', () => {
  it('sends the staged path to the engine, forgets the id, returns the new workspace without a path', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.check', checked)
    engine.answers.set('workspace.add', { workspace_id: 'barketing', kind: 'agency', label: 'Barketing' })
    const pick = (await handleRendererCall(c, 'workspace.pickRoot', { kind: 'agency' })) as PickOk
    const r = await handleRendererCall(c, 'workspace.add', { root_id: pick.value.root_id, kind: 'agency', label: 'Barketing' })
    expect(r).toEqual({ ok: true, value: { workspace_id: 'barketing', kind: 'agency', label: 'Barketing' } })
    expect(engine.calls.at(-1)).toEqual({ method: 'workspace.add', params: { kind: 'agency', root: FOLDER, label: 'Barketing' } })
    // the id is single use
    const again = await handleRendererCall(c, 'workspace.add', { root_id: pick.value.root_id, kind: 'agency', label: 'Otra' })
    expect(again).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
  })

  it('W1-06: the root_id is tied to the type the engine checked; another type is refused in main', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.check', checked)
    const pick = (await handleRendererCall(c, 'workspace.pickRoot', { kind: 'agency' })) as PickOk
    expect(await handleRendererCall(c, 'workspace.add', { root_id: pick.value.root_id, kind: 'office', label: 'X' })).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
    expect(engine.calls.map((x) => x.method)).toEqual(['workspace.check'])
  })

  it('an engine refusal keeps the id so the person can fix the name and retry', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.check', checked)
    engine.answers.set('workspace.add', new EngineError('E_WORKSPACE', 'ya hay un espacio con ese nombre: use otro'))
    const pick = (await handleRendererCall(c, 'workspace.pickRoot', { kind: 'agency' })) as PickOk
    expect(await handleRendererCall(c, 'workspace.add', { root_id: pick.value.root_id, kind: 'agency', label: 'Repetido' })).toMatchObject({
      ok: false,
      error: { code: 'E_WORKSPACE' }
    })
    engine.answers.set('workspace.add', { workspace_id: 'nuevo', kind: 'agency', label: 'Nuevo' })
    expect(await handleRendererCall(c, 'workspace.add', { root_id: pick.value.root_id, kind: 'agency', label: 'Nuevo' })).toMatchObject({ ok: true })
  })

  it('an unknown root_id, a path instead of an id, bad labels and extra keys are refused without the engine', async () => {
    const { engine, c } = setup()
    const bad = [
      { root_id: 'a'.repeat(24), kind: 'agency', label: 'X' },
      { root: FOLDER, kind: 'agency', label: 'X' },
      { root_id: FOLDER, kind: 'agency', label: 'X' },
      { root_id: 'a'.repeat(24), kind: 'agency', label: '' },
      { root_id: 'a'.repeat(24), kind: 'agency', label: 'x'.repeat(61) },
      { root_id: 'a'.repeat(24), kind: 'agency', label: 'a\nb' },
      { root_id: 'a'.repeat(24), kind: 'agency', label: 'X', id: 'x' }
    ]
    for (const b of bad) expect((await handleRendererCall(c, 'workspace.add', b)).ok).toBe(false)
    expect(engine.calls).toEqual([])
  })
})

describe('workspace.remove: native confirmation, folder never touched', () => {
  const list = { workspaces: [{ workspace_id: 'barketing', kind: 'agency', label: 'Barketing', available: true }] }

  it('declined: the engine never receives workspace.remove', async () => {
    const { engine, c, asks } = setup({ confirm: false })
    engine.answers.set('workspace.list', list)
    expect(await handleRendererCall(c, 'workspace.remove', { workspace_id: 'barketing' })).toEqual({ ok: true, value: { removed: false, closed: false } })
    expect(asks).toEqual([{ label: 'Barketing', kind: 'agency', open: false }])
    expect(engine.calls.map((x) => x.method)).toEqual(['workspace.list'])
  })

  it('confirmed on the OPEN workspace: closes it in main too (media root, last workspace)', async () => {
    const { engine, media, c, ui, asks } = setup({ confirm: true })
    engine.answers.set('workspace.open', { workspace_id: 'barketing', kind: 'agency', label: 'Barketing', root: FOLDER, owners: [] })
    engine.answers.set('workspace.list', list)
    engine.answers.set('workspace.remove', { workspace_id: 'barketing', kind: 'agency', label: 'Barketing', closed: true })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'barketing' })
    await handleRendererCall(c, 'ui.set', { last_workspace: { workspace_id: 'barketing', kind: 'agency', label: 'Barketing' } })
    expect(ui.value.last_workspace?.workspace_id).toBe('barketing')
    const r = await handleRendererCall(c, 'workspace.remove', { workspace_id: 'barketing' })
    expect(r).toEqual({ ok: true, value: { removed: true, closed: true } })
    expect(asks[0]).toEqual({ label: 'Barketing', kind: 'agency', open: true })
    expect(media.activeRoot).toBeNull()
    expect(ui.value.last_workspace).toBeNull()
  })

  it('an unknown workspace is refused before the dialog', async () => {
    const { engine, c, asks } = setup({ confirm: true })
    engine.answers.set('workspace.list', list)
    expect(await handleRendererCall(c, 'workspace.remove', { workspace_id: 'nadie' })).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
    expect(asks).toEqual([])
  })
})

describe('workspace.rename', () => {
  it('passes the label to the engine and updates the open workspace label', async () => {
    const { engine, c } = setup()
    engine.answers.set('workspace.open', { workspace_id: 'barketing', kind: 'agency', label: 'Barketing', root: FOLDER, owners: [] })
    engine.answers.set('workspace.rename', { workspace_id: 'barketing', kind: 'agency', label: 'Barketing Media' })
    await handleRendererCall(c, 'workspace.open', { workspace_id: 'barketing' })
    expect(await handleRendererCall(c, 'workspace.rename', { workspace_id: 'barketing', label: 'Barketing Media' })).toEqual({
      ok: true,
      value: { workspace_id: 'barketing', kind: 'agency', label: 'Barketing Media' }
    })
    expect(engine.calls.at(-1)).toEqual({ method: 'workspace.rename', params: { workspace_id: 'barketing', label: 'Barketing Media' } })
  })
})

describe('RootStage', () => {
  it('keeps at most a few roots and expires them', () => {
    let now = 1000
    const s = new RootStage(() => now)
    const ids = Array.from({ length: 7 }, (_, i) => s.stage(`C:${BSL}r${i}`))
    expect(s.resolve(ids[0]!)).toBeNull() // only the last 5 stay
    expect(s.resolve(ids[6]!)).toBe(`C:${BSL}r6`)
    now += 11 * 60_000
    expect(s.resolve(ids[6]!)).toBeNull()
  })
})
