import { useEffect, useRef } from 'react'

const KEYS: Array<[string, string]> = [
  ['Tab / Mayús+Tab', 'Ir al siguiente / anterior control'],
  ['Enter o Espacio', 'Abrir el espacio o el video seleccionado'],
  ['/', 'Buscar en la biblioteca'],
  ['?', 'Ver esta ayuda'],
  ['Esc', 'Cerrar esta ayuda']
]

/** Native <dialog>: modal, focus trapped, Esc closes and focus returns to the opener. */
export function Shortcuts(p: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (p.open && !d.open) d.showModal()
    if (!p.open && d.open) d.close()
  }, [p.open])
  return (
    <dialog ref={ref} aria-labelledby="keys-title" onClose={p.onClose} data-testid="shortcuts-dialog">
      <h2 id="keys-title">Atajos de teclado</h2>
      <table className="keys">
        <tbody>
          {KEYS.map(([k, d]) => (
            <tr key={k}>
              <td>
                <kbd>{k}</kbd>
              </td>
              <td>{d}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="acts">
        <button type="button" className="btn pri" onClick={p.onClose} autoFocus>
          Cerrar
        </button>
      </div>
    </dialog>
  )
}
