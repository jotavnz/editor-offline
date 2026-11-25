import { spawnSync } from 'node:child_process'
import http from 'node:http'
import type { AddressInfo } from 'node:net'
import path from 'node:path'
import { mkdirSync, rmSync } from 'node:fs'
import { makeFixture, type Fixture } from './helpers'
import { _electron as electron, expect, test, type ElectronApplication, type Page } from '@playwright/test'

const appDir = path.resolve(__dirname, '../..')
const tmp = path.join(appDir, 'tests', '_tmp')

let fx: Fixture
let app: ElectronApplication
let page: Page
let canary: http.Server
let canaryHits = 0
let canaryUrl = ''
const stdout: string[] = []
const consoleErrors: string[] = []

const securityEvents = () =>
  stdout
    .join('')
    .split('\n')
    .filter((l) => l.startsWith('[bmedit-security] '))
    .map((l) => JSON.parse(l.slice('[bmedit-security] '.length)) as { event: string; target?: string })

test.beforeAll(async () => {
  // Canary: a local listener that must never receive a single connection.
  canary = http.createServer((_req, res) => res.end('canary'))
  canary.on('connection', () => canaryHits++)
  canary.on('upgrade', () => canaryHits++)
  await new Promise<void>((r) => canary.listen(0, '127.0.0.1', r))
  canaryUrl = `http://127.0.0.1:${(canary.address() as AddressInfo).port}`

  mkdirSync(tmp, { recursive: true })
  // Own BMEDIT_HOME and userData: never the person's real settings (and the second-instance lock is per userData).
  fx = makeFixture([{ id: 'agencia-test', kind: 'agency', label: 'Agencia de prueba', owners: ['cliente-demo'], projects: [] }])
  const env = { ...process.env, BMEDIT_HOME: fx.home } as Record<string, string>
  delete env['ELECTRON_RENDERER_URL'] // production path: UI served by bmedit-app://, not Vite
  delete env['ELECTRON_RUN_AS_NODE']
  app = await electron.launch({ args: ['.', `--user-data-dir=${fx.userData}`], cwd: appDir, env })
  app.process().stdout?.on('data', (d: Buffer) => stdout.push(d.toString()))
  page = await app.firstWindow()
  page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()))
  page.on('pageerror', (e) => consoleErrors.push(String(e)))
  await page.reload() // re-run the load with listeners attached
  await expect(page.getByTestId('screen-title')).toHaveText('¿En qué espacio vas a trabajar?', { timeout: 60_000 })
})

test.afterAll(async () => {
  await app?.close()
  canary?.close()
  if (fx) rmSync(fx.base, { recursive: true, force: true })
})

test('shell renders, is served by bmedit-app:// and has no console errors', async () => {
  expect(page.url()).toMatch(/^bmedit-app:\/\/app\/index\.html(#.*)?$/)
  await expect(page.getByTestId('screen-title')).toHaveText('¿En qué espacio vas a trabajar?')
  await expect(page.getByTestId('offline-pill')).toHaveText('Sin internet: todo en esta PC')
  expect(consoleErrors).toEqual([])
  const accent = await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--acc').trim())
  expect(accent).toBe('#3fc1b0')
  await page.screenshot({ path: path.join(tmp, 'shell.png') })
})

test('webPreferences of the created window are locked down', async () => {
  const wp = await app.evaluate(({ BrowserWindow }) => {
    const w = BrowserWindow.getAllWindows()[0]!
    // Not in the public typings but present at runtime in Electron's WebContents.
    return (w.webContents as unknown as { getLastWebPreferences(): Record<string, unknown> }).getLastWebPreferences()
  })
  expect(wp.contextIsolation).toBe(true)
  expect(wp.sandbox).toBe(true)
  expect(wp.nodeIntegration).toBe(false)
  expect(wp.webSecurity).toBe(true)
  expect(wp.webviewTag).toBe(false)
  expect(wp.allowRunningInsecureContent).toBe(false)
  expect(await app.evaluate(({ session }) => session.defaultSession.isSpellCheckerEnabled())).toBe(false)
  // devTools:false in production: asking for them must not open anything.
  const hasDevTools = await app.evaluate(async ({ BrowserWindow }) => {
    const c = BrowserWindow.getAllWindows()[0]!.webContents
    c.openDevTools()
    await new Promise((r) => setTimeout(r, 300))
    return c.isDevToolsOpened()
  })
  expect(hasDevTools).toBe(false)
})

test('renderer has no Node, no ipcRenderer, only the concrete typed API', async () => {
  const r = await page.evaluate(() => ({
    require: typeof (window as unknown as { require?: unknown }).require,
    process: typeof (window as unknown as { process?: unknown }).process,
    keys: Object.keys(window.bmedit).sort(),
    ipc: typeof (window as unknown as { ipcRenderer?: unknown }).ipcRenderer
  }))
  expect(r).toEqual({
    require: 'undefined',
    process: 'undefined',
    keys: ['cancelJob', 'chooseHook', 'decideProposals', 'dropClips', 'editApply', 'editGet', 'editRedo', 'editUndo', 'engineStatus', 'exportProject', 'forgetClip', 'onEvent', 'perfTable', 'pickClips', 'ping', 'projectExact', 'projectGet', 'projectProxy', 'projectsList', 'reportPath', 'rerenderProject', 'settingsGet', 'settingsSet', 'startAuto', 'startAutoTestClip', 'styleFromReference', 'styleSaveDraft', 'stylesList', 'systemInfo', 'uiGet', 'uiSet', 'workspaceAdd', 'workspaceOpen', 'workspacePickRoot', 'workspaceRemove', 'workspaceRename', 'workspacesList'],
    ipc: 'undefined'
  })
})

test('CSP header is strict on our own scheme', async () => {
  const csp = await app.evaluate(({ net }) => net.fetch('bmedit-app://app/index.html').then((r) => r.headers.get('content-security-policy')))
  // F-9: exact string, so an added host or scheme cannot slip past a substring check
  expect(csp).toBe(
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob: bmedit-media:; font-src 'self'; media-src bmedit-media: blob:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'none'; frame-ancestors 'none'"
  )
  expect(csp).toContain("default-src 'none'")
  expect(csp).toContain("connect-src 'none'")
  expect(csp).not.toContain('unsafe-inline')
  expect(csp).not.toContain('unsafe-eval')
  const resp = await page.reload()
  expect(resp?.headers()['content-security-policy']).toContain("script-src 'self'")
})

test('path traversal and foreign hosts on bmedit-app:// are refused', async () => {
  const codes = await app.evaluate(async ({ net }) => {
    const get = async (u: string) => (await net.fetch(u)).status
    return [
      await get('bmedit-app://evil/index.html'),
      await get('bmedit-app://app/..%2f..%2fpackage.json'),
      await get('bmedit-app://app/nope.js'),
      await get('bmedit-app://app/%E0%A4%A') // malformed %-escape (F-8)
    ]
  })
  expect(codes[0]).toBe(403)
  expect(codes[1]).toBe(403)
  expect(codes[2]).toBe(404)
  expect(codes[3]).toBe(400)
})

test('bmedit-media:// refuses ids that were never registered (403)', async () => {
  const codes = await app.evaluate(async ({ net }) => {
    const get = async (u: string) => (await net.fetch(u)).status
    return [await get('bmedit-media://abcdef123456'), await get('bmedit-media://..')]
  })
  expect(codes).toEqual([403, 403])
})

test('hostile renderer attempts all fail and the canary sees nothing', async () => {
  const results = await page.evaluate(async (url) => {
    const out: Record<string, string> = {}
    const settle = async (name: string, p: () => Promise<unknown>) => {
      try {
        await p()
        out[name] = 'ALLOWED'
      } catch {
        out[name] = 'blocked'
      }
    }
    await settle('fetch', () => fetch(url))
    await settle('xhr', () => new Promise((res, rej) => {
      const x = new XMLHttpRequest()
      x.onload = res
      x.onerror = () => rej(new Error('x'))
      x.open('GET', url)
      x.send()
    }))
    await settle('websocket', () => new Promise((res, rej) => {
      const w = new WebSocket(url.replace('http', 'ws'))
      w.onopen = res
      w.onerror = () => rej(new Error('x'))
    }))
    await settle('img', () => new Promise((res, rej) => {
      const i = new Image()
      i.onload = res
      i.onerror = () => rej(new Error('x'))
      i.src = `${url}/pixel.png`
    }))
    await settle('font+css', () => new Promise((res, rej) => {
      const l = document.createElement('link')
      l.rel = 'stylesheet'
      l.href = `${url}/x.css`
      l.onload = res
      l.onerror = () => rej(new Error('x'))
      document.head.appendChild(l)
    }))
    await settle('script', () => new Promise((res, rej) => {
      const s = document.createElement('script')
      s.src = `${url}/x.js`
      s.onload = res
      s.onerror = () => rej(new Error('x'))
      document.head.appendChild(s)
    }))
    navigator.sendBeacon(url, 'x') // returns true when queued; the request itself is refused by CSP (canary stays 0)
    out['window.open'] = window.open(url) === null ? 'blocked' : 'ALLOWED'
    return out
  }, canaryUrl)
  for (const [k, v] of Object.entries(results)) expect(v, k).not.toMatch(/ALLOWED/)

  // Navigation attempts: location, target=_blank link, form submit.
  await page.evaluate((url) => {
    location.href = url
  }, canaryUrl)
  await page.evaluate((url) => {
    const a = document.createElement('a')
    a.href = url
    a.target = '_blank'
    document.body.appendChild(a)
    a.click()
  }, canaryUrl)
  // event-driven: wait for the guard's own log lines instead of sleeping a fixed time (flaky under load)
  await expect.poll(() => securityEvents().map((e) => e.event), { timeout: 20_000 }).toEqual(expect.arrayContaining(['window-open-blocked']))
  await expect.poll(() => securityEvents().some((e) => e.event === 'navigation-blocked' || e.event === 'frame-navigation-blocked'), { timeout: 20_000 }).toBe(true)
  expect(page.url()).toMatch(/^bmedit-app:\/\/app\/index\.html(#.*)?$/)
  expect(await app.windows().length).toBe(1)
  expect(canaryHits).toBe(0)
  const ev = securityEvents().map((e) => e.event)
  expect(ev.some((e) => e === 'navigation-blocked' || e === 'frame-navigation-blocked')).toBe(true)
  expect(ev).toContain('window-open-blocked')
})

test('network guard (webRequest) cancels and logs requests that get past the renderer', async () => {
  const outcome = await app.evaluate(async ({ session }, url) => {
    const r: string[] = []
    for (const u of [`${url}/guard`, 'https://example.com/secret?token=abc', 'ws://127.0.0.1:1/']) {
      try {
        await session.defaultSession.fetch(u)
        r.push('ALLOWED')
      } catch {
        r.push('blocked')
      }
    }
    return r
  }, canaryUrl)
  expect(outcome).toEqual(['blocked', 'blocked', 'blocked'])
  expect(canaryHits).toBe(0)
  const blocked = securityEvents().filter((e) => e.event === 'request-blocked')
  expect(blocked.length).toBeGreaterThanOrEqual(2)
  const logged = JSON.stringify(blocked)
  expect(logged).toContain('http://127.0.0.1')
  expect(logged).toContain('https://example.com')
  expect(logged).not.toContain('token') // redaction: scheme+host only
  expect(logged).not.toContain('secret')
})

test('permissions are denied and webview is not attachable', async () => {
  const denied = await page.evaluate(async () => {
    const g = await new Promise<string>((res) => navigator.geolocation.getCurrentPosition(() => res('granted'), () => res('denied')))
    const n = await Notification.requestPermission()
    return { g, n }
  })
  expect(denied.g).toBe('denied')
  expect(denied.n).not.toBe('granted')
  const webview = await page.evaluate(() => {
    const w = document.createElement('webview')
    document.body.appendChild(w)
    return (w as unknown as { getURL?: unknown }).getURL === undefined
  })
  expect(webview).toBe(true)
})

test('hardened runtime copy has the security fuses flipped (RunAsNode off), read from the binary without launching it', async () => {
  const exe = path.join(appDir, '.hardened-electron', 'electron.exe')
  const fuses = spawnSync(process.execPath, [
    '-e',
    `import('@electron/fuses').then(async f=>{const w=await f.getCurrentFuseWire(process.argv[1]);const o={};for(const [k,v] of Object.entries(f.FuseV1Options)){if(typeof k==='string'&&isNaN(+k)){o[k]=w[v]}};console.log(JSON.stringify(o))})`,
    exe
  ], { cwd: appDir, encoding: 'utf8' })
  const wire = JSON.parse(fuses.stdout.trim().split('\n').pop()!) as Record<string, number>
  // 49 = ASCII '1' (enabled), 48 = '0' (disabled)
  const on = (k: string) => wire[k] === 49
  expect(on('RunAsNode')).toBe(false)
  expect(on('EnableNodeOptionsEnvironmentVariable')).toBe(false)
  expect(on('EnableNodeCliInspectArguments')).toBe(false)
  expect(on('GrantFileProtocolExtraPrivileges')).toBe(false)
  expect(on('EnableCookieEncryption')).toBe(true)
  // No runtime probe on purpose: launching the hardened binary with ELECTRON_RUN_AS_NODE and a script argument makes Electron treat the
  // argument as an app path and open a modal "Error launching app" on the person's desktop. The fuse wire read above is the proof
  // (RunAsNode=false); an E2E run must never leave a dialog on the screen.
})

test('every redirect is cancelled (will-redirect handler is live)', async () => {
  const r = await app.evaluate(({ BrowserWindow }) => {
    const c = BrowserWindow.getAllWindows()[0]!.webContents
    let prevented = false
    c.emit('will-redirect', { preventDefault: () => (prevented = true) }, 'https://example.com/')
    return prevented
  })
  expect(r).toBe(true)
  expect(securityEvents().map((e) => e.event)).toContain('redirect-blocked')
})

test('proxy is forced direct, spellcheck dictionaries and crash reporter are inert', async () => {
  const r = await app.evaluate(async ({ session, crashReporter }) => ({
    proxy: await session.defaultSession.resolveProxy('https://example.com/'),
    uploaded: crashReporter.getUploadedReports().length,
    last: crashReporter.getLastCrashReport()
  }))
  expect(r.proxy).toBe('DIRECT')
  expect(r.uploaded).toBe(0)
  expect(r.last).toBeNull()
})

test('WebRTC: non-proxied UDP is disabled and an ICE probe never reaches a UDP canary', async () => {
  const policy = await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0]!.webContents.getWebRTCIPHandlingPolicy())
  expect(policy).toBe('disable_non_proxied_udp')
  const dgram = await import('node:dgram')
  const udp = dgram.createSocket('udp4')
  let datagrams = 0
  udp.on('message', () => datagrams++)
  await new Promise<void>((r) => udp.bind(0, '127.0.0.1', r))
  const port = udp.address().port
  await page.evaluate(async (port) => {
    const pc = new RTCPeerConnection({ iceServers: [{ urls: `stun:127.0.0.1:${port}` }, { urls: `turn:127.0.0.1:${port}`, username: 'u', credential: 'c' }] })
    pc.createDataChannel('probe')
    await pc.setLocalDescription(await pc.createOffer())
    await new Promise((r) => setTimeout(r, 2500))
    pc.close()
  }, port)
  udp.close()
  expect(datagrams).toBe(0)
})

test('a second instance does not start (single-instance lock)', async () => {
  const electronPath = (await import('node:module')).createRequire(__filename)('electron') as string
  const env = { ...process.env } as Record<string, string>
  delete env['ELECTRON_RUN_AS_NODE']
  delete env['ELECTRON_RENDERER_URL']
  const child = (await import('node:child_process')).spawn(electronPath, ['.', `--user-data-dir=${fx.userData}`], { cwd: appDir, env, stdio: 'ignore' })
  const code = await new Promise<number | null>((res) => {
    const t = setTimeout(() => {
      child.kill()
      res(-1)
    }, 20_000)
    child.on('exit', (c) => {
      clearTimeout(t)
      res(c)
    })
  })
  expect(code).not.toBe(-1) // it quit by itself
  expect(app.windows().length).toBe(1)
})
