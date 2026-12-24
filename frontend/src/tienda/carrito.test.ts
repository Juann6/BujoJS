import { describe, expect, it } from 'vitest'

import {
  agregarAlCarrito,
  cambiarCantidad,
  lineasCarrito,
  MAXIMO_POR_LINEA,
  quitarDelCarrito,
  recargarCarrito,
  type LineaCarrito,
} from './carrito'

const linea = (variacion: number, cantidad = 1): LineaCarrito => ({
  variacion,
  cantidad,
  producto: 10,
  nombre: 'Buzo Flor',
  detalle: 'Beige · Talla M',
  imagen: null,
  precioVisto: '96000.00',
})

describe('carrito', () => {
  it('suma la cantidad si la variación ya está y guarda en el navegador', () => {
    agregarAlCarrito(linea(102))
    agregarAlCarrito(linea(102, 2))
    agregarAlCarrito(linea(104))
    expect(lineasCarrito().map((l) => [l.variacion, l.cantidad])).toEqual([
      [102, 3],
      [104, 1],
    ])
    expect(JSON.parse(localStorage.getItem('buho.carrito') ?? '[]')).toHaveLength(2)
  })

  it('cambia y quita cantidades; con 0 quita la línea', () => {
    agregarAlCarrito(linea(102))
    cambiarCantidad(102, 4)
    expect(lineasCarrito()[0]?.cantidad).toBe(4)
    cambiarCantidad(102, 0)
    expect(lineasCarrito()).toEqual([])
    agregarAlCarrito(linea(103))
    quitarDelCarrito(103)
    expect(lineasCarrito()).toEqual([])
  })

  it('no pasa del máximo por línea', () => {
    agregarAlCarrito(linea(102, 500))
    expect(lineasCarrito()[0]?.cantidad).toBe(MAXIMO_POR_LINEA)
  })

  it('ignora datos dañados en el navegador', () => {
    localStorage.setItem(
      'buho.carrito',
      JSON.stringify([{ variacion: 'x' }, linea(102), { variacion: 5, cantidad: -1 }]),
    )
    recargarCarrito()
    expect(lineasCarrito().map((l) => l.variacion)).toEqual([102])
    localStorage.setItem('buho.carrito', '{no es json')
    recargarCarrito()
    expect(lineasCarrito()).toEqual([])
  })
})
