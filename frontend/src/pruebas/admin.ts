/** API falsa de la administración, con estado: productos, variaciones y una compra. */
import { http, HttpResponse } from 'msw/http'

import type { Compra, VariacionAdmin } from '../admin/api'
import { API_URL } from '../api/config'
import type { PeticionRegistrada } from './caja'
import { servidor } from './servidor'

export const COLORES = [
  { id: 1, nombre: 'Beige', codigo_hex: '#E8DCC4' },
  { id: 2, nombre: 'Negro', codigo_hex: '#000000' },
  { id: 3, nombre: 'Verde', codigo_hex: '#2F6B3A' },
]
export const TALLAS = [
  { id: 1, nombre: 'S' },
  { id: 2, nombre: 'M' },
  { id: 3, nombre: 'L' },
]

const pagina = <T>(results: T[]) => ({ count: results.length, next: null, previous: null, results })

export function variacionAdmin(extra: Partial<VariacionAdmin> & { id: number }): VariacionAdmin {
  const color = COLORES.find((c) => c.id === (extra.color ?? 1)) ?? COLORES[0]!
  const talla = TALLAS.find((t) => t.id === (extra.talla ?? 2)) ?? TALLAS[1]!
  return {
    producto: 10,
    producto_nombre: 'Buzo Flor',
    color: color.id,
    color_nombre: color.nombre,
    talla: talla.id,
    talla_nombre: talla.nombre,
    sku: `BHO${extra.id}`,
    codigo_barras: '',
    stock: 0,
    disponibles: 0,
    precio_compra: '50000.00',
    porcentaje_ganancia: '40.00',
    precio_final: '96000.00',
    precio_antes_descuento: '96000.00',
    ...extra,
  } as VariacionAdmin
}

export const BUZO_BEIGE_M = variacionAdmin({
  id: 102,
  sku: 'BHO086',
  codigo_barras: '7700000000017',
  stock: 3,
})

function compraBorrador(id: number): Compra {
  return {
    id,
    proveedor: null,
    numero_factura: 'F-001',
    fecha_compra: '2026-12-24',
    estado: 'BORRADOR',
    detalles: [],
    total: '0.00',
  } as unknown as Compra
}

/** Monta la API falsa y devuelve el estado para revisar qué recibió. */
export function apiDeAdmin(opciones: { compra?: Partial<Compra> } = {}) {
  const estado = {
    peticiones: [] as PeticionRegistrada[],
    productos: new Map<number, { id: number; nombre: string }>([
      [10, { id: 10, nombre: 'Buzo Flor' }],
    ]),
    variaciones: [BUZO_BEIGE_M] as VariacionAdmin[],
    compra: { ...compraBorrador(5), ...opciones.compra } as Compra,
    siguiente: 500,
  }
  const registrar = (metodo: string, ruta: string, cuerpo: unknown) =>
    estado.peticiones.push({ metodo, ruta, cuerpo })
  const producto = (id: number, nombre: string) => ({
    id,
    nombre,
    descripcion: '',
    categoria: null,
    activo: true,
    aplica_iva: true,
    es_destacado: false,
    imagenes: [],
    variaciones: [],
  })
  const recalcular = (c: Compra) => {
    const total = c.detalles.reduce((s, d) => s + d.cantidad * Number(d.costo_unitario), 0)
    return { ...c, total: total.toFixed(2) } as Compra
  }
  const pdf = () => new HttpResponse('%PDF-1.4', { headers: { 'Content-Type': 'application/pdf' } })

  servidor.use(
    http.get(`${API_URL}/categorias/`, () => HttpResponse.json(pagina([]))),
    http.get(`${API_URL}/colores/`, () => HttpResponse.json(pagina(COLORES))),
    http.get(`${API_URL}/tallas/`, () => HttpResponse.json(pagina(TALLAS))),
    http.get(`${API_URL}/proveedores/`, () => HttpResponse.json(pagina([]))),
    http.get(`${API_URL}/imagenes/`, () => HttpResponse.json(pagina([]))),
    http.get(`${API_URL}/tienda/configuracion/completa/`, () =>
      HttpResponse.json({
        etiqueta_formato: 'ROLLO',
        etiqueta_ancho_mm: '50.00',
        etiqueta_alto_mm: '25.00',
      }),
    ),
    http.post(`${API_URL}/productos/`, async ({ request }) => {
      const cuerpo = (await request.json()) as { nombre: string }
      registrar('POST', 'productos/', cuerpo)
      const id = 50
      estado.productos.set(id, { id, nombre: cuerpo.nombre })
      return HttpResponse.json(producto(id, cuerpo.nombre), { status: 201 })
    }),
    http.get(`${API_URL}/productos/:id/`, ({ params }) => {
      const p = estado.productos.get(Number(params.id))
      return p
        ? HttpResponse.json(producto(p.id, p.nombre))
        : HttpResponse.json({ detail: 'No encontrado.' }, { status: 404 })
    }),
    http.get(`${API_URL}/variaciones/`, ({ request }) => {
      const filtro = new URL(request.url).searchParams.get('producto')
      return HttpResponse.json(
        pagina(
          filtro
            ? estado.variaciones.filter((v) => v.producto === Number(filtro))
            : estado.variaciones,
        ),
      )
    }),
    http.post(`${API_URL}/productos/:id/variaciones/generar/`, async ({ params, request }) => {
      const cuerpo = (await request.json()) as {
        colores: number[]
        tallas: number[]
        stock_inicial: { color: number; talla: number; stock: number }[]
      }
      registrar('POST', `productos/${String(params.id)}/variaciones/generar/`, cuerpo)
      const p = estado.productos.get(Number(params.id))
      const creadas = cuerpo.stock_inicial.map((x) =>
        variacionAdmin({
          id: estado.siguiente++,
          producto: Number(params.id),
          producto_nombre: p?.nombre ?? '',
          color: x.color,
          talla: x.talla,
          stock: x.stock,
          disponibles: x.stock,
        }),
      )
      estado.variaciones.push(...creadas)
      return HttpResponse.json({ simulado: false, creadas, omitidas: [] }, { status: 201 })
    }),
    http.post(`${API_URL}/variaciones/etiquetas/`, async ({ request }) => {
      registrar('POST', 'variaciones/etiquetas/', await request.json())
      return pdf()
    }),
    http.get(`${API_URL}/compras/:id/`, () => HttpResponse.json(recalcular(estado.compra))),
    http.post(`${API_URL}/compras/:id/escanear/`, async ({ request }) => {
      const cuerpo = (await request.json()) as { codigo: string; cantidad: number }
      registrar('POST', 'compras/5/escanear/', cuerpo)
      const v = estado.variaciones.find(
        (x) => x.codigo_barras === cuerpo.codigo || x.sku === cuerpo.codigo,
      )
      if (!v)
        return HttpResponse.json(
          { detail: 'No hay una variación con ese código.' },
          { status: 404 },
        )
      const c = estado.compra
      const existente = c.detalles.find((d) => d.variacion === v.id)
      const detalles = existente
        ? c.detalles.map((d) =>
            d === existente ? { ...d, cantidad: d.cantidad + 1, subtotal: '' } : d,
          )
        : [
            ...c.detalles,
            {
              id: c.detalles.length + 1,
              variacion: v.id,
              sku: v.sku,
              cantidad: 1,
              costo_unitario: '50000.00',
              subtotal: '',
            },
          ]
      estado.compra = recalcular({ ...c, detalles } as Compra)
      const linea = estado.compra.detalles.find((d) => d.variacion === v.id)
      return HttpResponse.json({
        linea,
        producto: v.producto_nombre,
        color: v.color_nombre,
        talla: v.talla_nombre,
        unidades_totales: estado.compra.detalles.reduce((s, d) => s + d.cantidad, 0),
        lineas: estado.compra.detalles.length,
        total: estado.compra.total,
      })
    }),
    http.post(`${API_URL}/compras/:id/recibir/`, async ({ request }) => {
      registrar('POST', 'compras/5/recibir/', await request.json())
      estado.compra = { ...estado.compra, estado: 'RECIBIDA' } as Compra
      return HttpResponse.json(recalcular(estado.compra))
    }),
    http.get(`${API_URL}/compras/:id/etiquetas/`, () => {
      registrar('GET', 'compras/5/etiquetas/', null)
      return pdf()
    }),
  )
  return estado
}
