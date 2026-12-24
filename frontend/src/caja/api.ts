/** Consultas y acciones de la caja (TanStack Query + cliente tipado). */
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { api, datos } from '../api/cliente'
import { ErrorApi } from '../api/errores'
import type { components } from '../api/esquema'

export type Turno = components['schemas']['TurnoCaja']
export type VentaCaja = components['schemas']['Venta']
export type Detalle = components['schemas']['DetalleVenta']
export type PagoVenta = components['schemas']['Pago']
type VariacionPersonal = components['schemas']['VariacionPersonal']
type VariacionAdmin = components['schemas']['VariacionAdmin']
export type MetodoPago = components['schemas']['RegistrarPagoMetodoEnum']
export type Origen = components['schemas']['OrigenCajaEnum']
export type SaldoAFavor = components['schemas']['SaldoAFavor']
export type Devolucion = components['schemas']['Devolucion']

export const NOMBRE_METODO: Record<string, string> = {
  EFECTIVO: 'Efectivo',
  TARJETA: 'Tarjeta',
  TRANSFERENCIA: 'Transferencia',
  NEQUI: 'Nequi',
  DAVIPLATA: 'Daviplata',
  QR: 'QR',
  LLAVE: 'Llave',
  PASARELA: 'Pasarela en línea',
  SALDO_A_FAVOR: 'Saldo a favor',
  CAMBIO: 'Crédito por cambio',
}

export const ORIGENES: { valor: Origen; texto: string }[] = [
  { valor: 'TIENDA_FISICA', texto: 'Tienda física' },
  { valor: 'INSTAGRAM', texto: 'Instagram' },
  { valor: 'WHATSAPP', texto: 'WhatsApp' },
  { valor: 'FERIA', texto: 'Feria' },
  { valor: 'OTRO', texto: 'Otro' },
]

export const CLAVE_TURNO = ['caja', 'turno'] as const
export const claveVenta = (id: number) => ['caja', 'venta', id] as const

/** El turno abierto del usuario, o null si no tiene (la API responde 404). */
export function useTurno() {
  return useQuery({
    queryKey: CLAVE_TURNO,
    queryFn: async (): Promise<Turno | null> => {
      try {
        return await datos(api.GET('/api/v1/caja/turnos/actual/'))
      } catch (error) {
        if (error instanceof ErrorApi && error.estado === 404) return null
        throw error
      }
    },
    staleTime: 30_000,
  })
}

/** Guarda el turno que devuelve la API (abrir, movimientos, cierre) sin volver a pedirlo. */
export function guardarTurno(consultas: QueryClient, turno: Turno | null) {
  consultas.setQueryData(CLAVE_TURNO, turno)
}

export function useVentaCaja(id: number | null) {
  return useQuery({
    queryKey: claveVenta(id ?? 0),
    queryFn: () => datos(api.GET('/api/v1/ventas/{id}/', { params: { path: { id: id ?? 0 } } })),
    enabled: id !== null,
    staleTime: 0,
  })
}

/**
 * Toda acción sobre una venta devuelve la venta completa: se guarda en la caché tal cual.
 * `despues` corre aunque la pantalla ya no esté (por ejemplo, si la venta quedó pagada y se fue al recibo).
 */
export function useAccionVenta<A>(
  accion: (argumentos: A) => Promise<VentaCaja>,
  despues?: (venta: VentaCaja) => void,
) {
  const consultas = useQueryClient()
  return useMutation({
    mutationFn: accion,
    onSuccess: (venta) => {
      consultas.setQueryData(claveVenta(venta.id), venta)
      despues?.(venta)
    },
  })
}

/** Lo que la caja necesita de una variación, venga como la ve un vendedor o un administrador. */
export type VariacionCaja = {
  id: number
  nombre: string
  detalle: string
  sku: string
  precio_final: string
  disponibles: number
}

/**
 * Un vendedor recibe la variación con el producto, el color y la talla como objetos; un
 * administrador la recibe con sus costos y con esos nombres en campos aparte.
 */
function paraCaja(v: VariacionPersonal | VariacionAdmin): VariacionCaja {
  const comun = {
    id: v.id,
    sku: v.sku ?? '',
    precio_final: v.precio_final,
    disponibles: v.disponibles,
  }
  if (typeof v.producto === 'number') {
    const admin = v as VariacionAdmin
    return {
      ...comun,
      nombre: admin.producto_nombre,
      detalle: detalleDe(admin.color_nombre, admin.talla_nombre),
    }
  }
  const personal = v as VariacionPersonal
  return {
    ...comun,
    nombre: personal.producto.nombre,
    detalle: detalleDe(personal.color.nombre, personal.talla.nombre),
  }
}

/**
 * Busca una variación por SKU o código de barras exacto. null si no existe.
 * Así funciona el lector: escribe el código como un teclado y termina con Enter.
 */
export async function buscarPorCodigo(codigo: string): Promise<VariacionCaja | null> {
  try {
    const variacion = await datos(
      api.GET('/api/v1/variaciones/por-codigo/{codigo}/', { params: { path: { codigo } } }),
    )
    return paraCaja(variacion as VariacionPersonal | VariacionAdmin)
  } catch (error) {
    if (error instanceof ErrorApi && error.estado === 404) return null
    throw error
  }
}

export async function buscarVariaciones(texto: string): Promise<VariacionCaja[]> {
  const pagina = await datos(
    api.GET('/api/v1/variaciones/', { params: { query: { search: texto, tamano: 10 } } }),
  )
  return (pagina.results as (VariacionPersonal | VariacionAdmin)[]).map(paraCaja)
}

/** Detalle corto de una línea: "Beige · M". Omite "Única". */
export function detalleDe(color: string, talla: string): string {
  return [color, talla].filter((t) => t && t !== 'Única' && t !== 'Unico').join(' · ')
}
