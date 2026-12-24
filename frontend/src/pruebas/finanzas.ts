/** API falsa de ventas, finanzas y ajustes de la administración (fase 5). */
import { http, HttpResponse } from 'msw/http'

import type { EstadoMes } from '../admin/finanzas'
import { API_URL } from '../api/config'
import type { PeticionRegistrada } from './caja'
import { servidor } from './servidor'

const pagina = <T>(results: T[]) => ({ count: results.length, next: null, previous: null, results })

export function estadoMes(extra: Partial<EstadoMes> = {}): EstadoMes {
  return {
    desde: '2026-12-01',
    hasta: '2026-12-31',
    ventas_por_categoria: [
      {
        categoria: 'Ropa',
        ventas_brutas: '8000000.00',
        devoluciones: '200000.00',
        ventas_netas: '7800000.00',
        costo_ventas: '3600000.00',
        utilidad_bruta: '4200000.00',
      },
      {
        categoria: 'Joyería',
        ventas_brutas: '3373600.00',
        devoluciones: '0.00',
        ventas_netas: '3373600.00',
        costo_ventas: '1546196.00',
        utilidad_bruta: '1827404.00',
      },
    ],
    ventas_brutas: '11373600.00',
    devoluciones: '200000.00',
    ventas_netas: '11173600.00',
    ingresos_envios: '0.00',
    ingresos_totales: '11173600.00',
    costo_ventas: '5146196.00',
    utilidad_bruta: '6027404.00',
    margen_bruto_porcentaje: '53.94',
    gastos_por_categoria: [
      { categoria: 'Arriendo', es_nomina: false, total: '3000000.00' },
      { categoria: 'Nómina', es_nomina: true, total: '929395.00' },
    ],
    total_gastos: '3929395.00',
    utilidad_operacional: '2098009.00',
    margen_operacional_porcentaje: '18.78',
    ...extra,
  }
}

export const CATEGORIAS_GASTO = [
  { id: 1, nombre: 'Arriendo', es_nomina: false, activa: true },
  { id: 2, nombre: 'Nómina', es_nomina: true, activa: true },
]

export function apiDeFinanzas() {
  const estado = {
    peticiones: [] as PeticionRegistrada[],
    gastos: [] as Record<string, unknown>[],
    configuracion: {
      actualizado_por: 'buhoadmin',
      margen_default: '40.00',
      iva_porcentaje: '19.00',
      unidad_redondeo: '100.00',
      minutos_reserva: 30,
      dias_devolucion: 30,
      costo_envio_fijo: '12000.00',
      envio_gratis_desde: null,
      whatsapp_tienda: '573001234567',
      descuento_max_vendedor: '10.00',
      alerta_margen_bajo: '20.00',
      alerta_margen_alto: '60.00',
      alerta_stock_bajo: 3,
      etiqueta_formato: 'ROLLO',
      etiqueta_ancho_mm: '50.00',
      etiqueta_alto_mm: '25.00',
      fecha_actualizacion: '2026-12-01T10:00:00-05:00',
    } as Record<string, unknown>,
    pagos: [
      {
        id: 31,
        venta: 12,
        metodo: 'TRANSFERENCIA',
        monto: '96000.00',
        estado: 'PENDIENTE',
        referencia: 'NEQ-889',
        referencia_pasarela: '',
        url_pago: '',
        saldo_a_favor: '0.00',
        turno: null,
        fecha_creacion: '2026-12-20T10:00:00-05:00',
        fecha_confirmacion: null,
      },
    ],
  }
  const registrar = (metodo: string, url: string, cuerpo: unknown) =>
    estado.peticiones.push({ metodo, ruta: url.replace(`${API_URL}/`, ''), cuerpo })

  servidor.use(
    http.get(`${API_URL}/reportes/estado-resultados/`, ({ request }) => {
      const mes = new URL(request.url).searchParams.get('mes') ?? ''
      registrar('GET', request.url, null)
      return HttpResponse.json({
        mes,
        actual: estadoMes(),
        mes_anterior: {
          mes: '2026-11',
          ...estadoMes({ ventas_netas: '9000000.00', utilidad_operacional: '1500000.00' }),
        },
      })
    }),
    http.get(`${API_URL}/categorias-gasto/`, () => HttpResponse.json(pagina(CATEGORIAS_GASTO))),
    http.get(`${API_URL}/proveedores/`, () => HttpResponse.json(pagina([]))),
    http.get(`${API_URL}/gastos/`, () => HttpResponse.json(pagina(estado.gastos))),
    http.post(`${API_URL}/gastos/`, async ({ request }) => {
      const cuerpo = (await request.json()) as Record<string, unknown>
      registrar('POST', request.url, cuerpo)
      const categoria = CATEGORIAS_GASTO.find((c) => c.id === cuerpo.categoria)
      const gasto = {
        id: estado.gastos.length + 1,
        ...cuerpo,
        categoria_nombre: categoria?.nombre ?? '',
        es_nomina: categoria?.es_nomina ?? false,
        proveedor_nombre: '',
        comprobante: null,
        registrado_por: 'buhoadmin',
        anulado: false,
        motivo_anulacion: '',
        fecha_anulacion: null,
        anulado_por: '',
        fecha_creacion: '2026-12-24T10:00:00-05:00',
        fecha_actualizacion: '2026-12-24T10:00:00-05:00',
      }
      estado.gastos.push(gasto)
      return HttpResponse.json(gasto, { status: 201 })
    }),
    http.post(`${API_URL}/gastos/:id/anular/`, async ({ params, request }) => {
      const cuerpo = (await request.json()) as { motivo: string }
      registrar('POST', request.url, cuerpo)
      const gasto = estado.gastos.find((g) => g.id === Number(params.id))
      if (gasto) Object.assign(gasto, { anulado: true, motivo_anulacion: cuerpo.motivo })
      return HttpResponse.json(gasto)
    }),
    http.get(`${API_URL}/tienda/configuracion/completa/`, () =>
      HttpResponse.json(estado.configuracion),
    ),
    http.patch(`${API_URL}/tienda/configuracion/completa/`, async ({ request }) => {
      const cuerpo = (await request.json()) as Record<string, unknown>
      registrar('PATCH', request.url, cuerpo)
      estado.configuracion = {
        ...estado.configuracion,
        ...cuerpo,
        fecha_actualizacion: '2026-12-24T11:00:00-05:00',
      }
      return HttpResponse.json(estado.configuracion)
    }),
    http.get(`${API_URL}/pagos/`, ({ request }) => {
      const filtro = new URL(request.url).searchParams.get('estado')
      return HttpResponse.json(pagina(estado.pagos.filter((p) => !filtro || p.estado === filtro)))
    }),
    http.post(`${API_URL}/pagos/:id/confirmar/`, ({ params, request }) => {
      registrar('POST', request.url, null)
      const pago = estado.pagos.find((p) => p.id === Number(params.id))
      if (pago) Object.assign(pago, { estado: 'CONFIRMADO' })
      return HttpResponse.json(pago)
    }),
  )
  return estado
}
