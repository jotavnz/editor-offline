// UI check of the INSTALLED per-user TEST build (task 2.7). The packaged exe has the inspect fuses off, so Playwright's
// _electron.launch cannot drive it; the DevTools port is enough to read the real window. Security sign-off 2.7, I-4: the installed
// app refuses the port unless it is the TEST build AND BMEDIT_E2E=1 (set here). This script refuses to run elevated, so no
// unelevated process can ever drive an elevated app through the port. The per-machine build is never read this way.
//   node ui-instalado.mjs <install dir> <work dir> <result.json>
// <work dir>\home holds workspaces.json (BMEDIT_HOME) and <work dir>\userdata is the Electron profile: Job's real settings are never
// used. The script clicks nothing that opens a native dialog, and it kills only the process tree it started.
import { createRequire } from 'node:module'
import { spawn, execFileSync } from 'node:child_process'
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const require = createRequire(path.join(here, '..', '..', 'app', 'package.json'))
const { chromium } = require('@playwright/test')

const [installDir, work, resultFile] = process.argv.slice(2)
// Absolute System32 paths (I-1: never by name through PATH). Unelevated here, so the environment is the user's own.
const sys32 = path.join(process.env.SystemRoot ?? 'C:\\Windows', 'System32')
const whoami = execFileSync(path.join(sys32, 'whoami.exe'), ['/groups'], { encoding: 'utf8' })
if (whoami.includes('S-1-16-12288') || whoami.includes('S-1-16-16384')) {
  console.error('ui-instalado.mjs no se corre elevado (I-4): use una consola normal')
  process.exit(3)
}
const exe = path.join(installDir, 'BMEdit.exe')
const userData = path.join(work, 'userdata')
mkdirSync(userData, { recursive: true })
const env = { ...process.env, BMEDIT_HOME: path.join(work, 'home'), BMEDIT_E2E: '1' }
delete env.ELECTRON_RUN_AS_NODE
delete env.ELECTRON_RENDERER_URL
const res = { checks: {}, errors: [] }
const ok = (k, v) => { res.checks[k] = v; console.log(`${v ? 'OK  ' : 'FAIL'} ${k}`) }
const child = spawn(exe, ['--remote-debugging-port=0', `--user-data-dir=${userData}`], { env, stdio: 'ignore', windowsHide: false })
const kill = () => { try { execFileSync(path.join(sys32, 'taskkill.exe'), ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' }) } catch { /* already gone */ } }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
try {
  const portFile = path.join(userData, 'DevToolsActivePort')
  for (let i = 0; i < 60 && !existsSync(portFile); i++) await sleep(500)
  const port = readFileSync(portFile, 'utf8').split('\n')[0].trim()
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`)
  let page
  for (let i = 0; i < 40 && !page; i++) {
    page = browser.contexts().flatMap((c) => c.pages()).find((p) => p.url().startsWith('bmedit-app://'))
    if (!page) await sleep(500)
  }
  page.on('console', (m) => m.type() === 'error' && res.errors.push(m.text()))
  ok('page served from bmedit-app:// (asar, production path)', page.url().startsWith('bmedit-app://'))
  await page.waitForSelector('[data-testid="screen-title"]', { timeout: 30_000 })
  ok('workspace picker shows the test workspace', await page.getByTestId('ws-card-prueba').isVisible())
  ok('offline pill', (await page.getByTestId('offline-pill').innerText()).includes('Sin internet'))
  await page.getByTestId('open-prueba').click()
  await page.getByText('prueba-instalada').first().waitFor({ timeout: 30_000 })
  ok('library lists the project the installed engine edited', true)
  await page.evaluate(() => { location.hash = '#/ajustes' })
  await page.getByTestId('perf-rows').waitFor({ timeout: 60_000 })
  for (const id of ['whisper-cpu', 'whisper-gpu', 'deepfilter', 'upscale', 'interpolate']) {
    const t = await page.getByTestId(`model-${id}`).innerText()
    res.checks[`model ${id}`] = t
    console.log(`     model ${id}: ${t.replace(/\s+/g, ' ')}`)
  }
  ok('CPU transcription model found in the data folder', (await page.getByTestId('model-whisper-cpu').innerText()).includes('Instalado'))
  ok('no "Falta modelo" warning', (await page.getByTestId('model-missing').count()) === 0)
  await page.screenshot({ path: path.join(work, 'instalado-ajustes.png'), fullPage: true })
  const procs = execFileSync(path.join(sys32, 'WindowsPowerShell', 'v1.0', 'powershell.exe'), ['-NoProfile', '-Command',
    `Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '${installDir.replaceAll("'", "''")}\\*' } | ForEach-Object { $_.ExecutablePath }`], { encoding: 'utf8' })
  ok('engine runs on the embedded python of the install', procs.toLowerCase().includes(path.join(installDir, 'resources', 'python', 'python.exe').toLowerCase()))
  ok('no console errors', res.errors.length === 0)
  await browser.close().catch(() => undefined)
} catch (e) {
  res.errors.push(String(e?.stack ?? e))
  console.error(e)
} finally {
  kill()
  await sleep(1500)
  writeFileSync(resultFile, JSON.stringify(res, null, 1))
}
process.exit(Object.values(res.checks).every((v) => v !== false) && res.errors.length === 0 ? 0 : 1)
