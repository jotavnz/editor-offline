import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { _electron as electron, expect, test, type ElectronApplication, type Page } from '@playwright/test'

// Task 2.1 end to end: the real app starts the real engine (`bmedit serve`) over stdio, runs a synthetic clip through the
// automatic pass (fake transcription backend: dev only), streams progress, cancels, exports, and survives an engine crash.
const appDir = path.resolve(__dirname, '../..')
test.describe.configure({ mode: 'serial', timeout: 180_000 })

let base: string
let root: string
let home: string
let app: ElectronApplication
let page: Page
const consoleErrors: string[] = []

const ps = (script: string) =>
  spawnSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], { encoding: 'utf8', timeout: 30_000 }).stdout.trim()

let mainPid = 0
/** The engine of THIS test app only: python.exe children of the Electron main process (the venv launcher) and their child (the interpreter). */
const engineTree = (): { launcher: number[]; interpreter: number[] } => {
  const kids = (pid: number) =>
    ps(`Get-CimInstance Win32_Process -Filter "ParentProcessId=${pid} AND Name='python.exe'" | ForEach-Object { $_.ProcessId }`)
      .split(/\s+/)
      .filter(Boolean)
      .map(Number)
  const launcher = kids(mainPid)
  return { launcher, interpreter: launcher.flatMap(kids) }
}
const engineChildren = (): number[] => engineTree().launcher

const alive = (pid: number) => {
  try {
    process.kill(pid, 0)
    return true
  } catch {
    return false
  }
}
const engineState = () => page.getByTestId('engine-state').getAttribute('data-state')
const projectDirs = () => {
  const v = path.join(root, 'clientes', 'cliente-demo', 'videos')
  return existsSync(v) ? readdirSync(v).map((d) => path.join(v, d)) : []
}

test.beforeAll(async () => {
  base = mkdtempSync(path.join(tmpdir(), 'bmedit-e2e-'))
  root = path.join(base, 'espacio')
  home = path.join(base, 'home')
  mkdirSync(path.join(root, 'clientes', 'cliente-demo'), { recursive: true })
  mkdirSync(home)
  writeFileSync(path.join(home, 'workspaces.json'), JSON.stringify({ workspaces: [{ id: 'agencia-test', kind: 'agency', root, label: 'Agencia de prueba' }] }))
  const env = { ...process.env, BMEDIT_HOME: home, BMEDIT_IPC_FAKE_ASR: '1' } as Record<string, string>
  delete env['ELECTRON_RENDERER_URL']
  delete env['ELECTRON_RUN_AS_NODE']
  app = await electron.launch({ args: ['.', `--user-data-dir=${path.join(base, 'userdata')}`], cwd: appDir, env })
  mainPid = await app.evaluate(() => process.pid)
  await app.evaluate(({ dialog }) => {
    // never leave a native dialog on the desktop: cancel by default (the export test answers Exportar itself)
    dialog.showMessageBox = (async () => ({ response: 1, checkboxChecked: false })) as never
    dialog.showOpenDialog = (async () => ({ canceled: true, filePaths: [] })) as never
    dialog.showErrorBox = (() => undefined) as never
  })
  page = await app.firstWindow()
  page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()))
  page.on('pageerror', (e) => consoleErrors.push(String(e)))
  await page.reload()
  // the debug panel lives on the dev-only route (the engine reports dev=true in the unpackaged app)
  await expect(page.getByTestId('screen-title')).toHaveText('¿En qué espacio vas a trabajar?', { timeout: 60_000 })
  await page.evaluate(() => (location.hash = '#/debug'))
  await expect(page.getByTestId('debug-panel')).toBeVisible({ timeout: 30_000 })
})

test.afterAll(async () => {
  await app?.close().catch(() => undefined)
  rmSync(base, { recursive: true, force: true })
})

test('the engine starts by itself over stdio and reports its protocol', async () => {
  await expect(page.getByTestId('engine-state')).toHaveAttribute('data-state', 'ready', { timeout: 40_000 })
  await expect(page.getByTestId('engine-state')).toContainText('bmedit.ipc/1')
  expect(engineChildren().length).toBe(1)
})

test('the renderer only has concrete typed functions, and cannot smuggle a path or a generic call', async () => {
  const r = await page.evaluate(async () => {
    const w = window as unknown as { bmedit: Record<string, unknown>; require?: unknown; ipcRenderer?: unknown }
    const api = window.bmedit
    const bad = await api.startAutoTestClip({ owner: 'cliente-demo', name: 'x', style: 'base-barketing', format: 'hablado', source: 'C:\\Windows\\win.ini' } as never)
    const extra = await api.settingsSet({ parallel_videos: 1, path: 'C:\\x' } as never)
    const noApprove = await api.cancelJob('j1; calc.exe')
    return { keys: Object.keys(w.bmedit).sort(), generic: [typeof w.bmedit['invoke'], typeof w.bmedit['send'], typeof w.bmedit['on'], typeof w.ipcRenderer, typeof w.require], bad, extra, noApprove }
  })
  expect(r.keys).toEqual(
    ['cancelJob', 'chooseHook', 'decideProposals', 'dropClips', 'editApply', 'editGet', 'editRedo', 'editUndo', 'engineStatus', 'exportProject', 'forgetClip', 'onEvent', 'perfTable', 'pickClips', 'ping', 'projectExact', 'projectGet', 'projectProxy', 'projectsList', 'reportPath', 'rerenderProject', 'settingsGet', 'settingsSet', 'startAuto', 'startAutoTestClip', 'styleFromReference', 'styleSaveDraft', 'stylesList', 'systemInfo', 'uiGet', 'uiSet', 'workspaceAdd', 'workspaceOpen', 'workspacePickRoot', 'workspaceRemove', 'workspaceRename', 'workspacesList'].sort()
  )
  expect(r.generic).toEqual(['undefined', 'undefined', 'undefined', 'undefined', 'undefined'])
  expect(r.bad).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
  expect(r.extra).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
  expect(r.noApprove).toMatchObject({ ok: false, error: { code: 'E_INVALID_PARAMS' } })
})

test('hardware is read through the engine', async () => {
  await page.getByTestId('btn-hardware').click()
  await expect(page.getByTestId('hardware')).toBeVisible({ timeout: 60_000 })
  expect((await page.getByTestId('hw-cpu').innerText()).length).toBeGreaterThan(5)
})

test('workspace list and open go through ids; the root path never reaches the page', async () => {
  await page.getByTestId('btn-workspaces').click()
  await page.getByTestId('open-ws-agencia-test').click()
  await expect(page.getByTestId('workspace-open')).toContainText('base-barketing', { timeout: 30_000 }) // styles arrive after the workspace opens
  const t = await page.getByTestId('workspace-open').innerText()
  expect(t).toContain('Agencia de prueba')
  expect(t).toContain('cliente-demo')
  expect(await page.content()).not.toContain(base)
})

test('automatic pass on a synthetic clip: live progress, finished report path, draft playable via bmedit-media://', async () => {
  await page.evaluate(() => {
    const w = window as unknown as { __steps: string[]; __pcts: number[] }
    w.__steps = []
    w.__pcts = []
    new MutationObserver(() => {
      const s = document.querySelector('[data-testid="job-step"]')?.getAttribute('data-step')
      const p = document.querySelector('[data-testid="job-progress"]')?.getAttribute('aria-valuenow')
      if (s && w.__steps.at(-1) !== s) w.__steps.push(s)
      if (p !== null && p !== undefined) w.__pcts.push(Number(p))
    }).observe(document.body, { subtree: true, childList: true, attributes: true })
  })
  await page.getByTestId('run-test-clip').click()
  await expect(page.getByTestId('job-progress')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByTestId('job-done')).toBeVisible({ timeout: 150_000 })
  const seen = await page.evaluate(() => ({ steps: (window as unknown as { __steps: string[] }).__steps, pcts: (window as unknown as { __pcts: number[] }).__pcts }))
  expect(seen.steps.length).toBeGreaterThanOrEqual(3) // several stages were observed live, not just the end
  expect(seen.steps).toContain('render')
  const dedup = seen.pcts.filter((p, i) => p !== seen.pcts[i - 1])
  expect(dedup).toEqual([...dedup].sort((a, b) => a - b)) // monotonic
  const rel = (await page.getByTestId('report-path').innerText()).trim()
  expect(rel).toMatch(/^clientes\/cliente-demo\/videos\/\d{6}-prueba-[a-z0-9]+\/informe\.html$/)
  expect(path.isAbsolute(rel)).toBe(false)
  expect(existsSync(path.join(root, rel))).toBe(true)
  expect(readFileSync(path.join(root, rel), 'utf8')).toContain('Informe de revision')
  // the draft plays through the media protocol (id in the URL, no path)
  const video = page.getByTestId('draft-video')
  await expect(video).toBeVisible()
  const src = await video.getAttribute('src')
  expect(src).toMatch(/^bmedit-media:\/\/[a-z0-9]{24}$/)
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 20_000 }).toBeGreaterThanOrEqual(1)
  expect(await video.evaluate((v: HTMLVideoElement) => v.duration)).toBeGreaterThan(1)
  expect(await video.evaluate((v: HTMLVideoElement) => v.error === null)).toBe(true)
})

test('bmedit-media:// serves the registered draft (with ranges) and refuses everything else', async () => {
  const src = (await page.getByTestId('draft-video').getAttribute('src'))!
  const outside = path.join(base, 'secret.mp4')
  writeFileSync(outside, 'SECRET-OUTSIDE-THE-WORKSPACE')
  const r = await app.evaluate(
    async ({ net }, { src, outside }) => {
      const get = async (u: string, headers: Record<string, string> = {}) => {
        try {
          const x = await net.fetch(u, { headers })
          return { status: x.status, type: x.headers.get('content-type'), len: (await x.arrayBuffer()).byteLength }
        } catch {
          return { status: 0, type: null, len: 0 } // the URL was not even well-formed: nothing was served
        }
      }
      const b64 = (s: string) => Buffer.from(s).toString('hex')
      return {
        ok: await get(src),
        range: await get(src, { range: 'bytes=0-99' }),
        unknown: await get('bmedit-media://abcdef0123456789abcdef01'),
        dots: await get('bmedit-media://..'),
        withPath: await get(`${src}/..%2f..%2fsecret.mp4`),
        forgedFromPath: await get(`bmedit-media://${b64(outside).slice(0, 40)}`),
        windowsPath: await get('bmedit-media://C%3A%5CWindows%5Cwin.ini')
      }
    },
    { src, outside }
  )
  expect(r.ok.status).toBe(200)
  expect(r.ok.type).toBe('video/mp4')
  expect(r.ok.len).toBeGreaterThan(1000)
  expect(r.range).toMatchObject({ status: 206, len: 100 })
  for (const k of ['unknown', 'withPath', 'forgedFromPath'] as const) expect(r[k].status, k).toBe(403)
  for (const k of ['dots', 'windowsPath'] as const) expect([0, 403], k).toContain(r[k].status)
})

test('cancelling mid-run leaves a consistent project and the engine keeps answering', async () => {
  const before = new Set(projectDirs())
  await page.getByTestId('run-test-clip').click()
  await expect(page.getByTestId('job-progress')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('btn-cancel').click()
  await expect(page.getByTestId('job-cancelled')).toBeVisible({ timeout: 90_000 })
  const created = projectDirs().filter((d) => !before.has(d))
  for (const d of created) {
    const data = JSON.parse(readFileSync(path.join(d, 'project.json'), 'utf8')) as { status: string; warnings: string[] }
    expect(data.status).toBe('new')
    expect(existsSync(path.join(d, 'work', 'draft.mp4'))).toBe(false)
    expect(existsSync(path.join(d, 'final'))).toBe(true)
    expect(readdirSync(path.join(d, 'final'))).toEqual([])
    expect(data.warnings).toContain('Cancelado por la persona.')
  }
  await expect(page.getByTestId('run-test-clip')).toBeEnabled()
  await page.getByTestId('btn-hardware').click()
  await expect(page.getByTestId('hardware')).toBeVisible()
})

test('approve and export writes final/ only after the explicit click', async () => {
  const finals = () => projectDirs().flatMap((d) => (existsSync(path.join(d, 'final')) ? readdirSync(path.join(d, 'final')).filter((f) => f.endsWith('.mp4')) : []))
  expect(finals()).toEqual([])
  await page.getByTestId('run-test-clip').click()
  await expect(page.getByTestId('job-done')).toBeVisible({ timeout: 150_000 })
  expect(finals()).toEqual([]) // finished draft, still not exported
  // S-3: the approval is the native dialog of the main process: stub it (Playwright cannot press a native dialog) and answer Exportar
  await app.evaluate(({ dialog }) => {
    dialog.showMessageBox = (async () => ({ response: 0, checkboxChecked: false })) as never
  })
  await page.getByTestId('btn-export').click()
  const rel = (await page.getByTestId('export-path').innerText()).trim()
  expect(rel).toMatch(/\/final\/prueba-[a-z0-9]+\.mp4$/)
  expect(existsSync(path.join(root, rel))).toBe(true)
  expect(finals().length).toBe(1)
})

test('if the engine dies mid-job the panel hears about it, the engine restarts and the workspace is reopened', async () => {
  await page.getByTestId('run-test-clip').click()
  await expect(page.getByTestId('job-progress')).toBeVisible({ timeout: 30_000 })
  const tree = engineTree()
  const pids = tree.launcher
  expect(pids.length).toBe(1)
  expect(tree.interpreter.length).toBe(1)
  ps(`Stop-Process -Id ${tree.interpreter[0]} -Force`) // the real interpreter crashes (the launcher exits with it)
  await expect(page.getByTestId('job-error')).toContainText('E_ENGINE_DOWN', { timeout: 30_000 })
  await expect(page.getByTestId('engine-state')).toHaveAttribute('data-state', 'ready', { timeout: 40_000 })
  await expect(page.getByTestId('engine-state')).toContainText('reinicios: 1')
  const now = engineChildren()
  expect(now.length).toBe(1)
  expect(now[0]).not.toBe(pids[0])
  // workspace-dependent call works again without the page doing anything (the main process reopened it)
  const r = await page.evaluate(() => window.bmedit.stylesList())
  expect(r.ok).toBe(true)
  await page.getByTestId('run-test-clip').click()
  await expect(page.getByTestId('job-done')).toBeVisible({ timeout: 150_000 })
})

test('no console errors, and quitting the app takes the engine with it', async () => {
  expect(consoleErrors).toEqual([])
  const tree = engineTree()
  const all = [...tree.launcher, ...tree.interpreter]
  expect(all.length).toBe(2)
  await app.close()
  for (const pid of all) await expect.poll(() => alive(pid), { timeout: 20_000 }).toBe(false)
})
