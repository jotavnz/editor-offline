import { describe, expect, it } from 'vitest'
import { wordClass, wordsInRange, WORD_STATE_LABEL } from '../../src/renderer/lib/editor'
import { RENDERER_PARAMS, WORD_STATES, type EditWord } from '../../src/shared/ipc'
import { check } from '../../src/shared/validate'

const W = (i: number, start: number, end: number, state: EditWord['state'] = 'kept'): EditWord => ({ i, text: `w${i}`, start, end, state, edited: false })
const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'

describe('editor helpers (3.2)', () => {
  it('wordsInRange takes the words whose middle lies inside the marks', () => {
    const ws = [W(0, 0, 1), W(1, 1, 2), W(2, 2, 3), W(3, 3, 4)]
    expect(wordsInRange(ws, 0.9, 2.6)).toEqual([1, 2])
    expect(wordsInRange(ws, 0.2, 0.3)).toBeNull()
  })
  it('wordClass carries state, correction and selection; every state has a label', () => {
    expect(wordClass({ ...W(0, 0, 1, 'cut_manual'), edited: true }, true)).toBe('w cut_manual edited sel')
    for (const s of WORD_STATES) expect(WORD_STATE_LABEL[s]).toBeTruthy()
  })
})

describe('edit.apply schema (closed)', () => {
  const ok = (ops: unknown) => check(RENDERER_PARAMS['edit.apply'], { project_id: UUID, base_rev: 0, ops }).ok
  it('accepts the three ops', () => {
    expect(ok([{ op: 'words.cut', from: 0, to: 3 }, { op: 'words.restore', from: 1, to: 1 }, { op: 'word.text', i: 2, text: 'Rasasi' }])).toBe(true)
  })
  it('refuses empty lists, unknown ops, extra keys, paths, control characters and long texts', () => {
    for (const ops of [[], [{ op: 'drop' }], [{ op: 'words.cut', from: 0, to: 1, path: 'C:/x' }], [{ op: 'word.text', i: 0, text: 'a\nb' }],
      [{ op: 'word.text', i: 0, text: 'x'.repeat(61) }], [{ op: 'words.cut', from: -1, to: 2 }], [{ op: 'words.cut', from: '0', to: 1 }], 'x',
      Array.from({ length: 201 }, () => ({ op: 'words.cut', from: 0, to: 0 }))])
      expect(ok(ops)).toBe(false)
    expect(check(RENDERER_PARAMS['edit.apply'], { project_id: '../x', base_rev: 0, ops: [{ op: 'words.cut', from: 0, to: 0 }] }).ok).toBe(false)
  })
})

describe('project.exact schema (3.4)', () => {
  it('accepts a start and up to 5 s; refuses negatives, longer views and extra keys', () => {
    const v = RENDERER_PARAMS['project.exact']
    expect(check(v, { project_id: UUID, start: 1.5 }).ok).toBe(true)
    expect(check(v, { project_id: UUID, start: 0, duration: 5 }).ok).toBe(true)
    for (const bad of [{ project_id: UUID, start: -1 }, { project_id: UUID, start: 0, duration: 6 }, { project_id: UUID, start: 0, path: 'C:/x' }, { project_id: UUID }])
      expect(check(v, bad).ok).toBe(false)
  })
})
