// UI check of the INSTALLED build (task 2.7). The packaged exe has the inspect fuses off, so Playwright's _electron.launch cannot
// drive it; Chromium's DevTools port still works and is enough to read the real window.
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
const exe = path.join(installDir, 'BMEdit.exe')
const userData = path.join(work, 'userdata')
mkdirSync(userData, { recursive: true })
const env = { ...process.env, BMEDIT_HOME: path.join(work, 'home') }
delete env.ELECTRON_RUN_AS_NODE
delete env.ELECTRON_RENDERER_URL
const res = { checks: {}, errors: [] }
const ok = (k, v) => { res.checks[k] = v; console.log(`${v ? 'OK  ' : 'FAIL'} ${k}`) }
const child = spawn(exe, ['--remote-debugging-port=0', `--user-data-dir=${userData}`], { env, stdio: 'ignore', windowsHide: false })
const kill = () => { try { execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' }) } catch { /* already gone */ } }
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
  const procs = execFileSync('powershell', ['-NoProfile', '-Command',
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
