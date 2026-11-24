// Copies the installed Electron runtime to .hardened-electron/ and flips the security fuses on the COPY,
// so node_modules stays byte-identical to the official release (checksum-verified).
// Usage: node scripts/harden-electron.mjs [--packaged]
//   (default)   fuses that work with an unpacked app folder (dev/test).
//   --packaged  also OnlyLoadAppFromAsar + asar integrity (Phase 8, when the app is packed into app.asar).
import { cpSync, existsSync, rmSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const src = path.join(root, 'node_modules', 'electron', 'dist')
const dest = path.join(root, '.hardened-electron')
const packaged = process.argv.includes('--packaged')

if (!existsSync(path.join(src, 'electron.exe'))) {
  console.error('Electron runtime not installed. Run: node node_modules/electron/install.js')
  process.exit(1)
}
rmSync(dest, { recursive: true, force: true })
cpSync(src, dest, { recursive: true })

const { flipFuses, FuseVersion, FuseV1Options, getCurrentFuseWire } = await import('@electron/fuses')
const exe = path.join(dest, 'electron.exe')
await flipFuses(exe, {
  version: FuseVersion.V1,
  [FuseV1Options.RunAsNode]: false,
  [FuseV1Options.EnableCookieEncryption]: true,
  [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
  [FuseV1Options.EnableNodeCliInspectArguments]: false,
  [FuseV1Options.GrantFileProtocolExtraPrivileges]: false,
  ...(packaged
    ? {
        [FuseV1Options.OnlyLoadAppFromAsar]: true,
        [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: true
      }
    : {})
})
console.log(JSON.stringify(await getCurrentFuseWire(exe), null, 2))
