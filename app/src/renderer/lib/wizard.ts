// Pure helpers of the "Nuevo video" wizard: the name -> folder slug, the per-clip names and number formats.
const MAX_BASE = 56 // the engine allows 63 characters; "-01" for several clips must still fit

/** "Reseña Producto 01" -> "resena-producto-01". Lower case, no accents, only a-z 0-9 and single hyphens. */
export function slugify(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, MAX_BASE)
    .replace(/-+$/g, '')
}

export function nameProblem(name: string): string | null {
  if (name.trim() === '') return 'Escribe un nombre para el video.'
  if (slugify(name) === '') return 'Usa al menos una letra o un número.'
  if (name.length > 80) return 'El nombre es demasiado largo (máximo 80 caracteres).'
  return null
}

const two = (n: number): string => String(n).padStart(2, '0')
/** Folder name the engine will create: YYMMDD-slug. */
export const folderName = (slug: string, now: Date): string => `${two(now.getFullYear() % 100)}${two(now.getMonth() + 1)}${two(now.getDate())}-${slug}`

/** One clip keeps the name; several clips become one video each: name-01, name-02... */
export function videoNames(slug: string, count: number): string[] {
  if (count <= 1) return [slug]
  return Array.from({ length: count }, (_, i) => `${slug}-${two(i + 1)}`)
}

/** 2:04 or 1:02:03 */
export function fmtDuration(s: number): string {
  const t = Math.max(0, Math.round(s))
  const h = Math.floor(t / 3600)
  const m = Math.floor((t % 3600) / 60)
  const sec = t % 60
  return h > 0 ? `${h}:${two(m)}:${two(sec)}` : `${m}:${two(sec)}`
}

export function fmtSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1).replace('.', ',')} MB`
  return `${(bytes / 1024 ** 3).toFixed(2).replace('.', ',')} GB`
}
