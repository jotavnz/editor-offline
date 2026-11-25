// Fake `bmedit serve` for unit tests: speaks the protocol and misbehaves on demand (by method name).
import { createInterface } from 'node:readline'

if (process.argv.includes('--die-on-start')) process.exit(7)

const send = (o) => process.stdout.write(JSON.stringify(o) + '\n')
const HELLO = { protocol: 'bmedit.ipc/1', engine: 'fake 0', methods: ['hello'], dev: true, max_line: 1000000 }

const rl = createInterface({ input: process.stdin })
rl.on('line', (line) => {
  const msg = JSON.parse(line)
  const { id, method, params } = msg
  switch (method) {
    case 'hello':
      send({ id, result: HELLO })
      if (process.argv.includes('--die-after-hello')) setTimeout(() => process.exit(9), 10) // S-2: answers hello, then dies
      return
    case 'settings.get':
      return send({ id, result: { settings: { performance_mode: 'auto', parallel_videos: 1 }, modes: [{ id: 'auto', label: 'Automatico' }], extra: 'ignored' } })
    case 'workspace.list':
      return send({ id, result: { workspaces: [{ workspace_id: 'Bad Id!', kind: 'agency', label: 'x' }] } }) // invalid on purpose
    case 'system.info':
      return // never answers (timeout test)
    case 'styles.list':
      return send({ id, error: { code: 'E_NO_WORKSPACE', message: 'abra un espacio' } })
    case 'job.cancel':
      send({ event: 'progress', job: 'j1', step: 'import', label: 'Importando', pct: 2, elapsed_s: 0.1 })
      send({ event: 'nope', job: 'j1' }) // unknown event
      send({ event: 'progress', job: 'j1', step: 'import', label: 'x', pct: 500, elapsed_s: 0 }) // invalid pct
      send({ id: 99999, result: {} }) // unknown id
      process.stdout.write('this is not json\n')
      process.stdout.write('[1,2,3]\n')
      process.stdout.write('x'.repeat(1_200_000) + '\n') // oversized line
      send({ event: 'job.cancelled', job: 'j1' })
      return send({ id, result: { job_id: params.job_id, state: 'cancelling' } })
    case 'project.list':
      return process.exit(3) // crash while a request is pending
    default:
      return send({ id, error: { code: 'E_UNKNOWN_METHOD', message: 'metodo desconocido' } })
  }
})
rl.on('close', () => process.exit(0))
