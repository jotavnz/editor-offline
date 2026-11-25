// Pure review logic: traffic light, labels and the summary of what the program did. Everything comes from the engine's project data.
import type { CheckItem, DecisionItem, ProposalItem } from '../../shared/ipc'

export type Tone = 'ok' | 'warn' | 'bad'
const TONE: Record<string, Tone> = { ok: 'ok', warn: 'warn', fail: 'bad' }
export const toneOf = (status: string): Tone => (Object.prototype.hasOwnProperty.call(TONE, status) ? TONE[status]! : 'warn')
export const RESULT_WORD: Record<Tone, string> = { ok: 'Cumple', warn: 'Atención', bad: 'Error' }

const CHECK_LABEL: Record<string, string> = {
  loudness: 'Volumen',
  true_peak: 'Pico de audio',
  silences: 'Sin silencios largos',
  duration: 'Duración del video',
  safe_zone: 'Subtítulos dentro de la zona segura',
  corrections: 'Correcciones de imagen y voz',
  sfx: 'Sonidos del estilo'
}
export const checkLabel = (id: string): string => (Object.prototype.hasOwnProperty.call(CHECK_LABEL, id) ? CHECK_LABEL[id]! : id)

export interface Verdict {
  tone: Tone
  title: string
  detail: string
  blocks: boolean
}

export function verdict(checks: readonly CheckItem[]): Verdict {
  const bad = checks.filter((c) => c.status === 'fail').length
  const warn = checks.filter((c) => c.status === 'warn').length
  const ok = checks.length - bad - warn
  if (bad > 0)
    return { tone: 'bad', title: `No se puede exportar: ${bad === 1 ? '1 regla no se cumple' : `${bad} reglas no se cumplen`}`, detail: 'Una regla en rojo bloquea la exportación hasta que se corrija.', blocks: true }
  if (warn > 0)
    return {
      tone: 'warn',
      title: `Listo para exportar, con ${warn === 1 ? '1 advertencia' : `${warn} advertencias`}`,
      detail: `${ok} ${ok === 1 ? 'regla cumple' : 'reglas cumplen'} y ${warn} pide${warn === 1 ? '' : 'n'} tu atención. Puedes aprobar con advertencias.`,
      blocks: false
    }
  return { tone: 'ok', title: 'Listo para exportar', detail: checks.length ? `Las ${checks.length} reglas del estilo se cumplen.` : 'No hay reglas medidas para este video.', blocks: false }
}

/** m:ss,s for a second mark. */
export function mark(s: number | undefined): string {
  if (s === undefined || !Number.isFinite(s)) return ''
  const t = Math.max(0, s)
  const m = Math.floor(t / 60)
  return `${m}:${(t - m * 60).toFixed(1).padStart(4, '0').replace('.', ',')}`
}

const STAGE_LABEL: Record<string, string> = { cuts: 'Corte', highlights: 'Resaltado', quality: 'Corrección', sfx: 'Sonido' }
export const stageLabel = (s: string): string => (Object.prototype.hasOwnProperty.call(STAGE_LABEL, s) ? STAGE_LABEL[s]! : s)
const STATUS_LABEL: Record<string, string> = { applied: 'Aplicado', proposed: 'Propuesto', rejected: 'Rechazado', off: 'Apagado', 'not needed': 'No hizo falta' }
export const decisionStatus = (s: string): string => (Object.prototype.hasOwnProperty.call(STATUS_LABEL, s) ? STATUS_LABEL[s]! : s)

export interface Summary {
  cuts: number
  proposed: number
  highlights: number
  sfx: number
  corrections: number
}

export function summarize(decisions: readonly DecisionItem[]): Summary {
  const s: Summary = { cuts: 0, proposed: 0, highlights: 0, sfx: 0, corrections: 0 }
  for (const d of decisions) {
    if (d.stage === 'cuts' && d.status === 'applied') s.cuts++
    else if (d.stage === 'cuts' && d.status === 'proposed') s.proposed++
    else if (d.stage === 'highlights') s.highlights++
    else if (d.stage === 'sfx' && d.status === 'applied') s.sfx++
    else if (d.stage === 'quality' && d.status === 'applied') s.corrections++
  }
  return s
}

export const proposalState = (p: ProposalItem): string => (p.status === 'accepted' ? 'Aceptada' : p.status === 'rejected' ? 'Rechazada' : 'Por decidir')
