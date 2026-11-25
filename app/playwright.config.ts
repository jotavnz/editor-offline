import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'tests/e2e',
  timeout: 60_000,
  // The machine can be busy (engine, renders): web-first assertions get a generous, event-driven window instead of the 5 s default.
  expect: { timeout: 20_000 },
  workers: 1,
  reporter: [['list']],
  outputDir: 'tests/_tmp/results'
})
