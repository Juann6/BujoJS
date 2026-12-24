/**
 * Ventas, finanzas y ajustes de la administración (fase 5): tipos de los reportes que la API
 * no declara en el esquema, fechas de los filtros y descarga en CSV.
 */
import { useQuery } from '@tanstack/react-query'

import { api, datos } from '../api/cliente'
import type { components } from '../api/esquema'
import { guardarArchivo } from '../utilidades/navegador'
import { hoyIso } from './api'

type S = components['schemas']
export type Gasto = S['Gasto']
export type CategoriaGasto = S['CategoriaGasto']
export type UsuarioAdmin = S['UsuarioAdmin']
export type Configuracion = S['ConfiguracionCompleta']
export type Pago = S['Pago']
export type Devolucion = S['Devolucion']
export type Venta = S['Venta']
export type MedioPago = S['MedioPagoEnum']

export const MEDIOS_PAGO: { valor: MedioPago; texto: string }[] = [
  { valor: 'EFECTIVO', texto: 'Efectivo' },
  { valor: 'TRANSFERENCIA', texto: 'Transferencia' },
  { valor: 'TARJETA', texto: 'Tarjeta' },
  { valor: 'NEQUI', texto: 'Nequi' },
  { valor: 'DAVIPLATA', texto: 'Daviplata' },
  { valor: 'OTRO', texto: 'Otro' },
]

export const NOMBRE_ORIGEN: Record<string, string> = {
  TIENDA_FISICA: 'Tienda física',
  WEB: 'Página web',
  INSTAGRAM: 'Instagram',
  WHATSAPP: 'WhatsApp',
  FERIA: 'Feria',
  OTRO: 'Otro',
}

export const NOMBRE_ROL: Record<string, string> = {
  ADMINISTRADOR: 'Administrador',
  VENDEDOR: 'Vendedor',
  CLIENTE: 'Cliente',
}

/** Montos de los reportes: texto con 2 decimales. */
type M = string

export type EstadoMes = {
  desde: string
  hasta: string
  ventas_por_categoria: {
    categoria: string
    ventas_brutas: M
    devoluciones: M
    ventas_netas: M
    costo_ventas: M
    utilidad_bruta: M
  }[]
  ventas_brutas: M
  devoluciones: M
  ventas_netas: M
  ingresos_envios: M
  ingresos_totales: M
  costo_ventas: M
  utilidad_bruta: M
  margen_bruto_porcentaje: M
  gastos_por_categoria: { categoria: string; es_nomina: boolean; total: M }[]
  total_gastos: M
  utilidad_operacional: M
  margen_operacional_porcentaje: M
}

export type ReporteEstadoResultados = {
  mes: string
  actual: EstadoMes
  mes_anterior: EstadoMes & { mes: string }
}

export type DiaFlujo = { fecha: string; entradas: M; salidas: M; neto: M; saldo_acumulado: M }
export type ReporteFlujo = {
  desde: string
  hasta: string
  totales: { entradas: M; salidas: M; neto: M }
  entradas_por_metodo: Record<string, M>
  salidas_por_categoria: Record<string, M>
  cuentas_por_pagar: { compras: number; total: M; vencidas: number; total_vencido: M }
  dias: DiaFlujo[]
}

export type TurnoReporte = {
  turno: number
  usuario: string
  estado: 'ABIERTO' | 'CERRADO'
  fecha_apertura: string
  fecha_cierre: string | null
  efectivo_inicial: M
  efectivo_esperado: M | null
  efectivo_contado: M | null
  diferencia: M | null
  nota_cierre: string
  cobros_por_metodo: Record<string, M>
}
export type ReporteCaja = {
  totales: {
    turnos: number
    abiertos: number
    faltantes: M
    sobrantes: M
    turnos_con_diferencia: number
    cobros_por_metodo: Record<string, M>
  }
  turnos: TurnoReporte[]
}

type FilaVentas = { numero_ventas: number; total_vendido: M; devoluciones: M }
export type ReporteVentasCompleto = {
  totales: {
    numero_ventas: number
    total_vendido: M
    devoluciones: M
    neto: M
    ticket_promedio: M
  }
  por_canal: (FilaVentas & { canal: string })[]
  por_origen: (FilaVentas & { origen: string })[]
  por_periodo: (FilaVentas & { periodo: string; canal: string; envios: M })[]
  descuentos_manuales: { total: M; cantidad: number }
}

export type FilaMasVendido = {
  producto: string
  producto_id?: number
  variacion?: number
  sku?: string
  color?: string
  talla?: string
  unidades_vendidas: number
  unidades_devueltas: number
  valor_vendido: M
}

export type FilaGanancia = {
  id?: number | null
  nombre?: string | null
  periodo?: string
  ingresos_sin_iva: M
  costo: M
  ganancia: M
  margen_porcentaje: M
}
export type ReporteGananciaCompleto = {
  totales: { ingresos_sin_iva: M; costo: M; ganancia: M; margen_porcentaje: M }
  resultados: FilaGanancia[]
}

/** Primer y último día del mes "AAAA-MM". */
export function limitesMes(mes: string): { desde: string; hasta: string } {
  const [anio, numero] = mes.split('-').map(Number) as [number, number]
  return { desde: hoyIso(new Date(anio, numero - 1, 1)), hasta: hoyIso(new Date(anio, numero, 0)) }
}

/** "2026-12" del mes de la fecha dada. */
export function mesDe(fecha = new Date()): string {
  return hoyIso(fecha).slice(0, 7)
}

/** "diciembre de 2026". */
export function nombreMes(mes: string): string {
  const [anio, numero] = mes.split('-').map(Number) as [number, number]
  return new Date(anio, numero - 1, 1).toLocaleDateString('es-CO', {
    month: 'long',
    year: 'numeric',
  })
}

/** Descarga filas como CSV (separado por punto y coma, para abrirlo en Excel en español). */
export function descargarCsv(nombre: string, filas: (string | number | null | undefined)[][]) {
  const celda = (v: string | number | null | undefined) => {
    const texto = v === null || v === undefined ? '' : String(v)
    return /[";\n]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto
  }
  const contenido = '﻿' + filas.map((f) => f.map(celda).join(';')).join('\r\n')
  guardarArchivo(new Blob([contenido], { type: 'text/csv;charset=utf-8' }), nombre)
}

/** Vendedores y administradores (para filtrar turnos y ventas). */
export function usePersonal() {
  return useQuery({
    queryKey: ['admin', 'usuarios', 'personal'],
    queryFn: () => datos(api.GET('/api/v1/usuarios/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results.filter((u) => u.rol !== 'CLIENTE'),
  })
}
