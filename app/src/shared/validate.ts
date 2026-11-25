// Tiny hand-written validator (no dependency: zod would add a package to the supply chain for ~60 lines of code).
// A validator takes `unknown` and returns a NEW typed value or throws ValidationError. Objects are rebuilt from the declared
// keys only, so nothing undeclared (e.g. `__proto__`) ever travels on. `strict` objects reject unknown keys.

export class ValidationError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ValidationError'
  }
}

export type V<T> = (x: unknown, path?: string) => T

const fail = (path: string, what: string): never => {
  throw new ValidationError(`${path}: ${what}`)
}

export const str =
  (o: { min?: number; max?: number; pattern?: RegExp } = {}): V<string> =>
  (x, p = '$') => {
    if (typeof x !== 'string') return fail(p, 'se esperaba texto')
    if (o.min !== undefined && x.length < o.min) return fail(p, 'texto demasiado corto')
    if (x.length > (o.max ?? 4096)) return fail(p, 'texto demasiado largo')
    if (o.pattern && !o.pattern.test(x)) return fail(p, 'formato no permitido')
    return x
  }

export const int =
  (o: { min?: number; max?: number } = {}): V<number> =>
  (x, p = '$') => {
    if (typeof x !== 'number' || !Number.isSafeInteger(x)) return fail(p, 'se esperaba un entero')
    if (o.min !== undefined && x < o.min) return fail(p, 'valor fuera de rango')
    if (o.max !== undefined && x > o.max) return fail(p, 'valor fuera de rango')
    return x
  }

export const num: V<number> = (x, p = '$') => (typeof x === 'number' && Number.isFinite(x) ? x : fail(p, 'se esperaba un numero'))
export const bool: V<boolean> = (x, p = '$') => (typeof x === 'boolean' ? x : fail(p, 'se esperaba verdadero o falso'))
export const anyJson: V<unknown> = (x) => x

export const lit =
  <T extends string | number | boolean>(v: T): V<T> =>
  (x, p = '$') =>
    x === v ? v : fail(p, `debe ser ${JSON.stringify(v)}`)

export const oneOf =
  <T extends string>(vals: readonly T[]): V<T> =>
  (x, p = '$') =>
    typeof x === 'string' && (vals as readonly string[]).includes(x) ? (x as T) : fail(p, `debe ser uno de ${vals.join(', ')}`)

export const arr =
  <T>(item: V<T>, max = 1000): V<T[]> =>
  (x, p = '$') => {
    if (!Array.isArray(x)) return fail(p, 'se esperaba una lista')
    if (x.length > max) return fail(p, 'lista demasiado larga')
    return x.map((v, i) => item(v, `${p}[${i}]`))
  }

export const nullable =
  <T>(v: V<T>): V<T | null> =>
  (x, p) =>
    x === null ? null : v(x, p)

/** A string-keyed map whose values are validated; prototype-polluting keys are refused. */
export const rec =
  <T>(v: V<T>, max = 200): V<Record<string, T>> =>
  (x, p = '$') => {
    if (typeof x !== 'object' || x === null || Array.isArray(x)) return fail(p, 'se esperaba un objeto')
    const keys = Object.keys(x)
    if (keys.length > max) return fail(p, 'demasiadas claves')
    const out: Record<string, T> = {}
    for (const k of keys) {
      if (k === '__proto__' || k === 'constructor' || k === 'prototype') return fail(p, `clave no permitida '${k}'`)
      out[k] = v((x as Record<string, unknown>)[k], `${p}.${k}`)
    }
    return out
  }

const OPT = Symbol('optional')
export interface Optional<T> extends V<T> {
  [OPT]: true
}
export const opt = <T>(v: V<T>): Optional<T> => Object.assign(((x: unknown, p?: string) => v(x, p)) as V<T>, { [OPT]: true as const })

type Shape = Record<string, V<unknown>>
type Out<S extends Shape> = {
  [K in keyof S as S[K] extends Optional<unknown> ? never : K]: ReturnType<S[K]>
} & { [K in keyof S as S[K] extends Optional<unknown> ? K : never]?: ReturnType<S[K]> }

export function obj<S extends Shape>(shape: S, o: { strict?: boolean } = {}): V<Out<S>> {
  const strict = o.strict ?? true
  return (x, p = '$') => {
    if (typeof x !== 'object' || x === null || Array.isArray(x)) return fail(p, 'se esperaba un objeto')
    const src = x as Record<string, unknown>
    const out: Record<string, unknown> = {}
    if (strict) {
      for (const k of Object.keys(src)) if (!Object.prototype.hasOwnProperty.call(shape, k)) fail(p, `campo no permitido '${k}'`)
    }
    for (const [k, v] of Object.entries(shape)) {
      const has = Object.prototype.hasOwnProperty.call(src, k) && src[k] !== undefined
      if (!has) {
        if ((v as Partial<Optional<unknown>>)[OPT]) continue
        fail(p, `falta el campo '${k}'`)
      }
      out[k] = v(src[k], `${p}.${k}`)
    }
    return out as Out<S>
  }
}

export const SLUG = /^[a-z0-9][a-z0-9-]{0,62}$/
export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
export const JOB_ID = /^j[0-9]{1,9}$/
export const CLIP_ID = /^[a-f0-9]{24}$/
export const ROOT_ID = /^[a-f0-9]{24}$/

/** Run a validator and return a result instead of throwing. */
export function check<T>(v: V<T>, x: unknown): { ok: true; value: T } | { ok: false; error: string } {
  try {
    return { ok: true, value: v(x) }
  } catch (e) {
    if (e instanceof ValidationError) return { ok: false, error: e.message }
    throw e
  }
}
