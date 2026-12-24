import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw/http'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { API_URL } from '../../api/config'
import { abrirApp, rutaDe } from '../../pruebas/app'
import { servidor } from '../../pruebas/servidor'
import {
  apiDeTienda,
  BUZO,
  cotizarComoApi,
  GORRO,
  pedidoDePrueba,
  productoLista,
} from '../../pruebas/tienda'
import { agregarAlCarrito, lineasCarrito } from '../../tienda/carrito'
import { guardarPedido, marcarPedidoActual } from '../../tienda/pedidosGuardados'
import { irAFuera } from '../../utilidades/navegador'

vi.mock('../../utilidades/navegador', () => ({ irAFuera: vi.fn() }))

beforeEach(() => {
  vi.mocked(irAFuera).mockClear()
  apiDeTienda()
})

function enCarrito(variacion: number, cantidad: number, precioVisto = '96000.00') {
  const producto = variacion === 201 ? GORRO : BUZO
  agregarAlCarrito({
    variacion,
    cantidad,
    producto: producto.id,
    nombre: producto.nombre,
    detalle: variacion === 201 ? '' : 'Beige · Talla M',
    imagen: null,
    precioVisto,
  })
}

describe('catálogo (T2)', () => {
  it('lista, filtra por talla, quita el filtro y carga más productos', async () => {
    const pedidas: URLSearchParams[] = []
    servidor.use(
      http.get(`${API_URL}/productos/`, ({ request }) => {
        const p = new URL(request.url).searchParams
        pedidas.push(p)
        const pagina = Number(p.get('pagina') ?? '1')
        const results =
          pagina === 1
            ? [
                productoLista(10, 'Buzo Flor', { es_nuevo: true }),
                productoLista(11, 'Gorro negro', { disponible: false }),
              ]
            : [productoLista(12, 'Chaqueta Zay')]
        return HttpResponse.json({
          count: 3,
          next: pagina === 1 ? 'siguiente' : null,
          previous: null,
          results,
        })
      }),
    )
    const { router } = abrirApp('/catalogo')
    expect(await screen.findByRole('link', { name: /Buzo Flor/ })).toHaveAttribute(
      'href',
      '/producto/10',
    )
    expect(screen.getByText('3 productos')).toBeInTheDocument()
    expect(screen.getByText('Agotado')).toBeInTheDocument()
    expect(screen.getByText('Desde')).toBeInTheDocument()

    const persona = userEvent.setup()
    await persona.click(screen.getByText('Filtros y orden'))
    await persona.selectOptions(await screen.findByLabelText('Talla'), 'M')
    await waitFor(() => expect(rutaDe(router)).toBe('/catalogo?talla=2'))
    await waitFor(() => expect(pedidas.at(-1)?.get('talla')).toBe('2'))
    expect(pedidas.at(-1)?.get('tamano')).toBe('12')

    await persona.click(screen.getByRole('button', { name: /Talla: M/ }))
    await waitFor(() => expect(rutaDe(router)).toBe('/catalogo'))

    await persona.click(await screen.findByRole('button', { name: 'Ver más productos' }))
    expect(await screen.findByRole('link', { name: /Chaqueta Zay/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Buzo Flor/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ver más productos' })).not.toBeInTheDocument()
  })

  it('la búsqueda del inicio llega al catálogo', async () => {
    let busqueda: string | null = null
    servidor.use(
      http.get(`${API_URL}/productos/`, ({ request }) => {
        busqueda = new URL(request.url).searchParams.get('search')
        return HttpResponse.json({ count: 0, next: null, previous: null, results: [] })
      }),
    )
    const { router } = abrirApp('/')
    const persona = userEvent.setup()
    await persona.type(screen.getByLabelText('Buscar productos'), 'buzo{Enter}')
    await waitFor(() => expect(rutaDe(router)).toBe('/catalogo?q=buzo'))
    expect(
      await screen.findByRole('heading', { name: 'Resultados para «buzo»' }),
    ).toBeInTheDocument()
    await waitFor(() => expect(busqueda).toBe('buzo'))
    expect(
      await screen.findByText('No encontramos productos con estos filtros.'),
    ).toBeInTheDocument()
  })
})

describe('producto (T3)', () => {
  it('elige color y talla, tacha las agotadas y agrega al carrito', async () => {
    abrirApp('/producto/10')
    expect(await screen.findByRole('heading', { name: 'Buzo Flor' })).toBeInTheDocument()

    const persona = userEvent.setup()
    await persona.click(screen.getByRole('radio', { name: /Beige/ }))
    expect(screen.getByRole('radio', { name: /^S\s*\(agotada\)$/ })).toBeDisabled()
    await persona.click(screen.getByRole('radio', { name: 'M' }))
    expect(screen.getByText('Quedan 2 en talla M')).toBeInTheDocument()
    expect(screen.getByText('−20 % · Navidad')).toBeInTheDocument()

    // No deja pedir más de lo disponible
    await persona.click(screen.getByRole('button', { name: 'Agregar uno' }))
    expect(screen.getByRole('button', { name: 'Agregar uno' })).toBeDisabled()
    await persona.click(screen.getByRole('button', { name: 'Agregar al carrito' }))

    expect(screen.getByText('Agregaste 2 unidades de Buzo Flor al carrito.')).toBeInTheDocument()
    expect(lineasCarrito()).toMatchObject([
      { variacion: 102, cantidad: 2, detalle: 'Beige · Talla M', precioVisto: '96000.00' },
    ])
    const menu = screen.getByRole('navigation', { name: 'Tienda' })
    expect(
      within(menu).getByRole('link', { name: /^Carrito\s*:\s*2\s*productos$/ }),
    ).toBeInTheDocument()
    // Ya están todas las unidades en el carrito
    expect(screen.getByRole('button', { name: 'Agregar al carrito' })).toBeDisabled()
  })

  it('sin opciones no muestra color ni talla', async () => {
    abrirApp('/producto/20')
    expect(await screen.findByRole('heading', { name: 'Gorro tejido' })).toBeInTheDocument()
    expect(screen.queryByRole('radio')).not.toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Agregar al carrito' }))
    expect(lineasCarrito()).toMatchObject([{ variacion: 201, cantidad: 1, detalle: '' }])
  })

  it('un producto inactivo o inexistente lo dice', async () => {
    abrirApp('/producto/999')
    expect(
      await screen.findByRole('heading', { name: 'Este producto ya no está disponible' }),
    ).toBeInTheDocument()
  })
})

describe('carrito (T4)', () => {
  it('recotiza al abrir y al cambiar cantidades, y avisa si el precio cambió', async () => {
    enCarrito(102, 1, '120000.00')
    enCarrito(201, 1, '35000.00')
    const cotizadas: unknown[] = []
    servidor.use(
      http.post(`${API_URL}/pedidos/cotizar/`, async ({ request }) => {
        const cuerpo = (await request.json()) as {
          productos: { variacion: number; cantidad: number }[]
          tipo_envio: string
        }
        cotizadas.push(cuerpo)
        return HttpResponse.json(cotizarComoApi(cuerpo.productos, cuerpo.tipo_envio))
      }),
    )
    abrirApp('/carrito')
    expect(await screen.findByRole('heading', { name: 'Carrito (2)' })).toBeInTheDocument()
    expect(
      await screen.findByText(/El precio de Buzo Flor bajó de \$ 120.000 a \$ 96.000/),
    ).toBeInTheDocument()
    expect(screen.getByText('$ 131.000', { selector: '.total dd' })).toBeInTheDocument()
    expect(cotizadas[0]).toEqual({
      productos: [
        { variacion: 102, cantidad: 1 },
        { variacion: 201, cantidad: 1 },
      ],
      tipo_envio: 'LOCAL',
    })

    const persona = userEvent.setup()
    const gorro = screen.getByRole('group', { name: 'Cantidad de Gorro tejido' })
    await persona.click(within(gorro).getByRole('button', { name: 'Agregar uno' }))
    await waitFor(() => expect(screen.getAllByText('$ 166.000').length).toBeGreaterThan(0))
    expect(cotizadas.at(-1)).toMatchObject({
      productos: [
        { variacion: 102, cantidad: 1 },
        { variacion: 201, cantidad: 2 },
      ],
    })
    expect(screen.getByRole('button', { name: 'Continuar con la compra' })).toBeEnabled()
  })

  it('si no alcanzan las unidades no deja continuar', async () => {
    enCarrito(102, 3)
    abrirApp('/carrito')
    expect(await screen.findByText('Solo quedan 2.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Continuar con la compra' })).toBeDisabled()
  })

  it('vacío invita al catálogo', async () => {
    abrirApp('/carrito')
    expect(await screen.findByText('Tu carrito está vacío.')).toBeInTheDocument()
  })
})

describe('compra completa (T5 → T6 → T7)', () => {
  it('crea el pedido, muestra la reserva, va a la pasarela y al volver confirma el pago', async () => {
    enCarrito(102, 2)
    let creado: Record<string, unknown> = {}
    let pagado: unknown = null
    const pedido = pedidoDePrueba()
    servidor.use(
      http.post(`${API_URL}/pedidos/`, async ({ request }) => {
        creado = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(pedido, { status: 201 })
      }),
      http.post(`${API_URL}/pedidos/consultar/`, () => HttpResponse.json(pedido)),
      http.post(`${API_URL}/pedidos/41/pagar/`, async ({ request }) => {
        pagado = await request.json()
        return HttpResponse.json({
          pedido: pedido.codigo,
          referencia: 'PAGO-K2J9-XY',
          monto: '192000.00',
          pasarela: 'wompi',
          url_pago: 'https://checkout.wompi.co/l/prueba',
        })
      }),
    )
    const { router } = abrirApp('/compra/datos')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Nombre completo'), 'Laura Gómez')
    await persona.type(screen.getByLabelText('Correo'), 'laura@correo.com')
    await persona.type(screen.getByLabelText('Celular'), '300 123 4567')
    expect(await screen.findByText('$ 192.000', { selector: '.total dd' })).toBeInTheDocument()
    await persona.click(screen.getByRole('button', { name: 'Confirmar pedido e ir a pagar' }))

    await waitFor(() => expect(rutaDe(router)).toBe('/compra/pago?pedido=BUHO-7MW5A99W'))
    expect(creado).toEqual({
      nombre_cliente: 'Laura Gómez',
      email_cliente: 'laura@correo.com',
      telefono_cliente: '300 123 4567',
      tipo_envio: 'LOCAL',
      direccion_envio: '',
      ciudad_envio: '',
      notas: '',
      productos: [{ variacion: 102, cantidad: 2 }],
      metodo_pago: 'PASARELA',
    })
    expect(await screen.findByRole('heading', { name: 'Paga tu pedido' })).toBeInTheDocument()
    expect(screen.getByRole('timer')).toHaveTextContent(/(30:00|29:5\d)/)
    expect(screen.getByText('PAGO-K2J9-XY')).toBeInTheDocument()
    expect(screen.getByText('$ 192.000', { selector: '.total dd' })).toBeInTheDocument()
    // El carrito sigue hasta que se pague
    expect(lineasCarrito()).toHaveLength(1)

    await persona.click(screen.getByRole('button', { name: 'Pagar ahora' }))
    await waitFor(() => expect(irAFuera).toHaveBeenCalledWith('https://checkout.wompi.co/l/prueba'))
    expect(pagado).toEqual({ referencia: 'BUHO-7MW5A99W', correo: 'laura@correo.com' })
    expect(screen.getByRole('button', { name: 'Pagar ahora' })).toBeDisabled()

    // La pasarela devuelve al cliente a /pedido/{codigo}; el webhook ya confirmó el pago
    servidor.use(
      http.post(`${API_URL}/pedidos/consultar/`, () =>
        HttpResponse.json(
          pedidoDePrueba({
            estado: 'PAGADA',
            fecha_pago: '2026-12-24T15:21:00-05:00',
            total_pagado: '192000.00',
            saldo_pendiente: '0.00',
            pagos: [],
          }),
        ),
      ),
    )
    await router.navigate('/pedido/BUHO-7MW5A99W?id=123-abc&env=test')
    expect(await screen.findByRole('heading', { name: '¡Pago recibido!' })).toBeInTheDocument()
    expect(screen.getByText(/Te enviamos el resumen a laura@correo.com/)).toBeInTheDocument()
    expect(screen.getByText('Total pagado')).toBeInTheDocument()
    await waitFor(() => expect(lineasCarrito()).toEqual([]))
  })

  it('con envío a domicilio pide dirección y no deja pagar hasta confirmar el envío', async () => {
    enCarrito(102, 1)
    const pedido = pedidoDePrueba({
      tipo_envio: 'ENVIO',
      direccion_envio: 'Calle 45 # 12-30',
      ciudad_envio: 'Bogotá',
      envio_por_confirmar: true,
      mensaje_envio: 'El costo del envío depende de tu zona.',
    })
    let creado: Record<string, unknown> = {}
    servidor.use(
      http.post(`${API_URL}/pedidos/`, async ({ request }) => {
        creado = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(pedido, { status: 201 })
      }),
      http.post(`${API_URL}/pedidos/consultar/`, () => HttpResponse.json(pedido)),
    )
    abrirApp('/compra/datos')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Nombre completo'), 'Laura Gómez')
    await persona.type(screen.getByLabelText('Correo'), 'laura@correo.com')
    await persona.type(screen.getByLabelText('Celular'), '3001234567')
    await persona.click(screen.getByRole('radio', { name: /Envío a domicilio/ }))
    expect(await screen.findByText('Por confirmar')).toBeInTheDocument()
    expect(screen.getByText('Total sin envío')).toBeInTheDocument()
    await persona.click(screen.getByRole('button', { name: 'Confirmar pedido' }))
    expect(await screen.findByText('Escribe la dirección.')).toBeInTheDocument()

    await persona.type(screen.getByLabelText('Dirección'), 'Calle 45 # 12-30')
    await persona.type(screen.getByLabelText('Ciudad'), 'Bogotá')
    await persona.click(screen.getByRole('button', { name: 'Confirmar pedido' }))

    expect(await screen.findByText('Estamos confirmando el costo del envío.')).toBeInTheDocument()
    expect(creado).toMatchObject({
      tipo_envio: 'ENVIO',
      direccion_envio: 'Calle 45 # 12-30',
      ciudad_envio: 'Bogotá',
    })
    expect(screen.getByRole('button', { name: 'Pagar ahora' })).toBeDisabled()
    expect(screen.getByRole('link', { name: /Escribir por WhatsApp/ })).toHaveAttribute(
      'href',
      expect.stringContaining('https://wa.me/573001234567?text='),
    )
  })

  it('si la reserva venció ofrece volver a intentarlo con el carrito', async () => {
    enCarrito(102, 1)
    guardarPedido('BUHO-7MW5A99W', 'laura@correo.com')
    marcarPedidoActual('BUHO-7MW5A99W')
    servidor.use(
      http.post(`${API_URL}/pedidos/consultar/`, () =>
        HttpResponse.json(
          pedidoDePrueba({ reserva_vence_en: new Date(Date.now() - 1000).toISOString() }),
        ),
      ),
    )
    const { router } = abrirApp('/compra/pago?pedido=BUHO-7MW5A99W')
    expect(await screen.findByRole('heading', { name: 'Tu reserva venció' })).toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Volver a intentarlo' }))
    await waitFor(() => expect(rutaDe(router)).toBe('/compra/datos'))
    expect(await screen.findByLabelText('Nombre completo')).toBeInTheDocument()
  })

  it('si la API rechaza el pedido muestra el motivo', async () => {
    enCarrito(102, 1)
    servidor.use(
      http.post(`${API_URL}/pedidos/`, () =>
        HttpResponse.json(
          { detail: 'No hay suficientes unidades de Buzo Flor (Beige, M).', codigo: 'invalid' },
          { status: 400 },
        ),
      ),
    )
    abrirApp('/compra/datos')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Nombre completo'), 'Laura')
    await persona.type(screen.getByLabelText('Correo'), 'laura@correo.com')
    await persona.type(screen.getByLabelText('Celular'), '3001234567')
    await persona.click(screen.getByRole('button', { name: 'Confirmar pedido e ir a pagar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No hay suficientes unidades')
    expect(screen.getByRole('link', { name: 'Revisar el carrito' })).toBeInTheDocument()
  })
})

describe('seguimiento sin cuenta (T7)', () => {
  it('consulta con el código y el correo y abre el pedido', async () => {
    // La página del pedido puede volver a consultar (con el código en mayúsculas): se revisa la primera.
    const cuerpos: unknown[] = []
    servidor.use(
      http.post(`${API_URL}/pedidos/consultar/`, async ({ request }) => {
        cuerpos.push(await request.json())
        return HttpResponse.json(pedidoDePrueba({ estado: 'ENVIADA', pagos: [] }))
      }),
    )
    const { router } = abrirApp('/seguimiento')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Código del pedido'), 'buho-7mw5a99w')
    await persona.type(screen.getByLabelText('Correo'), 'laura@correo.com')
    await persona.click(screen.getByRole('button', { name: 'Ver el pedido' }))
    await waitFor(() => expect(rutaDe(router)).toBe('/pedido/BUHO-7MW5A99W'))
    expect(
      await screen.findByRole('heading', { name: 'Tu pedido va en camino' }),
    ).toBeInTheDocument()
    expect(cuerpos[0]).toEqual({ referencia: 'buho-7mw5a99w', correo: 'laura@correo.com' })
  })

  it('un pedido que no se encuentra lo dice', async () => {
    servidor.use(
      http.post(`${API_URL}/pedidos/consultar/`, () =>
        HttpResponse.json(
          { detail: 'No encontramos un pedido con ese código y ese correo.', codigo: 'not_found' },
          { status: 404 },
        ),
      ),
    )
    abrirApp('/seguimiento')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Código del pedido'), 'BUHO-NOEXISTE')
    await persona.type(screen.getByLabelText('Correo'), 'otra@correo.com')
    await persona.click(screen.getByRole('button', { name: 'Ver el pedido' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No encontramos un pedido')
  })

  it('un pedido sin correo guardado en el navegador pide el correo', async () => {
    servidor.use(
      http.post(`${API_URL}/pedidos/consultar/`, () =>
        HttpResponse.json(pedidoDePrueba({ pagos: [] })),
      ),
    )
    abrirApp('/pedido/BUHO-7MW5A99W')
    expect(
      await screen.findByText('Para verlo, escribe el correo con que hiciste el pedido.'),
    ).toBeInTheDocument()
    const persona = userEvent.setup()
    await persona.type(screen.getByLabelText('Correo'), 'laura@correo.com')
    await persona.click(screen.getByRole('button', { name: 'Ver el pedido' }))
    expect(await screen.findByRole('heading', { name: 'Esperando tu pago' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a pagar' })).toBeInTheDocument()
  })
})
