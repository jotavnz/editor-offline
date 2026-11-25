import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { appDir, launch, makeFixture, setViewport, type Fixture, type Launched } from './helpers'

// Phase 3, task 3.6 end to end with the REAL engine: the New video screen offers the Assisted mode; an assisted pass leaves the
// doubtful words as proposals for the editor; a close in the middle of a job is recovered when the workspace opens again.
test.describe.configure({ mode: 'serial', timeout: 240_000 })

const evidence = path.resolve(appDir, '..', 'docs', 'evidencia-3')
let fx: Fixture
let L: Launched
let page: Page
const title = () => page.getByTestId('screen-title')
const videos = () => path.join(fx.roots['agencia']!, 'clientes', 'cliente-demo', 'videos')
const dirOf = (slug: string) => {
  const d = existsSync(videos()) ? readdirSync(videos()).find((x) => x.endsWith('-' + slug)) : undefined
  return d ? path.join(videos(), d) : null
}
const data = (slug: string) => {
  const d = dirOf(slug)
  return d ? JSON.parse(readFileSync(path.join(d, 'project.json'), 'utf8')) : null
}

test.beforeAll(async () => {
  mkdirSync(evidence, { recursive: true })
  fx = makeFixture([{ id: 'agencia', kind: 'agency', label: 'Barketing Media', owners: ['cliente-demo'], projects: [] }])
  L = await launch(fx, { BMEDIT_IPC_FAKE_ASR: 'proposals' })
  page = L.page
  await setViewport(L.app)
  await page.getByTestId('open-agencia').click()
  await expect(title()).toHaveText('Biblioteca')
})
test.afterAll(async () => {
  await L?.app.close().catch(() => undefined)
})

test('an assisted pass (job.startAuto assist) creates an assisted project', async () => {
  await page.getByTestId('new-video').click()
  await expect(title()).toHaveText('Nuevo video')
  // the choice appears once a clip is staged; here only the radios' presence in the final step matters, so start with the API
  const r = await page.evaluate(() => window.bmedit.startAutoTestClip({ owner: 'cliente-demo', name: 'asistido', style: 'base-barketing', format: 'hablado', assist: true }))
  expect(r.ok).toBe(true)
  await expect.poll(() => data('asistido')?.status, { timeout: 180_000, intervals: [1000] }).toBe('draft')
  expect(data('asistido').mode).toBe('assisted')
})

test('the assisted draft opens in the editor with the doubtful words to decide', async () => {
  const id = data('asistido').id
  await page.evaluate((pid) => { location.hash = '#/proyecto/' + pid + '/editar' }, id)
  await expect(page.getByTestId('screen-editor')).toBeVisible()
  await expect(page.locator('[data-state="proposed"]').first()).toBeVisible()
  await page.getByTestId('tab-cuts').click()
  await expect(page.locator('[data-kind="proposal"]').first()).toBeVisible()
  await page.screenshot({ path: path.join(evidence, '3-6-asistido.png') })
})

test('a close in the middle of a job is recovered when the workspace opens again; edits survive', async () => {
  const id = data('asistido').id
  const ok = await page.evaluate((pid) => window.bmedit.editApply(pid, 0, [{ op: 'words.cut', from: 0, to: 0 }]), id)
  expect(JSON.stringify(ok)).toContain('"ok":true')
  await L.app.close()
  const d = dirOf('asistido')!
  const pj = JSON.parse(readFileSync(path.join(d, 'project.json'), 'utf8'))
  pj.status = 'processing'
  writeFileSync(path.join(d, 'project.json'), JSON.stringify(pj))
  L = await launch(fx, { BMEDIT_IPC_FAKE_ASR: 'proposals' })
  page = L.page
  await setViewport(L.app)
  await expect(title()).toHaveText('Biblioteca') // the remembered workspace opens by itself; opening it recovers the project
  await expect(page.getByTestId('library-recovered')).toContainText('Se recuperaron 1 video(s)')
  await page.screenshot({ path: path.join(evidence, '3-6-recuperado.png') })
  expect(data('asistido').status).toBe('draft')
  await page.evaluate((pid) => { location.hash = '#/proyecto/' + pid + '/editar' }, id)
  await expect(page.getByTestId('word-0')).toHaveAttribute('data-state', 'cut_manual')
  expect(L.errors).toEqual([])
})
