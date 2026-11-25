import { mkdtempSync, mkdirSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { checkLaunch, forbiddenSwitches, readInstallLayout } from '../../src/main/launch-guard'

const exe = 'C:\\Program Files\\BMEdit\\BMEdit.exe'

describe('forbiddenSwitches (security sign-off 2.7, I-4)', () => {
  it('finds every debugging and launch-control switch of the list', () => {
    const bad = [
      '--remote-debugging-port=0',
      '--remote-debugging-pipe',
      '--remote-debugging-address=0.0.0.0',
      '--renderer-cmd-prefix=cmd /c x',
      '--utility-cmd-prefix=x',
      '--gpu-launcher=x',
      '--browser-subprocess-path=x',
      '--no-sandbox',
      '--disable-web-security',
      '--inspect',
      '--inspect-brk=9229',
      '--inspect-port=9229',
      '--js-flags=--allow-natives-syntax',
      '--load-extension=C:\\x'
    ]
    for (const s of bad) expect(forbiddenSwitches([exe, s]), s).toEqual([s])
  })

  it('normalises the forms Chromium accepts on Windows: one dash, slash, upper case', () => {
    expect(forbiddenSwitches([exe, '-remote-debugging-port=9222'])).toHaveLength(1)
    expect(forbiddenSwitches([exe, '/remote-debugging-port=9222'])).toHaveLength(1)
    expect(forbiddenSwitches([exe, '--Remote-Debugging-Port=9222'])).toHaveLength(1)
    expect(forbiddenSwitches([exe, '--NO-SANDBOX'])).toHaveLength(1)
  })

  it('ignores the exe itself, harmless switches and plain arguments', () => {
    expect(forbiddenSwitches([exe])).toEqual([])
    expect(forbiddenSwitches([exe, '--user-data-dir=C:\\w\\userdata', '--lang=es'])).toEqual([])
    expect(forbiddenSwitches([exe, 'C:\\videos\\clip.mp4'])).toEqual([])
  })

  it('also reports switches Chromium parsed from elsewhere (hasSwitch)', () => {
    const has = (n: string): boolean => n === 'remote-debugging-port'
    expect(forbiddenSwitches([exe], has)).toEqual(['--remote-debugging-port'])
  })
})

describe('checkLaunch', () => {
  const debug = [exe, '--remote-debugging-port=0']

  it('lets an unpackaged (development) app through: Playwright drives it that way', () => {
    expect(checkLaunch({ packaged: false, layout: undefined, e2e: false, argv: debug }).allow).toBe(true)
  })

  it('per-machine install: always blocked, even with BMEDIT_E2E=1', () => {
    expect(checkLaunch({ packaged: true, layout: 'programdata', e2e: false, argv: debug }).allow).toBe(false)
    expect(checkLaunch({ packaged: true, layout: 'programdata', e2e: true, argv: debug }).allow).toBe(false)
  })

  it('per-user TEST build: only with BMEDIT_E2E=1', () => {
    expect(checkLaunch({ packaged: true, layout: 'install', e2e: false, argv: debug }).allow).toBe(false)
    expect(checkLaunch({ packaged: true, layout: 'install', e2e: true, argv: debug }).allow).toBe(true)
  })

  it('unknown or missing layout counts as per-machine (fails closed)', () => {
    expect(checkLaunch({ packaged: true, layout: undefined, e2e: true, argv: debug }).allow).toBe(false)
  })

  it('a clean launch is allowed in every build', () => {
    for (const layout of ['programdata', 'install', undefined] as const) {
      expect(checkLaunch({ packaged: true, layout, e2e: false, argv: [exe, '--user-data-dir=C:\\x'] }).allow).toBe(true)
    }
  })

  it('names the refused switches', () => {
    const r = checkLaunch({ packaged: true, layout: 'programdata', e2e: false, argv: [exe, '--no-sandbox', '--js-flags=x'] })
    expect(r.refused).toEqual(['--no-sandbox', '--js-flags=x'])
  })
})

describe('readInstallLayout', () => {
  const res = (layout: string | null): string => {
    const d = mkdtempSync(path.join(os.tmpdir(), 'bmedit-layout-'))
    mkdirSync(path.join(d, 'installer'))
    if (layout !== null) writeFileSync(path.join(d, 'installer', 'layout.json'), layout)
    return d
  }
  it('reads the two known layouts', () => {
    expect(readInstallLayout(res('{"schema":"bmedit.layout/1","data":"programdata"}'))).toBe('programdata')
    expect(readInstallLayout(res('{"schema":"bmedit.layout/1","data":"install"}'))).toBe('install')
  })
  it('anything else is undefined', () => {
    expect(readInstallLayout(res(null))).toBeUndefined()
    expect(readInstallLayout(res('{"schema":"x","data":"install"}'))).toBeUndefined()
    expect(readInstallLayout(res('not json'))).toBeUndefined()
    expect(readInstallLayout(undefined)).toBeUndefined()
  })
})
