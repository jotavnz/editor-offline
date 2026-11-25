// Phase 3 (3.2): small pure helpers of the editor screen (unit tested).
import type { EditWord, WordState } from '../../shared/ipc'

export const WORD_STATE_LABEL: Record<WordState, string> = {
  kept: 'se queda',
  cut: 'cortada por el programa',
  cut_manual: 'cortada por ti',
  proposed: 'corte dudoso sin decidir',
  restored: 'recuperada'
}

/** CSS classes of a word: its state, whether it was corrected and whether it is the selected one. */
export function wordClass(w: EditWord, selected: boolean): string {
  return ['w', w.state, w.edited ? 'edited' : '', selected ? 'sel' : ''].filter(Boolean).join(' ')
}

/** First and last index of the words whose middle lies inside [a, b] (source seconds); null when none does. */
export function wordsInRange(words: readonly EditWord[], a: number, b: number): [number, number] | null {
  let first = -1
  let last = -1
  for (const w of words) {
    const m = (w.start + w.end) / 2
    if (m >= a && m <= b) {
      if (first < 0) first = w.i
      last = w.i
    }
  }
  return first < 0 ? null : [first, last]
}
