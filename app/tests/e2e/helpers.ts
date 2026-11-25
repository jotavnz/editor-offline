import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { randomUUID } from 'node:crypto'
import { _electron as electron, type ElectronApplication, type Page } from '@playwright/test'

export const appDir = path.resolve(__dirname, '../..')

export interface FxProject {
  owner: string
  slug: string
  status: 'new' | 'processing' | 'draft' | 'reviewed' | 'exported'
  daysAgo?: number
  format?: string
}
export interface FxWorkspace {
  id: string
  kind: 'agency' | 'office'
  label: string
  owners: string[]
  projects: FxProject[]
}
export interface Fixture {
  base: string
  home: string
  userData: string
  roots: Record<string, string>
}

const isoDay = (daysAgo: number): string => new Date(Date.now() - daysAgo * 86_400_000).toISOString().slice(0, 10)

/** Builds real workspace folders with real project.json files (same shape as the engine's create_project): no engine mocks. */
export function makeFixture(workspaces: FxWorkspace[]): Fixture {
  const base = mkdtempSync(path.join(tmpdir(), 'bmedit-e2e-ui-'))
  const home = path.join(base, 'home')
  const userData = path.join(base, 'userdata')
  mkdirSync(home)
  mkdirSync(userData)
  const roots: Record<string, string> = {}
  for (const w of workspaces) {
    const root = path.join(base, `espacio-${w.id}`)
    roots[w.id] = root
    const dir = w.kind === 'agency' ? 'clientes' : 'marcas'
    for (const o of w.owners) mkdirSync(path.join(root, dir, o), { recursive: true })
    for (const p of w.projects) {
      const pdir = path.join(root, dir, p.owner, 'videos', `${isoDay(p.daysAgo ?? 1).replace(/-/g, '').slice(2)}-${p.slug}`)
      for (const sub of ['raw', 'work', 'final', 'thumbnails']) mkdirSync(path.join(pdir, sub), { recursive: true })
      const data = {
        schema: 'bmedit.project/1',
        id: randomUUID(),
        workspace_id: w.id,
        owner: { kind: w.kind === 'agency' ? 'client' : 'brand', slug: p.owner },
        slug: p.slug,
        created: isoDay(p.daysAgo ?? 1),
        format: p.format ?? 'hablado',
        style: { pack: 'base-barketing', version: '1.0.0' },
        mode: 'auto',
        status: p.status,
        sources: [],
        cuts: [],
        decisions: [],
        warnings: [],
        timings: {},
        exports: []
      }
      writeFileSync(path.join(pdir, 'project.json'), JSON.stringify(data, null, 2))
    }
  }
  writeFileSync(path.join(home, 'workspaces.json'), JSON.stringify({ workspaces: workspaces.map((w) => ({ id: w.id, kind: w.kind, root: roots[w.id], label: w.label })) }))
  return { base, home, userData, roots }
}

export interface Launched {
  app: ElectronApplication
  page: Page
  errors: string[]
  stdout: string[]
}

/** Production path (UI over bmedit-app://), own userData and BMEDIT_HOME so the person's real settings are never touched. */
export async function launch(fx: Fixture, extraEnv: Record<string, string> = {}): Promise<Launched> {
  const env = { ...process.env, BMEDIT_HOME: fx.home, BMEDIT_IPC_FAKE_ASR: '1', ...extraEnv } as Record<string, string>
  delete env['ELECTRON_RENDERER_URL']
  delete env['ELECTRON_RUN_AS_NODE']
  const app = await electron.launch({ args: ['.', `--user-data-dir=${fx.userData}`], cwd: appDir, env })
  const stdout: string[] = []
  app.process().stdout?.on('data', (d: Buffer) => stdout.push(d.toString()))
  await denyNativeDialogs(app)
  const page = await app.firstWindow()
  const errors: string[] = []
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  page.on('pageerror', (e) => errors.push(String(e)))
  await page.reload()
  return { app, page, errors, stdout }
}

/** Content size used for every evidence screenshot. */
export async function setViewport(app: ElectronApplication, width = 1440, height = 900): Promise<void> {
  await app.evaluate(({ BrowserWindow }, [w, h]) => {
    const win = BrowserWindow.getAllWindows()[0]!
    win.setContentSize(w as number, h as number)
  }, [width, height])
}

/** An E2E run must never leave a native dialog on the person's desktop: by default every dialog answers "cancel" (tests that need a different answer stub it again). */
export async function denyNativeDialogs(app: ElectronApplication): Promise<void> {
  await app.evaluate(({ dialog }) => {
    dialog.showMessageBox = (async () => ({ response: 1, checkboxChecked: false })) as never
    dialog.showOpenDialog = (async () => ({ canceled: true, filePaths: [] })) as never
    dialog.showErrorBox = (() => undefined) as never
  })
}
