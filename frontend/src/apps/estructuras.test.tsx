import { render, screen } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { describe, expect, it } from 'vitest'

import { rutas } from '../rutas'

function abrir(direccion: string) {
  render(<RouterProvider router={createMemoryRouter(rutas, { initialEntries: [direccion] })} />)
}

describe('estructuras de las tres aplicaciones', () => {
  it('la tienda tiene menú superior y barra inferior', () => {
    abrir('/')
    expect(screen.getByRole('navigation', { name: 'Tienda' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Tienda (barra inferior)' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Inicio' })).toBeInTheDocument()
  })

  it('la caja tiene barra superior', () => {
    abrir('/caja')
    const menu = screen.getByRole('navigation', { name: 'Caja' })
    expect(menu).toHaveTextContent('Ventas del turno')
    expect(screen.getByRole('heading', { name: 'Venta' })).toBeInTheDocument()
  })

  it('la administración tiene menú lateral por grupos', () => {
    abrir('/admin/gastos')
    const menu = screen.getByRole('navigation', { name: 'Administración' })
    expect(menu).toHaveTextContent('Finanzas')
    expect(screen.getByRole('link', { name: 'Gastos' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('heading', { name: 'Gastos' })).toBeInTheDocument()
  })

  it('las direcciones que usa la API existen en el front', () => {
    abrir('/pedido/BUHO-7MW5A99W')
    expect(screen.getByRole('heading', { name: 'Pedido' })).toBeInTheDocument()
  })

  it('una dirección desconocida muestra «No encontramos esta página»', () => {
    abrir('/admin/no-existe')
    expect(screen.getByRole('heading', { name: 'No encontramos esta página' })).toBeInTheDocument()
  })
})
