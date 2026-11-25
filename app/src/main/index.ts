import { appendFileSync, mkdirSync, renameSync, statSync } from 'node:fs'
import path from 'node:path'
import { BrowserWindow, app, dialog, ipcMain, session, type Session, type WebContents } from 'electron'
import { Controller, handleRendererCall, type ExportAsk, type RemoveAsk } from './controller'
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
import { EXIT_FORBIDDEN_SWITCH, checkLaunch, readInstallLayout } from './launch-guard'

// I-4 (sign-off 2.7): before anything else, an installed build refuses debugging and launch-control switches. app.exit() before
// ready, so Chromium never starts a DevTools server; process.exit() stops this module from running any further.
{
  const packaged = app.isPackaged
  const launch = checkLaunch({
    packaged,
    layout: packaged ? readInstallLayout(process.resourcesPath) : undefined,
    e2e: process.env['BMEDIT_E2E'] === '1',
    argv: process.argv,
    hasSwitch: (n) => app.commandLine.hasSwitch(n)
  })
  if (!launch.allow) {
    process.stderr.write(`[bmedit-security] ${JSON.stringify({ event: 'launch-refused', switches: launch.refused.map((s) => s.split('=')[0]) })}\n`)
    app.exit(EXIT_FORBIDDEN_SWITCH)
    process.exit(EXIT_FORBIDDEN_SWITCH)
  }
}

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

const LOG_MAX_BYTES = 1_000_000

/** engine.log: capped DURING the session too (S-5): past 1 MB it rotates to engine.log.1 (one generation), never grows without limit. */
function engineLogger(): (line: string) => void {
  const file = path.join(app.getPath('userData'), 'engine.log')
  let size = 0
  try {
    mkdirSync(path.dirname(file), { recursive: true })
    size = statSync(file).size
  } catch {
    /* first run */
  }
  return (line) => {
    try {
      const text = `${new Date().toISOString()} ${line.slice(0, 2000)}\n`
      if (size + text.length > LOG_MAX_BYTES) {
        renameSync(file, `${file}.1`)
        size = 0
      }
      appendFileSync(file, text)
      size += text.length
    } catch {
      /* logging must never break the app */
    }
  }
}

/** Native file dialog for clips (S-1: the path comes from the OS dialog, not from page text). */
async function pickFiles(): Promise<string[]> {
  const win = mainWindow
  const opts = {
    title: 'Elegir clips',
    properties: ['openFile', 'multiSelections'] as Array<'openFile' | 'multiSelections'>,
    filters: [{ name: 'Videos', extensions: ['mp4', 'mov', 'm4v', 'mkv', 'webm', 'avi'] }]
  }
  const r = win && !win.isDestroyed() ? await dialog.showOpenDialog(win, opts) : await dialog.showOpenDialog(opts)
  return r.canceled ? [] : r.filePaths
}

/** S-3: the approval to write into final/ is a native, modal confirmation of the main process; the page cannot press it. */
async function confirmExport(ask: ExportAsk): Promise<boolean> {
  const win = mainWindow
  if (!win || win.isDestroyed()) return false
  const r = await dialog.showMessageBox(win, {
    type: 'question',
    title: 'Exportar',
    message: `¿Exportar «${ask.slug}» a la carpeta final?`,
    detail:
      `Se creará:\n${ask.destination}\n\n` +
      (ask.replaces ? 'La versión que ya está en final pasa a final\\_anteriores; no se borra nada.\n\n' : '') +
      'Todo queda en esta PC: nada se publica ni se envía.',
    buttons: ['Exportar', 'Cancelar'],
    defaultId: 1,
    cancelId: 1,
    noLink: true
  })
  return r.response === 0
}

/** Task 3.W1: native folder dialog for a new workspace (the path comes from the OS dialog; the engine validates it). */
async function pickFolder(kind: 'agency' | 'office'): Promise<string | null> {
  const win = mainWindow
  const opts = {
    title: kind === 'agency' ? 'Elegir la carpeta de la agencia (la que tiene clientes)' : 'Elegir la carpeta de la oficina (la que tiene marcas)',
    buttonLabel: 'Elegir esta carpeta',
    properties: ['openDirectory', 'dontAddToRecent'] as Array<'openDirectory' | 'dontAddToRecent'>
  }
  const r = win && !win.isDestroyed() ? await dialog.showOpenDialog(win, opts) : await dialog.showOpenDialog(opts)
  return r.canceled || r.filePaths.length !== 1 ? null : r.filePaths[0]!
}

/** Task 3.W1: removing a workspace is confirmed natively; it only forgets the entry. */
async function confirmRemoveWorkspace(ask: RemoveAsk): Promise<boolean> {
  const win = mainWindow
  if (!win || win.isDestroyed()) return false
  const r = await dialog.showMessageBox(win, {
    type: 'question',
    title: 'Quitar espacio',
    message: `¿Quitar «${ask.label}» de la lista de espacios?`,
    detail:
      'La carpeta y todos sus archivos se quedan donde están: no se borra nada del disco. Puedes volver a agregarla cuando quieras.' +
      (ask.open ? ' Es el espacio abierto: se cerrará.' : ''),
    buttons: ['Quitar de la lista', 'Cancelar'],
    defaultId: 1,
    cancelId: 1,
    noLink: true
  })
  return r.response === 0
}

function startEngine(): void {
  const log = engineLogger()
  const emit = (e: BmEvent): void => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('bm:event', e)
  }
  try {
    const spec = buildEngineSpec({ localAppData: process.env['LOCALAPPDATA'], appPath: app.getAppPath(), packaged: app.isPackaged, env: process.env, resourcesPath: process.resourcesPath })
    engine = new EngineClient({ command: spec.command, args: spec.args, env: spec.env, cwd: spec.cwd, dev: spec.dev, onLog: log })
  } catch (e) {
    log(`engine-config-error ${(e as Error).message}`)
    engine = new EngineClient({ command: path.join(app.getPath('userData'), 'no-engine.exe'), args: [], env: {}, backoffMs: [], onLog: log })
  }
  controller = new Controller({ engine, media, ui: new UiStore(path.join(app.getPath('userData'), 'ui-settings.json')), emit, pickFiles, confirmExport, pickFolder, confirmRemoveWorkspace })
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
