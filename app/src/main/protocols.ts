import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { protocol } from 'electron'
import { serveMedia, type MediaRegistry } from './media'
import { APP_SCHEME, MEDIA_SCHEME, buildCsp, isPathInside } from './security'

const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.json': 'application/json; charset=utf-8'
}

/** Must run before app.whenReady(). */
export function registerSchemes(): void {
  protocol.registerSchemesAsPrivileged([
    { scheme: APP_SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true } },
    { scheme: MEDIA_SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } }
  ])
}

function headers(contentType: string): Record<string, string> {
  return {
    'content-type': contentType,
    'content-security-policy': buildCsp({ dev: false }),
    'x-content-type-options': 'nosniff',
    'cache-control': 'no-store'
  }
}

/** Serves out/renderer under bmedit-app://app/. Anything outside that folder is 403. */
export function handleAppScheme(rendererDir: string): void {
  protocol.handle(APP_SCHEME, async (request) => {
    const url = new URL(request.url)
    if (url.host !== 'app') return new Response('Forbidden', { status: 403 })
    let rel: string
    try {
      rel = decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)
    } catch {
      return new Response('Bad request', { status: 400 }) // malformed %-escape (review F-8)
    }
    const file = path.join(rendererDir, rel)
    if (!isPathInside(rendererDir, file)) return new Response('Forbidden', { status: 403 })
    try {
      const body = await readFile(file)
      const type = MIME[path.extname(file).toLowerCase()] ?? 'application/octet-stream'
      return new Response(new Uint8Array(body), { status: 200, headers: headers(type) })
    } catch {
      return new Response('Not found', { status: 404 })
    }
  })
}

/** bmedit-media://<id>: only registered files inside the open workspace (see media.ts); everything else is 403. */
export function handleMediaScheme(reg: MediaRegistry): void {
  protocol.handle(MEDIA_SCHEME, (request) => serveMedia(request, reg))
}
