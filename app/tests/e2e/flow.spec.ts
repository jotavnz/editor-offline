import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { appDir, launch, makeFixture, setViewport, type Fixture, type Launched } from './helpers'

// Task 2.3 end to end with the REAL engine and a synthetic clip made by ffmpeg:
//   wizard (clip from the native dialog and from a File with a real path) -> Procesando (live stages, cancel) -> Revisión
//   (player, rules, contact sheet, proposals) -> accept/reject a proposal + re-render -> Exportar with the main-process confirmation (S-3).
// Native dialogs cannot be pressed by Playwright: they are stubbed in the main process (the stub records what the app asked).
// Screenshots at 1440x900 go to docs/evidencia-2.3/.
test.describe.configure({ mode: 'serial', timeout: 300_000 })

const evidence = path.resolve(appDir, '..', 'docs', 'evidencia-2.3')
let fx: Fixture
let L: Launched
let page: Page
let root: string
let clip: string
let projectId = ''

const ffmpeg = path.join(process.env['LOCALAPPDATA'] ?? '', 'bmedit', 'bin', 'ffmpeg.exe')
const title = () => page.getByTestId('screen-title')
const shot = (name: string) => page.screenshot({ path: path.join(evidence, name) })
async function phaseShot(phase: '2.4' | '2.5' | '2.6', name: string) {
  const dir = path.resolve(appDir, '..', 'docs', 'evidencia-' + phase)
  mkdirSync(dir, { recursive: true })
  await page.screenshot({ path: path.join(dir, name + '.png') })
}
const videosDir = () => path.join(root, 'clientes', 'cliente-demo', 'videos')
const projectDirs = () => (existsSync(videosDir()) ? readdirSync(videosDir()).map((d) => path.join(videosDir(), d)) : [])
const projectJson = (name: string) => {
  const d = projectDirs().find((x) => x.endsWith(`-${name}`))
  return d ? { dir: d, data: JSON.parse(readFileSync(path.join(d, 'project.json'), 'utf8')) } : null
}
const finals = (dir: string) => (existsSync(path.join(dir, 'final')) ? readdirSync(path.join(dir, 'final')).filter((f) => f.endsWith('.mp4')) : [])

/** The native dialogs live in the main process: stub them there and record what the app asked. */
async function stubDialogs(o: { pick?: string[]; answer?: number }) {
  await L.app.evaluate(({ dialog }, opts) => {
    const g = globalThis as unknown as { __dlg?: unknown[]; __answer?: number; __pick?: string[] }
    g.__pick = opts.pick ?? g.__pick ?? []
    g.__answer = opts.answer ?? g.__answer ?? 1
    g.__dlg ??= []
    dialog.showOpenDialog = (async () => ({ canceled: (g.__pick ?? []).length === 0, filePaths: g.__pick ?? [] })) as never
    dialog.showMessageBox = (async (...a: unknown[]) => {
      g.__dlg!.push(a.length > 1 ? a[1] : a[0])
      return { response: g.__answer ?? 1, checkboxChecked: false }
    }) as never
  }, o)
}
const dialogsAsked = () =>
  L.app.evaluate(() => (globalThis as unknown as { __dlg?: Array<{ message: string; detail: string; buttons: string[] }> }).__dlg ?? [])

async function startVideo(name: string, opts: { cancelRightAway?: boolean } = {}) {
  await stubDialogs({ pick: [clip] })
  await page.getByTestId('nav-new').click()
  await expect(title()).toHaveText('Nuevo video')
  await page.getByTestId('pick-clips').click()
  await expect(page.getByTestId('clip-item')).toHaveCount(1)
  await page.getByTestId('wstep-2').click()
  await page.getByTestId('name-input').fill(name)
  await page.getByTestId('start-auto').click()
  await expect(title()).toContainText('Procesando')
  if (opts.cancelRightAway) return
}

test.beforeAll(async () => {
  mkdirSync(evidence, { recursive: true })
  fx = makeFixture([{ id: 'agencia', kind: 'agency', label: 'Barketing Media', owners: ['cliente-demo'], projects: [] }])
  root = fx.roots['agencia']!
  clip = path.join(fx.base, 'mi clip de prueba.mp4')
  const af = "sine=frequency=300:duration=8:sample_rate=48000,volume='if(lt(mod(t,3),2),1,0)':eval=frame"
  const r = spawnSync(ffmpeg, ['-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=360x640:rate=30:duration=8', '-f', 'lavfi', '-i', af, '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-shortest', clip], { encoding: 'utf8' })
  expect(r.status, r.stderr).toBe(0)
  // a text file renamed to .mp4 and a plain text file: the two refusals of the mockup ("archivo no es video")
  writeFileSync(path.join(fx.base, 'falso.mp4'), 'esto no es un video')
  writeFileSync(path.join(fx.base, 'nota.txt'), 'hola')
  L = await launch(fx, { BMEDIT_IPC_FAKE_ASR: 'proposals' })
  page = L.page
  await setViewport(L.app)
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?', { timeout: 60_000 })
  await page.getByTestId('open-agencia').click()
  await expect(title()).toHaveText('Biblioteca')
})

test.afterAll(async () => {
  await L?.app.close().catch(() => undefined)
  rmSync(fx.base, { recursive: true, force: true })
})

test('wizard: clip refusals in plain language, nothing staged, no folder shown', async () => {
  await page.getByTestId('new-video').click()
  await expect(title()).toHaveText('Nuevo video')
  await expect(page.getByTestId('start-why')).toHaveText('Falta al menos un clip.')
  await expect(page.getByTestId('start-auto')).toHaveAttribute('aria-disabled', 'true')
  await shot('03-nuevo-video-clips.png')
  await stubDialogs({ pick: [path.join(fx.base, 'falso.mp4'), path.join(fx.base, 'nota.txt'), path.join(fx.base, 'no-existe.mp4')] })
  await page.getByTestId('pick-clips').click()
  await expect(page.getByTestId('clip-rejected')).toHaveCount(3)
  await expect(page.getByTestId('clip-item')).toHaveCount(0)
  await expect(page.getByTestId('clip-rejected').first()).toContainText('no es un video que el editor pueda leer')
  const text = await page.getByTestId('screen-new').innerText()
  expect(text).not.toContain(fx.base) // S-5: no folders in the messages
  expect(text).not.toMatch(/[A-Za-z]:[\\/]/)
  await shot('estado-archivo-no-video.png')
})

test('a dropped File (real path read by the preload) is staged by opaque id; the page never gets the path', async () => {
  const r = await page.evaluate(async (file) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.id = 'tmp-file-input'
    document.body.appendChild(input)
    return file
  }, clip)
  expect(r).toBe(clip)
  await page.locator('#tmp-file-input').setInputFiles(clip)
  const out = await page.evaluate(async () => {
    const input = document.getElementById('tmp-file-input') as HTMLInputElement
    const res = await window.bmedit.dropClips(Array.from(input.files ?? []))
    // a File built by the page has no path on disk: it is refused as unreadable, never guessed
    const fake = await window.bmedit.dropClips([new File(['x'], 'inventado.mp4')])
    input.remove()
    return { res, fake }
  })
  expect(out.res.ok).toBe(true)
  const v = (out.res as { ok: true; value: { clips: Array<{ clip_id: string; name: string; duration: number; w: number; h: number }>; rejected: unknown[] } }).value
  expect(v.rejected).toEqual([])
  expect(v.clips).toHaveLength(1)
  expect(v.clips[0]).toMatchObject({ name: 'mi clip de prueba.mp4', w: 360, h: 640 })
  expect(v.clips[0]!.duration).toBeGreaterThan(7.5)
  expect(v.clips[0]!.clip_id).toMatch(/^[a-f0-9]{24}$/)
  expect(JSON.stringify(out.res)).not.toContain(fx.base)
  expect(out.fake).toMatchObject({ ok: true, value: { clips: [], rejected: [{ error: { code: 'E_PATH' } }] } })
  // a made-up clip id cannot start a job
  const bad = await page.evaluate(() => window.bmedit.startAuto({ clip_id: 'aaaaaaaaaaaaaaaaaaaaaaaa', owner: 'cliente-demo', name: 'x', style: 'base-barketing', format: 'hablado' }))
  expect(bad).toMatchObject({ ok: false, error: { code: 'E_NOT_FOUND' } })
  expect(projectDirs()).toEqual([])
})

test('wizard -> processing: stages with live progress, device and time; the clip is copied to raw/ with its SHA-256', async () => {
  await stubDialogs({ pick: [clip] })
  await page.getByTestId('nav-new').click()
  await page.getByTestId('pick-clips').click()
  await expect(page.getByTestId('clip-item')).toHaveCount(1)
  await expect(page.getByTestId('clip-item')).toContainText('mi clip de prueba.mp4')
  await expect(page.getByTestId('clip-item')).toContainText('0:08')
  await expect(page.getByTestId('clip-item')).toContainText('360×640')
  await shot('03-nuevo-video-clips-cargado.png')

  await page.getByTestId('wstep-2').click()
  await page.getByTestId('start-auto').click({ force: true }) // aria-disabled but clickable: it takes you to what is missing
  await expect(page.getByTestId('name-input')).toBeVisible()
  await expect(page.getByTestId('name-error')).toHaveText('Escribe un nombre para el video.')
  await page.getByTestId('name-input').fill('Reseña Prueba 01')
  await expect(page.getByTestId('folder-preview')).toContainText('-resena-prueba-01')
  await shot('03b-nuevo-video-nombre.png')
  await page.getByTestId('wstep-3').click()
  await expect(page.getByTestId('format-hablado')).toHaveAttribute('aria-checked', 'true')
  await expect(page.getByTestId('style-select')).toHaveValue('base-barketing')
  await expect(page.getByTestId('mode-select')).not.toHaveValue('')
  await expect(page.getByTestId('start-why')).toHaveCount(0)
  // 3.6: Automático / Asistido is a real choice now; this flow stays automatic
  await expect(page.getByTestId('mode-auto-radio')).toBeChecked()
  await page.getByTestId('mode-assisted').click()
  await expect(page.getByTestId('mode-assisted-radio')).toBeChecked()
  await page.getByTestId('mode-auto').click()
  await expect(page.getByTestId('mode-auto-radio')).toBeChecked()
  await shot('03c-nuevo-video-estilo.png')
  await page.getByTestId('start-auto').click()

  await expect(title()).toContainText('Procesando resena-prueba-01')
  await expect(page.getByTestId('stage-import')).toBeVisible()
  await expect(page.getByRole('progressbar').first()).toBeVisible()
  await expect(page.getByTestId('elapsed')).toHaveText(/^\d+:\d\d$/)
  await expect(page.getByTestId('device')).not.toHaveText('—')
  await expect(page.getByTestId('cancel-job')).toBeVisible()
  await expect(page.getByTestId('stage-render')).toHaveAttribute('data-status', /run|done/, { timeout: 120_000 })
  await shot('04-procesando.png')
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', 'done', { timeout: 180_000 })
  for (const s of ['import', 'transcribe', 'cuts', 'quality', 'render', 'review', 'report']) await expect(page.getByTestId(`stage-${s}`)).toHaveAttribute('data-status', 'done')
  await shot('04b-procesando-listo.png')

  const p = projectJson('resena-prueba-01')!
  expect(p.data.status).toBe('draft')
  const src = p.data.sources[0]
  expect(src.sha256).toMatch(/^[a-f0-9]{64}$/)
  expect(existsSync(path.join(p.dir, src.path))).toBe(true)
  expect(existsSync(path.join(p.dir, 'thumbnails', 'poster.jpg'))).toBe(true)
  projectId = p.data.id
})

test('review: the engine data rendered natively: player over bmedit-media, rules, contact sheet, proposals, summary', async () => {
  await page.getByTestId('view-review').click()
  await expect(title()).toHaveText('Revisión antes de exportar')
  await expect(page.getByTestId('review-slug')).toHaveText('resena-prueba-01')
  const player = page.getByTestId('draft-player')
  await expect(player).toBeVisible()
  expect(await player.getAttribute('src')).toMatch(/^bmedit-media:\/\/[a-z0-9]{24}$/)
  await expect.poll(() => player.evaluate((v) => (v as HTMLVideoElement).readyState), { timeout: 20_000 }).toBeGreaterThanOrEqual(1)
  const dur = await player.evaluate((v) => (v as HTMLVideoElement).duration)
  expect(dur).toBeGreaterThan(2)
  // contact sheet: real images through bmedit-media://
  await expect(page.getByTestId('contact-frame').first()).toBeVisible()
  await expect.poll(() => page.locator('[data-testid=contact-frame] img').evaluateAll((els) => els.every((e) => (e as HTMLImageElement).complete && (e as HTMLImageElement).naturalWidth > 0))).toBe(true)
  await page.getByTestId('contact-frame').nth(1).click()
  await expect.poll(() => player.evaluate((v) => (v as HTMLVideoElement).currentTime)).toBeGreaterThan(2)
  // rules traffic light: icon + text, and a verdict
  expect(await page.getByTestId('rule').count()).toBeGreaterThanOrEqual(5)
  await expect(page.getByTestId('rule').first()).toContainText(/Cumple|Atención|Error/)
  await expect(page.getByTestId('verdict')).toContainText('Listo para exportar')
  await expect(page.getByTestId('summary')).toContainText('cortes')
  await expect(page.getByTestId('proposal')).toHaveCount(1)
  await expect(page.getByTestId('proposal-state')).toHaveText('Por decidir')
  expect(await page.getByTestId('decision').count()).toBeGreaterThan(0)
  await page.evaluate(() => document.querySelector('main')!.scrollTo(0, 0))
  await shot('08-revision.png')
  await page.getByTestId('screen-review').getByText('Ver cada decisión').click()
  await page.evaluate(() => document.querySelector('main')!.scrollTo(0, document.querySelector('main')!.scrollHeight))
  await shot('08c-revision-decisiones.png')
  await page.evaluate(() => document.querySelector('main')!.scrollTo(0, 0))
  // the page is not an HTML report: no iframe, and no inline style attributes anywhere
  await expect(page.locator('iframe')).toHaveCount(0)
  expect(await page.locator('[style]').count()).toBe(0)
})

test('review toggles the source proxy, compares the draft and previews a real hook choice', async () => {
  await page.getByTestId('preview-toggle').click()
  const proxy = page.getByTestId('preview-video')
  await expect.poll(() => proxy.evaluate(v => (v as HTMLVideoElement).readyState)).toBeGreaterThanOrEqual(2)
  await page.getByTestId('curtain-toggle').check()
  await expect(page.getByTestId('curtain-after')).toBeVisible()
  await page.getByTestId('preview-timeline').focus()
  await page.keyboard.press('ArrowRight')
  await expect.poll(() => proxy.evaluate(v => (v as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(0.9)
  expect(await page.locator('[style]').count()).toBe(0)
  await page.getByTestId('preview-toggle').scrollIntoViewIfNeeded()
  await phaseShot('2.4', 'revision-cortina')
  await page.getByTestId('preview-toggle').click()
  const hooks = page.getByTestId('hook-choice')
  expect(await hooks.count()).toBeGreaterThanOrEqual(2)
  await hooks.last().click()
  await expect(page.getByTestId('rerender')).toBeVisible()
})

test('accept a proposal: the draft is re-assembled by the engine (shorter); reject it: back to the original length', async () => {
  const dur = async () => Number(((await page.getByTestId('review-duration').innerText()).split(':').reduce((a, x) => a * 60 + Number(x.replace(',', '.')), 0)))
  const d0 = await dur()
  await page.getByTestId('proposal-accept').click()
  await expect(page.getByTestId('proposal-state')).toHaveText('Aceptada')
  await expect(page.getByTestId('rerender')).toBeVisible()
  await expect(page.getByTestId('approve')).toBeDisabled() // decisions not applied yet: no export of an out-of-date draft
  await shot('08b-revision-corte-aceptado.png')
  await page.getByTestId('rerender').click()
  await expect(title()).toContainText('Volviendo a armar resena-prueba-01')
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', 'done', { timeout: 180_000 })
  await page.getByTestId('view-review').click()
  await expect(page.getByTestId('proposal-state')).toHaveText('Aceptada')
  await expect(page.getByTestId('rerender')).toHaveCount(0)
  await expect(page.getByTestId('approve')).toBeEnabled()
  await expect.poll(dur).toBeLessThan(d0)
  const j = projectJson('resena-prueba-01')!.data
  expect(j.status).toBe('draft')
  expect(j.timings.transcribe_reused).toBe(true) // the transcript was not computed again

  await page.getByTestId('proposal-reject').click()
  await expect(page.getByTestId('proposal-state')).toHaveText('Rechazada')
  await page.getByTestId('rerender').click()
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', 'done', { timeout: 180_000 })
  await page.getByTestId('view-review').click()
  await expect(page.getByTestId('proposal-state')).toHaveText('Rechazada')
  await expect.poll(dur).toBeGreaterThan(d0 - 0.3)
  await expect.poll(dur).toBeLessThan(d0 + 0.3)
})

test('export: S-3, the page cannot approve; declining the native dialog writes nothing; confirming writes final/', async () => {
  const dir = projectJson('resena-prueba-01')!.dir
  await page.getByTestId('approve').click()
  await expect(title()).toHaveText('Exportar')
  await expect(page.getByTestId('export-dest')).toContainText('final')
  await expect(page.getByTestId('export-dest')).not.toContainText(fx.base)
  await shot('09-exportar.png')

  await page.getByTestId('export-profile').selectOption('draft')
  await page.getByTestId('export-resolution').selectOption('720')
  await page.getByTestId('export-fps').selectOption('24')
  await phaseShot('2.5', 'exportar')

  // 1) declined in the native dialog
  await stubDialogs({ answer: 1 })
  await page.getByTestId('export-now').click()
  await expect(page.getByTestId('export-problem')).toContainText('No se exportó nada')
  expect(finals(dir)).toEqual([])
  // 2) the page tries to export by itself, with and without an approval flag: refused / dialog asked again, still nothing written
  const direct = await page.evaluate(async (id) => {
    const w = window.bmedit as unknown as Record<string, (...a: unknown[]) => Promise<unknown>>
    const viaApi = await w['exportProject']!(id)
    const viaApprove = await w['exportProject']!(id, true) // extra argument: ignored, there is no flag to send
    return { viaApi, viaApprove }
  }, projectId)
  expect(direct.viaApi).toMatchObject({ ok: false, error: { code: 'E_APPROVAL_REQUIRED' } })
  expect(direct.viaApprove).toMatchObject({ ok: false, error: { code: 'E_APPROVAL_REQUIRED' } })
  expect(finals(dir)).toEqual([])
  const asked = await dialogsAsked()
  expect(asked.length).toBeGreaterThanOrEqual(3) // every attempt went through the native confirmation
  expect(asked[0]!.buttons).toEqual(['Exportar', 'Cancelar'])
  expect(asked[0]!.message).toContain('resena-prueba-01')
  expect(asked[0]!.detail).toContain(path.join(dir, 'final', 'resena-prueba-01.mp4'))

  // 3) confirmed, at the resolution and frame rate selected by the person
  await stubDialogs({ answer: 0 })
  await page.getByTestId('export-now').click()
  await expect(page.getByTestId('export-done')).toBeVisible({ timeout: 120_000 })
  expect(finals(dir)).toEqual(['resena-prueba-01.mp4'])
  expect(existsSync(path.join(dir, 'final', 'resena-prueba-01-paquete', 'cortes.json'))).toBe(true)
  // 3.5: the OpenTimelineIO timeline travels in the package (Premiere / DaVinci Resolve)
  const otio = JSON.parse(readFileSync(path.join(dir, 'final', 'resena-prueba-01-paquete', 'edicion.otio'), 'utf8'))
  expect(otio.OTIO_SCHEMA).toBe('Timeline.1')
  expect(otio.tracks.children.map((t: { kind: string }) => t.kind)).toEqual(['Video', 'Audio'])
  await expect(page.getByTestId('export-file')).toContainText('final')
  await expect(page.getByTestId('final-player')).toBeVisible()
  await expect.poll(() => page.getByTestId('final-player').evaluate((v) => (v as HTMLVideoElement).readyState), { timeout: 20_000 }).toBeGreaterThanOrEqual(1)
  const probe = spawnSync(path.join(path.dirname(ffmpeg), 'ffprobe.exe'), [
    '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,avg_frame_rate', '-of', 'json',
    path.join(dir, 'final', 'resena-prueba-01.mp4')
  ], { encoding: 'utf8', windowsHide: true })
  expect(probe.status, probe.stderr).toBe(0)
  expect(JSON.parse(probe.stdout).streams[0]).toMatchObject({ width: 720, height: 1280, avg_frame_rate: '24/1' })
  expect(projectJson('resena-prueba-01')!.data.status).toBe('exported')
  await shot('09b-exportado.png')
})

test('library: the card shows the real thumbnail of the draft and the project opens', async () => {
  await page.getByTestId('back-library').click()
  await expect(title()).toHaveText('Biblioteca')
  const card = page.getByTestId('project-card').first()
  await expect(card).toContainText('resena-prueba-01')
  await expect(card).toContainText('Exportado')
  await expect.poll(() => card.locator('img').evaluate((e) => (e as HTMLImageElement).complete && (e as HTMLImageElement).naturalWidth > 0)).toBe(true)
  await shot('02-biblioteca.png')
})

test('cancel: confirmation first, the project stays consistent (status new, no draft, no final) and the clip stays copied', async () => {
  await startVideo('video para cancelar')
  await page.getByTestId('cancel-job').click()
  await expect(page.getByTestId('cancel-dialog')).toBeVisible()
  await page.getByTestId('cancel-keep').click() // first answer: keep going
  await expect(page.getByTestId('cancel-dialog')).toBeHidden()
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', /running|queued|done/)
  const state = await page.getByTestId('screen-processing').getAttribute('data-job-state')
  if (state === 'done') test.skip(true, 'the pass finished before the cancel could be pressed on this machine')
  await page.getByTestId('cancel-job').click()
  await page.getByTestId('cancel-confirm').click()
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', 'cancelled', { timeout: 60_000 })
  await expect(page.getByTestId('job-cancelled')).toContainText('no se borró nada')
  const p = projectJson('video-para-cancelar')!
  expect(p.data.status).toBe('new')
  expect(existsSync(path.join(p.dir, 'work', 'draft.mp4'))).toBe(false)
  expect(finals(p.dir)).toEqual([])
  expect(existsSync(path.join(p.dir, p.data.sources[0].path))).toBe(true)
  await shot('04c-procesando-cancelado.png')
})

test('states: GPU to CPU notice, processing failure and disk full are shown inside the block (events sent by the main process)', async () => {
  const send = (e: object) =>
    L.app.evaluate(({ BrowserWindow }, ev) => {
      BrowserWindow.getAllWindows()[0]!.webContents.send('bm:event', ev)
    }, e)
  await page.getByTestId('nav-library').click()
  await send({ type: 'progress', job: 'j901', step: 'render', label: 'Armando el borrador', pct: 60, elapsed_s: 31, device: 'gpu' })
  await send({
    type: 'job.done',
    job: 'j901',
    result: { project_id: projectId, status: 'draft', owner: 'cliente-demo', slug: 'demo-gpu', report: null, draft: 'x', checks: [], warnings: [], duration_in: 8, duration_out: 6, mode: 'auto', fallbacks: ['render: h264_amf fallo; se repitio en CPU (libx264)'] }
  })
  await page.evaluate(() => (location.hash = '#/procesando'))
  await page.getByTestId('queue-row').filter({ hasText: 'demo-gpu' }).getByRole('button').click()
  await expect(page.getByTestId('gpu-fallback')).toBeVisible()
  await shot('estado-gpu-a-cpu.png')
  await send({ type: 'progress', job: 'j902', step: 'transcribe', label: 'Transcribiendo', pct: 8, elapsed_s: 4, device: 'gpu' })
  await send({ type: 'job.error', job: 'j902', error: { code: 'E_DISK_FULL', message: 'No hay espacio en el disco. Libere espacio y vuelva a intentarlo; el proyecto no se perdio.' } })
  await page.getByTestId('queue-row').filter({ hasText: 'j902' }).getByRole('button').click()
  await expect(page.getByTestId('job-error')).toContainText('No hay espacio en el disco')
  await expect(page.getByTestId('stage-transcribe')).toHaveAttribute('data-status', 'fail')
  await shot('estado-procesando-fallo.png')
})

test('styles: analyze the chosen clip, save its unreviewed draft and reload the catalog', async () => {
  await page.evaluate(() => { location.hash = '#/estilos' })
  await expect(page.getByTestId('style-catalog')).toBeVisible()
  await stubDialogs({ pick: [clip] })
  await page.getByTestId('reference-pick').click()
  await expect(page.getByTestId('reference-save')).toBeEnabled({ timeout: 180_000 })
  await page.getByTestId('reference-save').click()
  await expect(page.getByTestId('reference-saved')).toBeVisible()
  await expect(page.getByTestId('style-catalog')).toContainText(/sin revisar/i)
  await page.getByTestId('screen-title').scrollIntoViewIfNeeded()
  await phaseShot('2.5', 'estilos')
})

test('performance: change mode, persist concurrency and report the quality defaults', async () => {
  await page.evaluate(() => { location.hash = '#/ajustes' })
  await expect(page.getByTestId('perf-rows')).toBeVisible()
  await page.getByTestId('perf-mode-cpu_only').click()
  await expect.poll(() => page.evaluate(async () => {
    const r = await window.bmedit.settingsGet()
    return r.ok && r.value.settings.performance_mode
  })).toBe('cpu_only')
  await page.getByTestId('perf-parallel').selectOption('2')
  await expect.poll(() => page.evaluate(async () => {
    const r = await window.bmedit.settingsGet()
    return r.ok && r.value.settings.parallel_videos
  })).toBe(2)
  await page.getByTestId('perf-mode-auto').click()
  await expect(page.getByTestId('perf-mode-auto')).toBeChecked()
  await expect(page.getByTestId('quality-upscale')).not.toBeChecked()
  await expect(page.getByTestId('quality-interpolate')).not.toBeChecked()
  await phaseShot('2.6', 'rendimiento')
  await page.getByTestId('quality-interpolate').scrollIntoViewIfNeeded()
  await phaseShot('2.6', 'calidad-maxima')
})

test('S-5: no absolute path in what the page saw, in the errors, or in engine.log; no console errors', async () => {
  const log = path.join(fx.userData, 'engine.log')
  const text = existsSync(log) ? readFileSync(log, 'utf8') : ''
  expect(text).not.toContain(fx.base)
  expect(text).not.toContain('espacio-agencia')
  expect(L.errors).toEqual([])
})
