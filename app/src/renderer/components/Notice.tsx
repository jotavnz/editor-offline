import type { ReactNode } from 'react'

const ICON = { ok: '✓', warn: '!', bad: '✕' } as const

/** Status block inside the page (never full screen). The icon shape + text carry the meaning, not only the colour. */
export function Notice(p: { tone: 'ok' | 'warn' | 'bad'; title: string; children?: ReactNode; actions?: ReactNode; alert?: boolean; testId?: string }) {
  return (
    <div className={`notice ${p.tone}`} role={p.alert ? 'alert' : 'status'} data-testid={p.testId}>
      <span className={`lt ${p.tone}`} aria-hidden="true">
        {ICON[p.tone]}
      </span>
      <div>
        <div className="t">{p.title}</div>
        {p.children ? <div className="d">{p.children}</div> : null}
      </div>
      {p.actions ? <div className="acts">{p.actions}</div> : <span />}
    </div>
  )
}
