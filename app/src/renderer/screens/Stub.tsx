/** Honest placeholder for screens that arrive in later tasks of Phase 2. It never pretends to work. */
export function StubScreen(p: { title: string; task: string; text: string; detail?: string }) {
  return (
    <div className="pad narrow" data-testid="screen-stub">
      <p className="crumb">
        <a href="#/biblioteca">← Biblioteca</a>
      </p>
      <h1 id="t-stub" tabIndex={-1} data-testid="screen-title">
        {p.title}
      </h1>
      <div className="stub">
        <p className="muted">{p.text}</p>
        {p.detail ? (
          <p className="mono faint" data-testid="stub-detail">
            {p.detail}
          </p>
        ) : null}
        <p className="faint">Llega en la tarea {p.task} de la Fase 2.</p>
      </div>
    </div>
  )
}
