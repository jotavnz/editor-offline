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
