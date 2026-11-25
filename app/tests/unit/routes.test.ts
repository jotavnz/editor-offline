import { describe, expect, it } from 'vitest'
import { parseRoute, routeHash, routeTitle, type Route } from '../../src/renderer/lib/routes'

const UUID = '3f2b8c1e-5d4a-4e6b-9a7c-1d2e3f4a5b6c'

describe('hash routes', () => {
  it('parses the known screens', () => {
    expect(parseRoute('#/espacios')).toEqual({ name: 'spaces' })
    expect(parseRoute('#/biblioteca')).toEqual({ name: 'library' })
    expect(parseRoute('#/nuevo')).toEqual({ name: 'new' })
    expect(parseRoute('#/estilos')).toEqual({ name: 'styles' })
    expect(parseRoute('#/ajustes')).toEqual({ name: 'settings' })
    expect(parseRoute('#/proyecto/' + UUID)).toEqual({ name: 'project', id: UUID })
    expect(parseRoute('#/debug')).toEqual({ name: 'debug' })
  })
  it('falls back to the library for empty or unknown hashes, and refuses bad project ids', () => {
    expect(parseRoute('')).toEqual({ name: 'library' })
    expect(parseRoute('#/nada')).toEqual({ name: 'library' })
    expect(parseRoute('#/proyecto/../../x')).toEqual({ name: 'library' })
    expect(parseRoute('#/proyecto/<img src=x onerror=alert(1)>')).toEqual({ name: 'library' })
  })
  it('round-trips and gives every screen a Spanish title', () => {
    const all: Route[] = [{ name: 'spaces' }, { name: 'library' }, { name: 'new' }, { name: 'styles' }, { name: 'settings' }, { name: 'project', id: UUID }, { name: 'debug' }]
    for (const r of all) {
      expect(parseRoute(routeHash(r))).toEqual(r)
      expect(routeTitle(r)).toMatch(/ · Editor de video$/)
    }
  })
})
