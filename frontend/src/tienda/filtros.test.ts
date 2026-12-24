import { describe, expect, it } from 'vitest'

import { enlaceWhatsApp } from '../utilidades/whatsapp'
import { filtrosDesdeUrl } from './filtros'

describe('filtros del catálogo', () => {
  it('convierte la dirección en los filtros de la API', () => {
    const p = new URLSearchParams(
      'q=buzo&categoria=buzos&talla=2&color=7&min=50000&max=150000&disponibles=1&orden=menor',
    )
    expect(filtrosDesdeUrl(p)).toEqual({
      search: 'buzo',
      categoria_slug: 'buzos',
      talla: 2,
      color: 7,
      precio_min: 50000,
      precio_max: 150000,
      disponible: true,
      ordering: 'precio',
    })
  })

  it('ignora valores inválidos', () => {
    expect(filtrosDesdeUrl(new URLSearchParams('talla=abc&min=-5&orden=raro&q=%20'))).toEqual({})
  })
})

describe('WhatsApp', () => {
  it('agrega el indicativo a un celular colombiano y codifica el mensaje', () => {
    expect(enlaceWhatsApp('300 123 4567', 'Hola, pedido BUHO-1')).toBe(
      'https://wa.me/573001234567?text=Hola%2C%20pedido%20BUHO-1',
    )
    expect(enlaceWhatsApp('+57 (300) 123-4567', 'x')).toBe('https://wa.me/573001234567?text=x')
    expect(enlaceWhatsApp('', 'x')).toBeNull()
  })
})
