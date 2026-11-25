import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { modelRows, perMinute, PerformanceView } from '../../src/renderer/screens/Performance'
import { ReferenceFields, StyleCatalog } from '../../src/renderer/screens/Styles'
import { PreviewPlayer } from '../../src/renderer/components/PreviewPlayer'
import { usableStyles } from '../../src/renderer/screens/NewVideo'
import type { PerformanceTable, SystemInfo } from '../../src/shared/ipc'

const info: SystemInfo = {
  hardware: { cpu: { name: 'Test CPU', threads: 4 }, ram_gb: 8, gpus: [], encoders: [], backends: {} },
  settings: { performance_mode: 'auto', parallel_videos: 1 },
  modes: [{ id: 'auto', label: 'Automático' }, { id: 'split', label: 'Repartir CPU + GPU' }, { id: 'gpu_first', label: 'Priorizar GPU' }, { id: 'cpu_only', label: 'Solo CPU' }],
  routes: {}, speeds: {}
}
const table: PerformanceTable = {
  rows: [{ task: 'transcribe', label: 'Transcribir', backend: 'cpu', device: 'cpu', note: 'Falta modelo', measured: null }],
  quality: { upscale: false, interpolate: true, gpu: 'GPU de prueba', estimate_upscale_s: 200, estimate_interpolate_s: 120, estimate_both_s: 600 }
}
describe('PerformanceView', () => {
  it('renders the measured routing table, local hardware and the four modes; legacy settings leave optional quality off', () => {
    const html = renderToStaticMarkup(<PerformanceView info={info} settings={info.settings} table={table} busy={false} change={() => {}} />)
    expect(html).toContain('Falta modelo')
    expect(html).toContain('falta medir')
    expect(html).toContain('Test CPU')
    expect(html.match(/type="radio"/g)).toHaveLength(4)
    expect(html.match(/checked=""/g)).toHaveLength(1)
    expect(html).toMatch(/<input type="checkbox"[^>]*disabled[^>]*data-testid="quality-upscale"/)
    expect(html).toContain('2 min por minuto a 30 fps')
  })
  it('lists the local models from what the engine detected and flags only a missing transcription model', () => {
    const missing = renderToStaticMarkup(<PerformanceView info={info} settings={info.settings} table={table} busy={false} change={() => {}} />)
    expect(missing).toContain('data-testid="model-missing"')
    expect(missing).toContain('✕ Falta modelo')
    const ok = { ...info, hardware: { ...info.hardware, backends: { 'faster-whisper-cpu': true } } }
    const rows = modelRows(ok, table.quality)
    expect(rows.find((r) => r.id === 'whisper-cpu')).toMatchObject({ installed: true })
    expect(rows.find((r) => r.id === 'interpolate')).toMatchObject({ installed: true, required: false })
    const html = renderToStaticMarkup(<PerformanceView info={ok} settings={info.settings} table={table} busy={false} change={() => {}} />)
    expect(html).not.toContain('data-testid="model-missing"')
    expect(html).toContain('Detectado: Test CPU')
  })
  it('shows measured speed as seconds per minute of video', () => {
    expect(perMinute(0.024)).toBe('≈ 1,4 s por minuto')
    expect(perMinute(0.5)).toBe('≈ 30 s por minuto')
    expect(perMinute(null)).toBeNull()
  })
  it('shows the engine estimate for both enhancements together', () => {
    const html = renderToStaticMarkup(<PerformanceView info={info} settings={{ ...info.settings, upscale: true, interpolate: true }} table={table} busy={false} change={() => {}} />)
    expect(html).toContain('10 min por minuto de video')
  })
})
describe('Styles', () => {
  it('excludes unreviewed drafts from the new-video choices', () => {
    const base = { style_id: 'base', name: 'Base', version: '1', scope: 'owner' as const, origin: 'workspace' as const, formats: [] }
    expect(usableStyles([base, { ...base, style_id: 'draft', reviewed: false }, { ...base, style_id: 'reviewed', reviewed: true }]).map((s) => s.style_id)).toEqual(['base', 'reviewed'])
  })
  it('shows each pack and its review status', () => {
    const html = renderToStaticMarkup(<StyleCatalog styles={[{ style_id: 'ejemplo', name: 'Ejemplo', version: '1', scope: 'owner', origin: 'workspace', reviewed: false, formats: [{ format: 'hablado', label: 'Frente a cámara' }] }]} />)
    expect(html).toContain('Frente a cámara')
    expect(html).toContain('Sin revisar')
  })
  it('shows measured values, unavailable values, confidence and escaped evidence', () => {
    const html = renderToStaticMarkup(<ReferenceFields draft={{ kind: 'reference', style_id: 'demo', draft_dir: 'work/demo', warnings: [], fields: [
      { path: 'fps', value: 30, confidence: 'high', score: 1, evidence: '<marca>' },
      { path: 'color', value: null, confidence: 'none', score: 0, evidence: 'sin muestra' }
    ] }} />)
    expect(html).toContain('Alta')
    expect(html).toContain('No disponible')
    expect(html).toContain('&lt;marca&gt;')
    expect(html).not.toContain('<marca>')
  })
})
it('conveys the kept spans and time without inline CSS in the secure renderer', () => {
  const keep = [{ start: 0, end: 2 }, { start: 3, end: 8 }]
  const html = renderToStaticMarkup(<PreviewPlayer proxyUrl="bmedit-media://preview" draftUrl="bmedit-media://draft" keep={keep} draftKeep={keep} sourceDuration={8} fps={30} label="Vista previa" />)
  expect(html).toContain('data-vduration="7.00"')
  expect(html.match(/<rect class="keep"/g)).toHaveLength(2)
  expect(html).toContain('role="slider"')
  expect(html).not.toContain(' style=')
})
