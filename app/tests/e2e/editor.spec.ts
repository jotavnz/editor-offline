import { existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { appDir, launch, makeFixture, setViewport, type Fixture, type Launched } from './helpers'

// Phase 3, task 3.2 end to end with the REAL engine: a draft made from the dev test clip opens in the editor; clicking words cuts
// them (the preview keep shrinks at once), a word is corrected without moving its times, undo/redo work, the draft is rebuilt with
// the edits, and I/O + "Cortar tramo" removes the words in a marked stretch. Screenshots go to docs/evidencia-3/.
test.describe.configure({ mode: 'serial', timeout: 240_000 })

const evidence = path.resolve(appDir, '..', 'docs', 'evidencia-3')
let fx: Fixture
let L: Launched
let page: Page
let projectId = ''
const title = () => page.getByTestId('screen-title')
const shot = (name: string) => page.screenshot({ path: path.join(evidence, name) })
const videos = () => path.join(fx.roots['agencia']!, 'clientes', 'cliente-demo', 'videos')
const projectData = () => {
  const d = existsSync(videos()) ? readdirSync(videos()).find((x) => x.endsWith('-editor-prueba')) : undefined
  return d ? JSON.parse(readFileSync(path.join(videos(), d, 'project.json'), 'utf8')) : null
}
const vduration = async () => Number(await page.getByTestId('preview').getAttribute('data-vduration'))

test.beforeAll(async () => {
  mkdirSync(evidence, { recursive: true })
  fx = makeFixture([{ id: 'agencia', kind: 'agency', label: 'Barketing Media', owners: ['cliente-demo'], projects: [] }])
  L = await launch(fx)
  page = L.page
  await setViewport(L.app)
  await page.getByTestId('open-agencia').click()
  await expect(title()).toHaveText('Biblioteca')
  const r = await page.evaluate(() => window.bmedit.startAutoTestClip({ owner: 'cliente-demo', name: 'editor-prueba', style: 'base-barketing', format: 'hablado' }))
  expect(r.ok).toBe(true)
  await expect.poll(() => projectData()?.status, { timeout: 180_000, intervals: [1000] }).toBe('draft')
  projectId = projectData().id
})
test.afterAll(async () => {
  await L?.app.close().catch(() => undefined)
})

test('the review links to the editor; the editor lists the transcript with states', async () => {
  await page.evaluate((id) => { location.hash = '#/proyecto/' + id }, projectId)
  await expect(title()).toContainText('Revisión')
  await page.getByTestId('open-editor').click()
  await expect(page.getByTestId('screen-editor')).toBeVisible()
  await expect(title()).toContainText('editor-prueba')
  await expect(page.getByTestId('word-0')).toHaveText('hola')
  await expect(page.getByTestId('word-0')).toHaveAttribute('data-state', 'kept')
  await expect(page.getByTestId('editor-undo')).toBeDisabled()
  await expect(page.getByTestId('preview-video')).toBeVisible()
  expect(await page.title()).toBe('Editor · Editor de video')
})

test('3.3 cuts panel: an automatic cut (a silence) comes back and can be cut again', async () => {
  await page.getByTestId('tab-cuts').click()
  await expect(page.getByTestId('panel-cuts')).toBeVisible()
  const auto = page.locator('[data-testid^="cut-"][data-kind="auto"]').first()
  await expect(auto).toBeVisible()
  const before = await vduration()
  await auto.getByRole('button', { name: 'Recuperar' }).click()
  await expect(auto.getByRole('button', { name: 'Volver a cortar' })).toBeVisible()
  await expect.poll(vduration).toBeGreaterThan(before + 0.05)
  await shot('3-3-cortes.png')
  await auto.getByRole('button', { name: 'Volver a cortar' }).click()
  await expect(auto.getByRole('button', { name: 'Recuperar' })).toBeVisible()
  await page.getByTestId('tab-word').click()
})

test('clicking a word cuts it and the preview gets shorter at once; another click brings it back', async () => {
  await expect.poll(vduration).toBeGreaterThan(1)
  const before = await vduration()
  await page.getByTestId('word-1').click()
  await expect(page.getByTestId('word-1')).toHaveAttribute('data-state', 'cut_manual')
  await expect(page.getByTestId('editor-saved')).toHaveText('Guardado automáticamente')
  await expect.poll(vduration).toBeLessThan(before - 0.2)
  await expect(page.getByTestId('editor-render-state')).toHaveText('Falta rearmar con tus cambios')
  await page.getByTestId('word-1').click()
  await expect(page.getByTestId('word-1')).toHaveAttribute('data-state', 'kept')
  await expect.poll(vduration).toBeGreaterThan(before - 0.05)
})

test('Shift+click cuts a range; Ctrl+Z undoes and Ctrl+Y redoes', async () => {
  await page.getByTestId('word-3').click()
  await page.getByTestId('word-6').click({ modifiers: ['Shift'] })
  for (const i of [3, 4, 5, 6]) await expect(page.getByTestId(`word-${i}`)).toHaveAttribute('data-state', 'cut_manual')
  await expect(page.getByTestId('editor-manual-count')).toHaveText('4 palabra(s)')
  await page.keyboard.press('Control+z')
  await expect(page.getByTestId('word-4')).toHaveAttribute('data-state', 'kept')
  await expect(page.getByTestId('word-3')).toHaveAttribute('data-state', 'cut_manual') // the first click is its own step
  await page.keyboard.press('Control+y')
  await expect(page.getByTestId('word-6')).toHaveAttribute('data-state', 'cut_manual')
})

test('correcting a word keeps its times; hostile text is shown as text', async () => {
  await page.getByTestId('word-9').click() // cuts it, selects it
  await page.getByTestId('word-9').click() // back
  const fix = page.getByTestId('word-fix')
  await fix.fill('<img/src=x/onerror=alert(1)>')
  await page.getByTestId('word-fix-save').click()
  await expect(page.getByTestId('word-9')).toHaveText('<img/src=x/onerror=alert(1)>')
  expect(await page.locator('.ed-words img').count()).toBe(0)
  await fix.fill('Rasasi')
  await page.getByTestId('word-fix-save').click()
  await expect(page.getByTestId('word-9')).toHaveText('Rasasi')
  const data = projectData()
  expect(data.edits.word_text['9']).toBe('Rasasi')
  const words = JSON.parse(readFileSync(path.join(videos(), readdirSync(videos()).find((x) => x.endsWith('-editor-prueba'))!, 'work', 'words.json'), 'utf8')).words
  expect(words[9].word).not.toBe('Rasasi') // the transcription stays; the correction lives in the edits
  await fix.fill('dos palabras')
  await page.getByTestId('word-fix-save').click()
  await expect(page.getByTestId('word-fix-form')).toContainText('una sola palabra')
  await shot('3-2-editor.png')
})

test('rebuilding the draft applies the edits; the editor stays consistent', async () => {
  const g0 = (await page.evaluate((id) => window.bmedit.projectGet(id), projectId)) as { ok: true; value: { duration_out: number } }
  const out0 = g0.value.duration_out
  await page.getByTestId('editor-rerender').click()
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', 'done', { timeout: 180_000 })
  await page.evaluate((id) => { location.hash = '#/proyecto/' + id + '/editar' }, projectId)
  await expect(page.getByTestId('screen-editor')).toBeVisible()
  await expect(page.getByTestId('editor-render-state')).toHaveText('Al día')
  await expect(page.getByTestId('word-4')).toHaveAttribute('data-state', 'cut_manual')
  await expect(page.getByTestId('word-9')).toHaveText('Rasasi')
  const g = (await page.evaluate((id) => window.bmedit.projectGet(id), projectId)) as { ok: true; value: { duration_out: number } }
  expect(g.value.duration_out).toBeLessThan(out0 - 0.5)
  await expect(page.getByTestId('editor-review')).toBeVisible()
})

test('I and O mark a stretch on the preview and "Cortar tramo" cuts the words inside', async () => {
  const player = page.getByTestId('preview-video')
  await page.getByTestId('word-7').click()
  await page.getByTestId('word-7').click()
  await expect.poll(() => player.evaluate((v) => (v as HTMLVideoElement).currentTime)).toBeGreaterThan(0)
  await page.locator('body').press('i')
  await page.getByTestId('word-10').click()
  await page.getByTestId('word-10').click()
  await page.locator('body').press('o')
  await expect(page.getByTestId('mark-out')).not.toHaveText('—')
  await page.getByTestId('cut-marked').click()
  await expect(page.getByTestId('word-8')).toHaveAttribute('data-state', 'cut_manual')
  await expect(page.getByTestId('mark-in')).toHaveText('—')
  expect(L.errors).toEqual([])
})

// ---------------------------------------------------------------- task 3.3: inspector panels
test('3.3 sounds panel: remove, bring back and move a sound placed by the style', async () => {
  await page.getByTestId('tab-sfx').click()
  const s = page.getByTestId('sfx-0')
  await expect(s).toHaveAttribute('data-state', 'on')
  await expect(s).toContainText('ping')
  await page.getByTestId('sfx-remove-0').click()
  await expect(s).toHaveAttribute('data-state', 'removed')
  await page.getByTestId('sfx-restore-0').click()
  await expect(s).toHaveAttribute('data-state', 'on')
  await page.getByTestId('sfx-to-0').fill('99')
  await expect(page.getByTestId('sfx-move-0')).toBeDisabled()
  await page.getByTestId('sfx-to-0').fill('0,5')
  await page.getByTestId('sfx-move-0').click()
  await expect(s).toHaveAttribute('data-state', 'moved')
  await shot('3-3-sonidos.png')
})

test('3.3 fixes panel: turning a fix off for this clip reaches the rebuilt draft', async () => {
  await page.getByTestId('tab-fixes').click()
  const toggle = page.getByTestId('fix-toggle-denoise')
  await expect(toggle).toBeChecked()
  await toggle.click()
  await expect(toggle).not.toBeChecked()
  await expect(page.getByTestId('fix-denoise')).toContainText('Apagado en este clip')
  await shot('3-3-arreglos.png')
  await page.getByTestId('editor-rerender').click()
  await expect(page.getByTestId('screen-processing')).toHaveAttribute('data-job-state', 'done', { timeout: 180_000 })
  const data = projectData()
  expect(data.decisions.some((d: { stage: string; kind?: string; status: string }) => d.stage === 'quality' && d.kind === 'denoise' && d.status === 'off')).toBe(true)
  // the moved sound is saved with the edits (its word, "primero", was cut by the I/O test, so the rules place no sound this time)
  expect(data.edits.sfx).toEqual([{ on: 'number', t: expect.any(Number), action: 'move', to: 0.5 }])
  await page.evaluate((id) => { location.hash = '#/proyecto/' + id + '/editar' }, projectId)
  await page.getByTestId('tab-fixes').click()
  await expect(page.getByTestId('fix-toggle-denoise')).not.toBeChecked()
  expect(L.errors).toEqual([])
})

// ---------------------------------------------------------------- task 3.4: exact view
test('3.4 "Ver exacto" renders up to 5 s with the real engine and leaves the draft as it was', async () => {
  const dir = path.join(videos(), readdirSync(videos()).find((x) => x.endsWith('-editor-prueba'))!)
  const draftBefore = readFileSync(path.join(dir, 'work', 'draft.mp4'))
  const pjBefore = readFileSync(path.join(dir, 'project.json'), 'utf8')
  await page.getByTestId('tab-word').click()
  await page.getByTestId('word-0').click()
  await page.getByTestId('word-0').click()
  await page.getByTestId('see-exact').click()
  const v = page.getByTestId('exact-video')
  await expect(v).toBeVisible({ timeout: 120_000 })
  expect(await v.getAttribute('src')).toMatch(/^bmedit-media:\/\/[a-z0-9]{24}$/)
  await expect.poll(() => v.evaluate((el) => (el as HTMLVideoElement).readyState), { timeout: 20_000 }).toBeGreaterThanOrEqual(1)
  const d = await v.evaluate((el) => (el as HTMLVideoElement).duration)
  expect(d).toBeGreaterThan(0.1)
  expect(d).toBeLessThanOrEqual(5.2)
  await shot('3-4-vista-exacta.png')
  expect(readFileSync(path.join(dir, 'work', 'draft.mp4')).equals(draftBefore)).toBe(true)
  expect(JSON.parse(readFileSync(path.join(dir, 'project.json'), 'utf8')).status).toBe(JSON.parse(pjBefore).status)
  await page.getByTestId('exact-close').click()
  await expect(page.getByTestId('exact-panel')).toHaveCount(0)
  expect(L.errors).toEqual([])
})
