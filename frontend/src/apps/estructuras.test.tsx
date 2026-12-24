import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { abrirApp, conSesionDe, USUARIOS } from '../pruebas/app'
import { apiDeFinanzas } from '../pruebas/finanzas'

describe('estructuras de las tres aplicaciones', () => {
  it('la tienda tiene menú superior y barra inferior', async () => {
    abrirApp('/')
    expect(await screen.findByRole('navigation', { name: 'Tienda' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Tienda (barra inferior)' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Inicio' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ingresar' })).toHaveAttribute('href', '/ingresar')
  })

  it('la caja tiene barra superior', async () => {
    conSesionDe(USUARIOS.vendedor)
    abrirApp('/caja')
    const menu = await screen.findByRole('navigation', { name: 'Caja' })
    expect(menu).toHaveTextContent('Ventas del turno')
    expect(await screen.findByRole('heading', { name: 'Venta' })).toBeInTheDocument()
  })

  it('la administración tiene menú lateral por grupos', async () => {
    conSesionDe(USUARIOS.admin)
    apiDeFinanzas()
    abrirApp('/admin/gastos')
    const menu = await screen.findByRole('navigation', { name: 'Administración' })
    expect(menu).toHaveTextContent('Finanzas')
    expect(screen.getByRole('link', { name: 'Gastos' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('heading', { name: 'Gastos' })).toBeInTheDocument()
  })

  it('las direcciones que usa la API existen en el front', async () => {
    abrirApp('/pedido/BUHO-7MW5A99W')
    expect(await screen.findByRole('heading', { name: 'Pedido BUHO-7MW5A99W' })).toBeInTheDocument()
  })

  it('una dirección desconocida muestra «No encontramos esta página»', async () => {
    conSesionDe(USUARIOS.admin)
    abrirApp('/admin/no-existe')
    expect(
      await screen.findByRole('heading', { name: 'No encontramos esta página' }),
    ).toBeInTheDocument()
  })
})
