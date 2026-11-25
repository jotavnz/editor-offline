// Pure hardening configuration (no Electron imports) so it can be unit tested.
import path from 'node:path'

export const APP_SCHEME = 'bmedit-app'
export const MEDIA_SCHEME = 'bmedit-media'
export const APP_ORIGIN = `${APP_SCHEME}://app`

export interface GuardOptions {
  dev: boolean
  devOrigin?: string | undefined
}

/** webPreferences for every window we create. Asserted by unit and E2E tests. */
export function buildWebPreferences(opts: { preload: string; dev: boolean }) {
  return {
    preload: opts.preload,
    contextIsolation: true,
    sandbox: true,
    nodeIntegration: false,
    nodeIntegrationInWorker: false,
    nodeIntegrationInSubFrames: false,
    webSecurity: true,
    webviewTag: false,
    allowRunningInsecureContent: false,
    experimentalFeatures: false,
    spellcheck: false,
    safeDialogs: true,
    navigateOnDragDrop: false,
    devTools: opts.dev
  } as const
}

/** Chromium switches applied before app ready (S-05). */
export function buildCommandLineSwitches(opts: { dev: boolean }): Array<[string, string?]> {
  // In dev the Vite server lives on 127.0.0.1; everything else stays unresolvable.
  const rules = opts.dev ? 'MAP * ~NOTFOUND, EXCLUDE 127.0.0.1' : 'MAP * ~NOTFOUND'
  return [
    ['no-proxy-server'],
    ['host-resolver-rules', rules],
    ['disable-background-networking'],
    ['disable-component-update'],
    ['disable-sync'],
    ['no-pings'],
    ['disable-domain-reliability'],
    ['disable-client-side-phishing-detection'],
    ['disable-default-apps'],
    ['no-first-run'],
    ['disable-features', 'OptimizationHints,MediaRouter,Translate,AutofillServerCommunication,CertificateTransparencyComponentUpdater']
  ]
}

/** Strict CSP from S-08. Dev adds what Vite HMR needs; production never does. */
export function buildCsp(opts: GuardOptions): string {
  if (opts.dev) {
    const o = opts.devOrigin ?? 'http://127.0.0.1:5173'
    const ws = o.replace(/^http/, 'ws')
    return [
      "default-src 'none'",
      `script-src 'self' ${o} 'unsafe-inline'`,
      `style-src 'self' ${o} 'unsafe-inline'`,
      "img-src 'self' data: blob: bmedit-media:",
      `font-src 'self' ${o}`,
      `media-src ${MEDIA_SCHEME}: blob:`,
      `connect-src ${o} ${ws}`,
      "object-src 'none'",
      "base-uri 'none'",
      "form-action 'none'",
      "frame-src 'none'",
      "frame-ancestors 'none'"
    ].join('; ')
  }
  return [
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data: blob: bmedit-media:",
    "font-src 'self'",
    `media-src ${MEDIA_SCHEME}: blob:`,
    "connect-src 'none'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'none'",
    "frame-src 'none'",
    "frame-ancestors 'none'"
  ].join('; ')
}

/** Network guard: only our schemes (and the local Vite server in dev) may be requested. */
export function isAllowedRequest(rawUrl: string, opts: GuardOptions): boolean {
  let u: URL
  try {
    u = new URL(rawUrl)
  } catch {
    return false
  }
  switch (u.protocol) {
    case `${APP_SCHEME}:`:
    case `${MEDIA_SCHEME}:`:
    case 'data:':
    case 'blob:':
      return true
    case 'devtools:':
      return opts.dev
    case 'http:':
    case 'ws:': {
      if (!opts.dev || !opts.devOrigin) return false
      return u.host === new URL(opts.devOrigin).host
    }
    default:
      return false
  }
}

/** Only frames of our own UI may call IPC (S-08). */
export function isTrustedSender(frameUrl: string | undefined, opts: GuardOptions): boolean {
  if (!frameUrl) return false
  try {
    const u = new URL(frameUrl)
    if (u.protocol === `${APP_SCHEME}:` && u.host === 'app') return true
    if (opts.dev && opts.devOrigin) return u.origin === new URL(opts.devOrigin).origin
    return false
  } catch {
    return false
  }
}

/** True when `candidate` resolves strictly inside `root` (no traversal, no sibling-prefix tricks). */
export function isPathInside(root: string, candidate: string): boolean {
  const rel = path.relative(path.resolve(root), path.resolve(candidate))
  return rel !== '' && !rel.startsWith('..') && !path.isAbsolute(rel)
}

/** bmedit-media ids are opaque tokens; reject anything else before touching the disk. */
export function isValidMediaId(id: string): boolean {
  return /^[a-z0-9]{8,64}$/.test(id)
}

/** Redact a URL for the log: scheme + host only, no path/query. */
export function redactUrl(rawUrl: string): string {
  try {
    const u = new URL(rawUrl)
    return `${u.protocol}//${u.host}`
  } catch {
    return 'invalid-url'
  }
}

export const DEV_ORIGIN = 'http://127.0.0.1:5173'

/** ELECTRON_RENDERER_URL is honoured only for an unpackaged app and only if it is exactly the local Vite server (review F-4). */
export function resolveDevOrigin(value: string | undefined, isPackaged: boolean): string | undefined {
  if (isPackaged || !value) return undefined
  return value === DEV_ORIGIN || value === `${DEV_ORIGIN}/` ? DEV_ORIGIN : undefined
}
