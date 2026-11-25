// Hash routes of the renderer. Same-document hash changes never trigger will-navigate, so the hardened shell keeps working.
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

export type Route =
  | { name: 'spaces' }
  | { name: 'library' }
  | { name: 'new' }
  | { name: 'processing' }
  | { name: 'styles' }
  | { name: 'settings' }
  | { name: 'project'; id: string }
  | { name: 'export'; id: string }
  | { name: 'editor'; id: string }
  | { name: 'debug' }

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, '')
  switch (path) {
    case 'espacios':
      return { name: 'spaces' }
    case 'nuevo':
      return { name: 'new' }
    case 'procesando':
      return { name: 'processing' }
    case 'estilos':
      return { name: 'styles' }
    case 'ajustes':
      return { name: 'settings' }
    case 'debug':
      return { name: 'debug' }
    case 'biblioteca':
      return { name: 'library' }
  }
  const m = /^proyecto\/([^/]+)$/.exec(path)
  if (m && UUID.test(m[1]!)) return { name: 'project', id: m[1]! }
  const ed = /^proyecto\/([^/]+)\/editar$/.exec(path)
  if (ed && UUID.test(ed[1]!)) return { name: 'editor', id: ed[1]! }
  const x = /^proyecto\/([^/]+)\/exportar$/.exec(path)
  if (x && UUID.test(x[1]!)) return { name: 'export', id: x[1]! }
  return { name: 'library' }
}

export function routeHash(r: Route): string {
  switch (r.name) {
    case 'spaces':
      return '#/espacios'
    case 'library':
      return '#/biblioteca'
    case 'new':
      return '#/nuevo'
    case 'processing':
      return '#/procesando'
    case 'styles':
      return '#/estilos'
    case 'settings':
      return '#/ajustes'
    case 'debug':
      return '#/debug'
    case 'project':
      return `#/proyecto/${r.id}`
    case 'export':
      return `#/proyecto/${r.id}/exportar`
    case 'editor':
      return `#/proyecto/${r.id}/editar`
  }
}

const TITLES: Record<Route['name'], string> = {
  spaces: 'Elegir espacio',
  library: 'Biblioteca',
  new: 'Nuevo video',
  processing: 'Procesando',
  styles: 'Estilos',
  settings: 'Ajustes',
  project: 'Revisión',
  export: 'Exportar',
  editor: 'Editor',
  debug: 'Depuración del motor'
}

export const routeTitle = (r: Route): string => `${TITLES[r.name]} · Editor de video`
