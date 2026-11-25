import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { expect, test, type ElectronApplication, type Page } from '@playwright/test'
import { appDir, launch, setViewport, type Fixture, type Launched } from './helpers'

// Task 3.W1 end to end with the REAL engine: a PC without workspaces.json registers the agency and the office from the app, the
// engine refuses wrong, network and overlapping folders, a workspace is renamed and removed (native confirmation), nothing is
// deleted from disk, and the registry survives a restart. Native dialogs are STUBBED (never shown on the desktop); folders are temp.
test.describe.configure({ mode: 'serial', timeout: 120_000 })

const evidence = path.resolve(appDir, '..', 'docs', 'evidencia-3')
let fx: Fixture
let L: Launched
let page: Page
let agency: string
let office: string
let plain: string
let nested: string
const closers: Array<() => Promise<void>> = []

const shot = (name: string) => page.screenshot({ path: path.join(evidence, name) })
const title = () => page.getByTestId('screen-title')
const registry = () => JSON.parse(readFileSync(path.join(fx.home, 'workspaces.json'), 'utf-8')) as { workspaces: Array<{ id: string; kind: string; root: string; label: string }> }

/** The next native folder dialog answers with `folder` (or cancel). Records the options the main process asked for. */
async function nextFolder(app: ElectronApplication, folder: string | null): Promise<void> {
  await app.evaluate(({ dialog }, f) => {
    const g = globalThis as unknown as { __folderAsks: unknown[] }
    g.__folderAsks = g.__folderAsks ?? []
    dialog.showOpenDialog = (async (...args: unknown[]) => {
      g.__folderAsks.push(args[args.length - 1])
      return f === null ? { canceled: true, filePaths: [] } : { canceled: false, filePaths: [f] }
    }) as never
  }, folder)
}
async function nextConfirm(app: ElectronApplication, response: number): Promise<void> {
  await app.evaluate(({ dialog }, r) => {
    const g = globalThis as unknown as { __confirms: unknown[] }
    g.__confirms = g.__confirms ?? []
    dialog.showMessageBox = (async (...args: unknown[]) => {
      g.__confirms.push(args[args.length - 1])
      return { response: r, checkboxChecked: false }
    }) as never
  }, response)
}

test.beforeAll(async () => {
  mkdirSync(evidence, { recursive: true })
  const base = mkdtempSync(path.join(tmpdir(), 'bmedit-e2e-ws-'))
  const home = path.join(base, 'home')
  const userData = path.join(base, 'userdata')
  mkdirSync(home)
  mkdirSync(userData)
  agency = path.join(base, 'Agencia Barketing')
  office = path.join(base, 'Oficina FCB')
  plain = path.join(base, 'Descargas')
  for (const o of ['panaderia-la-espiga', 'clinica-sonrisa']) mkdirSync(path.join(agency, 'clientes', o), { recursive: true })
  for (const o of ['cache', 'zimaxx', 'marca-tres']) mkdirSync(path.join(office, 'marcas', o), { recursive: true })
  mkdirSync(plain)
  writeFileSync(path.join(plain, 'nota.txt'), 'no es un espacio')
  nested = path.join(agency, 'clientes', 'panaderia-la-espiga', 'oficina-dentro')
  mkdirSync(path.join(nested, 'marcas', 'marca-x'), { recursive: true })
  fx = { base, home, userData, roots: {} }
  L = await launch(fx)
  page = L.page
  closers.push(() => L.app.close().catch(() => undefined))
  await setViewport(L.app)
})
test.afterAll(async () => {
  for (const c of closers.reverse()) await c()
})

test('first run without workspaces.json: the add form is the screen', async () => {
  expect(existsSync(path.join(fx.home, 'workspaces.json'))).toBe(false)
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?')
  await expect(page.getByTestId('add-space-form')).toBeVisible()
  await expect(page.getByText('Agrega tu primer espacio de trabajo')).toBeVisible()
  await expect(page.getByTestId('add-kind-agency')).toBeChecked()
  await expect(page.getByTestId('add-save')).toBeDisabled()
  await expect(page.getByTestId('add-cancel')).toHaveCount(0)
  await shot('3w1-01-primer-arranque.png')
})

test('cancelling the folder dialog changes nothing', async () => {
  await nextFolder(L.app, null)
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-picked')).toHaveCount(0)
  await expect(page.getByTestId('add-pick-error')).toHaveCount(0)
  const asks = await L.app.evaluate(() => (globalThis as unknown as { __folderAsks: Array<{ properties: string[] }> }).__folderAsks)
  expect(asks.at(-1)!.properties).toContain('openDirectory')
  expect(asks.at(-1)!.properties).not.toContain('openFile')
})

test('a folder without clientes/ and a network path are refused with a clear message', async () => {
  await nextFolder(L.app, plain)
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-pick-error')).toContainText('Esta carpeta no tiene clientes/')
  await expect(page.getByTestId('add-save')).toBeDisabled()
  expect(await page.locator('body').innerText()).not.toContain(fx.base)
  await shot('3w1-02-carpeta-sin-clientes.png')
  await nextFolder(L.app, '\\\\servidor\\recurso\\agencia')
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-pick-error')).toContainText('rutas de red')
  expect(existsSync(path.join(fx.home, 'workspaces.json'))).toBe(false)
})

test('the agency folder is checked, named and registered; the file is written by the engine', async () => {
  await nextFolder(L.app, agency)
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-picked')).toContainText('Agencia Barketing')
  await expect(page.getByTestId('add-picked')).toContainText('2 clientes')
  await expect(page.getByTestId('add-label')).toHaveValue('Agencia Barketing')
  await page.getByTestId('add-label').fill('Barketing Media')
  await shot('3w1-03-agencia-elegida.png')
  await page.getByTestId('add-save').click()
  await expect(page.getByTestId('ws-card-barketing-media')).toBeVisible()
  await expect(page.getByTestId('spaces-notice')).toContainText('Se agregó «Barketing Media»')
  const reg = registry()
  expect(reg.workspaces).toHaveLength(1)
  expect(reg.workspaces[0]).toMatchObject({ id: 'barketing-media', kind: 'agency', label: 'Barketing Media' })
  expect(reg.workspaces[0]!.root.toLowerCase()).toBe(agency.toLowerCase())
  expect(readdirSync(fx.home).filter((n) => n.endsWith('.tmp'))).toEqual([])
})

test('the office is added in amber; agency folders and folders inside the agency are refused as office', async () => {
  await page.getByTestId('add-space').click()
  await page.getByTestId('add-kind-office').check()
  await expect(page.getByTestId('add-space-form')).toHaveAttribute('data-accent', 'fcb')
  await nextFolder(L.app, agency)
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-pick-error')).toContainText('no tiene marcas/')
  await nextFolder(L.app, nested)
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-pick-error')).toContainText('dentro del espacio «Barketing Media»')
  await shot('3w1-04-oficina-dentro-de-agencia.png')
  await nextFolder(L.app, office)
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-picked')).toContainText('3 marcas')
  await page.getByTestId('add-label').fill('Oficina FCB')
  await page.getByTestId('add-save').click()
  await expect(page.getByTestId('ws-card-oficina-fcb')).toBeVisible()
  await expect(page.getByTestId('ws-card-oficina-fcb')).toHaveAttribute('data-accent', 'fcb')
  await expect(page.getByTestId('ws-card-barketing-media')).toHaveAttribute('data-accent', 'agency')
  expect(registry().workspaces.map((w) => [w.id, w.kind])).toEqual([
    ['barketing-media', 'agency'],
    ['oficina-fcb', 'office']
  ])
  await shot('3w1-05-dos-espacios.png')
})

test('the same folder cannot be registered again (not even as the other type)', async () => {
  await page.getByTestId('add-space').click()
  await nextFolder(L.app, office)
  await page.getByTestId('add-kind-office').check()
  await page.getByTestId('add-pick-folder').click()
  await expect(page.getByTestId('add-pick-error')).toContainText('Esa carpeta ya esta registrada')
  await page.getByTestId('add-cancel').click()
  await expect(page.getByTestId('add-space-form')).toHaveCount(0)
})

test('a registered workspace opens; rename updates the card and the top bar', async () => {
  await page.getByTestId('open-barketing-media').click()
  await expect(title()).toHaveText('Biblioteca')
  await page.getByTestId('workspace-chip').click()
  await expect(title()).toHaveText('¿En qué espacio vas a trabajar?')
  await page.getByTestId('ws-rename-barketing-media').click()
  await page.getByTestId('ws-rename-input-barketing-media').fill('Oficina FCB')
  await page.getByTestId('ws-rename-save-barketing-media').click()
  await expect(page.getByTestId('ws-rename-form-barketing-media')).toContainText('Ya hay un espacio con ese nombre')
  await page.getByTestId('ws-rename-input-barketing-media').fill('Barketing Media Agencia')
  await page.getByTestId('ws-rename-save-barketing-media').click()
  await expect(page.getByTestId('ws-card-barketing-media').locator('h2')).toHaveText('Barketing Media Agencia')
  await expect(page.getByTestId('workspace-chip')).toContainText('Barketing Media Agencia')
  expect(registry().workspaces[0]).toMatchObject({ id: 'barketing-media', label: 'Barketing Media Agencia' })
})

test('removing asks a native confirmation; cancelling keeps it; confirming forgets it and leaves the folder intact', async () => {
  await nextConfirm(L.app, 1)
  await page.getByTestId('ws-remove-oficina-fcb').click()
  await expect.poll(() => L.app.evaluate(() => (globalThis as unknown as { __confirms: unknown[] }).__confirms.length)).toBe(1)
  await expect(page.getByTestId('ws-remove-oficina-fcb')).toBeEnabled()
  await expect(page.getByTestId('ws-card-oficina-fcb')).toBeVisible()
  expect(registry().workspaces).toHaveLength(2)
  await nextConfirm(L.app, 0)
  await page.getByTestId('ws-remove-oficina-fcb').click()
  await expect(page.getByTestId('ws-card-oficina-fcb')).toHaveCount(0)
  await expect(page.getByTestId('spaces-notice')).toContainText('siguen en el disco')
  const confirms = await L.app.evaluate(() => (globalThis as unknown as { __confirms: Array<{ message: string; detail: string; buttons: string[] }> }).__confirms)
  expect(confirms).toHaveLength(2)
  expect(confirms[1]!.message).toContain('Oficina FCB')
  expect(confirms[1]!.detail).toContain('no se borra nada')
  expect(confirms[1]!.buttons).toEqual(['Quitar de la lista', 'Cancelar'])
  expect(registry().workspaces.map((w) => w.id)).toEqual(['barketing-media'])
  expect(readdirSync(path.join(office, 'marcas')).sort()).toEqual(['cache', 'marca-tres', 'zimaxx'])
  await shot('3w1-06-espacio-quitado.png')
})

test('removing the OPEN workspace closes it; the registry survives a restart', async () => {
  await page.getByTestId('open-barketing-media').click()
  await expect(title()).toHaveText('Biblioteca')
  await page.getByTestId('workspace-chip').click()
  await nextConfirm(L.app, 0)
  await page.getByTestId('ws-remove-barketing-media').click()
  await expect(page.getByTestId('add-space-form')).toBeVisible() // back to the first-run form
  await expect(page.getByTestId('workspace-chip')).toContainText('Elegir espacio')
  const confirms = await L.app.evaluate(() => (globalThis as unknown as { __confirms: Array<{ detail: string }> }).__confirms)
  expect(confirms.at(-1)!.detail).toContain('se cerrará')
  expect(existsSync(path.join(agency, 'clientes', 'panaderia-la-espiga'))).toBe(true)
  // register it again and restart: it is still there and opens
  await nextFolder(L.app, agency)
  await page.getByTestId('add-pick-folder').click()
  await page.getByTestId('add-save').click()
  await expect(page.getByTestId('ws-card-agencia-barketing')).toBeVisible()
  await L.app.close()
  closers.pop()
  L = await launch(fx)
  page = L.page
  closers.push(() => L.app.close().catch(() => undefined))
  await setViewport(L.app)
  await expect(page.getByTestId('ws-card-agencia-barketing')).toBeVisible()
  await page.getByTestId('open-agencia-barketing').click()
  await expect(title()).toHaveText('Biblioteca')
  expect(L.errors).toEqual([])
})
