import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { guardarVentaActual } from '../../caja/ventaActual'
import { abrirApp, conSesionDe, rutaDe, USUARIOS } from '../../pruebas/app'
import { apiDeCaja, ventaArmada } from '../../pruebas/caja'

function vendedorEnCaja(opciones: Parameters<typeof apiDeCaja>[0] = {}) {
  conSesionDe(USUARIOS.vendedor)
  return apiDeCaja(opciones)
}

describe('turno de caja (C1)', () => {
  it('sin turno abierto pide el efectivo inicial y después deja vender', async () => {
    const api = vendedorEnCaja({ turno: null })
    const { router } = abrirApp('/caja')
    await waitFor(() => expect(rutaDe(router)).toBe('/caja/abrir-turno'))
    const campo = await screen.findByLabelText('Efectivo en la caja al empezar')
    await waitFor(() => expect(campo).toHaveFocus())
    await userEvent.setup().keyboard('100.000{Enter}')
    await waitFor(() => expect(rutaDe(router)).toBe('/caja'))
    expect(await screen.findByRole('heading', { name: 'Venta' })).toBeInTheDocument()
    expect(screen.getByText(/Turno desde/)).toBeInTheDocument()
    expect(api.peticiones).toContainEqual({
      metodo: 'POST',
      ruta: 'caja/turnos/',
      cuerpo: { efectivo_inicial: '100000.00' },
    })
  })
})

describe('venta en el mostrador (C2 a C4)', () => {
  it('se completa solo con teclado y lector', async () => {
    const api = vendedorEnCaja()
    const { router } = abrirApp('/caja')
    const persona = userEvent.setup()
    const buscador = await screen.findByLabelText('Escanea o busca un producto')
    await waitFor(() => expect(buscador).toHaveFocus())

    // Dos escaneos muy seguidos: el código de barras y el SKU del mismo buzo.
    await persona.keyboard('7700000000017{Enter}BHO086{Enter}')
    const lineas = await screen.findByRole('list', { name: 'Productos de la venta' })
    await waitFor(() =>
      expect(
        within(lineas).getByRole('group', { name: /Cantidad de Buzo Flor/ }),
      ).toHaveTextContent('2'),
    )
    expect(api.peticiones.filter((p) => p.ruta === 'ventas/')).toHaveLength(1)
    await waitFor(() => expect(buscador).toHaveFocus())

    // Sin código exacto, busca por nombre; Tab hasta «Agregar» y Enter.
    await persona.keyboard('gorro{Enter}')
    const agregar = await screen.findByRole('button', { name: /Agregar Gorro tejido/ })
    await persona.tab()
    await persona.tab()
    expect(agregar).toHaveFocus()
    await persona.keyboard('{Enter}')
    expect(await within(lineas).findByText('Gorro tejido')).toBeInTheDocument()
    await waitFor(() => expect(buscador).toHaveFocus())
    expect(screen.getByRole('button', { name: /^Cobrar \$\s227\.000/ })).toBeEnabled()

    // F9 lleva al cobro; Enter con el campo vacío cobra el valor exacto en efectivo.
    await persona.keyboard('{F9}')
    await waitFor(() => expect(rutaDe(router)).toBe('/caja/cobro/1'))
    const recibido = await screen.findByLabelText('Efectivo recibido')
    await waitFor(() => expect(recibido).toHaveFocus())
    await persona.keyboard('{Enter}')
    await waitFor(() => expect(rutaDe(router)).toBe('/caja/recibo/1'))
    expect(await screen.findByRole('heading', { name: 'Venta N.º 1 cobrada' })).toBeInTheDocument()
    expect(api.peticiones).toContainEqual({
      metodo: 'POST',
      ruta: 'pagos/',
      cuerpo: { metodo: 'EFECTIVO', monto: '227000.00', confirmar: true },
    })
    const recibo = screen.getByRole('article', { name: 'Recibo' })
    expect(recibo).toHaveTextContent('2 × Buzo Flor (Beige · M)')
    expect(recibo).toHaveTextContent('1 × Gorro tejido (Negro)')
    expect(screen.getByRole('button', { name: 'Imprimir recibo' })).toHaveFocus()
  })

  it('el cobro mixto suma bien y el cambio sale de lo que faltaba', async () => {
    const api = vendedorEnCaja({ ventas: [ventaArmada(1)] })
    const { router } = abrirApp('/caja/cobro/1')
    const persona = userEvent.setup()
    const resumen = await screen.findByRole('complementary', { name: 'Resumen del cobro' })
    expect(resumen).toHaveTextContent('Falta$ 131.000')

    await persona.click(screen.getByRole('radio', { name: 'Tarjeta' }))
    await persona.type(screen.getByLabelText('Valor con Tarjeta'), '200.000{Enter}')
    expect(await screen.findByText(/No puedes cobrar más de lo que falta/)).toBeInTheDocument()
    await persona.clear(screen.getByLabelText('Valor con Tarjeta'))
    await persona.type(screen.getByLabelText('Valor con Tarjeta'), '50.000{Enter}')
    expect(
      await screen.findByText('Pago de $ 50.000 registrado. Falta $ 81.000.'),
    ).toBeInTheDocument()
    expect(resumen).toHaveTextContent('Pagado$ 50.000')

    await persona.click(screen.getByRole('radio', { name: 'Efectivo' }))
    await persona.type(screen.getByLabelText('Efectivo recibido'), '100.000')
    expect(screen.getByText('Cambio para el cliente').parentElement).toHaveTextContent('$ 19.000')
    await persona.keyboard('{Enter}')
    await waitFor(() => expect(rutaDe(router)).toBe('/caja/recibo/1'))

    const pagos = api.peticiones.filter((p) => p.ruta === 'pagos/').map((p) => p.cuerpo)
    expect(pagos).toEqual([
      { metodo: 'TARJETA', monto: '50000.00', confirmar: true },
      { metodo: 'EFECTIVO', monto: '81000.00', confirmar: true },
    ])
    const recibo = await screen.findByRole('article', { name: 'Recibo' })
    expect(recibo).toHaveTextContent('Tarjeta$ 50.000')
    expect(recibo).toHaveTextContent('Efectivo$ 81.000')
    expect(recibo).toHaveTextContent('Efectivo recibido$ 100.000')
    expect(recibo).toHaveTextContent('Cambio$ 19.000')
  })

  it('un descuento mayor al permitido muestra la explicación de la API', async () => {
    vendedorEnCaja({ ventas: [ventaArmada(1)] })
    guardarVentaActual('vendedor1', 1)
    abrirApp('/caja')
    const persona = userEvent.setup()
    await persona.click(
      await screen.findByRole('button', { name: 'Descuento de Buzo Flor Beige · M' }),
    )
    await persona.type(screen.getByLabelText('Descuento para la línea (con IVA)'), '20.000')
    await persona.type(
      within(screen.getByRole('list', { name: 'Productos de la venta' })).getByLabelText('Motivo'),
      'Cliente frecuente',
    )
    await persona.click(screen.getByRole('button', { name: 'Aplicar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Como vendedor puedes descontar hasta el 10 %',
    )
  })
})

describe('cierre de caja (C8)', () => {
  it('es ciego: el esperado aparece solo después de cerrar', async () => {
    const api = vendedorEnCaja()
    abrirApp('/caja/cierre')
    const persona = userEvent.setup()
    await screen.findByRole('heading', { name: 'Cierre de caja' })
    await persona.type(screen.getByLabelText('Billetes de $ 50.000'), '1')
    await persona.type(screen.getByLabelText('Billetes de $ 20.000'), '2')
    expect(screen.queryByText(/Efectivo esperado/)).not.toBeInTheDocument()

    await persona.click(screen.getByRole('button', { name: /^Cerrar turno con \$\s90\.000$/ }))
    await persona.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Cerrar turno' }),
    )
    expect(
      await screen.findByText(/escribe una nota que explique la diferencia/),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Efectivo esperado/)).not.toBeInTheDocument()

    await persona.type(screen.getByLabelText('Nota (opcional)'), 'Pagué un domicilio')
    await persona.click(screen.getByRole('button', { name: /^Cerrar turno con \$\s90\.000$/ }))
    await persona.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Cerrar turno' }),
    )
    expect(await screen.findByRole('heading', { name: 'Turno cerrado' })).toBeInTheDocument()
    expect(screen.getByText('Efectivo esperado').nextSibling).toHaveTextContent('$ 100.000')
    expect(screen.getByText('Faltan $ 10.000.')).toBeInTheDocument()
    expect(api.peticiones.filter((p) => p.ruta === 'cerrar').at(-1)?.cuerpo).toEqual({
      efectivo_contado: '90000.00',
      nota: 'Pagué un domicilio',
    })
  })
})

describe('devoluciones y pedidos (C6, C9)', () => {
  it('una devolución con saldo a favor entrega el código del vale', async () => {
    const api = vendedorEnCaja({ ventas: [ventaArmada(1, { estado: 'PAGADA' })] })
    abrirApp('/caja/devoluciones')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Número de venta'), '1{Enter}')
    await persona.type(
      await screen.findByLabelText('Unidades a devolver de Buzo Flor Beige · M'),
      '1',
    )
    await persona.click(screen.getByRole('radio', { name: 'Saldo a favor' }))
    await persona.type(screen.getByLabelText('Motivo'), 'No le quedó')
    await persona.click(screen.getByRole('button', { name: 'Registrar devolución' }))
    expect(await screen.findByText('SAF-7K2M9Q')).toBeInTheDocument()
    expect(api.peticiones.find((p) => p.ruta === 'devoluciones/')?.cuerpo).toEqual({
      venta: 1,
      tipo: 'DEVOLUCION',
      motivo: 'No le quedó',
      forma_reembolso: 'SALDO_A_FAVOR',
      metodo_reembolso: '',
      lineas: [{ detalle_venta: 901, cantidad: 1, reingresa_stock: true }],
    })
  })

  it('un pedido con envío por confirmar recibe su costo', async () => {
    const api = vendedorEnCaja({
      ventas: [
        ventaArmada(5, {
          canal: 'ONLINE',
          estado: 'PENDIENTE_PAGO',
          envio_por_confirmar: true,
          tipo_envio: 'ENVIO',
          nombre_cliente: 'Laura Gómez',
          direccion_envio: 'Cra 45 # 10-20',
          ciudad_envio: 'Medellín',
        }),
      ],
    })
    abrirApp('/caja/pedidos')
    const persona = userEvent.setup()
    const pedido = await screen.findByRole('article', { name: 'Pedido BUHO-CAJA5' })
    expect(pedido).toHaveTextContent('Envío a Cra 45 # 10-20, Medellín')
    await persona.type(within(pedido).getByLabelText('Costo del envío (sin IVA)'), '12.000{Enter}')
    expect(
      await screen.findByText('No hay pedidos esperando el costo del envío.'),
    ).toBeInTheDocument()
    expect(api.peticiones).toContainEqual({
      metodo: 'POST',
      ruta: 'envio/',
      cuerpo: { costo_envio: '12000.00' },
    })
  })
})
