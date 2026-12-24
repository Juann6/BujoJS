/** Tipos y consultas de la administración (catálogo, inventario y compras). */
import { useQuery } from '@tanstack/react-query'

import { api, datos } from '../api/cliente'
import type { components } from '../api/esquema'
import { detalleDe } from '../caja/api'

type S = components['schemas']
export type ProductoAdmin = S['ProductoLista']
export type ProductoDetalleAdmin = S['ProductoDetalle']
export type ProductoEscritura = S['ProductoEscrituraRequest']
/** El esquema declara VariacionPersonal, pero a un administrador la API responde VariacionAdmin. */
export type VariacionAdmin = S['VariacionAdmin']
export type Imagen = S['ImagenAdmin']
export type Categoria = S['Categoria']
export type Color = S['Color']
export type Talla = S['Talla']
export type Descuento = S['Descuento']
export type Proveedor = S['Proveedor']
export type Compra = S['Compra']
export type DetalleCompra = S['DetalleCompra']
export type Movimiento = S['MovimientoInventario']

/** Desglose del precio de una variación, como lo arma la API (montos en texto). */
export type Desglose = Partial<Record<string, string | boolean | null>>

export const CLAVE_ADMIN = ['admin'] as const
export const claveProducto = (id: number) => ['admin', 'producto', id] as const
export const claveVariacionesDe = (producto: number) => ['admin', 'variaciones', producto] as const
export const claveCompra = (id: number) => ['admin', 'compra', id] as const
export const claveLista = (nombre: string) => ['admin', 'lista', nombre] as const

const UN_MINUTO = 60_000

export function useCategoriasAdmin() {
  return useQuery({
    queryKey: claveLista('categorias'),
    queryFn: () => datos(api.GET('/api/v1/categorias/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results,
    staleTime: UN_MINUTO,
  })
}

export function useColoresAdmin() {
  return useQuery({
    queryKey: claveLista('colores'),
    queryFn: () => datos(api.GET('/api/v1/colores/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results,
    staleTime: UN_MINUTO,
  })
}

export function useTallasAdmin() {
  return useQuery({
    queryKey: claveLista('tallas'),
    queryFn: () => datos(api.GET('/api/v1/tallas/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results,
    staleTime: UN_MINUTO,
  })
}

export function useProveedores() {
  return useQuery({
    queryKey: claveLista('proveedores'),
    queryFn: () => datos(api.GET('/api/v1/proveedores/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results,
    staleTime: UN_MINUTO,
  })
}

export function useDescuentos() {
  return useQuery({
    queryKey: claveLista('descuentos'),
    queryFn: () => datos(api.GET('/api/v1/descuentos/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results,
    staleTime: UN_MINUTO,
  })
}

/** Variaciones de un producto, con costos (vista de administrador). */
export function useVariacionesDe(producto: number | null) {
  return useQuery({
    queryKey: claveVariacionesDe(producto ?? 0),
    queryFn: async () => {
      const pagina = await datos(
        api.GET('/api/v1/variaciones/', {
          params: { query: { producto: producto ?? 0, tamano: 100 } },
        }),
      )
      return pagina.results as unknown as VariacionAdmin[]
    },
    enabled: producto !== null,
  })
}

/** "Buzo Flor · Beige · M" (omite "Única"). */
export function nombreVariacion(
  v: Pick<VariacionAdmin, 'producto_nombre' | 'color_nombre' | 'talla_nombre'>,
): string {
  return [v.producto_nombre, detalleDe(v.color_nombre, v.talla_nombre)].filter(Boolean).join(' · ')
}

/** Fecha local "2026-12-24" para los filtros desde/hasta de la API. */
export function hoyIso(fecha = new Date()): string {
  return fecha.toLocaleDateString('en-CA')
}

// ---------- Reportes (la API los declara como objeto libre) ----------

export type ReporteVentas = {
  totales: { numero_ventas: number; total_vendido: string; devoluciones: string; neto: string }
}
export type ReporteGanancia = {
  totales: { ingresos_sin_iva: string; costo: string; ganancia: string; margen_porcentaje: string }
}
export type FilaPocoStock = {
  variacion: number
  sku: string
  producto: string
  color: string
  talla: string
  stock: number
  disponibles: number
}
export type ReporteInventario = {
  umbral: number
  totales: { unidades: number; valor_inventario: string }
  poco_stock: FilaPocoStock[]
}

export function useReporteInventario() {
  return useQuery({
    queryKey: ['admin', 'reporte', 'inventario'],
    queryFn: async () =>
      (await datos(api.GET('/api/v1/reportes/inventario/'))) as unknown as ReporteInventario,
  })
}

/**
 * Todas las variaciones con costos (hasta 3.000), para buscar sin ir a la API en cada tecla:
 * inventario, compras y etiquetas. Se refresca al volver a la pantalla.
 */
export function useTodasLasVariaciones() {
  return useQuery({
    queryKey: ['admin', 'variaciones', 'todas'],
    queryFn: async () => {
      const todas: VariacionAdmin[] = []
      for (let pagina = 1; pagina <= 30; pagina++) {
        const respuesta = await datos(
          api.GET('/api/v1/variaciones/', { params: { query: { pagina, tamano: 100 } } }),
        )
        todas.push(...(respuesta.results as unknown as VariacionAdmin[]))
        if (!respuesta.next) break
      }
      return todas
    },
  })
}

/** Variación por SKU o código de barras exacto (sin importar mayúsculas). */
export function porCodigo(
  variaciones: VariacionAdmin[],
  codigo: string,
): VariacionAdmin | undefined {
  const buscado = codigo.trim().toUpperCase()
  return variaciones.find(
    (v) => v.sku?.toUpperCase() === buscado || v.codigo_barras?.toUpperCase() === buscado,
  )
}

export function useCompra(id: number) {
  return useQuery({
    queryKey: claveCompra(id),
    queryFn: () => datos(api.GET('/api/v1/compras/{id}/', { params: { path: { id } } })),
    enabled: Number.isInteger(id) && id > 0,
  })
}

/** Respuesta de POST compras/{id}/escanear/ (la API no la declara en el esquema). */
export type Escaneo = {
  linea: DetalleCompra
  producto: string
  color: string
  talla: string
  unidades_totales: number
  lineas: number
  total: string
}
