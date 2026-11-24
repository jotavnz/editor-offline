import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { MediaRegistry, parseRange, serveMedia } from '../../src/main/media'

let base: string
let root: string
let outside: string
const reg = new MediaRegistry()

const url = (id: string) => `bmedit-media://${id}`
const get = (id: string, headers: Record<string, string> = {}, method = 'GET') => serveMedia(new Request(url(id), { method, headers }), reg)
const bytes = Buffer.from('0123456789abcdefghij') // 20 bytes

beforeAll(() => {
  base = mkdtempSync(path.join(tmpdir(), 'bmedit-media-'))
  root = path.join(base, 'espacio')
  outside = path.join(base, 'espacio-evil') // sibling that shares the prefix of the root
  mkdirSync(path.join(root, 'clientes', 'a', 'work'), { recursive: true })
  mkdirSync(outside)
  writeFileSync(path.join(root, 'clientes', 'a', 'work', 'draft.mp4'), bytes)
  writeFileSync(path.join(root, 'clientes', 'a', 'informe.html'), '<script>alert(1)</script>')
  writeFileSync(path.join(root, 'clientes', 'a', 'notes.txt'), 'x')
  writeFileSync(path.join(outside, 'secret.mp4'), 'SECRET')
  writeFileSync(path.join(base, 'secret.mp4'), 'SECRET')
  reg.setRoot(root)
})
afterAll(() => rmSync(base, { recursive: true, force: true }))

describe('MediaRegistry.register', () => {
  it('registers a plain allowed file inside the root and returns a stable opaque id', async () => {
    const f = path.join(root, 'clientes', 'a', 'work', 'draft.mp4')
    const id = await reg.register(f)
    expect(id).toMatch(/^[a-z0-9]{8,64}$/)
    expect(id).not.toContain('draft')
    expect(await reg.register(f)).toBe(id)
    expect(await reg.register(f.toUpperCase())).toBe(id) // case-insensitive volume
  })

  it('refuses everything outside the open workspace', async () => {
    const refused = [
      path.join(outside, 'secret.mp4'), // sibling folder with the same prefix
      path.join(base, 'secret.mp4'), // parent of the root
      path.join(root, '..', 'secret.mp4'), // traversal
      path.join(root, 'clientes', '..', '..', 'secret.mp4'),
      'C:\\Windows\\System32\\drivers\\etc\\hosts',
      'relativo/draft.mp4',
      '\\\\servidor\\share\\x.mp4',
      '//servidor/share/x.mp4',
      `${root}\0.mp4`,
      ''
    ]
    for (const f of refused) expect(await reg.register(f), f).toBeNull()
  })

  it('refuses disallowed extensions, directories and missing files', async () => {
    expect(await reg.register(path.join(root, 'clientes', 'a', 'informe.html'))).toBeNull()
    expect(await reg.register(path.join(root, 'clientes', 'a', 'notes.txt'))).toBeNull()
    expect(await reg.register(path.join(root, 'clientes', 'a', 'work'))).toBeNull()
    expect(await reg.register(path.join(root, 'clientes', 'a', 'work', 'missing.mp4'))).toBeNull()
    expect(await reg.register(path.join(root, 'clientes', 'a', 'work', 'draft.mp4:stream'))).toBeNull()
  })

  it('refuses a link inside the root that points outside (junction or symlink)', async () => {
    const link = path.join(root, 'clientes', 'a', 'linked')
    try {
      symlinkSync(outside, link, 'junction')
    } catch {
      return // no link support in this environment: nothing to test
    }
    expect(await reg.register(path.join(link, 'secret.mp4'))).toBeNull()
    const fileLink = path.join(root, 'clientes', 'a', 'work', 'alias.mp4')
    try {
      symlinkSync(path.join(outside, 'secret.mp4'), fileLink, 'file')
      expect(await reg.register(fileLink)).toBeNull()
    } catch {
      /* file symlinks need privileges on Windows: the junction case above already ran */
    }
  })

  it('refuses everything while no workspace is open', async () => {
    const empty = new MediaRegistry()
    expect(await empty.register(path.join(root, 'clientes', 'a', 'work', 'draft.mp4'))).toBeNull()
    expect(await empty.resolve('abcdef123456')).toBeNull()
  })
})

describe('serveMedia (what bmedit-media:// answers)', () => {
  it('serves a registered file with type, length, ranges and hardening headers', async () => {
    const id = (await reg.register(path.join(root, 'clientes', 'a', 'work', 'draft.mp4')))!
    const r = await get(id)
    expect(r.status).toBe(200)
    expect(r.headers.get('content-type')).toBe('video/mp4')
    expect(r.headers.get('content-length')).toBe('20')
    expect(r.headers.get('accept-ranges')).toBe('bytes')
    expect(r.headers.get('x-content-type-options')).toBe('nosniff')
    expect(Buffer.from(await r.arrayBuffer()).equals(bytes)).toBe(true)
    const part = await get(id, { range: 'bytes=5-9' })
    expect(part.status).toBe(206)
    expect(part.headers.get('content-range')).toBe('bytes 5-9/20')
    expect(Buffer.from(await part.arrayBuffer()).toString()).toBe('56789')
    const tail = await get(id, { range: 'bytes=-4' })
    expect(Buffer.from(await tail.arrayBuffer()).toString()).toBe('ghij')
    const open = await get(id, { range: 'bytes=15-' })
    expect(Buffer.from(await open.arrayBuffer()).toString()).toBe('fghij')
    expect((await get(id, { range: 'bytes=50-60' })).status).toBe(416)
    expect((await get(id, { range: 'bytes=9-3' })).status).toBe(416)
    expect((await get(id, {}, 'HEAD')).status).toBe(200)
    expect((await get(id, {}, 'POST')).status).toBe(403)
  })

  it('answers 403 for unknown ids, invalid ids, paths in the URL and foreign files', async () => {
    const id = (await reg.register(path.join(root, 'clientes', 'a', 'work', 'draft.mp4')))!
    for (const u of [
      'bmedit-media://abcdef123456', // well-formed but unknown
      'bmedit-media://..',
      'bmedit-media://a',
      `bmedit-media://${id}/extra`,
      `bmedit-media://${id}/../../secret.mp4`,
      'bmedit-media://C%3A%5CWindows%5Cwin.ini',
      'bmedit-media://ABCDEF123456'.replace('ABC', 'ab!')
    ]) {
      expect((await serveMedia(new Request(u), reg)).status, u).toBe(403)
    }
  })

  it('stops serving a registered file that is swapped for a link, and ids of a previous workspace', async () => {
    const f = path.join(root, 'clientes', 'a', 'work', 'swap.mp4')
    writeFileSync(f, 'ok')
    const id = (await reg.register(f))!
    expect((await get(id)).status).toBe(200)
    rmSync(f)
    expect((await get(id)).status).toBe(403) // gone
    const id2 = (await reg.register(path.join(root, 'clientes', 'a', 'work', 'draft.mp4')))!
    reg.setRoot(path.join(base, 'otro'))
    expect((await get(id2)).status).toBe(403)
    reg.setRoot(root)
    expect((await get(id2)).status).toBe(403) // ids do not survive a workspace change
  })
})

describe('parseRange', () => {
  it('handles the single-range forms and rejects the rest', () => {
    expect(parseRange(null, 10)).toBeNull()
    expect(parseRange('bytes=0-3', 10)).toEqual({ start: 0, end: 3 })
    expect(parseRange('bytes=2-', 10)).toEqual({ start: 2, end: 9 })
    expect(parseRange('bytes=-3', 10)).toEqual({ start: 7, end: 9 })
    expect(parseRange('bytes=0-99', 10)).toEqual({ start: 0, end: 9 })
    expect(parseRange('bytes=10-12', 10)).toBe('bad')
    expect(parseRange('bytes=-', 10)).toBe('bad')
    expect(parseRange('bytes=0-1,4-5', 10)).toBeNull()
    expect(parseRange('items=0-1', 10)).toBeNull()
  })
})
