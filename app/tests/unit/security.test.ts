import { describe, expect, it } from 'vitest'
import {
  buildCommandLineSwitches,
  buildCsp,
  buildWebPreferences,
  isAllowedRequest,
  isPathInside,
  isTrustedSender,
  isValidMediaId,
  redactUrl
} from '../../src/main/security'

const prod = { dev: false }
const dev = { dev: true, devOrigin: 'http://127.0.0.1:5173' }

describe('webPreferences', () => {
  const wp = buildWebPreferences({ preload: 'p.cjs', dev: false })
  it('locks the renderer down', () => {
    expect(wp.contextIsolation).toBe(true)
    expect(wp.sandbox).toBe(true)
    expect(wp.nodeIntegration).toBe(false)
    expect(wp.nodeIntegrationInWorker).toBe(false)
    expect(wp.nodeIntegrationInSubFrames).toBe(false)
    expect(wp.webSecurity).toBe(true)
    expect(wp.webviewTag).toBe(false)
    expect(wp.allowRunningInsecureContent).toBe(false)
    expect(wp.spellcheck).toBe(false)
  })
  it('enables DevTools only in development', () => {
    expect(wp.devTools).toBe(false)
    expect(buildWebPreferences({ preload: 'p.cjs', dev: true }).devTools).toBe(true)
  })
})

describe('command line switches (S-05)', () => {
  const names = (o: { dev: boolean }) => buildCommandLineSwitches(o).map(([n]) => n)
  it('carries every network-off switch', () => {
    for (const n of ['no-proxy-server', 'host-resolver-rules', 'disable-background-networking', 'disable-component-update', 'disable-sync', 'no-pings', 'disable-domain-reliability']) {
      expect(names(prod)).toContain(n)
    }
  })
  it('production resolves nothing; dev only excludes 127.0.0.1', () => {
    const rule = (o: { dev: boolean }) => buildCommandLineSwitches(o).find(([n]) => n === 'host-resolver-rules')?.[1]
    expect(rule(prod)).toBe('MAP * ~NOTFOUND')
    expect(rule({ dev: true })).toBe('MAP * ~NOTFOUND, EXCLUDE 127.0.0.1')
  })
})

describe('CSP (S-08)', () => {
  const csp = buildCsp(prod)
  it('matches the approved production policy', () => {
    expect(csp).toContain("default-src 'none'")
    expect(csp).toContain("script-src 'self'")
    expect(csp).toContain("connect-src 'none'")
    expect(csp).toContain("object-src 'none'")
    expect(csp).toContain("base-uri 'none'")
    expect(csp).toContain("form-action 'none'")
    expect(csp).toContain("frame-src 'none'")
    expect(csp).toContain("frame-ancestors 'none'")
    expect(csp).toContain('media-src bmedit-media: blob:')
  })
  it('has no unsafe-inline, unsafe-eval or file: in production', () => {
    expect(csp).not.toContain('unsafe-inline')
    expect(csp).not.toContain('unsafe-eval')
    expect(csp).not.toContain('file:')
    expect(csp).not.toMatch(/https?:/)
  })
  it('dev policy never allows unsafe-eval or remote hosts', () => {
    const d = buildCsp(dev)
    expect(d).not.toContain('unsafe-eval')
    expect(d).not.toMatch(/https:/)
  })
})

describe('network guard', () => {
  it('allows only our schemes in production', () => {
    expect(isAllowedRequest('bmedit-app://app/index.html', prod)).toBe(true)
    expect(isAllowedRequest('bmedit-media://abcdef12', prod)).toBe(true)
    expect(isAllowedRequest('data:text/plain,hi', prod)).toBe(true)
    for (const u of ['http://127.0.0.1:9/x', 'https://example.com', 'ws://127.0.0.1:5173/', 'wss://a.b', 'ftp://a.b', 'file:///C:/x', 'devtools://devtools/x', 'garbage']) {
      expect(isAllowedRequest(u, prod)).toBe(false)
    }
  })
  it('dev allows only the Vite origin and devtools', () => {
    expect(isAllowedRequest('http://127.0.0.1:5173/@vite/client', dev)).toBe(true)
    expect(isAllowedRequest('ws://127.0.0.1:5173/', dev)).toBe(true)
    expect(isAllowedRequest('devtools://devtools/bundled/x', dev)).toBe(true)
    expect(isAllowedRequest('http://127.0.0.1:9999/', dev)).toBe(false)
    expect(isAllowedRequest('https://example.com/', dev)).toBe(false)
  })
})

describe('IPC sender check', () => {
  it('trusts only our UI', () => {
    expect(isTrustedSender('bmedit-app://app/index.html', prod)).toBe(true)
    expect(isTrustedSender('bmedit-app://evil/index.html', prod)).toBe(false)
    expect(isTrustedSender('https://example.com/', prod)).toBe(false)
    expect(isTrustedSender('http://127.0.0.1:5173/', prod)).toBe(false)
    expect(isTrustedSender('http://127.0.0.1:5173/', dev)).toBe(true)
    expect(isTrustedSender(undefined, prod)).toBe(false)
    expect(isTrustedSender('not a url', prod)).toBe(false)
  })
})

describe('media ids and paths', () => {
  it('accepts opaque ids only', () => {
    expect(isValidMediaId('a1b2c3d4e5')).toBe(true)
    for (const bad of ['', 'short', '../../etc/passwd', 'C:\\x', 'AB12CD34EF', 'a'.repeat(65), 'abc def12']) {
      expect(isValidMediaId(bad)).toBe(false)
    }
  })
  it('detects traversal and sibling-prefix tricks', () => {
    expect(isPathInside('/root/a', '/root/a/b/c.mp4')).toBe(true)
    expect(isPathInside('/root/a', '/root/a/../b/c')).toBe(false)
    expect(isPathInside('/root/a', '/root/ab/c')).toBe(false)
    expect(isPathInside('/root/a', '/root/a')).toBe(false)
  })
})

describe('log redaction', () => {
  it('keeps scheme and host only', () => {
    expect(redactUrl('https://example.com/secret/path?token=abc')).toBe('https://example.com')
    expect(redactUrl('nonsense')).toBe('invalid-url')
  })
})
