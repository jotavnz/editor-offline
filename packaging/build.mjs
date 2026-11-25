// Build the unsigned NSIS installer from packaging/staging (run `python -I stage.py` first).
// Usage: node build.mjs user|machine [--dir]     user = per-user, no UAC (test), machine = per-machine, UAC (production design)
import { readFileSync, writeFileSync, mkdirSync, rmSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const mode = process.argv[2]
if (!['user', 'machine'].includes(mode)) { console.error('usage: node build.mjs user|machine [--dir]'); process.exit(2) }
const dirOnly = process.argv.includes('--dir')
// Test builds use a different rule prefix so they never touch the real "BMEdit ..." rules.
const fwPrefix = mode === 'machine' ? 'BMEdit' : 'BMEdit-TEST'

const nsh = readFileSync(path.join(here, 'installer', 'installer.nsh.tmpl'), 'utf8').replaceAll('@FW_PREFIX@', fwPrefix)
mkdirSync(path.join(here, 'staging'), { recursive: true })
writeFileSync(path.join(here, 'staging', `installer-${mode}.nsh`), nsh)

const config = {
  appId: mode === 'machine' ? 'com.barketing.bmedit' : 'com.barketing.bmedit.test',
  productName: mode === 'machine' ? 'BMEdit Editor Offline' : 'BMEdit Editor Offline (prueba)',
  copyright: 'Barketing Media (uso interno)',
  directories: { app: 'staging/app', output: `dist/${mode}`, buildResources: 'installer' },
  electronVersion: '45.2.3',
  electronDist: path.resolve(here, '..', 'app', 'node_modules', 'electron', 'dist'), // the checksum-verified runtime already on disk: nothing downloaded
  asar: true,
  npmRebuild: false,
  nodeGypRebuild: false,
  buildDependenciesFromSource: false,
  compression: 'normal',
  publish: null,
  extraResources: [
    { from: 'staging/res/python', to: 'python' },
    { from: 'staging/res/motor', to: 'motor' },
    { from: 'staging/res/styles', to: 'styles' },
    { from: 'staging/res/bin', to: 'bin' },
    { from: 'staging/res/installer', to: 'installer' }
  ],
  // Fuses (security sign-off 2.0 F-9c: OnlyLoadAppFromAsar + asar integrity belong to packaging).
  electronFuses: {
    runAsNode: false,
    enableCookieEncryption: true,
    enableNodeOptionsEnvironmentVariable: false,
    enableNodeCliInspectArguments: false,
    enableEmbeddedAsarIntegrityValidation: true,
    onlyLoadAppFromAsar: true,
    grantFileProtocolExtraPrivileges: false
  },
  win: {
    target: dirOnly ? [{ target: 'dir', arch: ['x64'] }] : [{ target: 'nsis', arch: ['x64'] }],
    signAndEditExecutable: false, // no certificate yet; also avoids downloading winCodeSign (its archive needs symlink rights to unpack)
    artifactName: `bmedit-setup-${mode}-\${version}.\${ext}`
  },
  nsis: {
    oneClick: false,
    perMachine: mode === 'machine',
    allowElevation: true,
    allowToChangeInstallationDirectory: true,
    createDesktopShortcut: true,
    createStartMenuShortcut: true,
    deleteAppDataOnUninstall: false,
    include: path.join(here, 'staging', `installer-${mode}.nsh`),
    differentialPackage: false
  }
}
mkdirSync(path.join(here, 'dist'), { recursive: true })
writeFileSync(path.join(here, 'staging', `electron-builder.${mode}.json`), JSON.stringify(config, null, 2))
rmSync(path.join(here, 'dist', mode), { recursive: true, force: true })
const bin = path.join(here, 'node_modules', 'electron-builder', 'cli.js')
const r = spawnSync(process.execPath, [bin, '--win', '--x64', '--publish', 'never', '--config', path.join(here, 'staging', `electron-builder.${mode}.json`)], { cwd: here, stdio: 'inherit', env: { ...process.env, CSC_IDENTITY_AUTO_DISCOVERY: 'false' } })
process.exit(r.status ?? 1)
