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

/** Pinned whisper.cpp folder and DeepFilterNet binary names inside `<resources>\bin` (same names as packaging/stage.py). */
export const PACKAGED_WHISPER_DIR = 'whisper-vulkan'
export const PACKAGED_DEEPFILTER = 'deep-filter-0.5.6-x86_64-pc-windows-msvc.exe'

/**
 * Absolute, pinned locations, never PATH, never relative.
 * - Development (not packaged): venv python of %LOCALAPPDATA%\bmedit, the repo's motor\bmedit_cli.py, %LOCALAPPDATA%\bmedit\bin\ffmpeg.exe.
 * - Installed (packaged, ADR-017 / docs/investigacion/R8-empaquetado.md): everything comes from the install tree, read-only:
 *   <resources>\python\python.exe (embedded Python), <resources>\motor\bmedit_cli.py, <resources>\bin\ffmpeg.exe, whisper.cpp and
 *   DeepFilterNet in <resources>\bin, models and the shared library in <install>\packs (one level above resources).
 */
export function buildEngineSpec(o: {
  localAppData: string | undefined
  appPath: string
  packaged: boolean
  env: NodeJS.ProcessEnv
  resourcesPath?: string | undefined
}): EngineSpec {
  const extra: Record<string, string> = {}
  let python: string, ffmpeg: string, entry: string
  if (o.packaged) {
    const res = o.resourcesPath
    if (!res || !path.isAbsolute(res)) throw new Error('falta la carpeta de recursos de la instalacion')
    python = path.join(res, 'python', 'python.exe')
    ffmpeg = path.join(res, 'bin', 'ffmpeg.exe')
    entry = path.join(res, 'motor', 'bmedit_cli.py')
    const packs = path.resolve(res, '..', 'packs')
    extra['BMEDIT_WHISPER_CPP'] = path.join(res, 'bin', PACKAGED_WHISPER_DIR)
    extra['BMEDIT_DEEPFILTER'] = path.join(res, 'bin', PACKAGED_DEEPFILTER)
    extra['BMEDIT_WHISPER_MODEL'] = path.join(packs, 'models', 'ggml-medium.bin')
    extra['BMEDIT_LIBRARY'] = path.join(packs, 'library')
  } else {
    const lad = o.localAppData
    if (!lad || !path.isAbsolute(lad)) throw new Error('LOCALAPPDATA no esta definido')
    python = path.join(lad, 'bmedit', 'venv', 'Scripts', 'python.exe')
    ffmpeg = path.join(lad, 'bmedit', 'bin', 'ffmpeg.exe')
    entry = path.resolve(o.appPath, '..', 'motor', 'bmedit_cli.py')
  }
  for (const [what, p] of [['python del motor', python], ['bmedit_cli.py', entry], ['ffmpeg', ffmpeg]] as const) {
    if (!path.isAbsolute(p) || !existsSync(p)) throw new Error(`falta ${what}: ${p}`)
  }
  const dev = !o.packaged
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
