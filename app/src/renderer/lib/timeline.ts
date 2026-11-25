// Virtual timeline of the review preview (ADR-005 option A; calculation in the spirit of dawn-cut's sync.ts/timeline.ts, written
// here from scratch). The proxy plays the SOURCE clip; the kept spans say what the final video keeps. The player jumps over the gaps,
// so the person hears and sees the edit without a new render. Pure and unit tested; all searches are binary (10 min, 1 500 words,
// hundreds of cuts stay cheap per frame).

export interface Span {
  start: number
  end: number
}

const EPS = 1e-6

/** Sorted, merged, clamped to [0, duration], without empty spans. */
export function normalize(spans: readonly Span[], duration = Infinity): Span[] {
  const s = spans
    .map((x) => ({ start: Math.max(0, Math.min(x.start, duration)), end: Math.max(0, Math.min(x.end, duration)) }))
    .filter((x) => Number.isFinite(x.start) && Number.isFinite(x.end) && x.end - x.start > EPS)
    .sort((a, b) => a.start - b.start)
  const out: Span[] = []
  for (const x of s) {
    const last = out[out.length - 1]
    if (last && x.start <= last.end + EPS) last.end = Math.max(last.end, x.end)
    else out.push({ ...x })
  }
  return out
}

/** Complement of `spans` inside [0, duration]. */
export function complement(spans: readonly Span[], duration: number): Span[] {
  const out: Span[] = []
  let t = 0
  for (const x of normalize(spans, duration)) {
    if (x.start - t > EPS) out.push({ start: t, end: x.start })
    t = x.end
  }
  if (duration - t > EPS) out.push({ start: t, end: duration })
  return out
}

export function subtract(spans: readonly Span[], remove: readonly Span[]): Span[] {
  let cur = normalize(spans)
  for (const r of normalize(remove)) {
    const next: Span[] = []
    for (const x of cur) {
      if (r.end <= x.start || r.start >= x.end) next.push(x)
      else {
        if (r.start > x.start) next.push({ start: x.start, end: r.start })
        if (r.end < x.end) next.push({ start: r.end, end: x.end })
      }
    }
    cur = next
  }
  return cur.filter((x) => x.end - x.start > EPS)
}

/** Share of `x` covered by `spans` (0..1). */
export function covered(x: Span, spans: readonly Span[]): number {
  const len = Math.max(EPS, x.end - x.start)
  let c = 0
  for (const s of spans) c += Math.max(0, Math.min(x.end, s.end) - Math.max(x.start, s.start))
  return Math.min(1, c / len)
}

export interface ProposalLike extends Span {
  status: string
}

/**
 * What the next re-render will keep, previewed now. Starts from the engine's kept spans (the draft) and applies the decisions not
 * yet rendered: an accepted proposal that is not cut yet is removed; a rejected one that the draft cut (>= 60 %, the engine's rule
 * in serve._needs_render) is put back. The engine stays the authority: the re-render recomputes everything.
 */
export function previewKeep(keep: readonly Span[], proposals: readonly ProposalLike[], duration: number): Span[] {
  const k = normalize(keep, duration)
  const cuts = complement(k, duration)
  const add: Span[] = []
  const remove: Span[] = []
  for (const p of proposals) {
    const applied = covered(p, cuts) >= 0.6
    if (p.status === 'accepted' && !applied) remove.push(p)
    else if (p.status === 'rejected' && applied) add.push(p)
  }
  return subtract(normalize([...k, ...add], duration), remove)
}

function lastAtOrBefore(starts: Float64Array, t: number): number {
  let lo = 0
  let hi = starts.length - 1
  let ans = -1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (starts[mid]! <= t + EPS) {
      ans = mid
      lo = mid + 1
    } else hi = mid - 1
  }
  return ans
}

/** Maps source time <-> virtual (edited) time over sorted kept spans. */
export class VirtualTimeline {
  readonly spans: Span[]
  readonly duration: number
  private readonly starts: Float64Array
  private readonly offsets: Float64Array

  constructor(spans: readonly Span[]) {
    this.spans = normalize(spans)
    this.starts = new Float64Array(this.spans.map((s) => s.start))
    this.offsets = new Float64Array(this.spans.length)
    let acc = 0
    this.spans.forEach((s, i) => {
      this.offsets[i] = acc
      acc += s.end - s.start
    })
    this.duration = acc
  }

  /** Index of the kept span containing source time t, or -1 when t is in a cut. */
  indexAt(t: number): number {
    const i = lastAtOrBefore(this.starts, t)
    return i >= 0 && t < this.spans[i]!.end - EPS ? i : -1
  }

  /** Source -> virtual. A time inside a cut maps to where the next kept span starts. */
  toVirtual(t: number): number {
    const i = lastAtOrBefore(this.starts, t)
    if (i < 0) return 0
    const s = this.spans[i]!
    return this.offsets[i]! + Math.min(Math.max(0, t - s.start), s.end - s.start)
  }

  /** Virtual -> source. */
  toSource(v: number): number {
    if (!this.spans.length) return 0
    const x = Math.max(0, Math.min(v, this.duration))
    let lo = 0
    let hi = this.spans.length - 1
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1
      if (this.offsets[mid]! <= x + EPS) lo = mid
      else hi = mid - 1
    }
    const s = this.spans[lo]!
    return Math.min(s.end, s.start + (x - this.offsets[lo]!))
  }

  /**
   * Where the player must jump from source time t, or null to keep playing. `lead` is how early (seconds) the jump is taken before
   * a span ends (one frame, so the cut frame is never shown). Returns `end` when nothing is kept after t.
   */
  skipTarget(t: number, lead = 0): number | 'end' | null {
    if (!this.spans.length) return 'end'
    const i = lastAtOrBefore(this.starts, t)
    if (i >= 0 && t < this.spans[i]!.end - lead - EPS) return null
    const next = this.spans[i + 1]
    if (!next) return 'end'
    return next.start
  }

  /** The kept span index for a virtual time (for the timeline bar). */
  indexAtVirtual(v: number): number {
    return this.indexAt(this.toSource(v))
  }
}

/** m:ss,s clock of a virtual time. */
export function vclock(s: number): string {
  const t = Math.max(0, s)
  const m = Math.floor(t / 60)
  return `${m}:${(t - m * 60).toFixed(1).padStart(4, '0').replace('.', ',')}`
}
