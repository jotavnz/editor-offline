// Review preview (task 2.4, ADR-005 option A): the 540p proxy of the SOURCE plays inside a virtual timeline that jumps over the cuts
// (requestVideoFrameCallback, one frame early), so accepting or rejecting a doubtful cut is heard and seen at once, before any
// re-render. Optional before/after curtain: the real draft (after) over the proxy (before), synced to the same moment.
// The numbers it measures (jumps, worst landing time, dropped frames) are written on the element as data-* for the smoke test.
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { VirtualTimeline, vclock, type Span } from '../lib/timeline'

type VideoWithRvfc = HTMLVideoElement & {
  requestVideoFrameCallback?: (cb: (now: number, meta: { mediaTime: number; presentedFrames: number }) => void) => number
  cancelVideoFrameCallback?: (h: number) => void
}

export interface PreviewStats {
  jumps: number
  worstLandingMs: number
  lastLandingMs: number
  frames: number
}

export function PreviewPlayer(p: {
  proxyUrl: string
  draftUrl: string | null
  /** What the preview keeps (draft + decisions not rendered yet), source time. */
  keep: readonly Span[]
  /** What the draft keeps (engine), source time: maps the curtain's draft to the same moment. */
  draftKeep: readonly Span[]
  sourceDuration: number
  fps: number
  label: string
  /** A source time to jump to (from the contact sheet); `nonce` makes repeated jumps to the same time work. */
  seek?: { t: number; nonce: number } | null
  /** Phase 3 (editor): the current SOURCE time, for marking in/out. */
  onTime?: (sourceT: number) => void
}) {
  const clipId = useId()
  const video = useRef<VideoWithRvfc>(null)
  const after = useRef<HTMLVideoElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const vt = useMemo(() => new VirtualTimeline(p.keep), [p.keep])
  const draftVt = useMemo(() => new VirtualTimeline(p.draftKeep), [p.draftKeep])
  const [playing, setPlaying] = useState(false)
  const [vnow, setVnow] = useState(0)
  const [curtain, setCurtain] = useState(false)
  const [split, setSplit] = useState(50)
  const [afterHere, setAfterHere] = useState(true)
  const stats = useRef<PreviewStats>({ jumps: 0, worstLandingMs: 0, lastLandingMs: 0, frames: 0 })
  const pendingJump = useRef<{ at: number; target: number } | null>(null)
  const lead = 1 / Math.max(1, p.fps)

  const writeStats = () => {
    const el = box.current
    if (!el) return
    const s = stats.current
    el.dataset['jumps'] = String(s.jumps)
    el.dataset['worstLandingMs'] = s.worstLandingMs.toFixed(1)
    el.dataset['frames'] = String(s.frames)
  }

  const syncAfter = useCallback(
    (t: number) => {
      const a = after.current
      if (!a || !curtain) return
      const i = draftVt.indexAt(t)
      setAfterHere(i >= 0)
      if (i < 0) return
      const dt = draftVt.toVirtual(t)
      if (Math.abs(a.currentTime - dt) > 0.12) a.currentTime = dt
    },
    [curtain, draftVt]
  )

  // Frame loop: jump over cuts and keep the clock (and the curtain) in sync.
  useEffect(() => {
    const v = video.current
    if (!v) return
    let handle = 0
    let raf = 0
    let alive = true
    const onFrame = (t: number) => {
      const s = stats.current
      s.frames++
      const pj = pendingJump.current
      if (pj && !v.seeking && (t >= pj.target - lead || performance.now() - pj.at > 1000)) {
        const ms = performance.now() - pj.at
        s.lastLandingMs = ms
        s.worstLandingMs = Math.max(s.worstLandingMs, ms)
        pendingJump.current = null
      }
      const target = vt.skipTarget(t, lead)
      if (target === 'end') {
        if (!v.paused) { v.pause(); setVnow(vt.duration) }
      } else if (target !== null && !v.paused && !pendingJump.current) {
        s.jumps++
        pendingJump.current = { at: performance.now(), target }
        v.currentTime = target
      }
      if (target !== 'end') setVnow(vt.toVirtual(t))
      syncAfter(t)
      if (s.frames % 15 === 0 || pj) writeStats()
    }
    if (typeof v.requestVideoFrameCallback === 'function') {
      const loop = (_now: number, meta: { mediaTime: number }) => {
        if (!alive) return
        onFrame(meta.mediaTime)
        handle = v.requestVideoFrameCallback!(loop)
      }
      handle = v.requestVideoFrameCallback(loop)
    } else {
      const loop = () => {
        if (!alive) return
        onFrame(v.currentTime)
        raf = requestAnimationFrame(loop)
      }
      raf = requestAnimationFrame(loop)
    }
    return () => {
      alive = false
      if (handle && v.cancelVideoFrameCallback) v.cancelVideoFrameCallback(handle)
      if (raf) cancelAnimationFrame(raf)
      writeStats()
    }
  }, [vt, lead, syncAfter])

  const seekVirtual = (v: number) => {
    const el = video.current
    if (!el) return
    const t = vt.toSource(v)
    pendingJump.current = null
    el.currentTime = t
    setVnow(vt.toVirtual(t))
    syncAfter(t)
  }

  // the editor can shorten the video while it is shown: the clock never stays past the new end
  useEffect(() => {
    setVnow((v) => Math.min(v, vt.duration))
  }, [vt])
  const onTime = p.onTime
  useEffect(() => {
    onTime?.(vt.toSource(vnow))
  }, [vnow, vt, onTime])

  useEffect(() => {
    if (p.seek) seekVirtual(vt.toVirtual(p.seek.t))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when a new seek arrives
  }, [p.seek?.nonce])

  const toggle = () => {
    const el = video.current
    if (!el) return
    if (el.paused) {
      pendingJump.current = null
      if (vt.skipTarget(el.currentTime, lead) === 'end') el.currentTime = vt.toSource(0)
      const t = vt.skipTarget(el.currentTime, lead)
      if (typeof t === 'number') el.currentTime = t
      void el.play().catch(() => setPlaying(false))
    } else el.pause()
  }

  useEffect(() => {
    const a = after.current
    if (!a) return
    if (video.current && curtain) syncAfter(video.current.currentTime)
    if (curtain && playing) void a.play().catch(() => undefined)
    else a.pause()
  }, [curtain, playing, syncAfter])

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === ' ' || e.key === 'k' || e.key === 'K') {
      e.preventDefault()
      toggle()
    } else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      seekVirtual(vnow + (e.key === 'ArrowRight' ? 1 : -1) * (e.shiftKey ? 5 : 1))
    } else if (e.key === 'j' || e.key === 'J' || e.key === 'l' || e.key === 'L') {
      e.preventDefault() // J / L: one second back / forward (K plays or pauses, as in other editors)
      seekVirtual(vnow + (e.key.toLowerCase() === 'l' ? 1 : -1))
    } else if (e.key === 'Home') {
      e.preventDefault()
      seekVirtual(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      seekVirtual(vt.duration)
    }
  }

  const sd = Math.max(p.sourceDuration, 0.001)
  // Same element objects on every frame: React skips the hundreds of span bars and only moves the play head.
  const keepBars = useMemo(
    () => vt.spans.map((s, i) => <rect key={i} className="keep" x={s.start / sd * 1000} width={(s.end - s.start) / sd * 1000} height={20} />),
    [vt, sd]
  )
  return (
    <div className="pv" ref={box} data-testid="preview" data-vduration={vt.duration.toFixed(2)} data-spans={vt.spans.length}>
      <div className="pv-stage">
        <video
          ref={video}
          className="player"
          preload="auto"
          playsInline
          src={p.proxyUrl}
          aria-label={p.label}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          data-testid="preview-video"
        />
        {curtain && p.draftUrl ? (
          <>
            <svg className="pv-overlay" width="100%" height="100%" aria-hidden="true">
              <defs><clipPath id={clipId} clipPathUnits="objectBoundingBox"><rect x={split / 100} y={0} width={1 - split / 100} height={1} /></clipPath></defs>
              <g clipPath={`url(#${clipId})`} visibility={afterHere ? 'visible' : 'hidden'}>
                <foreignObject width="100%" height="100%">
                  <video ref={after} className="player" muted preload="auto" playsInline src={p.draftUrl}
                    onLoadedMetadata={() => { if (video.current) syncAfter(video.current.currentTime) }} data-testid="curtain-after" />
                </foreignObject>
              </g>
              <line className="pv-line" x1={`${split}%`} x2={`${split}%`} y1="0" y2="100%" />
            </svg>
            <span className="pv-tag l">Antes</span>
            <span className="pv-tag r">{afterHere ? 'Después' : 'Después: este tramo aún no está en el borrador'}</span>
          </>
        ) : null}
      </div>
      <div className="pv-bar">
        <button type="button" className="btn sm" onClick={toggle} aria-label={playing ? 'Pausar' : 'Reproducir'} data-testid="preview-play">
          {playing ? 'Pausa' : 'Reproducir'}
        </button>
        <span className="mono pv-clock" data-testid="preview-clock">
          {vclock(vnow)} / {vclock(vt.duration)}
        </span>
        <span className="sp" />
        {p.draftUrl ? (
          <label className="chk inline">
            <input type="checkbox" checked={curtain} onChange={(e) => setCurtain(e.target.checked)} data-testid="curtain-toggle" />
            <span>Cortina antes/después</span>
          </label>
        ) : null}
      </div>
      {curtain && p.draftUrl ? (
        <div className="pv-split">
          <label htmlFor="pv-split">Cortina</label>
          <input id="pv-split" type="range" min={0} max={100} value={split} onChange={(e) => setSplit(Number(e.target.value))} aria-valuetext={`${split} % antes`} data-testid="curtain-range" />
        </div>
      ) : null}
      <div
        className="pv-tl"
        role="slider"
        tabIndex={0}
        aria-label="Línea de tiempo del video editado"
        aria-valuemin={0}
        aria-valuemax={Math.round(vt.duration * 10) / 10}
        aria-valuenow={Math.round(vnow * 10) / 10}
        aria-valuetext={`${vclock(vnow)} de ${vclock(vt.duration)}`}
        onKeyDown={onKey}
        onClick={(e) => {
          const r = (e.currentTarget as HTMLDivElement).getBoundingClientRect()
          const t = ((e.clientX - r.left) / r.width) * sd
          seekVirtual(vt.toVirtual(t))
        }}
        data-testid="preview-timeline"
      >
        <svg viewBox="0 0 1000 20" preserveAspectRatio="none" width="100%" height="100%" aria-hidden="true">
          {keepBars}
          <line x1={vt.toSource(vnow) / sd * 1000} x2={vt.toSource(vnow) / sd * 1000} y1={0} y2={20} />
        </svg>
      </div>
      <p className="faint pv-legend">
        <span className="sw keep" aria-hidden="true" /> se queda · <span className="sw cut" aria-hidden="true" /> se corta (rayado). Espacio o K: reproducir; flechas: 1 s (Mayús: 5 s).
      </p>
    </div>
  )
}
