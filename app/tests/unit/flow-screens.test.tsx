import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { clipRefusal } from '../../src/renderer/screens/NewVideo'
import { ExportView, exportProblem } from '../../src/renderer/screens/Export'
import { ProcessingView, errorTitle } from '../../src/renderer/screens/Processing'
import { ReviewView } from '../../src/renderer/screens/Review'
import type { JobRec } from '../../src/renderer/lib/jobs'
import type { ProjectView } from '../../src/shared/ipc'

const noop = () => undefined
const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'
const job = (over: Partial<JobRec> = {}): JobRec => ({
  job_id: 'j1', slug: 'mi-video', kind: 'new', project_id: null, state: 'running', step: 'transcribe', pct: 8, elapsed_s: 5, stageStart: { import: 0, transcribe: 2 },
  device: 'gpu', devices: { transcribe: 'gpu' }, error: null, result: null, gpuFallback: false, ...over
})
const proc = (jobs: JobRec[], over = {}) => renderToStaticMarkup(<ProcessingView jobs={jobs} selected={null} onSelect={noop} onCancel={async () => undefined} onDismiss={noop} now={() => 0} {...over} />)

describe('ProcessingView', () => {
  it('shows stage rows with progress bars (native progressbar), time, device and a cancel button', () => {
    const html = proc([job()])
    expect(html).toContain('Procesando mi-video')
    expect(html).toContain('data-testid="stage-transcribe"')
    expect(html).toContain('data-status="run"')
    expect(html).toContain('<progress')
    expect(html).toContain('Tarjeta de video')
    expect(html).toContain('data-testid="cancel-job"')
    expect(html).toContain('data-testid="cancel-dialog"')
    expect(html).toContain('Sí, cancelar')
    expect(html).not.toContain(' style=')
  })
  it('error state sits inside the block with a plain title and a way out', () => {
    const html = proc([job({ state: 'error', error: { code: 'E_DISK_FULL', message: 'No hay espacio en el disco.' } })])
    expect(html).toContain('role="alert"')
    expect(html).toContain('No hay espacio en el disco')
    expect(html).toContain('Empezar de nuevo')
    expect(html).not.toContain('data-testid="cancel-job"')
    expect(errorTitle('E_MEDIA')).toMatch(/video/)
    expect(errorTitle('E_ENGINE_DOWN')).toMatch(/motor/)
    expect(errorTitle('E_RARO')).toBe('Falló el procesamiento')
  })
  it('done: link to the review; GPU to CPU fallback is a notice, not an error', () => {
    const html = proc([job({ state: 'done', pct: 100, project_id: UUID, gpuFallback: true, result: { project_id: UUID, status: 'draft', owner: 'a', slug: 'x', report: null, draft: 'd', checks: [], warnings: [], duration_in: 1, duration_out: 1, mode: 'auto', fallbacks: ['render: h264_amf fallo; se repitio en CPU (libx264)'] } })])
    expect(html).toContain(`href="#/proyecto/${UUID}"`)
    expect(html).toContain('data-testid="gpu-fallback"')
    expect(html).toContain('se usó el procesador')
  })
  it('cancelled and empty states', () => {
    expect(proc([job({ state: 'cancelled' })])).toContain('data-testid="job-cancelled"')
    expect(proc([])).toContain('No hay videos en proceso')
  })
  it('renders hostile video names as text', () => {
    const html = proc([job({ slug: '<img src=x onerror=alert(1)>' })])
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
  })
})

const view = (over: Partial<ProjectView> = {}): ProjectView => ({
  project_id: UUID, owner: 'cliente-demo', slug: 'mi-video', format: 'hablado', status: 'draft', style: { pack: 'base', version: '1' }, created: '2026-11-25',
  keep_count: 2, cut_count: 2, proposal_count: 1, checks: [{ check: 'loudness', status: 'ok', detail: '-14.0 LUFS' }, { check: 'safe_zone', status: 'warn', detail: 'cerca del borde' }],
  warnings: ['aviso uno'], timings: {}, draft: { rel: 'c/work/draft.mp4', media_url: 'bmedit-media://aaaaaaaaaaaaaaaaaaaaaaaa' }, final: null, report: null,
  poster_url: 'bmedit-media://bbbbbbbbbbbbbbbbbbbbbbbb', duration_in: 8, duration_out: 6.2, needs_render: false, fallbacks: [],
  routing: { mode: 'auto', label: 'Automatico', devices: { transcribe: 'gpu', export: 'cpu' } }, hook: { source: 'auto', text: 'Hola amigos', candidates: [{ text: 'Hola amigos', score: 72, reason: 'corta y concreta', start: 0.1, end: 1 }, { text: 'Hoy hablamos de videos', score: 61, reason: 'tema', start: 3.1, end: 4.5 }] },
  hook_on_screen: true, keep: [{ start: 0, end: 2 }, { start: 3, end: 8 }], source: { duration: 8, fps: 30, w: 360, h: 640 },
  decisions: [{ stage: 'cuts', kind: 'silence', start: 2, end: 3, reason: 'silence 0.9s', confidence: 1, status: 'applied' }],
  proposals: [{ id: 'p1', kind: 'filler', start: 3.46, end: 3.77, reason: 'muletilla "este,"', confidence: 0.7, status: 'proposed' }],
  cuts: [], contact_sheet: [{ t: 0, media_url: 'bmedit-media://cccccccccccccccccccccccc' }, { t: 3, media_url: 'bmedit-media://dddddddddddddddddddddddd' }],
  ...over
})
const rev = (v: ProjectView, over = {}) => renderToStaticMarkup(<ReviewView project={v} busy={false} error={null} onDecide={noop} onRerender={noop} {...over} />)

describe('ReviewView', () => {
  it('renders the engine data natively: player, verdict, rules with icon + text, contact sheet, proposals, summary', () => {
    const html = rev(view())
    expect(html).toContain('<video')
    expect(html).toContain('src="bmedit-media://aaaaaaaaaaaaaaaaaaaaaaaa"')
    expect(html).toContain('poster="bmedit-media://bbbbbbbbbbbbbbbbbbbbbbbb"')
    expect(html).toContain('Listo para exportar, con 1 advertencia')
    expect(html).toContain('Volumen')
    expect(html).toContain('Cumple')
    expect(html).toContain('Atención')
    expect(html).toContain('data-testid="contact-sheet"')
    expect(html.match(/data-testid="contact-frame"/g)).toHaveLength(2)
    expect(html).toContain('data-testid="proposal"')
    expect(html).toContain('Aceptar corte')
    expect(html).toContain('Rechazar')
    expect(html).toContain('Hola amigos')
    expect(html).toContain('Vista previa de cortes')
    expect(html.match(/data-testid="hook-choice"/g)).toHaveLength(2)
    expect(html).toContain('href="#/proyecto/' + UUID + '/exportar"')
    expect(html).not.toContain('<iframe')
    expect(html).not.toContain(' style=')
  })
  it('an accepted proposal asks to re-render and blocks approving until then', () => {
    const html = rev(view({ needs_render: true, proposals: [{ ...view().proposals[0]!, status: 'accepted' }] }))
    expect(html).toContain('data-testid="rerender"')
    expect(html).toContain('Hay decisiones nuevas sin aplicar')
    expect(html).toMatch(/<button[^>]*disabled[^>]*data-testid="approve"/)
  })
  it('a failing rule blocks the export (disabled button, reason visible)', () => {
    const html = rev(view({ checks: [{ check: 'loudness', status: 'fail', detail: '-20 LUFS' }] }))
    expect(html).toContain('No se puede exportar')
    expect(html).toMatch(/<button[^>]*disabled[^>]*data-testid="approve"/)
  })
  it('still processing: waiting notice and no player', () => {
    const html = rev(view({ status: 'processing', draft: null }))
    expect(html).toContain('data-testid="review-waiting"')
    expect(html).not.toContain('<video')
  })
  it('GPU to CPU fallback is shown as a notice', () => {
    expect(rev(view({ fallbacks: ['render: h264_amf fallo; se repitio en CPU (libx264)'] }))).toContain('data-testid="gpu-fallback"')
  })
  it('hostile transcript text, reasons and hooks are rendered as text, never as HTML', () => {
    const evil = '<img src=x onerror=alert(1)>'
    const html = rev(view({
      hook: { source: 'manual', text: evil, candidates: [{ text: evil, score: 50, reason: evil }] },
      proposals: [{ id: 'p1', kind: evil, start: 1, end: 2, reason: evil, confidence: 0.6, status: 'proposed' }],
      decisions: [{ stage: 'cuts', kind: evil, reason: evil, status: 'applied' }],
      warnings: [evil],
      slug: evil
    }))
    expect(html).not.toContain('<img src=x')
    expect(html).toContain('&lt;img src=x')
  })
})

describe('ExportView', () => {
  const exp = (phase: 'idle' | 'working' | 'done', over = {}) =>
    renderToStaticMarkup(<ExportView project={view()} phase={phase} error={null} result={null} onExport={noop} {...over} />)
  it('idle: shows the destination (relative), what will be created and the export button', () => {
    const html = exp('idle')
    expect(html).toContain('data-testid="export-now"')
    expect(html).toContain('mi-video.mp4')
    expect(html).toContain('Cuadros por segundo')
    expect(html).toContain('Resolución')
    expect(html).toContain('Perfil')
    expect(html).toContain('cortes.json')
    expect(html).not.toMatch(/[A-Za-z]:[\\/]/)
  })
  it('working: says the confirmation is waiting in the native dialog', () => {
    const html = exp('working')
    expect(html).toContain('Esperando tu confirmación')
    expect(html).toContain('data-testid="export-working"')
  })
  it('declined, disk full and unknown errors have their own plain messages', () => {
    expect(exportProblem({ code: 'E_APPROVAL_REQUIRED', message: 'x' })).toMatchObject({ tone: 'warn', title: 'No se exportó nada' })
    expect(exportProblem({ code: 'E_DISK_FULL', message: 'x' })).toMatchObject({ tone: 'bad' })
    expect(exportProblem({ code: 'E_RARO', message: 'texto del motor' }).text).toBe('texto del motor')
    expect(exp('idle', { error: { code: 'E_APPROVAL_REQUIRED', message: 'x' } })).toContain('data-testid="export-problem"')
  })
  it('done: result with next steps, the final video and a way back', () => {
    const html = exp('done', { result: { final: { rel: 'clientes/a/videos/x/final/mi-video.mp4', media_url: 'bmedit-media://eeeeeeeeeeeeeeeeeeeeeeee' }, package: { rel: 'clientes/a/videos/x/final/mi-video-paquete' } } })
    expect(html).toContain('data-testid="export-done"')
    expect(html).toContain('Qué sigue')
    expect(html).toContain('data-testid="back-library"')
  })
  it('a project that is not a draft shows why it cannot be exported', () => {
    const html = renderToStaticMarkup(<ExportView project={view({ status: 'processing' })} phase="idle" error={null} result={null} onExport={noop} />)
    expect(html).toContain('data-testid="export-not-ready"')
    expect(html).toMatch(/<button[^>]*disabled[^>]*data-testid="export-now"/)
  })
})

describe('clip refusals in plain language', () => {
  it('a file that is not a video says so; other codes pass the engine message', () => {
    expect(clipRefusal({ name: 'a.mp4', error: { code: 'E_MEDIA', message: 'ffprobe fallo' } })).toMatch(/no es un video/)
    expect(clipRefusal({ name: 'a.txt', error: { code: 'E_PATH', message: 'tipo de archivo no permitido' } })).toBe('tipo de archivo no permitido')
  })
})
