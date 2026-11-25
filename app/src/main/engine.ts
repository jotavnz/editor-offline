// Client of `bmedit serve` (JSON Lines over the child's stdin/stdout). No Electron imports: unit tested with a fake engine.
// Rules: absolute command and argument list (shell: false), minimal environment, 1 MB line cap, every incoming message
// validated, unknown/duplicate ids dropped, requests expire, crash -> pending requests fail + restart with backoff, stop() kills.
import { spawn as nodeSpawn, spawnSync, type ChildProcessWithoutNullStreams, type SpawnOptions } from 'node:child_process'
import path from 'node:path'
import { ENGINE_EVENT, ENGINE_RESULT, MAX_LINE, PROTOCOL, type EngineEventName, type EngineState, type EngineStatus } from '../shared/ipc'
import { ValidationError, obj, oneOf, str, type V } from '../shared/validate'

export class EngineError extends Error {
  constructor(
    readonly code: string,
    message: string
  ) {
    super(message)
    this.name = 'EngineError'
  }
}

export type SpawnFn = (cmd: string, args: string[], opts: SpawnOptions) => ChildProcessWithoutNullStreams
export type EngineEvent = { name: EngineEventName; data: Record<string, unknown> }

export interface EngineOptions {
  command: string
  args: string[]
  env: Record<string, string>
  cwd?: string
  dev?: boolean
  /** delays before restart attempt 1, 2, 3...; more failures than entries -> state "down" */
  backoffMs?: number[]
  requestTimeoutMs?: number
  stopGraceMs?: number
  /** S-2: failures only reset after the engine stayed up this long (default 60 s), so a crash right after hello cannot loop forever */
  stableMs?: number
  spawnFn?: SpawnFn
  onLog?: (line: string) => void
}

const eventName = oneOf(Object.keys(ENGINE_EVENT) as EngineEventName[])

interface Pending {
  method: string
  resolve: (v: unknown) => void
  reject: (e: Error) => void
  timer: NodeJS.Timeout
}

const MINIMAL_ENV_KEYS = ['SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'HOME', 'PROGRAMDATA', 'PATHEXT', 'BMEDIT_HOME']

/** Environment for the child: an allow-list, nothing else (no tokens, proxies, NODE_OPTIONS, PATH). */
export function minimalEnv(src: NodeJS.ProcessEnv, extra: Record<string, string> = {}): Record<string, string> {
  const out: Record<string, string> = { DO_NOT_TRACK: '1', PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' }
  for (const k of MINIMAL_ENV_KEYS) {
    const v = src[k]
    if (typeof v === 'string' && v !== '') out[k] = v
  }
  return { ...out, ...extra }
}

export class EngineClient {
  private child: ChildProcessWithoutNullStreams | null = null
  private pending = new Map<number, Pending>()
  private nextId = 1
  private buf: Buffer = Buffer.alloc(0)
  private skipping = false
  private stopping = false
  private failures = 0
  private restartTimer: NodeJS.Timeout | null = null
  private stableTimer: NodeJS.Timeout | null = null
  private statusCbs: Array<(s: EngineStatus) => void> = []
  private eventCbs: Array<(e: EngineEvent) => void> = []
  private downCbs: Array<() => void> = []
  private readyCbs: Array<() => void> = []
  protocolErrors = 0
  state: EngineState = 'starting'
  protocol: string | null = null
  engineName: string | null = null
  devMode = false
  restarts = 0

  constructor(private readonly o: EngineOptions) {}

  status(): EngineStatus {
    return { state: this.state, protocol: this.protocol, engine: this.engineName, dev: this.devMode, restarts: this.restarts }
  }
  onStatus(cb: (s: EngineStatus) => void): void {
    this.statusCbs.push(cb)
  }
  onEvent(cb: (e: EngineEvent) => void): void {
    this.eventCbs.push(cb)
  }
  /** Fired each time the engine process dies by itself (not on stop()). */
  onCrash(cb: () => void): void {
    this.downCbs.push(cb)
  }
  /** Fired every time hello succeeds (first start and every restart). */
  onReady(cb: () => void): void {
    this.readyCbs.push(cb)
  }

  private setState(s: EngineState): void {
    this.state = s
    const st = this.status()
    for (const cb of this.statusCbs) cb(st)
  }
  private log(m: string): void {
    this.o.onLog?.(m)
  }

  start(): void {
    this.stopping = false
    this.launch()
  }

  private launch(): void {
    const spawnFn = this.o.spawnFn ?? (nodeSpawn as unknown as SpawnFn)
    this.buf = Buffer.alloc(0)
    this.skipping = false
    let child: ChildProcessWithoutNullStreams
    try {
      child = spawnFn(this.o.command, this.o.args, {
        cwd: this.o.cwd,
        env: this.o.env,
        shell: false,
        windowsHide: true,
        stdio: ['pipe', 'pipe', 'pipe']
      })
    } catch (e) {
      this.log(`spawn-failed ${(e as Error).message}`)
      this.onExit(null, null, null)
      return
    }
    this.child = child
    child.stdout.on('data', (d: Buffer) => this.onData(child, d))
    child.stderr.on('data', (d: Buffer) => this.log(d.toString('utf8').replace(/\r?\n$/, '')))
    child.stdin.on('error', () => undefined) // EPIPE after a crash: handled by the exit event
    child.on('error', (e) => {
      this.log(`child-error ${e.message}`)
      if (!child.pid) this.onExit(child, null, null) // never started (ENOENT...): no 'exit' event will come
    })
    child.on('exit', (code, signal) => this.onExit(child, code, signal))
    // hello proves the protocol version before anything else is sent
    this.request('hello', {}, 15_000)
      .then((r) => {
        if (this.child !== child) return
        const h = r as { protocol: string; engine: string; dev: boolean }
        this.protocol = h.protocol
        this.engineName = h.engine
        this.devMode = h.dev
        if (this.stableTimer) clearTimeout(this.stableTimer)
        this.stableTimer = setTimeout(() => {
          this.stableTimer = null
          if (this.child === child) this.failures = 0
        }, this.o.stableMs ?? 60_000)
        this.stableTimer.unref()
        this.setState('ready')
        for (const cb of this.readyCbs) cb()
      })
      .catch((e: Error) => {
        this.log(`hello-failed ${e.message}`)
        if (this.child === child) this.kill(child)
      })
  }

  private onData(child: ChildProcessWithoutNullStreams, chunk: Buffer): void {
    if (this.child !== child) return
    let data = chunk
    while (data.length > 0) {
      const nl = data.indexOf(0x0a)
      if (nl === -1) {
        if (!this.skipping) {
          this.buf = Buffer.concat([this.buf, data])
          if (this.buf.length > MAX_LINE) {
            this.protocolErrors++
            this.log('line-too-large: dropped')
            this.buf = Buffer.alloc(0)
            this.skipping = true
          }
        }
        return
      }
      const part = data.subarray(0, nl)
      data = data.subarray(nl + 1)
      if (this.skipping) {
        this.skipping = false
        continue
      }
      const line = Buffer.concat([this.buf, part])
      this.buf = Buffer.alloc(0)
      if (line.length > MAX_LINE) {
        this.protocolErrors++
        this.log('line-too-large: dropped')
        continue
      }
      this.handleLine(line.toString('utf8'))
    }
  }

  private handleLine(line: string): void {
    if (line.trim() === '') return
    let msg: unknown
    try {
      msg = JSON.parse(line)
    } catch {
      this.protocolErrors++
      this.log('bad-json-from-engine')
      return
    }
    if (typeof msg !== 'object' || msg === null || Array.isArray(msg)) {
      this.protocolErrors++
      return
    }
    const m = msg as Record<string, unknown>
    let p: Pending | undefined
    try {
      if ('event' in m) {
        const name = eventName(m['event'])
        const data = ENGINE_EVENT[name](m) as Record<string, unknown>
        for (const cb of this.eventCbs) cb({ name, data })
        return
      }
      const id = m['id']
      if (typeof id !== 'number' || !Number.isSafeInteger(id)) {
        // an error with id null (e.g. line too large / bad json we sent): log only
        if (m['id'] === null && typeof m['error'] === 'object') this.log(`engine-error-null-id ${JSON.stringify(m['error']).slice(0, 200)}`)
        else this.protocolErrors++
        return
      }
      p = this.pending.get(id)
      if (!p) {
        this.protocolErrors++
        this.log(`unknown-response-id ${id}`)
        return
      }
      this.pending.delete(id)
      clearTimeout(p.timer)
      if ('error' in m) {
        const e = obj({ code: str({ max: 40 }), message: str({ max: 500 }) }, { strict: false })(m['error'])
        p.reject(new EngineError(e.code, e.message))
      } else if ('result' in m) {
        const v = (ENGINE_RESULT as Record<string, V<unknown>>)[p.method]
        p.resolve(v ? v(m['result']) : m['result'])
      } else {
        throw new ValidationError('respuesta sin result ni error')
      }
    } catch (e) {
      this.protocolErrors++
      this.log(`invalid-engine-message ${(e as Error).message}`)
      if (p) {
        clearTimeout(p.timer)
        p.reject(new EngineError('E_PROTOCOL', 'respuesta del motor no valida'))
      }
    }
  }

  request(method: string, params: Record<string, unknown> = {}, timeoutMs = this.o.requestTimeoutMs ?? 120_000): Promise<unknown> {
    const child = this.child
    if (!child || child.stdin.destroyed) return Promise.reject(new EngineError('E_ENGINE_DOWN', 'el motor no esta disponible'))
    const id = this.nextId++
    const line = JSON.stringify({ id, method, params }) + '\n'
    if (Buffer.byteLength(line) > MAX_LINE) return Promise.reject(new EngineError('E_TOO_LARGE', 'peticion demasiado grande'))
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id)
        reject(new EngineError('E_TIMEOUT', 'el motor no respondio a tiempo'))
      }, timeoutMs)
      this.pending.set(id, { method, resolve, reject, timer })
      child.stdin.write(line, (err) => {
        if (err && this.pending.delete(id)) {
          clearTimeout(timer)
          reject(new EngineError('E_ENGINE_DOWN', 'no se pudo escribir al motor'))
        }
      })
    })
  }

  private failPending(code: string, message: string): void {
    for (const [id, p] of this.pending) {
      clearTimeout(p.timer)
      p.reject(new EngineError(code, message))
      this.pending.delete(id)
    }
  }

  private onExit(child: ChildProcessWithoutNullStreams | null, code: number | null, signal: string | null): void {
    if (child && this.child !== child) return
    this.child = null
    if (this.stableTimer) clearTimeout(this.stableTimer)
    this.stableTimer = null
    this.failPending('E_ENGINE_DOWN', 'el motor se detuvo')
    if (this.stopping) {
      this.setState('down')
      return
    }
    this.log(`engine-exited code=${String(code)} signal=${String(signal)}`)
    for (const cb of this.downCbs) cb()
    const delays = this.o.backoffMs ?? [250, 1000, 3000, 8000, 15000]
    if (this.failures >= delays.length) {
      this.setState('down')
      return
    }
    const delay = delays[this.failures] ?? 15000
    this.failures++
    this.restarts++
    this.setState('restarting')
    this.restartTimer = setTimeout(() => {
      this.restartTimer = null
      if (!this.stopping) this.launch()
    }, delay)
  }

  /** Kill the whole tree: on Windows the venv's python.exe is a launcher that starts the real interpreter as ITS child. */
  private kill(child: ChildProcessWithoutNullStreams): void {
    try {
      if (process.platform === 'win32' && child.pid) {
        const taskkill = path.join(process.env['SYSTEMROOT'] ?? 'C:\Windows', 'System32', 'taskkill.exe')
        spawnSync(taskkill, ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, timeout: 5000, stdio: 'ignore', shell: false })
      }
      child.kill()
    } catch {
      /* already gone */
    }
  }

  /** Synchronous last resort for process exit. */
  killNow(): void {
    this.stopping = true
    if (this.child) this.kill(this.child)
  }

  /** Close stdin (the engine cancels its jobs and exits by itself); kill after a grace period. */
  async stop(): Promise<void> {
    this.stopping = true
    if (this.restartTimer) clearTimeout(this.restartTimer)
    this.restartTimer = null
    const child = this.child
    if (!child) {
      this.setState('down')
      return
    }
    await new Promise<void>((resolve) => {
      const t = setTimeout(() => {
        this.kill(child)
        resolve()
      }, this.o.stopGraceMs ?? 4000)
      child.once('exit', () => {
        clearTimeout(t)
        resolve()
      })
      try {
        child.stdin.end()
      } catch {
        this.kill(child)
      }
    })
    this.failPending('E_ENGINE_DOWN', 'la aplicacion se esta cerrando')
    this.setState('down')
  }
}

export { PROTOCOL }
