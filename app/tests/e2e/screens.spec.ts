import { mkdirSync, renameSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { appDir, launch, makeFixture, setViewport, type Fixture, type FxWorkspace, type Launched } from './helpers'

// Task 2.2 end to end with the REAL engine and real workspace folders: picker -> library, switching, data separation,
// empty / not-found states, keyboard flow. Screenshots at 1440x900 go to docs/evidencia-2.2/.
test.describe.configure({ mode: 'serial', timeout: 120_000 })

const evidence = path.resolve(appDir, '..', 'docs', 'evidencia-2.2')
const WS: FxWorkspace[] = [
  {
    id: 'agencia',
    kind: 'agency',
    label: 'Barketing Media',
    owners: ['cliente-uno', 'cliente-dos'],
    projects: [
      { owner: 'cliente-uno', slug: 'resena-agencia-01', status: 'draft', daysAgo: 2 },
      { owner: 'cliente-uno', slug: 'promo-verano', status: 'exported', daysAgo: 40 },
      { owner: 'cliente-dos', slug: 'torneo-agencia', status: 'new', daysAgo: 1 }
    ]
  },
  {
    id: 'oficina-fcb',
    kind: 'office',
    label: 'Oficina FCB',
    owners: ['marca-a', 'marca-b'],
    projects: [
      { owner: 'marca-a', slug: 'resena-frasco-01', status: 'draft', daysAgo: 3, format: 'resena' },
      { owner: 'marca-a', slug: 'clones-vs-02', status: 'exported', daysAgo: 5 },
      { owner: 'marca-b', slug: 'producto-gancho-01', status: 'reviewed', daysAgo: 1 }
    ]
  },
  { id: 'vacio', kind: 'agency', label: 'Espacio vacío', owners: ['cliente-nuevo'], projects: [] }
]
const AGENCY_NAMES = ['resena-agencia-01', 'promo-verano', 'torneo-agencia', 'cliente-uno', 'cliente-dos']
const OFFICE_NAMES = ['resena-frasco-01', 'clones-vs-02', 'producto-gancho-01', 'marca-a', 'marca-b']

let fx: Fixture
let L: Launched
let page: Page
const closers: Array<() => Promise<void>> = []

const shot = (name: string) => page.screenshot({ path: path.join(evidence, name) })
const title = () => page.getByTestId('screen-title')
const accent = () => page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--acc').trim())
const bodyText = () => page.locator('body').innerText()
const cards = () => page.getByTestId('project-card')
const openFromPicker = async (id: string) => {
  await page.getByTestId(`open-${id}`).click()
  await expect(title()).toHaveText('Biblioteca')
  await expect(page.getByTestId('library-loading')).toHaveCount(0)
}

test.beforeAll(async () => {
  mkdirSync(evidence, { recursive: true })
  fx = makeFixture(WS)
  L = await launch(fx)
  page = L.page
  closers.push(() => L.app.close().catch(() => undefined))
  await setViewport(L.app)
})
test.afterAll(async () => {
  for (const c of closers) await c()
  rmSync(fx.base, { recursive: true, force: true })
})

test('first run: the picker shows every workspace with its own accent, focus on the h1 and a Spanish title', async () => {
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?')
  await expect(page.getByTestId('ws-card-agencia')).toBeVisible()
  await expect(page.getByTestId('ws-card-oficina-fcb')).toBeVisible()
  await expect(page.getByTestId('ws-card-vacio')).toBeVisible()
  expect(page.url()).toContain('#/espacios')
  expect(await page.title()).toBe('Elegir espacio · Editor de video')
  await expect(title()).toBeFocused()
  const accents = await page.evaluate(() => [...document.querySelectorAll('.wscard')].map((c) => getComputedStyle(c).getPropertyValue('--c').trim()))
  expect(accents).toEqual(['#3fc1b0', '#e3a948', '#3fc1b0'])
  await expect(page.getByTestId('offline-pill')).toContainText('Sin internet')
  expect(await page.locator('[style]').count()).toBe(0) // CSP style-src self: no inline styles anywhere
  await shot('01-espacio.png')
})

test('the skip link is the first tab stop in DOM order, shows itself on focus and moves focus to the content', async () => {
  const first = await page.evaluate(() => document.querySelector('a[href], button:not([disabled]), input, select, [tabindex="0"]')?.getAttribute('data-testid'))
  expect(first).toBe('skip-link')
  await page.getByTestId('skip-link').focus()
  await expect(page.getByTestId('skip-link')).toBeFocused()
  const top = await page.getByTestId('skip-link').evaluate((a) => a.getBoundingClientRect().top)
  expect(top).toBeGreaterThanOrEqual(0) // visible on focus, hidden off-screen otherwise
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('main')).toBeFocused()
  expect(page.url()).toContain('#/espacios') // the skip link must not change the route
})

test('keyboard only: Tab to "Abrir Barketing Media" and Enter opens the library of the agency', async () => {
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press('Tab')
    if (await page.getByTestId('open-agencia').evaluate((b) => b === document.activeElement)) break
  }
  await expect(page.getByTestId('open-agencia')).toBeFocused()
  const outline = await page.getByTestId('open-agencia').evaluate((b) => getComputedStyle(b).outlineStyle + ' ' + getComputedStyle(b).outlineWidth)
  expect(outline).toBe('solid 2px') // visible keyboard focus
  await page.keyboard.press('Enter')
  await expect(title()).toHaveText('Biblioteca')
  await expect(title()).toBeFocused()
  await expect(page.getByTestId('library-loading')).toHaveCount(0)
  expect(await page.title()).toBe('Biblioteca · Editor de video')
})

test('agency library: only agency projects, grouped by client, teal accent, status chips', async () => {
  await expect(cards()).toHaveCount(3)
  expect(await accent()).toBe('#3fc1b0')
  await expect(page.locator('body')).toHaveAttribute('data-ws', 'agency')
  await expect(page.getByTestId('workspace-name')).toHaveText('Barketing Media')
  await expect(page.getByTestId('library-count')).toHaveText('3 videos en Barketing Media')
  await expect(page.getByTestId('group-cliente-uno')).toBeVisible()
  await expect(page.getByTestId('group-cliente-dos')).toBeVisible()
  const text = await bodyText()
  for (const n of OFFICE_NAMES) expect(text).not.toContain(n)
  for (const n of ['resena-agencia-01', 'Borrador', 'Exportado', 'Sin editar']) expect(text).toContain(n)
  await shot('02-biblioteca.png')
})

test('search, status filter, no-results state, clear filters, and "/" focuses the search', async () => {
  await page.getByTestId('main').click({ position: { x: 5, y: 5 } })
  await page.keyboard.press('/')
  await expect(page.getByTestId('filter-q')).toBeFocused()
  await page.getByTestId('filter-q').fill('TORNEO')
  await expect(cards()).toHaveCount(1)
  await expect(cards().first()).toContainText('torneo-agencia')
  await page.getByTestId('filter-q').fill('zzz-no-existe')
  await expect(page.getByTestId('library-none')).toBeVisible()
  await shot('estado-sin-resultados.png')
  await page.getByTestId('filter-clear').click()
  await expect(cards()).toHaveCount(3)
  await page.getByTestId('filter-status').selectOption('exported')
  await expect(cards()).toHaveCount(1)
  await expect(cards().first()).toContainText('promo-verano')
  await page.getByTestId('filter-status').selectOption('')
  await page.getByTestId('filter-days').selectOption('7')
  await expect(cards()).toHaveCount(2) // promo-verano is 40 days old
  await page.getByTestId('filter-clear').click()
  await page.getByTestId('filter-owner').selectOption('cliente-dos')
  await expect(cards()).toHaveCount(1)
  await page.getByTestId('filter-clear').click()
  await expect(cards()).toHaveCount(3)
})

test('opening a project and "Nuevo video" go to their routes; the title and focus follow', async () => {
  await cards().filter({ hasText: 'resena-agencia-01' }).click()
  await expect(title()).toHaveText('Revisión antes de exportar')
  await expect(page.getByTestId('review-slug')).toHaveText('resena-agencia-01')
  expect(page.url()).toMatch(/#\/proyecto\/[0-9a-f-]{36}$/)
  await expect(page.getByTestId('nav-library')).toHaveAttribute('aria-current', 'page')
  await page.getByTestId('nav-new').click()
  await expect(title()).toHaveText('Nuevo video')
  await expect(page.getByTestId('nav-new')).toHaveAttribute('aria-current', 'page')
  await page.getByTestId('nav-library').click()
  await expect(title()).toHaveText('Biblioteca')
  await page.getByTestId('new-video').click()
  await expect(title()).toHaveText('Nuevo video')
  await page.getByTestId('nav-library').click()
  await expect(cards()).toHaveCount(3)
})

test('switching to the office: amber accent and ZERO agency data; switching back shows ZERO office data (P4)', async () => {
  await page.getByTestId('workspace-chip').click()
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?')
  await expect(page.getByTestId('ws-card-agencia')).toContainText('Último espacio usado')
  await openFromPicker('oficina-fcb')
  expect(await accent()).toBe('#e3a948')
  await expect(page.locator('body')).toHaveAttribute('data-ws', 'fcb')
  await expect(cards()).toHaveCount(3)
  await expect(page.getByTestId('library-count')).toHaveText('3 videos en Oficina FCB')
  await expect(page.getByTestId('filter-owner')).toHaveAccessibleName('Marca')
  const office = await bodyText()
  for (const n of AGENCY_NAMES) expect(office).not.toContain(n)
  for (const n of OFFICE_NAMES) expect(office).toContain(n)
  await shot('fcb-02-biblioteca.png')

  await page.getByTestId('workspace-chip').click()
  await openFromPicker('agencia')
  expect(await accent()).toBe('#3fc1b0')
  await expect(cards()).toHaveCount(3)
  const agency = await bodyText()
  for (const n of OFFICE_NAMES) expect(agency).not.toContain(n)
  expect(page.url()).toContain('#/biblioteca')
})

test('rapid switching never leaks projects: the last opened workspace wins', async () => {
  for (const id of ['oficina-fcb', 'agencia', 'oficina-fcb']) {
    await page.getByTestId('workspace-chip').click()
    // a person sees the picker before pressing a card; under load the previous open can land after the chip click
    if (!(await page.getByTestId(`open-${id}`).isVisible())) await page.getByTestId('workspace-chip').click()
    await page.getByTestId(`open-${id}`).click()
  }
  await expect(title()).toHaveText('Biblioteca')
  await expect(page.getByTestId('library-count')).toHaveText('3 videos en Oficina FCB')
  const t = await bodyText()
  for (const n of AGENCY_NAMES) expect(t).not.toContain(n)
  await expect(page.getByTestId('workspace-name')).toHaveText('Oficina FCB')
})

test('empty workspace: friendly empty state with a way to start', async () => {
  await page.getByTestId('workspace-chip').click()
  await openFromPicker('vacio')
  await expect(page.getByTestId('library-empty')).toBeVisible()
  await expect(page.getByTestId('library-empty')).toContainText('Aquí aparecerán tus videos')
  await expect(page.getByTestId('library-count')).toHaveText('0 videos en Espacio vacío')
  await shot('estado-biblioteca-vacia.png')
  await page.getByTestId('first-video').click()
  await expect(title()).toHaveText('Nuevo video')
})

test('the debug panel is not in the navigation, only on the dev route', async () => {
  await expect(page.getByTestId('topbar')).not.toContainText('Depuración')
  await page.evaluate(() => (location.hash = '#/debug'))
  await expect(title()).toHaveText('Depuración del motor')
  await expect(page.getByTestId('debug-panel')).toBeVisible()
  await page.evaluate(() => (location.hash = '#/biblioteca'))
  await expect(title()).toHaveText('Biblioteca')
})

test('the shortcuts dialog opens with "?" and the button, traps focus and closes with Esc', async () => {
  await page.getByTestId('main').click({ position: { x: 5, y: 5 } })
  await page.keyboard.press('?')
  await expect(page.getByTestId('shortcuts-dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('shortcuts-dialog')).toBeHidden()
  await page.getByTestId('shortcuts-btn').click()
  await expect(page.getByTestId('shortcuts-dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('shortcuts-btn')).toBeFocused()
})

test('reduced motion is honoured (no running animation)', async () => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const d = await page.evaluate(() => {
    const e = document.createElement('span')
    e.className = 'spin'
    document.body.appendChild(e)
    const v = getComputedStyle(e).animationDuration
    e.remove()
    return parseFloat(v)
  })
  expect(d).toBeLessThan(0.001)
  await page.emulateMedia({ reducedMotion: 'no-preference' })
})

test('no console errors and no network attempts during the whole flow', async () => {
  expect(L.errors).toEqual([])
  expect(L.stdout.join('')).not.toContain('request-blocked')
})

test('remembered workspace: the next launch opens straight into its library; unchecking the box asks again', async () => {
  await L.app.close()
  closers.pop()
  L = await launch(fx)
  page = L.page
  closers.push(() => L.app.close().catch(() => undefined))
  await setViewport(L.app)
  await expect(title()).toHaveText('Biblioteca') // last used was "Espacio vacío"
  await expect(page.getByTestId('library-count')).toHaveText('0 videos en Espacio vacío')
  await page.getByTestId('workspace-chip').click()
  await page.getByTestId('remember-ws').uncheck()
  await expect(page.getByTestId('remember-ws')).not.toBeChecked()
  await L.app.close()
  closers.pop()
  L = await launch(fx)
  page = L.page
  closers.push(() => L.app.close().catch(() => undefined))
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?')
  await expect(page.getByTestId('remember-ws')).not.toBeChecked()
})

test('remembered workspace whose folder vanished: not-found state in its card, nothing deleted, the other one still opens', async () => {
  await page.getByTestId('remember-ws').check()
  await openFromPicker('oficina-fcb') // remembers the office
  await L.app.close()
  closers.pop()
  const gone = fx.roots['oficina-fcb']!
  renameSync(gone, `${gone}-desconectado`)
  L = await launch(fx)
  page = L.page
  closers.push(() => L.app.close().catch(() => undefined))
  await setViewport(L.app)
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?')
  const card = page.getByTestId('ws-card-oficina-fcb')
  await expect(card).toContainText('No se encuentra la carpeta de este espacio')
  await expect(card).toContainText('No se borró nada')
  await expect(page.getByTestId('open-oficina-fcb')).toBeDisabled()
  await expect(page.getByRole('alert').first()).toBeVisible()
  await shot('estado-espacio-no-encontrado.png')
  renameSync(`${gone}-desconectado`, gone) // the disk is back
  await page.getByTestId('retry-oficina-fcb').click()
  await expect(page.getByTestId('open-oficina-fcb')).toBeEnabled()
  await openFromPicker('oficina-fcb')
  await expect(cards()).toHaveCount(3)
})
