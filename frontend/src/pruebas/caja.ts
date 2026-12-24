/** API falsa de la caja, con estado: turno, ventas, pagos y devoluciones. */
import { http, HttpResponse } from 'msw/http'

import { API_URL } from '../api/config'
import type { Turno, VentaCaja } from '../caja/api'
import { servidor } from './servidor'
import { CONFIGURACION } from './tienda'

type VariacionFalsa = {
  id: number
  sku: string
  codigo_barras: string
  producto: { id: number; nombre: string }
  color: { id: number; nombre: string; codigo_hex: string }
  talla: { id: number; nombre: string }
  precio_antes_descuento: string
  precio_final: string
  descuento: null
  stock: number
  disponibles: number
}

export const BUZO_M: VariacionFalsa = {
  id: 102,
  sku: 'BHO086',
  codigo_barras: '7700000000017',
  producto: { id: 10, nombre: 'Buzo Flor' },
  color: { id: 7, nombre: 'Beige', codigo_hex: '#E8DCC4' },
  talla: { id: 2, nombre: 'M' },
  precio_antes_descuento: '96000.00',
  precio_final: '96000.00',
  descuento: null,
  stock: 5,
  disponibles: 5,
}

export const GORRO_NEGRO: VariacionFalsa = {
  id: 201,
  sku: 'BHO120',
  codigo_barras: '7700000000024',
  producto: { id: 20, nombre: 'Gorro tejido' },
  color: { id: 31, nombre: 'Negro', codigo_hex: '#000000' },
  talla: { id: 9, nombre: 'Única' },
  precio_antes_descuento: '35000.00',
  precio_final: '35000.00',
  descuento: null,
  stock: 10,
  disponibles: 10,
}

const VARIACIONES = [BUZO_M, GORRO_NEGRO]

export function turnoAbierto(extra: Partial<Turno> = {}): Turno {
  return {
    id: 7,
    usuario: 'vendedor1',
    estado: 'ABIERTO',
    efectivo_inicial: '100000.00',
    fecha_apertura: '2026-12-24T08:00:00-05:00',
    fecha_cierre: null,
    efectivo_contado: null,
    efectivo_esperado: null,
    diferencia: null,
    nota_cierre: '',
    movimientos: [],
    resumen: null,
    ...extra,
  }
}

const pesos = (centavos: number) => (centavos / 100).toFixed(2)
const centavos = (texto: string) => Math.round(Number(texto) * 100)

function ventaVacia(id: number): VentaCaja {
  return {
    id,
    codigo: `BUHO-CAJA${id}`,
    canal: 'TIENDA',
    origen: 'TIENDA_FISICA',
    estado: 'ABIERTA',
    cliente: null,
    nombre_cliente: 'Cliente de mostrador',
    email_cliente: '',
    telefono_cliente: '',
    vendedor: 'vendedor1',
    fecha_venta: '2026-12-24T10:00:00-05:00',
    tipo_envio: 'LOCAL',
    direccion_envio: '',
    ciudad_envio: '',
    subtotal: '0.00',
    total_iva: '0.00',
    costo_envio: '0.00',
    costo_envio_confirmado: true,
    envio_por_confirmar: false,
    mensaje_envio: '',
    total_venta: '0.00',
    total_pagado: '0.00',
    saldo_pendiente: '0.00',
    reserva_vence_en: null,
    fecha_pago: null,
    motivo_cancelacion: '',
    fecha_cancelacion: null,
    notas: '',
    detalles: [],
    pagos: [],
  }
}

/** Recalcula como la API: precios con IVA del 19 % incluido, descuento manual por línea. */
function recalcular(venta: VentaCaja): VentaCaja {
  let total = 0
  const detalles = venta.detalles.map((d) => {
    const linea = centavos(d.precio_final) * d.cantidad - centavos(d.descuento_manual)
    total += linea
    return {
      ...d,
      subtotal: pesos(linea),
      total_bruto: pesos(centavos(d.precio_final) * d.cantidad),
    }
  })
  const sinIva = Math.round(total / 1.19)
  const pagado = venta.pagos
    .filter((p) => p.estado === 'CONFIRMADO')
    .reduce((s, p) => s + centavos(p.monto), 0)
  const saldo = Math.max(total - pagado, 0)
  return {
    ...venta,
    detalles,
    subtotal: pesos(sinIva),
    total_iva: pesos(total - sinIva),
    total_venta: pesos(total),
    total_pagado: pesos(pagado),
    saldo_pendiente: pesos(saldo),
    estado:
      venta.estado === 'ABIERTA' && detalles.length > 0 && saldo === 0 ? 'PAGADA' : venta.estado,
  }
}

function detalleDe(variacion: VariacionFalsa, id: number, cantidad: number) {
  return {
    id,
    variacion: variacion.id,
    producto: variacion.producto.nombre,
    sku: variacion.sku,
    color: variacion.color.nombre,
    talla: variacion.talla.nombre,
    cantidad,
    precio_sin_iva: pesos(Math.round(centavos(variacion.precio_final) / 1.19)),
    descuento_unitario: '0.00',
    iva_porcentaje: '19.00',
    iva_monto: '0.00',
    precio_final: variacion.precio_final,
    total_bruto: '0.00',
    descuento_manual: '0.00',
    descuento_manual_sin_iva: '0.00',
    descuento_manual_motivo: '',
    descuento_manual_por: '',
    precio_sin_iva_con_descuento: '0.00',
    subtotal_sin_iva: '0.00',
    subtotal: '0.00',
    costo_unitario: '0.00',
  }
}

const noEncontrado = (detail = 'No encontrado.') =>
  HttpResponse.json({ detail, codigo: 'not_found' }, { status: 404 })
const invalido = (detail: string) =>
  HttpResponse.json({ detail, codigo: 'invalid' }, { status: 400 })

export type PeticionRegistrada = { metodo: string; ruta: string; cuerpo: unknown }

/**
 * Monta la API falsa. `turno: null` = el vendedor no tiene turno abierto.
 * `ventas` precarga ventas (por ejemplo, una lista para cobrar).
 * Devuelve el estado para revisar qué recibió la API.
 */
export function apiDeCaja(opciones: { turno?: Turno | null; ventas?: VentaCaja[] } = {}) {
  const estado = {
    turno: opciones.turno === undefined ? turnoAbierto() : opciones.turno,
    ventas: new Map<number, VentaCaja>((opciones.ventas ?? []).map((v) => [v.id, recalcular(v)])),
    peticiones: [] as PeticionRegistrada[],
    siguienteVenta: 1,
    siguienteDetalle: 1,
    siguientePago: 1,
  }
  for (const v of estado.ventas.values())
    estado.siguienteVenta = Math.max(estado.siguienteVenta, v.id + 1)

  const registrar = (metodo: string, ruta: string, cuerpo: unknown) =>
    estado.peticiones.push({ metodo, ruta, cuerpo })
  const guardar = (venta: VentaCaja) => {
    const lista = recalcular(venta)
    estado.ventas.set(lista.id, lista)
    return HttpResponse.json(lista)
  }
  const ventaDe = (id: unknown) => estado.ventas.get(Number(id))
  const agregar = (venta: VentaCaja, variacionId: number, cantidad: number) => {
    const variacion = VARIACIONES.find((v) => v.id === variacionId)
    if (!variacion) throw new Error('variación desconocida')
    const existente = venta.detalles.find((d) => d.variacion === variacionId)
    const detalles = existente
      ? venta.detalles.map((d) => (d === existente ? { ...d, cantidad: d.cantidad + cantidad } : d))
      : [...venta.detalles, detalleDe(variacion, estado.siguienteDetalle++, cantidad)]
    return { ...venta, detalles }
  }

  servidor.use(
    http.get(`${API_URL}/tienda/configuracion/`, () => HttpResponse.json(CONFIGURACION)),
    http.get(`${API_URL}/caja/turnos/actual/`, () =>
      estado.turno
        ? HttpResponse.json(estado.turno)
        : noEncontrado('No tienes un turno de caja abierto.'),
    ),
    http.post(`${API_URL}/caja/turnos/`, async ({ request }) => {
      const cuerpo = (await request.json()) as { efectivo_inicial: string }
      registrar('POST', 'caja/turnos/', cuerpo)
      estado.turno = turnoAbierto({ efectivo_inicial: cuerpo.efectivo_inicial })
      return HttpResponse.json(estado.turno, { status: 201 })
    }),
    http.post(`${API_URL}/caja/turnos/:id/cerrar/`, async ({ request }) => {
      const cuerpo = (await request.json()) as { efectivo_contado: string; nota: string }
      registrar('POST', 'cerrar', cuerpo)
      const turno = estado.turno ?? turnoAbierto()
      let esperado = centavos(turno.efectivo_inicial)
      for (const v of estado.ventas.values()) {
        for (const p of v.pagos) if (p.metodo === 'EFECTIVO') esperado += centavos(p.monto)
      }
      const diferencia = centavos(cuerpo.efectivo_contado) - esperado
      if (diferencia !== 0 && !cuerpo.nota) {
        return invalido(
          'Lo contado no coincide con lo esperado: escribe una nota que explique la diferencia.',
        )
      }
      const cerrado = {
        ...turno,
        estado: 'CERRADO' as const,
        fecha_cierre: '2026-12-24T18:00:00-05:00',
        efectivo_contado: cuerpo.efectivo_contado,
        efectivo_esperado: pesos(esperado),
        diferencia: pesos(diferencia),
        nota_cierre: cuerpo.nota,
      }
      estado.turno = null
      return HttpResponse.json(cerrado)
    }),
    http.get(`${API_URL}/variaciones/por-codigo/:codigo/`, ({ params }) => {
      const codigo = String(params.codigo)
      const variacion = VARIACIONES.find((v) => v.sku === codigo || v.codigo_barras === codigo)
      return variacion
        ? HttpResponse.json(variacion)
        : noEncontrado(`No hay ningún producto con el código «${codigo}».`)
    }),
    http.get(`${API_URL}/variaciones/`, ({ request }) => {
      const texto = (new URL(request.url).searchParams.get('search') ?? '').toLowerCase()
      const results = VARIACIONES.filter((v) => v.producto.nombre.toLowerCase().includes(texto))
      return HttpResponse.json({ count: results.length, next: null, previous: null, results })
    }),
    http.get(`${API_URL}/ventas/`, ({ request }) => {
      const consulta = new URL(request.url).searchParams
      const results = [...estado.ventas.values()].filter(
        (v) =>
          (!consulta.get('canal') || v.canal === consulta.get('canal')) &&
          (!consulta.get('estado') || v.estado === consulta.get('estado')),
      )
      return HttpResponse.json({ count: results.length, next: null, previous: null, results })
    }),
    http.post(`${API_URL}/ventas/`, async ({ request }) => {
      const cuerpo = (await request.json()) as {
        origen: VentaCaja['origen']
        productos?: { variacion: number; cantidad: number }[]
      }
      registrar('POST', 'ventas/', cuerpo)
      let venta = { ...ventaVacia(estado.siguienteVenta++), origen: cuerpo.origen }
      for (const p of cuerpo.productos ?? []) venta = agregar(venta, p.variacion, p.cantidad)
      const respuesta = guardar(venta)
      return HttpResponse.json(await respuesta.json(), { status: 201 })
    }),
    http.get(`${API_URL}/ventas/:id/`, ({ params }) => {
      const venta = ventaDe(params.id)
      return venta ? HttpResponse.json(venta) : noEncontrado()
    }),
    http.post(`${API_URL}/ventas/:id/productos/`, async ({ params, request }) => {
      const cuerpo = (await request.json()) as { variacion: number; cantidad: number }
      registrar('POST', 'productos/', cuerpo)
      const venta = ventaDe(params.id)
      return venta ? guardar(agregar(venta, cuerpo.variacion, cuerpo.cantidad)) : noEncontrado()
    }),
    http.patch(`${API_URL}/ventas/:id/productos/:detalle/`, async ({ params, request }) => {
      const cuerpo = (await request.json()) as {
        cantidad?: number
        descuento_manual?: string
        motivo?: string
      }
      registrar('PATCH', 'productos/', cuerpo)
      const venta = ventaDe(params.id)
      if (!venta) return noEncontrado()
      const detalle = venta.detalles.find((d) => d.id === Number(params.detalle))
      if (!detalle) return noEncontrado()
      if (cuerpo.descuento_manual !== undefined) {
        const limite = (centavos(detalle.precio_final) * detalle.cantidad) / 10
        if (centavos(cuerpo.descuento_manual) > limite) {
          return HttpResponse.json(
            {
              detail: `Como vendedor puedes descontar hasta el 10 % de la línea (${pesos(limite)}).`,
              codigo: 'permission_denied',
            },
            { status: 403 },
          )
        }
      }
      const cambiado = {
        ...detalle,
        ...(cuerpo.cantidad !== undefined ? { cantidad: cuerpo.cantidad } : {}),
        ...(cuerpo.descuento_manual !== undefined
          ? {
              descuento_manual: cuerpo.descuento_manual,
              descuento_manual_motivo: cuerpo.motivo ?? '',
            }
          : {}),
      }
      return guardar({
        ...venta,
        detalles: venta.detalles.map((d) => (d === detalle ? cambiado : d)),
      })
    }),
    http.delete(`${API_URL}/ventas/:id/productos/:detalle/`, ({ params }) => {
      registrar('DELETE', 'productos/', params.detalle)
      const venta = ventaDe(params.id)
      if (!venta) return noEncontrado()
      return guardar({
        ...venta,
        detalles: venta.detalles.filter((d) => d.id !== Number(params.detalle)),
      })
    }),
    http.post(`${API_URL}/ventas/:id/pagos/`, async ({ params, request }) => {
      const cuerpo = (await request.json()) as { metodo: string; monto?: string }
      registrar('POST', 'pagos/', cuerpo)
      const venta = ventaDe(params.id)
      if (!venta) return noEncontrado()
      if (!estado.turno) return invalido('Abre un turno de caja para cobrar.')
      const pago = {
        id: estado.siguientePago++,
        venta: venta.id,
        metodo: cuerpo.metodo as VentaCaja['pagos'][number]['metodo'],
        monto: cuerpo.monto ?? venta.saldo_pendiente,
        estado: 'CONFIRMADO' as const,
        referencia: '',
        url_pago: '',
        referencia_pasarela: '',
        saldo_a_favor: '',
        turno: estado.turno.id,
        fecha_creacion: '2026-12-24T10:05:00-05:00',
        fecha_confirmacion: '2026-12-24T10:05:00-05:00',
      }
      const respuesta = guardar({ ...venta, pagos: [...venta.pagos, pago] })
      return HttpResponse.json(await respuesta.json(), { status: 201 })
    }),
    http.post(`${API_URL}/ventas/:id/envio/`, async ({ params, request }) => {
      const cuerpo = (await request.json()) as { costo_envio: string }
      registrar('POST', 'envio/', cuerpo)
      const venta = ventaDe(params.id)
      if (!venta) return noEncontrado()
      return guardar({ ...venta, envio_por_confirmar: false, costo_envio: cuerpo.costo_envio })
    }),
    http.post(`${API_URL}/devoluciones/`, async ({ request }) => {
      const cuerpo = (await request.json()) as {
        venta: number
        tipo: 'DEVOLUCION' | 'CAMBIO'
        forma_reembolso: string
        metodo_reembolso: string
        motivo: string
        lineas: { detalle_venta: number; cantidad: number; reingresa_stock: boolean }[]
      }
      registrar('POST', 'devoluciones/', cuerpo)
      const venta = ventaDe(cuerpo.venta)
      if (!venta) return invalido('Venta desconocida.')
      const valor = cuerpo.lineas.reduce((s, l) => {
        const d = venta.detalles.find((x) => x.id === l.detalle_venta)
        return s + (d ? (centavos(d.subtotal) / d.cantidad) * l.cantidad : 0)
      }, 0)
      let ventaNueva: number | null = null
      if (cuerpo.tipo === 'CAMBIO') {
        ventaNueva = estado.siguienteVenta++
        estado.ventas.set(ventaNueva, recalcular(ventaVacia(ventaNueva)))
      }
      return HttpResponse.json(
        {
          id: 1,
          venta: venta.id,
          tipo: cuerpo.tipo,
          estado: 'CONFIRMADA',
          motivo: cuerpo.motivo,
          forma_reembolso: cuerpo.forma_reembolso,
          metodo_reembolso: cuerpo.metodo_reembolso,
          valor_total: pesos(valor),
          saldo_a_favor: cuerpo.forma_reembolso === 'SALDO_A_FAVOR' ? 'SAF-7K2M9Q' : '',
          venta_nueva: ventaNueva,
          lineas: [],
          turno: estado.turno?.id ?? null,
          fecha_confirmacion: '2026-12-24T11:00:00-05:00',
          fecha_creacion: '2026-12-24T11:00:00-05:00',
        },
        { status: 201 },
      )
    }),
  )
  return estado
}

/** Una venta de tienda ya armada: un buzo M y un gorro ($ 131.000). */
export function ventaArmada(id = 1, extra: Partial<VentaCaja> = {}): VentaCaja {
  return {
    ...ventaVacia(id),
    detalles: [detalleDe(BUZO_M, 901, 1), detalleDe(GORRO_NEGRO, 902, 1)],
    ...extra,
  }
}

/** Respuestas mínimas para abrir la caja en las pruebas de sesión y estructuras. */
export function apiBasicaDeCaja() {
  servidor.use(
    http.get(`${API_URL}/caja/turnos/actual/`, () => HttpResponse.json(turnoAbierto())),
    http.get(`${API_URL}/ventas/`, () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
    ),
  )
}
