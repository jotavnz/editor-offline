// Where the engine lives and how it is started. Pure (no Electron): unit tested.
import { existsSync } from 'node:fs'
import path from 'node:path'
import { minimalEnv } from './engine'

export interface EngineSpec {
  command: string
  args: string[]
  env: Record<string, string>
  cwd: string
  dev: boolean
}

/** Absolute, pinned locations: venv python (-I), the repo's bmedit_cli.py and the dedicated ffmpeg. Never PATH, never relative. */
export function buildEngineSpec(o: { localAppData: string | undefined; appPath: string; packaged: boolean; env: NodeJS.ProcessEnv }): EngineSpec {
  const lad = o.localAppData
  if (!lad || !path.isAbsolute(lad)) throw new Error('LOCALAPPDATA no esta definido')
  const python = path.join(lad, 'bmedit', 'venv', 'Scripts', 'python.exe')
  const ffmpeg = path.join(lad, 'bmedit', 'bin', 'ffmpeg.exe')
  const entry = path.resolve(o.appPath, '..', 'motor', 'bmedit_cli.py')
  for (const [what, p] of [['python del motor', python], ['bmedit_cli.py', entry], ['ffmpeg', ffmpeg]] as const) {
    if (!path.isAbsolute(p) || !existsSync(p)) throw new Error(`falta ${what}: ${p}`)
  }
  const dev = !o.packaged
  const extra: Record<string, string> = {}
  const fake = o.env['BMEDIT_IPC_FAKE_ASR']
  if (dev && (fake === '1' || fake === 'proposals')) extra['BMEDIT_IPC_FAKE_ASR'] = fake // E2E only: deterministic transcription backend ('proposals' adds one doubtful cut)
  return {
    command: python,
    args: ['-I', entry, '--ffmpeg', ffmpeg, 'serve', ...(dev ? ['--dev'] : [])],
    env: minimalEnv(o.env, extra),
    cwd: path.dirname(entry),
    dev
  }
}
