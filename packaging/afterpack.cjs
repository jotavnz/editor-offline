// electron-builder afterPack hook (task 2.7): the packaged app must never fall back to Electron's demo app.
// `electronDist` points at the plain runtime, which ships resources/default_app.asar; remove it from the packed tree.
const { rmSync, existsSync } = require('node:fs')
const path = require('node:path')

exports.default = async function afterPack(context) {
  const f = path.join(context.appOutDir, 'resources', 'default_app.asar')
  if (existsSync(f)) {
    rmSync(f)
    console.log('  • afterPack: removed resources/default_app.asar')
  }
}
