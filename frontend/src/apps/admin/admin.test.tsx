import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { abrirApp, conSesionDe, rutaDe, USUARIOS } from '../../pruebas/app'
import { apiDeAdmin, BUZO_BEIGE_M } from '../../pruebas/admin'
import { guardarArchivo } from '../../utilidades/navegador'

vi.mock('../../utilidades/navegador', async (original) => ({
  ...(await original<typeof import('../../utilidades/navegador')>()),
  guardarArchivo: vi.fn(),
}))

function adminConApi(opciones: Parameters<typeof apiDeAdmin>[0] = {}) {
  conSesionDe(USUARIOS.admin)
  return apiDeAdmin(opciones)
}

beforeEach(() => vi.mocked(guardarArchivo).mockClear())

describe('producto con variaciones en bloque (A3, A20)', () => {
  it('crea el producto, genera 9 variaciones y descarga sus etiquetas', async () => {
    const api = adminConApi()
    const { router } = abrirApp('/admin/productos/nuevo')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText(/^Nombre/), 'Buzo Luna')
    await persona.click(screen.getByRole('button', { name: 'Crear producto' }))
    await waitFor(() => expect(rutaDe(router)).toBe('/admin/productos/50'))
    expect(api.peticiones).toContainEqual(
      expect.objectContaining({
        ruta: 'productos/',
        cuerpo: expect.objectContaining({ nombre: 'Buzo Luna', aplica_iva: true }),
      }),
    )

    await persona.click(await screen.findByRole('link', { name: /Variaciones en bloque/ }))
    expect(
      await screen.findByRole('heading', { name: 'Crear variaciones en bloque' }),
    ).toBeInTheDocument()
    for (const nombre of ['Beige', 'Negro', 'Verde', 'S', 'M', 'L'])
      await persona.click(screen.getByRole('checkbox', { name: nombre }))
    for (const color of ['Beige', 'Negro', 'Verde'])
      for (const talla of ['S', 'M', 'L'])
        await persona.type(screen.getByLabelText(`Stock de ${color} talla ${talla}`), '2')
    await persona.type(screen.getByLabelText(/Costo unitario/), '50000')
    expect(screen.getByRole('status')).toHaveTextContent('Se crearán 9 variaciones con 18 unidades')
    await persona.click(screen.getByRole('button', { name: 'Crear 9 variaciones' }))

    expect(
      await screen.findByRole('heading', { name: '9 variaciones creadas' }),
    ).toBeInTheDocument()
    const generar = api.peticiones.find((p) => p.ruta.endsWith('generar/'))
    expect(generar?.cuerpo).toMatchObject({
      colores: [1, 2, 3],
      tallas: [1, 2, 3],
      costo: '50000.00',
    })
    expect((generar?.cuerpo as { stock_inicial: unknown[] }).stock_inicial).toHaveLength(9)
    await waitFor(() =>
      expect(guardarArchivo).toHaveBeenCalledWith(expect.any(Blob), 'etiquetas-50.pdf'),
    )
    const etiquetas = api.peticiones.find((p) => p.ruta === 'variaciones/etiquetas/')
    expect(etiquetas?.cuerpo).toHaveLength(9)
  })
})

describe('recibir compra con lector (A21)', () => {
  it('suma con cada lectura, ofrece crear lo desconocido y descarga las etiquetas al recibir', async () => {
    const api = adminConApi()
    abrirApp('/admin/compras/5/recibir')
    const persona = userEvent.setup()
    const lector = await screen.findByLabelText(/^Escanea cada prenda/)
    await waitFor(() => expect(lector).toHaveFocus())
    await persona.keyboard('7700000000017{Enter}BHO086{Enter}')
    expect(await screen.findByText(/Ahora van 2 en esta compra/)).toBeInTheDocument()

    await persona.keyboard('NUEVO-123{Enter}')
    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Código no encontrado: NUEVO-123')
    expect(
      within(alerta).getByRole('link', { name: 'Crear producto con este código' }),
    ).toHaveAttribute('href', '/admin/productos/nuevo?codigo=NUEVO-123&compra=5')

    await persona.click(screen.getByRole('button', { name: 'Recibir 2 unidades' }))
    await persona.click(await screen.findByRole('button', { name: 'Recibir compra' }))
    expect(await screen.findByText(/Compra recibida: 2 unidades/)).toBeInTheDocument()
    expect(api.peticiones).toContainEqual({
      metodo: 'POST',
      ruta: 'compras/5/recibir/',
      cuerpo: { pagada: true, medio_pago: 'TRANSFERENCIA' },
    })
    await waitFor(() =>
      expect(guardarArchivo).toHaveBeenCalledWith(expect.any(Blob), 'etiquetas-compra-5.pdf'),
    )
    expect(api.peticiones.filter((p) => p.ruta === 'compras/5/escanear/')).toHaveLength(3)
  })
})

describe('etiquetas (A22)', () => {
  it('trae una etiqueta por unidad de la compra y descarga el PDF', async () => {
    const api = adminConApi({
      compra: {
        estado: 'RECIBIDA',
        detalles: [
          {
            id: 1,
            variacion: BUZO_BEIGE_M.id,
            sku: 'BHO086',
            cantidad: 2,
            costo_unitario: '50000.00',
            subtotal: '100000.00',
          },
        ],
      } as never,
    })
    abrirApp('/admin/etiquetas?compra=5')
    const persona = userEvent.setup()
    expect(await screen.findByLabelText('Copias de Buzo Flor · Beige · M')).toHaveValue('2')
    expect(screen.getByText('Total: 2 etiquetas')).toBeInTheDocument()
    expect(await screen.findByText(/rollo térmico 50 × 25 mm/)).toBeInTheDocument()
    await persona.click(screen.getByRole('button', { name: 'Descargar PDF para imprimir' }))
    await waitFor(() =>
      expect(guardarArchivo).toHaveBeenCalledWith(expect.any(Blob), 'etiquetas-compra-5.pdf'),
    )
    expect(api.peticiones).toContainEqual({
      metodo: 'POST',
      ruta: 'variaciones/etiquetas/',
      cuerpo: [{ variacion: 102, copias: 2 }],
    })
  })
})
