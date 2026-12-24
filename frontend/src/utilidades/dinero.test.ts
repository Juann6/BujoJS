import { describe, expect, it } from 'vitest'

import { aCentavos, deCentavos, leerPesos } from './dinero'

describe('dinero en centavos', () => {
  it('convierte montos de la API sin errores de decimales', () => {
    expect(aCentavos('45900.00')).toBe(4590000)
    expect(aCentavos('0.10') + aCentavos('0.20')).toBe(30)
    expect(aCentavos(null)).toBe(0)
    expect(deCentavos(4590050)).toBe('45900.50')
  })

  it('lee lo que escribe el vendedor', () => {
    expect(leerPesos('50000')).toBe(5000000)
    expect(leerPesos('50.000')).toBe(5000000)
    expect(leerPesos('$ 1.250.000')).toBe(125000000)
    expect(leerPesos('45.900,5')).toBe(4590050)
    expect(leerPesos('')).toBeNull()
    expect(leerPesos('abc')).toBeNull()
    expect(leerPesos('-5')).toBeNull()
  })
})
