import { appendFileSync, mkdirSync, statSync, truncateSync } from 'node:fs'
import path from 'node:path'
import { BrowserWindow, app, ipcMain, session, type Session, type WebContents } from 'electron'
import { Controller, handleRendererCall } from './controller'
import { EngineClient } from './engine'
import { buildEngineSpec } from './engine-config'
import { MediaRegistry } from './media'
import { UiStore } from './ui-store'
import { handleAppScheme, handleMediaScheme, registerSchemes } from './protocols'
import { RENDERER_METHODS, type BmEvent } from '../shared/ipc'
import {
  APP_ORIGIN,
  buildCommandLineSwitches,
  buildCsp,
  buildWebPreferences,
  isAllowedRequest,
  isTrustedSender,
  redactUrl,
  resolveDevOrigin
} from './security'

// F-4: only the exact local Vite origin, only unpackaged; anything else is ignored (dev=false).
const devOrigin = resolveDevOrigin(process.env['ELECTRON_RENDERER_URL'], app.isPackaged)
const dev = devOrigin !== undefined
const guard = { dev, devOrigin }

/** Structured security log on stdout: scheme+host only, never paths, queries or content. */
function secLog(event: string, detail: Record<string, string>): void {
  process.stdout.write(`[bmedit-security] ${JSON.stringify({ event, ...detail })}\n`)
}

// Chromium switches must be set before ready (S-05).
for (const [name, value] of buildCommandLineSwitches({ dev })) app.commandLine.appendSwitch(name, value)
registerSchemes()

function hardenSession(ses: Session): void {
  void ses.setProxy({ mode: 'direct' })
  ses.setSpellCheckerEnabled(false)
  ses.setSpellCheckerDictionaryDownloadURL('bmedit-app://app/no-dictionaries/')
  ses.setPermissionRequestHandler((_wc, permission, callback) => {
    secLog('permission-denied', { permission })
    callback(false)
  })
  ses.setPermissionCheckHandler(() => false)
  ses.setDevicePermissionHandler(() => false)
  // Defence in depth (the real guarantees are the flags above, CSP and the OS firewall rule).
  ses.webRequest.onBeforeRequest({ urls: ['<all_urls>'] }, (details, callback) => {
    if (isAllowedRequest(details.url, guard)) return callback({})
    secLog('request-blocked', { target: redactUrl(details.url), method: details.method })
    callback({ cancel: true })
  })
  ses.webRequest.onHeadersReceived({ urls: ['<all_urls>'] }, (details, callback) => {
    const responseHeaders = { ...(details.responseHeaders ?? {}) }
    for (const k of Object.keys(responseHeaders)) {
      if (k.toLowerCase() === 'content-security-policy') delete responseHeaders[k]
    }
    responseHeaders['Content-Security-Policy'] = [buildCsp(guard)]
    callback({ responseHeaders })
  })
}

function hardenContents(contents: WebContents): void {
  contents.setWindowOpenHandler((d) => {
    secLog('window-open-blocked', { target: redactUrl(d.url) })
    return { action: 'deny' }
  })
  contents.on('will-navigate', (e, url) => {
    // Dev reloads stay on the Vite origin; everything else is refused.
    if (isTrustedSender(url, guard)) return
    e.preventDefault()
    secLog('navigation-blocked', { target: redactUrl(url) })
  })
  contents.on('will-frame-navigate', (e) => {
    if (isTrustedSender(e.url, guard)) return
    e.preventDefault()
    secLog('frame-navigation-blocked', { target: redactUrl(e.url) })
  })
  contents.on('will-redirect', (e, url) => {
    e.preventDefault()
    secLog('redirect-blocked', { target: redactUrl(url) })
  })
  contents.on('will-attach-webview', (e) => {
    e.preventDefault()
    secLog('webview-blocked', {})
  })
  contents.setWebRTCIPHandlingPolicy('disable_non_proxied_udp')
}

let mainWindow: BrowserWindow | null = null

function createWindow(): BrowserWindow {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 960,
    minHeight: 600,
    show: false,
    backgroundColor: '#0f1114',
    title: 'Editor de video',
    webPreferences: buildWebPreferences({ preload: path.join(__dirname, '../preload/index.cjs'), dev })
  })
  win.once('ready-to-show', () => win.show())
  win.removeMenu()
  void win.loadURL(devOrigin ?? `${APP_ORIGIN}/index.html`)
  mainWindow = win
  win.on('closed', () => {
    mainWindow = null
  })
  return win
}

app.on('web-contents-created', (_e, contents) => hardenContents(contents))

// ---------------------------------------------------------------- engine (bmedit serve over stdio)
const media = new MediaRegistry()
let engine: EngineClient | null = null
let controller: Controller | null = null

function engineLogger(): (line: string) => void {
  const file = path.join(app.getPath('userData'), 'engine.log')
  try {
    mkdirSync(path.dirname(file), { recursive: true })
    if (statSync(file).size > 1_000_000) truncateSync(file, 0) // simple cap: the log is local and only for diagnosing
  } catch {
    /* first run */
  }
  return (line) => {
    try {
      appendFileSync(file, `${new Date().toISOString()} ${line.slice(0, 2000)}
`)
    } catch {
      /* logging must never break the app */
    }
  }
}

function startEngine(): void {
  const log = engineLogger()
  const emit = (e: BmEvent): void => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('bm:event', e)
  }
  try {
    const spec = buildEngineSpec({ localAppData: process.env['LOCALAPPDATA'], appPath: app.getAppPath(), packaged: app.isPackaged, env: process.env })
    engine = new EngineClient({ command: spec.command, args: spec.args, env: spec.env, cwd: spec.cwd, dev: spec.dev, onLog: log })
  } catch (e) {
    log(`engine-config-error ${(e as Error).message}`)
    engine = new EngineClient({ command: path.join(app.getPath('userData'), 'no-engine.exe'), args: [], env: {}, backoffMs: [], onLog: log })
  }
  controller = new Controller({ engine, media, ui: new UiStore(path.join(app.getPath('userData'), 'ui-settings.json')), emit })
  engine.start()
}

function registerIpc(): void {
  ipcMain.handle('bm:ping', (event) => {
    if (!isTrustedSender(event.senderFrame?.url, guard)) throw new Error('untrusted sender')
    return { pong: true as const, appVersion: app.getVersion() }
  })
  // One channel per concrete method (bm:<name>); each is validated in handleRendererCall. No generic channel exists.
  for (const method of RENDERER_METHODS) {
    const channel = `bm:${method}`
    ipcMain.handle(channel, async (event, params: unknown) => {
      if (!isTrustedSender(event.senderFrame?.url, guard) || event.senderFrame !== event.sender.mainFrame) {
        secLog('ipc-untrusted-sender', { channel })
        return { ok: false, error: { code: 'E_FORBIDDEN', message: 'origen no permitido' } }
      }
      if (!controller) return { ok: false, error: { code: 'E_ENGINE_DOWN', message: 'el motor no esta disponible' } }
      return handleRendererCall(controller, method, params)
    })
  }
}

// F-10: one instance only (two instances would race on the engine and the workspace folders).
if (!app.requestSingleInstanceLock()) {
  app.quit()
} else {
  let quitting = false
  app.on('before-quit', (e) => {
    if (quitting || !engine) return
    e.preventDefault()
    quitting = true
    void engine.stop().finally(() => app.quit())
  })
  process.on('exit', () => engine?.killNow())
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore()
      mainWindow.focus()
    }
  })

  void app.whenReady().then(() => {
    hardenSession(session.defaultSession)
    handleAppScheme(path.join(__dirname, '../renderer'))
    handleMediaScheme(media)
    registerIpc()
    startEngine()
    createWindow()
    app.on('window-all-closed', () => app.quit())
  })
}
