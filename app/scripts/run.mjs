// Launcher: sets the "no telemetry / no network" environment, then runs a local bin.
// Usage: node scripts/run.mjs <electron-vite|playwright> [args...]
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const bins = {
  'electron-vite': 'node_modules/electron-vite/bin/electron-vite.js',
  playwright: 'node_modules/@playwright/test/cli.js'
}
const [tool, ...args] = process.argv.slice(2)
if (!bins[tool]) {
  console.error(`Unknown tool: ${tool}`)
  process.exit(2)
}
const env = {
  ...process.env,
  DO_NOT_TRACK: '1',
  ELECTRON_SKIP_BINARY_DOWNLOAD: '1',
  NPM_CONFIG_UPDATE_NOTIFIER: 'false',
  PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD: '1'
}
// A run-as-node flag inherited from the shell would break Electron launches.
delete env.ELECTRON_RUN_AS_NODE
const child = spawn(process.execPath, [path.join(root, bins[tool]), ...args], {
  cwd: root,
  env,
  stdio: 'inherit',
  shell: false
})
child.on('exit', (code) => process.exit(code ?? 1))
