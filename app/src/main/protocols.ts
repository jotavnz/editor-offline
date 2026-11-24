import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { protocol } from 'electron'
import { APP_SCHEME, MEDIA_SCHEME, buildCsp, isPathInside, isValidMediaId } from './security'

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
    const rel = decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)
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

/**
 * bmedit-media://<id>. No media roots are registered yet (task 2.1+), so every id is 403.
 * Ids are opaque tokens, never paths; the resolver will map id -> file inside the active root.
 */
export function handleMediaScheme(resolveId: (id: string) => string | null = () => null): void {
  protocol.handle(MEDIA_SCHEME, async (request) => {
    const id = new URL(request.url).host
    if (!isValidMediaId(id)) return new Response('Forbidden', { status: 403 })
    const file = resolveId(id)
    if (!file) return new Response('Forbidden', { status: 403 })
    return new Response('Not implemented', { status: 501 })
  })
}
