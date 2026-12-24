import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { mesDe } from '../../admin/finanzas'
import { abrirApp, conSesionDe, USUARIOS } from '../../pruebas/app'
import { apiDeFinanzas } from '../../pruebas/finanzas'

function adminConFinanzas() {
  conSesionDe(USUARIOS.admin)
  return apiDeFinanzas()
}

const sinEspacios = (texto: string | null) => (texto ?? '').replace(/\s/g, ' ')

describe('estado de resultados (A16)', () => {
  it('muestra los totales tal como los calcula la API para el mes pedido', async () => {
    const api = adminConFinanzas()
    abrirApp('/admin/estado-resultados')
    expect(await screen.findByRole('heading', { name: 'Estado de resultados' })).toBeInTheDocument()
    await screen.findByTestId('actual-ventas_netas')
    const valor = (clave: string) => sinEspacios(screen.getByTestId(`actual-${clave}`).textContent)
    expect(valor('ventas_netas')).toBe('$ 11.173.600')
    expect(valor('costo')).toBe('−$ 5.146.196')
    expect(valor('utilidad_bruta')).toBe('$ 6.027.404')
    expect(valor('total_gastos')).toBe('−$ 3.929.395')
    expect(valor('utilidad_operacional')).toBe('$ 2.098.009')
    expect(screen.getByRole('rowheader', { name: 'Nómina (nómina)' })).toBeInTheDocument()
    expect(api.peticiones).toContainEqual(
      expect.objectContaining({ ruta: `reportes/estado-resultados/?mes=${mesDe()}` }),
    )

    fireEvent.change(screen.getByLabelText('Mes'), { target: { value: '2026-11' } })
    await waitFor(() =>
      expect(api.peticiones).toContainEqual(
        expect.objectContaining({ ruta: 'reportes/estado-resultados/?mes=2026-11' }),
      ),
    )
  })

  it('un vendedor no ve el estado de resultados ni los gastos (nómina)', async () => {
    conSesionDe(USUARIOS.vendedor)
    const api = apiDeFinanzas()
    abrirApp('/admin/estado-resultados')
    expect(await screen.findByRole('heading', { name: 'No tienes permiso' })).toBeInTheDocument()
    expect(screen.queryByText(/Nómina/)).not.toBeInTheDocument()
    expect(api.peticiones).toHaveLength(0)
  })
})

describe('gastos (A14)', () => {
  it('registra un gasto y lo anula con motivo', async () => {
    const api = adminConFinanzas()
    abrirApp('/admin/gastos')
    const persona = userEvent.setup()
    await persona.click(await screen.findByRole('button', { name: 'Registrar gasto' }))
    const formulario = screen.getByRole('form', { name: 'Registrar gasto' })
    await waitFor(() =>
      expect(within(formulario).getByRole('option', { name: 'Arriendo' })).toBeInTheDocument(),
    )
    await persona.selectOptions(within(formulario).getByLabelText('Categoría'), 'Arriendo')
    await persona.type(within(formulario).getByLabelText(/^Valor/), '3.000.000')
    await persona.type(within(formulario).getByLabelText(/^Descripción/), 'Arriendo diciembre')
    await persona.click(within(formulario).getByRole('button', { name: 'Guardar gasto' }))
    expect(await screen.findByText('Arriendo diciembre')).toBeInTheDocument()
    expect(api.peticiones).toContainEqual(
      expect.objectContaining({
        metodo: 'POST',
        ruta: 'gastos/',
        cuerpo: expect.objectContaining({
          categoria: 1,
          valor: '3000000.00',
          descripcion: 'Arriendo diciembre',
          medio_pago: 'TRANSFERENCIA',
        }),
      }),
    )

    await persona.click(screen.getByRole('button', { name: 'Anular Arriendo diciembre' }))
    const dialogo = await screen.findByRole('dialog', { name: '¿Anular este gasto?' })
    await persona.type(within(dialogo).getByLabelText(/^Motivo/), 'Quedó repetido')
    await persona.click(within(dialogo).getByRole('button', { name: 'Anular gasto' }))
    await waitFor(() =>
      expect(api.peticiones).toContainEqual({
        metodo: 'POST',
        ruta: 'gastos/1/anular/',
        cuerpo: { motivo: 'Quedó repetido' },
      }),
    )
  })
})

describe('configuración (A19)', () => {
  it('envía solo los campos que cambiaron', async () => {
    const api = adminConFinanzas()
    abrirApp('/admin/configuracion')
    const persona = userEvent.setup()
    const dias = await screen.findByLabelText(/^Días para devolver o cambiar/)
    expect(screen.getByRole('button', { name: 'Guardar cambios' })).toBeDisabled()
    await persona.clear(dias)
    await persona.type(dias, '15')
    await persona.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByText('Cambios guardados.')).toBeInTheDocument()
    expect(api.peticiones).toContainEqual({
      metodo: 'PATCH',
      ruta: 'tienda/configuracion/completa/',
      cuerpo: { dias_devolucion: 15 },
    })
  })
})

describe('pagos (A11)', () => {
  it('confirma una transferencia pendiente', async () => {
    const api = adminConFinanzas()
    abrirApp('/admin/pagos')
    const persona = userEvent.setup()
    await persona.click(await screen.findByRole('button', { name: 'Confirmar el pago N.º 31' }))
    const dialogo = await screen.findByRole('dialog')
    await persona.click(within(dialogo).getByRole('button', { name: 'Confirmar pago' }))
    await waitFor(() =>
      expect(api.peticiones).toContainEqual({
        metodo: 'POST',
        ruta: 'pagos/31/confirmar/',
        cuerpo: null,
      }),
    )
  })
})
