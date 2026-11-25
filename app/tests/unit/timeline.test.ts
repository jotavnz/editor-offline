import { describe, expect, it } from 'vitest'
import { VirtualTimeline, complement, covered, normalize, previewKeep, subtract, vclock } from '../../src/renderer/lib/timeline'

describe('span helpers', () => {
  it('normalize sorts, merges, clamps and drops empty spans', () => {
    expect(normalize([{ start: 5, end: 6 }, { start: 0, end: 2 }, { start: 1.5, end: 3 }, { start: 4, end: 4 }, { start: 9, end: 12 }], 10)).toEqual([
      { start: 0, end: 3 },
      { start: 5, end: 6 },
      { start: 9, end: 10 }
    ])
  })
  it('complement and subtract', () => {
    expect(complement([{ start: 1, end: 2 }, { start: 3, end: 4 }], 5)).toEqual([
      { start: 0, end: 1 },
      { start: 2, end: 3 },
      { start: 4, end: 5 }
    ])
    expect(subtract([{ start: 0, end: 10 }], [{ start: 2, end: 3 }, { start: 9, end: 11 }])).toEqual([
      { start: 0, end: 2 },
      { start: 3, end: 9 }
    ])
    expect(covered({ start: 0, end: 10 }, [{ start: 0, end: 6 }])).toBeCloseTo(0.6)
  })
})

describe('previewKeep: the decisions not rendered yet, previewed now', () => {
  const keep = [{ start: 0, end: 2 }, { start: 3, end: 8 }] // the draft cut 2..3
  it('an accepted proposal that is not cut yet is removed; a rejected one that the draft cut is put back', () => {
    const k = previewKeep(keep, [{ start: 5, end: 6, status: 'accepted' }, { start: 2, end: 3, status: 'rejected' }], 8)
    expect(k).toEqual([
      { start: 0, end: 5 },
      { start: 6, end: 8 }
    ])
  })
  it('already applied decisions and undecided proposals change nothing', () => {
    expect(previewKeep(keep, [{ start: 2, end: 3, status: 'accepted' }, { start: 5, end: 6, status: 'proposed' }, { start: 6, end: 7, status: 'rejected' }], 8)).toEqual(keep)
  })
})

describe('VirtualTimeline', () => {
  const vt = new VirtualTimeline([{ start: 1, end: 3 }, { start: 5, end: 6 }, { start: 8, end: 10 }])
  it('maps source <-> virtual both ways', () => {
    expect(vt.duration).toBe(5)
    expect(vt.toVirtual(0)).toBe(0)
    expect(vt.toVirtual(2)).toBe(1)
    expect(vt.toVirtual(4)).toBe(2) // inside a cut: where the next span starts
    expect(vt.toVirtual(5.5)).toBe(2.5)
    expect(vt.toVirtual(99)).toBe(5)
    expect(vt.toSource(0)).toBe(1)
    expect(vt.toSource(2.5)).toBe(5.5)
    expect(vt.toSource(3)).toBe(8)
    expect(vt.toSource(5)).toBe(10)
    for (const v of [0.1, 1.9, 2.2, 3.3, 4.9]) expect(vt.toVirtual(vt.toSource(v))).toBeCloseTo(v, 9)
  })
  it('skipTarget jumps over every cut, one frame early, and reports the end', () => {
    const f = 1 / 30
    expect(vt.skipTarget(0)).toBe(1) // before the first kept span
    expect(vt.skipTarget(2)).toBeNull()
    expect(vt.skipTarget(3 - f / 2, f)).toBe(5)
    expect(vt.skipTarget(4)).toBe(5)
    expect(vt.skipTarget(6)).toBe(8)
    expect(vt.skipTarget(9.99, f)).toBe('end')
    expect(vt.indexAt(4)).toBe(-1)
    expect(vt.indexAt(5.2)).toBe(1)
    expect(new VirtualTimeline([]).skipTarget(0)).toBe('end')
  })
  it('stays cheap with a 10 min clip edited from ~1 500 words (hundreds of cuts)', () => {
    const spans = []
    let t = 0
    for (let i = 0; i < 450; i++) {
      spans.push({ start: t, end: t + 1.1 })
      t += 1.33
    }
    const big = new VirtualTimeline(spans)
    const t0 = performance.now()
    let n = 0
    for (let k = 0; k < 100_000; k++) {
      const s = (k * 0.006) % 600
      if (big.skipTarget(s, 1 / 30) !== null) n++
      big.toVirtual(s)
    }
    const ms = performance.now() - t0
    expect(n).toBeGreaterThan(0)
    expect(ms).toBeLessThan(250) // 200 000 lookups; a frame callback does 1-2
  })
  it('vclock', () => {
    expect(vclock(66.6)).toBe('1:06,6')
    expect(vclock(0)).toBe('0:00,0')
  })
})
