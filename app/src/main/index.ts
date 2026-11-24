import path from 'node:path'
import { BrowserWindow, app, ipcMain, session, type Session, type WebContents } from 'electron'
import { handleAppScheme, handleMediaScheme, registerSchemes } from './protocols'
import {
  APP_ORIGIN,
  buildCommandLineSwitches,
  buildCsp,
  buildWebPreferences,
  isAllowedRequest,
  isTrustedSender,
  redactUrl
} from './security'

const devOrigin = !app.isPackaged ? process.env['ELECTRON_RENDERER_URL'] : undefined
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
  return win
}

app.on('web-contents-created', (_e, contents) => hardenContents(contents))

void app.whenReady().then(() => {
  hardenSession(session.defaultSession)
  handleAppScheme(path.join(__dirname, '../renderer'))
  handleMediaScheme()

  ipcMain.handle('bm:ping', (event) => {
    if (!isTrustedSender(event.senderFrame?.url, guard)) throw new Error('untrusted sender')
    return { pong: true as const, appVersion: app.getVersion() }
  })

  createWindow()
  app.on('window-all-closed', () => app.quit())
})
