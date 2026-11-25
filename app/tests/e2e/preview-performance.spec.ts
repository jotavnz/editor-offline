import { createHash } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { copyFileSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from '@playwright/test'
import { launch, makeFixture, setViewport, type Launched } from './helpers'

test('review preview plays through 20 cuts of a ten-minute synthetic project', async ({}, testInfo) => {
  test.setTimeout(150_000)
  const fx = makeFixture([{ id: 'demo', kind: 'agency', label: 'Agencia de prueba', owners: ['demo'], projects: [{ owner: 'demo', slug: 'prueba-larga', status: 'draft' }] }])
  let editor: Launched | undefined
  try {
    const videos = path.join(fx.roots['demo']!, 'clientes', 'demo', 'videos')
    const project = path.join(videos, readdirSync(videos)[0]!)
    const manifest = path.join(project, 'project.json')
    const work = path.join(project, 'work')
    const source = path.join(project, 'raw', 'source.mp4')
    const ffmpeg = path.join(process.env['LOCALAPPDATA']!, 'bmedit', 'bin', 'ffmpeg.exe')
    const encode = (args: string[]) => {
      const r = spawnSync(ffmpeg, ['-nostdin', '-loglevel', 'error', ...args], { encoding: 'utf8', windowsHide: true })
      expect(r.status, r.stderr).toBe(0)
    }
    const unit = path.join(fx.base, 'segment.mp4')
    encode(['-f', 'lavfi', '-i', 'testsrc2=size=304x540:rate=30:duration=2', '-c:v', 'libx264', '-preset', 'veryfast', '-g', '15', '-bf', '0', unit])
    encode(['-stream_loop', '299', '-i', unit, '-c', 'copy', '-movflags', '+faststart', source])
    copyFileSync(source, path.join(work, 'proxy.mp4'))
    copyFileSync(unit, path.join(work, 'draft.mp4')) // only the proxy is played in this test
    const words = Array.from({ length: 1500 }, (_, i) => ({ word: 'palabra', start: i * 0.4, end: i * 0.4 + 0.32 }))
    writeFileSync(path.join(work, 'words.json'), JSON.stringify({ words, segments: [], lang: 'es', model: 'fixture' }))
    const data = JSON.parse(readFileSync(manifest, 'utf8'))
    data.transcript = { source: 's1', words_path: 'work/words.json', lang: 'es' }
    data.sources = [{ id: 's1', path: 'raw/source.mp4', sha256: createHash('sha256').update(readFileSync(source)).digest('hex'), w: 304, h: 540, duration: 600, has_audio: false, fps: 30 }]
    data.keep = words.filter((_, i) => i % 3 === 0).map(w => ({ start: w.start, end: w.start + 0.8 }))
    writeFileSync(manifest, JSON.stringify(data))
    editor = await launch(fx)
    const { page } = editor
    await setViewport(editor.app)
    await page.getByTestId('open-demo').click()
    // wait until the library is shown: setting the hash while the workspace is still opening was overwritten (flaky run)
    await expect(page.getByTestId('screen-title')).toHaveText('Biblioteca')
    await page.evaluate(id => { location.hash = '#/proyecto/' + id }, data.id)
    await expect(page.getByTestId('screen-title')).toHaveText(/Revisión/)
    await page.getByTestId('preview-toggle').click()
    const preview = page.getByTestId('preview')
    await expect(preview).toHaveAttribute('data-spans', '500')
    const video = page.getByTestId('preview-video')
    await expect.poll(() => video.evaluate(el => (el as HTMLVideoElement).readyState)).toBeGreaterThanOrEqual(2)
    const longTasks = await page.evaluateHandle(() => {
      const durations: number[] = []
      const observer = new PerformanceObserver(list => durations.push(...list.getEntries().map(e => e.duration)))
      observer.observe({ type: 'longtask' })
      return { durations, observer }
    })
    const start = Date.now()
    await page.getByTestId('preview-play').click()
    await expect.poll(async () => Number(await preview.getAttribute('data-jumps')), { timeout: 45_000, intervals: [150] }).toBeGreaterThanOrEqual(20)
    await page.getByTestId('preview-play').click()
    const stats = await video.evaluate(el => {
      const q = (el as HTMLVideoElement).getVideoPlaybackQuality()
      return { decodedFrames: q.totalVideoFrames, droppedFrames: q.droppedVideoFrames }
    })
    const delays = await longTasks.evaluate(v => { v.observer.disconnect(); return v.durations })
    const result = {
      words: words.length, spans: data.keep.length, sourceSeconds: 600, playbackMs: Date.now() - start,
      jumps: Number(await preview.getAttribute('data-jumps')), worstLandingMs: Number(await preview.getAttribute('data-worst-landing-ms')),
      ...stats, longTasks: delays.length, longestTaskMs: Math.max(0, ...delays)
    }
    console.log('BMEDIT_PREVIEW_MEASUREMENT', JSON.stringify(result))
    await testInfo.attach('preview-measurement', { body: JSON.stringify(result, null, 2), contentType: 'application/json' })
    expect(result.decodedFrames).toBeGreaterThan(200)
    expect(result.worstLandingMs).toBeGreaterThan(0)
    expect(editor.errors).toEqual([])
  } finally {
    await editor?.app.close()
    rmSync(fx.base, { recursive: true, force: true })
  }
})
