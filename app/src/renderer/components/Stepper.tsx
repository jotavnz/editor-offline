/** The four stages of the automatic flow (mockup): Clips, Edición automática, Revisión, Exportar. Done ones carry a check mark, not only colour. */
const STAGES = ['Clips', 'Edición automática', 'Revisión', 'Exportar'] as const

export function Stepper(p: { current: 1 | 2 | 3 | 4 }) {
  return (
    <ol className="stages" aria-label="Progreso del video">
      {STAGES.map((label, i) => {
        const n = i + 1
        const state = n < p.current ? 'done' : n === p.current ? 'on' : ''
        return (
          <li key={label} className={`stg ${state}`} aria-current={n === p.current ? 'step' : undefined}>
            <b aria-hidden="true">{n < p.current ? '✓' : n}</b>
            {label}
          </li>
        )
      })}
    </ol>
  )
}
