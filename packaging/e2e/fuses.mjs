// Prints the fuse wire of a packaged exe and exits 0 only if it is the hardened set (task 2.7, sign-off 2.0 F-9c / 2.1).
//   node fuses.mjs <BMEdit.exe>
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const require = createRequire(path.join(here, '..', '..', 'app', 'package.json'))
const { getCurrentFuseWire, FuseV1Options, FuseState } = require('@electron/fuses')
const wire = await getCurrentFuseWire(process.argv[2])
const want = {
  RunAsNode: false,
  EnableCookieEncryption: true,
  EnableNodeOptionsEnvironmentVariable: false,
  EnableNodeCliInspectArguments: false,
  EnableEmbeddedAsarIntegrityValidation: true,
  OnlyLoadAppFromAsar: true,
  GrantFileProtocolExtraPrivileges: false
}
const got = {}
let ok = true
for (const [name, on] of Object.entries(want)) {
  const state = wire[FuseV1Options[name]]
  got[name] = state === FuseState.ENABLE ? 'on' : state === FuseState.DISABLE ? 'off' : String(state)
  if (got[name] !== (on ? 'on' : 'off')) ok = false
}
console.log(JSON.stringify(got))
process.exit(ok ? 0 : 1)
