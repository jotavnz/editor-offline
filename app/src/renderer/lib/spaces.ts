// Task 3.W1: what the page checks before asking (the engine checks again and is the authority).
import { WS_LABEL_MAX } from '../../shared/ipc'

const BAD = /[\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Zl}\p{Zp}]/u

/** null when the workspace name is fine; otherwise a short message for the person. */
export function checkWsLabel(label: string): string | null {
  const s = label.trim()
  if (!s) return 'Escribe un nombre para el espacio.'
  if (s.length > WS_LABEL_MAX) return `El nombre admite hasta ${WS_LABEL_MAX} caracteres.`
  if (BAD.test(s)) return 'El nombre tiene caracteres no permitidos.'
  return null
}

/** Engine messages start in lower case and without a final stop; shown as a sentence. */
export const sentence = (msg: string): string => {
  const s = msg.trim()
  if (!s) return s
  const t = s[0]!.toLocaleUpperCase('es') + s.slice(1)
  return /[.!?…]$/.test(t) ? t : `${t}.`
}
