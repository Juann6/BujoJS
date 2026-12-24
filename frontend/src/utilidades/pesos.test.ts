import { describe, expect, it } from 'vitest'

import { formatearPesos } from './pesos'

const ESPACIO = '\u00a0' // Intl separa el signo con un espacio que no se parte

describe('formatearPesos', () => {
  it('muestra un monto de la API en pesos colombianos sin decimales', () => {
    expect(formatearPesos('45900.00')).toBe(`$${ESPACIO}45.900`)
  })

  it('formatea millones con puntos de miles', () => {
    expect(formatearPesos('1250000.00')).toBe(`$${ESPACIO}1.250.000`)
  })

  it('redondea los centavos al peso', () => {
    expect(formatearPesos('8403.36')).toBe(`$${ESPACIO}8.403`)
  })

  it('muestra cero y negativos', () => {
    expect(formatearPesos('0.00')).toBe(`$${ESPACIO}0`)
    expect(formatearPesos('-3195000.00')).toMatch(/^-\$\s3\.195\.000$/u)
  })

  it('muestra una raya si no hay monto o no es válido', () => {
    expect(formatearPesos(null)).toBe('—')
    expect(formatearPesos(undefined)).toBe('—')
    expect(formatearPesos('')).toBe('—')
    expect(formatearPesos('abc')).toBe('—')
  })
})
