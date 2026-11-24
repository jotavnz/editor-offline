// bmedit-media://<id>: serves ONLY files inside the open workspace, by opaque id (never by path), with an extension allow-list,
// no links on the way (realpath must equal the path), Range support, 403 for everything else. No Electron imports (unit tested).
import { createReadStream } from 'node:fs'
import { lstat, realpath } from 'node:fs/promises'
import { randomBytes } from 'node:crypto'
import path from 'node:path'
import { Readable } from 'node:stream'
import { isPathInside, isValidMediaId } from './security'

export const MEDIA_TYPES: Record<string, string> = {
  '.mp4': 'video/mp4',
  '.m4v': 'video/mp4',
  '.mov': 'video/quicktime',
  '.webm': 'video/webm',
  '.wav': 'audio/wav',
  '.mp3': 'audio/mpeg',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.vtt': 'text/vtt; charset=utf-8'
}
const MAX_ENTRIES = 500

const norm = (p: string): string => path.normalize(p).toLowerCase()

export class MediaRegistry {
  private root: string | null = null
  private byId = new Map<string, string>()
  private byPath = new Map<string, string>()

  /** The engine tells us which workspace is open; ids of the previous one stop resolving. */
  setRoot(root: string | null): void {
    this.root = root ? path.resolve(root) : null
    this.byId.clear()
    this.byPath.clear()
  }

  get activeRoot(): string | null {
    return this.root
  }

  /** Register a file for serving; null when it is outside the root, has a disallowed extension, is not a plain file, or is linked. */
  async register(file: string): Promise<string | null> {
    if (!this.root || typeof file !== 'string' || file.includes('\0')) return null
    if (!path.isAbsolute(file) || file.startsWith('\\\\') || file.startsWith('//')) return null
    if (!(path.extname(file).toLowerCase() in MEDIA_TYPES)) return null
    const abs = path.resolve(file)
    if (!isPathInside(this.root, abs)) return null
    if (!(await this.plainFileInsideRoot(abs))) return null
    const key = norm(abs)
    const known = this.byPath.get(key)
    if (known) return known
    if (this.byId.size >= MAX_ENTRIES) {
      const oldest = this.byId.keys().next().value as string
      const p = this.byId.get(oldest)
      this.byId.delete(oldest)
      if (p) this.byPath.delete(norm(p))
    }
    const id = randomBytes(12).toString('hex') // 24 chars: matches isValidMediaId
    this.byId.set(id, abs)
    this.byPath.set(key, id)
    return id
  }

  /** Re-checked at every request: a file swapped for a link after registration is refused. */
  async resolve(id: string): Promise<string | null> {
    if (!this.root || !isValidMediaId(id)) return null
    const abs = this.byId.get(id)
    if (!abs) return null
    return (await this.plainFileInsideRoot(abs)) ? abs : null
  }

  private async plainFileInsideRoot(abs: string): Promise<boolean> {
    try {
      const st = await lstat(abs)
      if (!st.isFile() || st.isSymbolicLink()) return false
      const [realFile, realRoot] = await Promise.all([realpath(abs), realpath(this.root as string)])
      // No link between the root and the file: the real path must be exactly <real root>/<relative part>, and inside it.
      const expected = path.join(realRoot, path.relative(this.root as string, abs))
      return norm(realFile) === norm(expected) && isPathInside(realRoot, realFile)
    } catch {
      return false
    }
  }
}

const SECURITY_HEADERS = {
  'x-content-type-options': 'nosniff',
  'cache-control': 'no-store',
  'content-security-policy': "default-src 'none'",
  'cross-origin-resource-policy': 'same-origin'
}
const forbidden = (): Response => new Response('Forbidden', { status: 403, headers: SECURITY_HEADERS })

/** Parse a single `bytes=a-b` range. null = no/ignored range, 'bad' = unsatisfiable. */
export function parseRange(h: string | null, size: number): { start: number; end: number } | null | 'bad' {
  if (!h) return null
  const m = /^bytes=(\d*)-(\d*)$/.exec(h.trim())
  if (!m) return null // multiple ranges or junk: serve the whole file
  const [, a, b] = m
  if (a === '' && b === '') return 'bad'
  let start: number
  let end: number
  if (a === '') {
    const n = Number(b)
    if (n === 0) return 'bad'
    start = Math.max(0, size - n)
    end = size - 1
  } else {
    start = Number(a)
    end = b === '' ? size - 1 : Math.min(Number(b), size - 1)
  }
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start > end || start >= size) return 'bad'
  return { start, end }
}

export async function serveMedia(request: Request, reg: MediaRegistry): Promise<Response> {
  let id: string
  try {
    const u = new URL(request.url)
    if (u.pathname !== '' && u.pathname !== '/') return forbidden()
    id = u.host
  } catch {
    return forbidden()
  }
  const file = await reg.resolve(id)
  if (!file) return forbidden()
  const type = MEDIA_TYPES[path.extname(file).toLowerCase()]
  if (!type || (request.method !== 'GET' && request.method !== 'HEAD')) return forbidden()
  let size: number
  try {
    size = (await lstat(file)).size
  } catch {
    return forbidden()
  }
  const base = { ...SECURITY_HEADERS, 'content-type': type, 'accept-ranges': 'bytes' }
  const range = parseRange(request.headers.get('range'), size)
  if (range === 'bad') return new Response(null, { status: 416, headers: { ...base, 'content-range': `bytes */${size}` } })
  const [start, end] = range ? [range.start, range.end] : [0, size - 1]
  const headers: Record<string, string> = { ...base, 'content-length': String(size === 0 ? 0 : end - start + 1) }
  if (range) headers['content-range'] = `bytes ${start}-${end}/${size}`
  if (request.method === 'HEAD' || size === 0) return new Response(null, { status: range ? 206 : 200, headers })
  const body = Readable.toWeb(createReadStream(file, { start, end })) as unknown as ReadableStream
  return new Response(body, { status: range ? 206 : 200, headers })
}
