import { useEffect, useState } from 'react'
import type { Mode, PerformanceTable, SettingsView, SystemInfo } from '../../shared/ipc'
import { Notice } from '../components/Notice'
import { deviceLabel } from '../lib/jobs'

type Api = Window['bmedit']
type Changes = Parameters<Api['settingsSet']>[0]
const descriptions: Record<Mode, string> = {
  auto: 'Recomendado. Usa la GPU donde rinde más y reparte el resto.',
  split: 'Trabajan a la vez: la GPU transcribe mientras la CPU prepara y exporta.',
  gpu_first: 'Todo lo posible a la tarjeta. Deja la PC libre para trabajar en otra cosa.',
  cpu_only: 'Sin tarjeta. Para PCs sin GPU compatible o si algo falla.'
}

const DEVICE_CHIP: Record<string, string> = { gpu: 'GPU', cpu: 'CPU', 'cpu+gpu': 'CPU + GPU', off: 'Apagado' }

/** Seconds of work per minute of video, from the engine's median real-time factor (local log). */
export function perMinute(rtf: number | null | undefined): string | null {
  if (rtf == null || !Number.isFinite(rtf)) return null
  const s = rtf * 60
  return `≈ ${s < 10 ? s.toFixed(1).replace('.', ',') : Math.round(s)} s por minuto`
}
export interface ModelRow { id: string; name: string; use: string; installed: boolean; required: boolean }

/** What the engine detected (system.info backends, perf.table quality); nothing is assumed by the page. */
export function modelRows(info: SystemInfo, quality: PerformanceTable['quality']): ModelRow[] {
  const b = info.hardware.backends
  return [
    { id: 'whisper-cpu', name: 'Transcripción · CPU', use: 'Convierte la voz en texto con el procesador', installed: b['faster-whisper-cpu'] === true, required: b['whisper-cpp-vulkan'] !== true },
    { id: 'whisper-gpu', name: 'Transcripción · GPU', use: 'La misma transcripción en la tarjeta de video (Vulkan)', installed: b['whisper-cpp-vulkan'] === true, required: false },
    { id: 'deepfilter', name: 'Limpieza de voz', use: 'Quita ruido de fondo cuando se mide', installed: b['deepfilternet'] === true, required: false },
    { id: 'upscale', name: 'Calidad máxima · escalar', use: 'Real-ESRGAN, opcional', installed: quality.upscale, required: false },
    { id: 'interpolate', name: 'Calidad máxima · interpolar', use: 'RIFE, opcional', installed: quality.interpolate, required: false }
  ]
}

export function PerformanceView({ info, settings, table, busy, change }: {
  info: SystemInfo; settings: SettingsView['settings']; table: PerformanceTable; busy: boolean; change: (p: Changes) => void
}) {
  const quality = table.quality
  const time = (s: number) => s < 60 ? `${Math.round(s)} s` : `${Math.round(s / 60)} min`
  const estimate = settings.upscale && settings.interpolate ? quality.estimate_both_s
    : settings.upscale ? quality.estimate_upscale_s : settings.interpolate ? quality.estimate_interpolate_s : null
  const models = modelRows(info, quality)
  const missing = models.filter((m) => m.required && !m.installed)
  const detected = [info.hardware.cpu.name, ...info.hardware.gpus].filter(Boolean).join(' · ')
  return <>
    <section className="card spaced" aria-label="Modelos y herramientas" data-testid="models">
      <h2 className="sh pad-h">Modelos y herramientas en esta PC</h2>
      {missing.length ? <div className="pad-h">
        <Notice tone="warn" title={`Falta ${missing.map((m) => `«${m.name}»`).join(' y ')}`} testId="model-missing">
          Sin internet no se puede bajar. Cópialo a la carpeta de modelos del motor y vuelve a abrir el programa.
        </Notice></div> : null}
      <div className="table-scroll"><table className="perf-table">
        <caption className="sr">Modelos y herramientas locales</caption>
        <thead><tr><th>Modelo</th><th>Para qué sirve</th><th>Estado</th></tr></thead>
        <tbody>{models.map((m) => <tr key={m.id} data-testid={`model-${m.id}`}>
          <th scope="row">{m.name}</th><td>{m.use}</td>
          <td>{m.installed ? <span className="chip ok">✓ Instalado</span> : m.required ? <span className="chip bad">✕ Falta modelo</span> : <span className="chip">No instalado</span>}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
    <section className="card cardp spaced">
      <div className="preview-heading"><span className="sh">Rendimiento · reparto entre procesador (CPU) y tarjeta de video (GPU)</span>
        {detected ? <span className="chip acc" data-testid="hw-detected">Detectado: {detected}</span> : null}</div>
      <fieldset disabled={busy} className="mode-picker"><legend className="sr">Modo de rendimiento</legend>
        <div className="mode-grid">{info.modes.map((m) => <label key={m.id} className="mode-card">
          <input type="radio" name="mode" checked={settings.performance_mode === m.id} onChange={() => change({ performance_mode: m.id })} data-testid={`perf-mode-${m.id}`} />
          <span><b>{m.label}</b><small>{descriptions[m.id]}</small></span>
        </label>)}</div>
      </fieldset>
      <div className="table-scroll"><table className="perf-table">
        <caption className="sr">Qué dispositivo hace cada tarea según el modo elegido</caption>
        <thead><tr><th>Tarea</th><th>Lo hace</th><th>Medido en esta PC</th></tr></thead>
        <tbody data-testid="perf-rows">{table.rows.map((r) => <tr key={r.task}>
          <th scope="row">{r.label}</th><td><span className={`chip ${r.device === 'off' ? '' : r.device.includes('gpu') ? 'acc' : ''}`} title={deviceLabel(r.device)}>{DEVICE_CHIP[r.device] ?? r.device}</span>
            {r.backend && r.backend !== r.device ? <small>{r.backend}</small> : null}{r.note ? <small>{r.note}</small> : null}</td>
          <td>{perMinute(r.measured_rtf) ?? r.measured ?? '⚠ falta medir'}</td>
        </tr>)}</tbody>
      </table></div>
      <label className="parallel">Videos procesándose a la vez
        <select disabled={busy} value={settings.parallel_videos} onChange={(e) => change({ parallel_videos: Number(e.target.value) })} data-testid="perf-parallel">
          {[1, 2, 3].map((n) => <option key={n}>{n}</option>)}
        </select>
        <small>Con 2 o más, mientras uno se transcribe otro se exporta.</small>
      </label>
    </section>
    <div className="perf-detail">
      <section className="card cardp"><h2 className="sh">Hardware detectado</h2>
        <dl className="kv">
          <dt>Procesador</dt><dd>{info.hardware.cpu.name}{info.hardware.cpu.threads ? ` · ${info.hardware.cpu.threads} hilos` : ''}</dd>
          <dt>Memoria</dt><dd>{info.hardware.ram_gb == null ? 'No disponible' : `${info.hardware.ram_gb} GB`}</dd>
          <dt>Tarjeta de video</dt><dd>{info.hardware.gpus.join(', ') || 'No detectada'}</dd>
          <dt>Codificadores</dt><dd>{info.hardware.encoders.join(', ') || 'No disponibles'}</dd>
        </dl>
      </section>
      <section className="card cardp"><h2 className="sh">Calidad máxima</h2>
        <fieldset disabled={busy} className="quality-options">
          <label className="chk"><input type="checkbox" checked={settings.upscale ?? false} disabled={!quality.upscale && !settings.upscale}
            onChange={(e) => change({ upscale: e.target.checked })} data-testid="quality-upscale" />
            <span><b>Escalar con Real-ESRGAN</b><small>Para clips de menos de 1080p sin caras en primer plano. Puede suavizar la piel.</small>
            <small>{quality.upscale ? `Estimado: ${time(quality.estimate_upscale_s)} por minuto a 30 fps.` : 'Requiere el modelo y una GPU compatible.'}</small></span>
          </label>
          <label className="chk"><input type="checkbox" checked={settings.interpolate ?? false} disabled={!quality.interpolate && !settings.interpolate}
            onChange={(e) => change({ interpolate: e.target.checked })} data-testid="quality-interpolate" />
            <span><b>Interpolar con RIFE</b><small>Para cámara lenta. Revisa las manos y el pelo cuando haya movimiento rápido.</small>
            <small>{quality.interpolate ? `Estimado: ${time(quality.estimate_interpolate_s)} por minuto a 30 fps.` : 'Requiere el modelo y una GPU compatible.'}</small></span>
          </label>
        </fieldset>
        {estimate != null ? <p role="status" className="note">Tiempo adicional estimado con esta selección: {time(estimate)} por minuto de video a 30 fps (medido en una RX 6800 XT; una tarjeta más lenta tarda más). Apagado por defecto.</p> : null}
      </section>
    </div>
  </>
}

export function PerformanceScreen() {
  const [info, setInfo] = useState<SystemInfo | null>(null)
  const [settings, setSettings] = useState<SettingsView['settings'] | null>(null)
  const [table, setTable] = useState<PerformanceTable | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let active = true
    setError('')
    setBusy(true)
    void (async () => {
      const r = await window.bmedit.systemInfo()
      if (!active) return
      if (!r.ok) { setError(r.error.message); setBusy(false); return }
      const rows = await window.bmedit.perfTable(r.value.settings.performance_mode)
      if (!active) return
      setInfo(r.value)
      setSettings(r.value.settings)
      if (rows.ok) setTable(rows.value)
      else { setTable(null); setError(rows.error.message) }
      setBusy(false)
    })()
    return () => { active = false }
  }, [revision])
  async function change(p: Changes) {
    setBusy(true)
    setError('')
    const r = await window.bmedit.settingsSet(p)
    if (!r.ok) { setError(r.error.message); setBusy(false); return }
    const rows = await window.bmedit.perfTable(r.value.settings.performance_mode)
    setSettings(r.value.settings)
    if (rows.ok) setTable(rows.value)
    else { setTable(null); setError(rows.error.message) }
    setBusy(false)
  }
  return <div className="pad" data-testid="screen-settings">
    <div className="head"><div><h1 tabIndex={-1} data-testid="screen-title">Ajustes</h1><p>Rendimiento del motor en esta PC</p></div></div>
    {error ? <Notice tone="bad" alert title="No se pudo completar la consulta" actions={<button type="button" className="btn sm" onClick={() => setRevision((n) => n + 1)}>Reintentar</button>}>{error}</Notice> : null}
    {info && settings && table ? <PerformanceView info={info} settings={settings} table={table} busy={busy} change={(p) => void change(p)} />
      : !error ? <p role="status">Consultando los dispositivos y sus mediciones…</p> : null}
  </div>
}
