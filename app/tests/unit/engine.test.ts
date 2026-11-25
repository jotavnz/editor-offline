import path from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { EngineClient, EngineError, minimalEnv, type EngineEvent } from '../../src/main/engine'

const FAKE = path.resolve(__dirname, '../fixtures/fake-engine.mjs')
const clients: EngineClient[] = []

function make(extraArgs: string[] = [], o: Partial<ConstructorParameters<typeof EngineClient>[0]> = {}) {
  const logs: string[] = []
  const c = new EngineClient({
    command: process.execPath,
    args: [FAKE, ...extraArgs],
    env: { DO_NOT_TRACK: '1' },
    backoffMs: [20, 40, 80],
    requestTimeoutMs: 3000,
    stopGraceMs: 2000,
    onLog: (l) => logs.push(l),
    ...o
  })
  clients.push(c)
  return { c, logs }
}
const until = async (cond: () => boolean, ms = 8000) => {
  const t = Date.now()
  while (!cond()) {
    if (Date.now() - t > ms) throw new Error('timeout waiting for condition')
    await new Promise((r) => setTimeout(r, 15))
  }
}
afterEach(async () => {
  await Promise.all(clients.splice(0).map((c) => c.stop()))
})

describe('EngineClient with a fake engine', () => {
  it('starts, says hello, reports ready and answers a validated request (extra fields dropped)', async () => {
    const { c } = make()
    const states: string[] = []
    c.onStatus((s) => states.push(s.state))
    c.start()
    await until(() => c.state === 'ready')
    expect(c.protocol).toBe('bmedit.ipc/1')
    expect(c.devMode).toBe(true)
    const r = (await c.request('settings.get')) as Record<string, unknown>
    expect(r).toEqual({ settings: { performance_mode: 'auto', parallel_videos: 1 }, modes: [{ id: 'auto', label: 'Automatico' }] })
    expect(states).toContain('ready')
  })

  it('maps engine errors to EngineError and rejects results that break the schema', async () => {
    const { c } = make()
    c.start()
    await until(() => c.state === 'ready')
    await expect(c.request('styles.list')).rejects.toMatchObject({ code: 'E_NO_WORKSPACE' })
    await expect(c.request('workspace.list')).rejects.toMatchObject({ code: 'E_PROTOCOL' }) // invalid workspace id from the engine
    await expect(c.request('nothing.here')).rejects.toBeInstanceOf(EngineError)
    expect(c.protocolErrors).toBeGreaterThan(0)
  })

  it('drops malformed lines, unknown ids, unknown/invalid events and a line over 1 MB, and keeps working', async () => {
    const { c, logs } = make()
    const events: EngineEvent[] = []
    c.onEvent((e) => events.push(e))
    c.start()
    await until(() => c.state === 'ready')
    const r = (await c.request('job.cancel', { job_id: 'j1' })) as { state: string }
    expect(r.state).toBe('cancelling')
    await until(() => events.some((e) => e.name === 'job.cancelled'))
    expect(events.map((e) => e.name)).toEqual(['progress', 'job.cancelled']) // the bogus ones never arrived
    expect(c.protocolErrors).toBeGreaterThanOrEqual(5)
    expect(logs.some((l) => l.includes('line-too-large'))).toBe(true)
    await expect(c.request('settings.get')).resolves.toBeTruthy()
  })

  it('times out a request the engine never answers', async () => {
    const { c } = make([], { requestTimeoutMs: 150 })
    c.start()
    await until(() => c.state === 'ready')
    await expect(c.request('system.info', {}, 150)).rejects.toMatchObject({ code: 'E_TIMEOUT' })
  })

  it('refuses to send a request over 1 MB', async () => {
    const { c } = make()
    c.start()
    await until(() => c.state === 'ready')
    await expect(c.request('settings.get', { pad: 'a'.repeat(1_100_000) })).rejects.toMatchObject({ code: 'E_TOO_LARGE' })
  })

  it('when the engine crashes pending requests fail, the crash callback fires and it restarts with backoff', async () => {
    const { c } = make()
    let crashes = 0
    let readies = 0
    c.onCrash(() => crashes++)
    c.onReady(() => readies++)
    c.start()
    await until(() => c.state === 'ready')
    await expect(c.request('project.list')).rejects.toMatchObject({ code: 'E_ENGINE_DOWN' })
    expect(crashes).toBe(1)
    await until(() => c.state === 'restarting' || (c.state === 'ready' && readies === 2))
    await until(() => c.state === 'ready' && readies === 2)
    expect(c.restarts).toBe(1)
    await expect(c.request('settings.get')).resolves.toBeTruthy()
  })

  it('gives up (state down) after the backoff list is exhausted', async () => {
    const { c } = make(['--die-on-start'], { backoffMs: [10, 10] })
    c.start()
    await until(() => c.state === 'down')
    expect(c.restarts).toBe(2)
    await expect(c.request('hello')).rejects.toMatchObject({ code: 'E_ENGINE_DOWN' })
  })

  it('S-2: an engine that answers hello and then dies does NOT restart forever (failures are not reset by hello)', async () => {
    const { c } = make(['--die-after-hello'], { backoffMs: [10, 10, 10], stableMs: 60_000 })
    c.start()
    await until(() => c.state === 'down')
    expect(c.restarts).toBe(3) // bounded by the backoff list, then it stops and tells the person
  })

  it('S-2: after a stable period the failure counter is reset (a healthy engine that crashes once restarts again)', async () => {
    const { c } = make([], { backoffMs: [10], stableMs: 60 })
    c.start()
    await until(() => c.state === 'ready')
    await new Promise((r) => setTimeout(r, 200)) // stable for > stableMs
    for (let round = 0; round < 2; round++) {
      const before = c.restarts
      await expect(c.request('project.list')).rejects.toMatchObject({ code: 'E_ENGINE_DOWN' }) // the fake engine crashes on this call
      await until(() => c.state === 'ready' && c.restarts === before + 1)
      await new Promise((r) => setTimeout(r, 200))
    }
    expect(c.state).toBe('ready') // with backoffMs of 1 entry it would be down if the counter were never reset
  })

  it('a command that does not exist ends in down, not in a hang', async () => {
    const { c } = make([], { command: path.join(__dirname, 'no-such-engine.exe'), backoffMs: [10] })
    c.start()
    await until(() => c.state === 'down')
  })

  it('stop() closes the child and never restarts it', async () => {
    const { c } = make()
    c.start()
    await until(() => c.state === 'ready')
    await c.stop()
    expect(c.state).toBe('down')
    await new Promise((r) => setTimeout(r, 200))
    expect(c.state).toBe('down')
    expect(c.restarts).toBe(0)
  })
})

describe('minimalEnv', () => {
  it('passes an allow-list only: no PATH, no tokens, no NODE_OPTIONS, no proxies', () => {
    const env = minimalEnv({
      PATH: 'C:\\evil',
      NODE_OPTIONS: '--require x',
      GITHUB_TOKEN: 'secret',
      HF_TOKEN: 'secret',
      HTTPS_PROXY: 'http://p',
      PYTHONPATH: 'C:\\evil',
      LOCALAPPDATA: 'C:\\Users\\u\\AppData\\Local',
      SYSTEMROOT: 'C:\\Windows',
      TEMP: 'C:\\t',
      BMEDIT_HOME: 'C:\\h'
    })
    expect(Object.keys(env).sort()).toEqual(['BMEDIT_HOME', 'DO_NOT_TRACK', 'LOCALAPPDATA', 'PYTHONIOENCODING', 'PYTHONUTF8', 'SYSTEMROOT', 'TEMP'])
    expect(JSON.stringify(env)).not.toMatch(/secret|evil|proxy|NODE_OPTIONS/i)
  })
})
