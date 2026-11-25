// Launch guard of the installed app (security sign-off 2.7, I-4). Pure (no Electron): unit tested.
// A per-machine install must never accept Chromium switches that open a debugging channel or replace the programs Chromium
// launches: any local process could then drive the app (and, through the preload, the engine) without authentication.
// The per-user TEST build accepts them only when BMEDIT_E2E=1 (the installed E2E reads the real window over DevTools).
import { readFileSync } from 'node:fs'
import path from 'node:path'

export type InstallLayout = 'programdata' | 'install'

/** Exact switch names (lower case, without dashes). */
const EXACT = new Set([
  'remote-debugging-port',
  'remote-debugging-pipe',
  'remote-debugging-address',
  'remote-debugging-socket-name',
  'remote-allow-origins',
  'gpu-launcher',
  'browser-subprocess-path',
  'no-sandbox',
  'disable-web-security',
  'disable-gpu-sandbox',
  'js-flags',
  'load-extension',
  'disable-extensions-except'
])
const PREFIXES = ['inspect', 'remote-debugging-']
const SUFFIXES = ['-cmd-prefix']

/** Switch name as Chromium sees it on Windows: prefixes "--", "-" or "/", case-insensitive, value after "=". */
function switchName(arg: string): string | undefined {
  const m = /^(?:--|-|\/)([A-Za-z][A-Za-z0-9-]*)(?:=|$)/.exec(arg)
  return m ? m[1]!.toLowerCase() : undefined
}

function isForbidden(name: string): boolean {
  return EXACT.has(name) || PREFIXES.some((p) => name.startsWith(p)) || SUFFIXES.some((s) => name.endsWith(s))
}

/**
 * The forbidden switches present in `argv` (argv[0] is the exe and is skipped). `hasSwitch` (app.commandLine.hasSwitch) also
 * catches the exact names Chromium may have parsed from somewhere other than argv.
 */
export function forbiddenSwitches(argv: readonly string[], hasSwitch?: (name: string) => boolean): string[] {
  const found = argv.slice(1).filter((a) => {
    const n = switchName(a)
    return n !== undefined && isForbidden(n)
  })
  if (hasSwitch) {
    for (const n of EXACT) {
      if (hasSwitch(n) && !found.some((a) => switchName(a) === n)) found.push(`--${n}`)
    }
  }
  return found
}

/** layout.json of the install (`<resources>\installer\layout.json`); undefined when missing or unknown. */
export function readInstallLayout(resourcesPath: string | undefined): InstallLayout | undefined {
  if (!resourcesPath) return undefined
  try {
    const l = JSON.parse(readFileSync(path.join(resourcesPath, 'installer', 'layout.json'), 'utf8')) as { schema?: unknown; data?: unknown }
    if (l?.schema !== 'bmedit.layout/1') return undefined
    return l.data === 'programdata' || l.data === 'install' ? l.data : undefined
  } catch {
    return undefined
  }
}

export interface LaunchCheck {
  allow: boolean
  refused: string[]
}

/**
 * Development (unpackaged) is not guarded. Packaged: a forbidden switch is allowed only in the per-user TEST build
 * (layout "install") with BMEDIT_E2E=1. A per-machine install, or one whose layout cannot be read, refuses it.
 */
export function checkLaunch(o: {
  packaged: boolean
  layout: InstallLayout | undefined
  e2e: boolean
  argv: readonly string[]
  hasSwitch?: (name: string) => boolean
}): LaunchCheck {
  if (!o.packaged) return { allow: true, refused: [] }
  const refused = forbiddenSwitches(o.argv, o.hasSwitch)
  if (refused.length === 0) return { allow: true, refused }
  if (o.layout === 'install' && o.e2e) return { allow: true, refused: [] }
  return { allow: false, refused }
}

/** Exit code of a refused launch. */
export const EXIT_FORBIDDEN_SWITCH = 2
