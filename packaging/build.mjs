// Windows installer build (task 2.7, ADR-017): electron-builder + NSIS, asar + fuses, packs copied next to the exe.
//   node build.mjs machine   -> dist/machine/BMEdit-Setup-<version>.exe + componentes/   (production: per-machine, UAC once)
//   node build.mjs user      -> dist/user/BMEdit-PRUEBA-usuario-<version>.exe + componentes/ (per-user TEST build, no UAC)
//   add --dir to stop at win-unpacked (no installer).
// Needs `python -I stage.py` first. A machine build refuses a staging tree that did not come from a clean HEAD (Q-9).
import { createHash } from 'node:crypto'
import { copyFileSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { spawnSync, execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { nsisWriteFileMacro, writeElevatedManifest } from './elevado.mjs'

const here = path.dirname(fileURLToPath(import.meta.url))
const repo = path.resolve(here, '..')
const mode = process.argv[2]
if (!['user', 'machine'].includes(mode)) { console.error('usage: node build.mjs user|machine [--dir]'); process.exit(2) }
const dirOnly = process.argv.includes('--dir')
const machine = mode === 'machine'
const fail = (m) => { console.error(`BUILD REFUSED: ${m}`); process.exit(1) }
const sha256 = (f) => createHash('sha256').update(readFileSync(f)).digest('hex')

// 1. Provenance (Q-9): BUILD.json from stage.py, clean tree and current HEAD for a release build.
const build = JSON.parse(readFileSync(path.join(here, 'staging', 'res', 'BUILD.json'), 'utf8'))
const head = execFileSync('git', ['-C', repo, 'rev-parse', 'HEAD'], { encoding: 'utf8' }).trim()
if (machine && !build.clean) fail('staging was made from a dirty tree (--allow-dirty); commit and run stage.py again')
if (machine && build.commit !== head) fail(`staging is from ${build.commit.slice(0, 12)}, HEAD is ${head.slice(0, 12)}; run stage.py again`)
// build.mjs, the NSIS template, afterpack.cjs and pins.json are read from the working tree now: it must still be clean.
const dirty = execFileSync('git', ['-C', repo, 'status', '--porcelain', '--untracked-files=all', '--', 'app', 'motor', 'styles', 'library', 'packaging'], { encoding: 'utf8' }).trim()
if (machine && dirty) fail(`the tree changed after stage.py:
${dirty}`)

// 2. The build kit electron-builder downloads (once) must match the pinned SHA-256 (electron-builder checks them too).
// I-8 (sign-off 2.7): environment variables can swap the kit for an unverified folder, and electron-builder runs makensis, the
// stubs and the plugins from the EXTRACTED folders, which it re-checks only by file count. A release build refuses those
// variables, and deletes the extracted folders so electron-builder extracts them again from the archives it re-verifies.
const KIT_ENV = /^(ELECTRON_BUILDER_(NSIS_DIR|NSIS_RESOURCES_DIR|RCEDIT_PATH|WINDOWS_KITS_PATH|OSSL_SIGNCODE_PATH|CACHE|BINARIES_MIRROR|BINARIES_ALLOW_HTTP)|SIGNTOOL_PATH|(NPM_CONFIG|npm_package_config)_ELECTRON_BUILDER_BINARIES_MIRROR|ELECTRON_MIRROR|ELECTRON_CUSTOM_DIR)$/i
const kitEnv = Object.keys(process.env).filter((k) => KIT_ENV.test(k))
if (machine && kitEnv.length) fail(`these variables change the build kit; unset them: ${kitEnv.join(', ')}`)
const childEnv = Object.fromEntries(Object.entries(process.env).filter(([k]) => !KIT_ENV.test(k)))
const pins = JSON.parse(readFileSync(path.join(here, 'pins.json'), 'utf8'))
const cache = path.join(process.env.LOCALAPPDATA, 'electron-builder', 'Cache')
const kitArchives = Object.entries(pins.build_tools).filter(([k]) => !k.startsWith('_'))
const checkKit = () => {
  for (const [rel, want] of kitArchives) {
    const f = path.join(cache, ...rel.split('/'))
    if (existsSync(f) && sha256(f) !== want) fail(`${rel} in the electron-builder cache does not match pins.json`)
  }
}
const dropExtractedKit = () => {
  for (const [rel] of kitArchives) {
    const dir = path.join(cache, ...rel.split('/').slice(0, -1))
    const stem = rel.split('/').at(-1).replace(/\.(tar\.gz|tgz|tar\.xz|txz|tar\.7z|zip|7z)$/, '')
    if (!existsSync(dir)) continue
    for (const f of readdirSync(dir)) {
      if (f.startsWith(`${stem}-`) && !f.endsWith('.lock')) rmSync(path.join(dir, f), { recursive: true, force: true })
    }
  }
}
checkKit()
if (machine) dropExtractedKit()

// 3. Layout (where models and the library live) and the NSIS hooks for this mode.
const group = machine ? 'BMEdit (sin internet)' : 'BMEdit-TEST (sin internet)'
writeFileSync(path.join(here, 'staging', 'res', 'installer', 'layout.json'),
  JSON.stringify({ schema: 'bmedit.layout/1', data: machine ? 'programdata' : 'install' }))
// I-3: manifest of everything the installer runs elevated (resources/installer + resources/python), its SHA-256 compiled into
// the NSIS script, and the verifier written by the installer itself from strings inside the exe.
const manifest = writeElevatedManifest(path.join(here, 'staging', 'res'))
const manifestSha = sha256(manifest)
const defines = [machine ? '!define BMEDIT_MACHINE' : '', `!define BMEDIT_MANIFEST_SHA256 "${manifestSha}"`].filter(Boolean).join('\n')
const nsh = readFileSync(path.join(here, 'installer', 'installer.nsh.tmpl'), 'utf8')
  .replaceAll('@DEFINES@', defines)
  .replaceAll('@GROUP@', group)
  .replaceAll('@LOCKACL@', machine ? '--lock-acl' : '')
  + '\n' + nsisWriteFileMacro('bmeditWriteVerifier', '$INSTDIR\\resources\\installer\\verificar-elevado.ps1',
    readFileSync(path.join(here, 'installer', 'verificar-elevado.ps1'), 'utf8'))
writeFileSync(path.join(here, 'staging', `installer-${mode}.nsh`), nsh)
console.log(`elevated manifest: ${readFileSync(manifest, 'ascii').trim().split('\n').length} files, sha256 ${manifestSha}`)

const electronVersion = JSON.parse(readFileSync(path.join(repo, 'app', 'node_modules', 'electron', 'package.json'), 'utf8')).version
const version = build.app_version
const config = {
  appId: machine ? 'com.barketing.bmedit' : 'com.barketing.bmedit.prueba',
  productName: machine ? 'BMEdit' : 'BMEdit-PRUEBA',
  executableName: 'BMEdit',
  copyright: 'Barketing Media (uso interno)',
  directories: { app: 'staging/app', output: `dist/${mode}`, buildResources: 'installer' },
  electronVersion,
  electronDist: path.resolve(repo, 'app', 'node_modules', 'electron', 'dist'), // the checksum-verified runtime already on disk
  // I-3: NSIS 3.12 (electron-builder's pinned bundle, checksum in app-builder-lib/out/toolsets/windows.js) instead of 3.0.4.1
  // (CVE-2023-37378 in the uninstaller's temp folder handling, fixed in 3.09).
  toolsets: { nsis: '1.2.1' },
  asar: true,
  npmRebuild: false,
  nodeGypRebuild: false,
  buildDependenciesFromSource: false,
  compression: 'normal',
  publish: null,
  afterPack: path.join(here, 'afterpack.cjs'),
  extraResources: ['python', 'motor', 'styles', 'library', 'bin', 'installer', 'BUILD.json'].map((d) => ({ from: `staging/res/${d}`, to: d })),
  // Fuses (security sign-off 2.0 F-9c / 2.1): OnlyLoadAppFromAsar + embedded asar integrity belong to the packaged build.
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
    signAndEditExecutable: false, // no certificate yet (SmartScreen warns); also avoids downloading winCodeSign
    artifactName: machine ? 'BMEdit-Setup-${version}.${ext}' : 'BMEdit-PRUEBA-usuario-${version}.${ext}'
  },
  nsis: {
    oneClick: false,
    perMachine: machine,
    allowElevation: true,
    allowToChangeInstallationDirectory: !machine, // Q-2: per-machine folder is fixed (also forced in customInit)
    createDesktopShortcut: true,
    createStartMenuShortcut: true,
    shortcutName: machine ? 'BMEdit Editor Offline' : 'BMEdit PRUEBA',
    uninstallDisplayName: machine ? 'BMEdit Editor Offline' : 'BMEdit PRUEBA (por usuario)',
    deleteAppDataOnUninstall: false,
    include: path.join(here, 'staging', `installer-${mode}.nsh`),
    differentialPackage: false
  }
}
mkdirSync(path.join(here, 'dist'), { recursive: true })
writeFileSync(path.join(here, 'staging', `electron-builder.${mode}.json`), JSON.stringify(config, null, 2))
rmSync(path.join(here, 'dist', mode), { recursive: true, force: true })
const bin = path.join(here, 'node_modules', 'electron-builder', 'cli.js')
const t0 = Date.now()
const r = spawnSync(process.execPath, [bin, '--win', '--x64', '--publish', 'never', '--config', path.join(here, 'staging', `electron-builder.${mode}.json`)],
  { cwd: here, stdio: 'inherit', env: { ...childEnv, CSC_IDENTITY_AUTO_DISCOVERY: 'false' } })
if (r.status !== 0) process.exit(r.status ?? 1)
checkKit() // in case electron-builder downloaded the kit during this build
console.log(`electron-builder done in ${Math.round((Date.now() - t0) / 1000)} s`)
if (dirOnly) process.exit(0)

// 4. Componentes next to the installer (hard links: same bytes, no extra disk). The installer trusts only its embedded index.
const out = path.join(here, 'dist', mode)
const comp = path.join(out, 'componentes')
mkdirSync(comp, { recursive: true })
for (const f of readdirSync(path.join(here, 'staging', 'componentes'))) {
  const src = path.join(here, 'staging', 'componentes', f)
  try { linkSync(src, path.join(comp, f)) } catch { copyFileSync(src, path.join(comp, f)) }
}
const setup = readdirSync(out).find((f) => f.endsWith('.exe'))
const sizes = { installer: statSync(path.join(out, setup)).size, componentes: readdirSync(comp).reduce((a, f) => a + statSync(path.join(comp, f)).size, 0) }
const lines = [`${sha256(path.join(out, setup))}  ${setup}`, ...readdirSync(comp).filter((f) => f.endsWith('.bmpkg')).map((f) => `${JSON.parse(readFileSync(path.join(comp, 'packs.json'), 'utf8')).packs.find((p) => p.file === f).sha256}  componentes/${f}`)]
writeFileSync(path.join(out, 'SHA256SUMS.txt'), lines.join('\n') + '\n')
console.log(JSON.stringify({ setup, commit: build.commit, clean: build.clean, mb: { installer: Math.round(sizes.installer / 2 ** 20), componentes: Math.round(sizes.componentes / 2 ** 20) } }, null, 1))
