import { describe, expect, it } from 'vitest'

import { destinoSeguro, inicioPorRol, puedeAbrir } from './roles'

describe('roles', () => {
  it('cada rol llega a su aplicación', () => {
    expect(inicioPorRol('CLIENTE')).toBe('/')
    expect(inicioPorRol('VENDEDOR')).toBe('/caja')
    expect(inicioPorRol('ADMINISTRADOR')).toBe('/admin')
  })

  it('la caja es para vendedores y administradores; la administración, solo administradores', () => {
    expect(puedeAbrir('VENDEDOR', '/caja/ventas')).toBe(true)
    expect(puedeAbrir('VENDEDOR', '/admin')).toBe(false)
    expect(puedeAbrir('CLIENTE', '/caja')).toBe(false)
    expect(puedeAbrir('ADMINISTRADOR', '/caja')).toBe(true)
    expect(puedeAbrir('CLIENTE', '/cajasecreta')).toBe(true)
  })

  it('después de ingresar solo vuelve a rutas internas que el rol puede abrir', () => {
    expect(destinoSeguro('/caja/ventas', 'VENDEDOR')).toBe('/caja/ventas')
    expect(destinoSeguro('/carrito', 'CLIENTE')).toBe('/carrito')
    expect(destinoSeguro('/admin', 'VENDEDOR')).toBe('/caja')
    expect(destinoSeguro('https://otro.sitio', 'CLIENTE')).toBe('/')
    expect(destinoSeguro('//otro.sitio', 'CLIENTE')).toBe('/')
    expect(destinoSeguro('/\\otro.sitio', 'CLIENTE')).toBe('/')
    expect(destinoSeguro('/ingresar', 'ADMINISTRADOR')).toBe('/admin')
    expect(destinoSeguro(null, 'VENDEDOR')).toBe('/caja')
  })
})
