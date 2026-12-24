/** Datos y API de prueba de la tienda en línea. */
import { http, HttpResponse } from 'msw/http'

import { API_URL } from '../api/config'
import type { ProductoDetalle, ProductoLista, Venta } from '../tienda/api'
import { servidor } from './servidor'

const CATEGORIA = { id: 1, nombre: 'Buzos', slug: 'buzos', activa: true }
const NEGRO = { id: 31, nombre: 'Negro', codigo_hex: '#000000' }
const BEIGE = { id: 7, nombre: 'Beige', codigo_hex: '#E8DCC4' }
const S = { id: 1, nombre: 'S' }
const M = { id: 2, nombre: 'M' }
const L = { id: 3, nombre: 'L' }
const UNICA = { id: 9, nombre: 'Única' }

export function productoLista(
  id: number,
  nombre: string,
  extra: Partial<ProductoLista> = {},
): ProductoLista {
  return {
    id,
    nombre,
    categoria: CATEGORIA,
    precio_desde: '96000.00',
    disponible: true,
    es_nuevo: false,
    es_destacado: false,
    tiene_opciones: true,
    imagen_principal: null,
    activo: true,
    aplica_iva: true,
    ...extra,
  }
}

function variacion(
  id: number,
  color: typeof NEGRO,
  talla: typeof S,
  disponibles: number,
  precio = '96000.00',
  antes = precio,
) {
  return {
    id,
    sku: `BUHO-${String(id).padStart(6, '0')}`,
    color,
    talla,
    precio_antes_descuento: antes,
    precio_final: precio,
    descuento: antes !== precio ? { nombre: 'Navidad', tipo: 'PORCENTAJE', valor: '20.00' } : null,
    disponibles,
  }
}

/** Buzo Flor: Beige S (agotada), M (2), L (8); Negro M (5). Con 20 % de descuento. */
export const BUZO: ProductoDetalle = {
  ...productoLista(10, 'Buzo Flor', { es_nuevo: true }),
  descripcion: 'Buzo de algodón perchado.',
  imagenes: [],
  variaciones: [
    variacion(101, BEIGE, S, 0, '96000.00', '120000.00'),
    variacion(102, BEIGE, M, 2, '96000.00', '120000.00'),
    variacion(103, BEIGE, L, 8, '96000.00', '120000.00'),
    variacion(104, NEGRO, M, 5, '96000.00', '120000.00'),
  ],
}

/** Gorro sin opciones: una sola variación. */
export const GORRO: ProductoDetalle = {
  ...productoLista(20, 'Gorro tejido', { tiene_opciones: false, precio_desde: '35000.00' }),
  descripcion: '',
  imagenes: [],
  variaciones: [variacion(201, NEGRO, UNICA, 10, '35000.00')],
}

export const CONFIGURACION = {
  costo_envio_fijo: '12000.00',
  envio_gratis_desde: null,
  minutos_reserva: 30,
  dias_devolucion: 30,
  whatsapp_tienda: '300 123 4567',
  mensaje_envio:
    'El costo del envío depende de tu zona. Te contactaremos para confirmarlo; cuando lo confirmemos podrás pagar el pedido.',
}

const VARIACIONES = new Map(
  [BUZO, GORRO].flatMap((p) => p.variaciones.map((v) => [v.id, { producto: p, v }] as const)),
)

/** pedidos/cotizar/ como lo hace la API: precio final, disponibles y alcanza. */
export function cotizarComoApi(
  productos: { variacion: number; cantidad: number }[],
  tipo: string,
  precios: Record<number, string> = {},
) {
  const lineas = productos.map(({ variacion: id, cantidad }) => {
    const encontrado = VARIACIONES.get(id)
    if (!encontrado) throw new Error(`Variación ${id} desconocida`)
    const { producto, v } = encontrado
    const precio = precios[id] ?? v.precio_final
    return {
      variacion: id,
      producto: producto.nombre,
      color: v.color.nombre,
      talla: v.talla.nombre,
      cantidad,
      precio_antes_descuento: v.precio_antes_descuento,
      precio_final: precio,
      subtotal: (Number(precio) * cantidad).toFixed(2),
      disponibles: v.disponibles,
      alcanza: cantidad <= v.disponibles,
    }
  })
  const subtotal = lineas.reduce((s, l) => s + Number(l.subtotal), 0)
  const envio = tipo === 'ENVIO' ? 12000 : 0
  return {
    lineas,
    subtotal: subtotal.toFixed(2),
    tipo_envio: tipo,
    costo_envio: envio.toFixed(2),
    envio_por_confirmar: tipo === 'ENVIO',
    mensaje_envio: tipo === 'ENVIO' ? CONFIGURACION.mensaje_envio : '',
    total: (subtotal + envio).toFixed(2),
    todo_disponible: lineas.every((l) => l.alcanza),
  }
}

export function pedidoDePrueba(extra: Partial<Venta> = {}): Venta {
  return {
    id: 41,
    codigo: 'BUHO-7MW5A99W',
    canal: 'ONLINE',
    origen: 'WEB',
    estado: 'PENDIENTE_PAGO',
    cliente: null,
    nombre_cliente: 'Laura Gómez',
    email_cliente: 'laura@correo.com',
    telefono_cliente: '3001234567',
    vendedor: '',
    fecha_venta: '2026-12-24T15:00:00-05:00',
    tipo_envio: 'LOCAL',
    direccion_envio: '',
    ciudad_envio: '',
    subtotal: '192000.00',
    total_iva: '30655.46',
    costo_envio: '0.00',
    costo_envio_confirmado: false,
    envio_por_confirmar: false,
    mensaje_envio: '',
    total_venta: '192000.00',
    total_pagado: '0.00',
    saldo_pendiente: '192000.00',
    reserva_vence_en: new Date(Date.now() + 30 * 60_000).toISOString(),
    fecha_pago: null,
    motivo_cancelacion: '',
    fecha_cancelacion: null,
    notas: '',
    detalles: [
      {
        id: 1,
        variacion: 102,
        producto: 'Buzo Flor',
        sku: 'BUHO-000102',
        color: 'Beige',
        talla: 'M',
        cantidad: 2,
        precio_sin_iva: '80672.27',
        descuento_unitario: '0.00',
        iva_porcentaje: '19.00',
        iva_monto: '15327.73',
        precio_final: '96000.00',
        total_bruto: '192000.00',
        descuento_manual: '0.00',
        descuento_manual_sin_iva: '0.00',
        descuento_manual_motivo: '',
        descuento_manual_por: '',
        precio_sin_iva_con_descuento: '80672.27',
        subtotal_sin_iva: '161344.54',
        subtotal: '192000.00',
        costo_unitario: '0.00',
      },
    ],
    pagos: [
      {
        id: 7,
        venta: 41,
        metodo: 'PASARELA',
        monto: '192000.00',
        estado: 'PENDIENTE',
        referencia: 'PAGO-K2J9-XY',
        url_pago: '',
        referencia_pasarela: '',
        saldo_a_favor: '0.00',
        turno: null,
        fecha_creacion: '2026-12-24T15:00:00-05:00',
        fecha_confirmacion: null,
      },
    ],
    ...extra,
  }
}

/** Configuración, listas y productos públicos. */
export function apiDeTienda() {
  const pagina = <T>(results: T[]) => ({
    count: results.length,
    next: null,
    previous: null,
    results,
  })
  servidor.use(
    http.get(`${API_URL}/tienda/configuracion/`, () => HttpResponse.json(CONFIGURACION)),
    http.get(`${API_URL}/categorias/`, () => HttpResponse.json(pagina([CATEGORIA]))),
    http.get(`${API_URL}/tallas/`, () => HttpResponse.json(pagina([S, M, L]))),
    http.get(`${API_URL}/colores/`, () => HttpResponse.json(pagina([NEGRO, BEIGE]))),
    http.get(`${API_URL}/productos/:id/`, ({ params }) => {
      const producto = [BUZO, GORRO].find((p) => String(p.id) === params.id)
      return producto
        ? HttpResponse.json(producto)
        : HttpResponse.json({ detail: 'No encontrado.', codigo: 'not_found' }, { status: 404 })
    }),
    http.post(`${API_URL}/pedidos/cotizar/`, async ({ request }) => {
      const cuerpo = (await request.json()) as {
        productos: { variacion: number; cantidad: number }[]
        tipo_envio: string
      }
      return HttpResponse.json(cotizarComoApi(cuerpo.productos, cuerpo.tipo_envio))
    }),
  )
}
