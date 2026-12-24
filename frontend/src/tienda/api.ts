/** Consultas de la tienda en línea (TanStack Query + cliente tipado). */
import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'

import { api, datos } from '../api/cliente'
import { API_SERVIDOR } from '../api/config'
import type { components } from '../api/esquema'
import { useSesion } from '../sesion/contexto'
import { correoDelPedido } from './pedidosGuardados'

export type ProductoLista = components['schemas']['ProductoLista']
export type ProductoDetalle = components['schemas']['ProductoDetalle']
export type VariacionPublica = components['schemas']['VariacionPublica']
export type Cotizacion = components['schemas']['Cotizacion']
export type Venta = components['schemas']['Venta']
export type TipoEnvio = components['schemas']['TipoEnvioEnum']

/** Las imágenes llegan con URL completa; si alguna llega relativa, se completa con el servidor. */
export function urlImagen(url: string | null | undefined): string | null {
  if (!url) return null
  return url.startsWith('/') ? `${API_SERVIDOR}${url}` : url
}

const UNA_HORA = 60 * 60_000

export function useConfiguracion() {
  return useQuery({
    queryKey: ['tienda', 'configuracion'],
    queryFn: () => datos(api.GET('/api/v1/tienda/configuracion/')),
    staleTime: UNA_HORA,
  })
}

export function useCategorias() {
  return useQuery({
    queryKey: ['tienda', 'categorias'],
    queryFn: () =>
      datos(api.GET('/api/v1/categorias/', { params: { query: { activa: true, tamano: 100 } } })),
    select: (r) => r.results,
    staleTime: UNA_HORA,
  })
}

export function useTallas() {
  return useQuery({
    queryKey: ['tienda', 'tallas'],
    queryFn: () => datos(api.GET('/api/v1/tallas/', { params: { query: { tamano: 100 } } })),
    select: (r) => r.results,
    staleTime: UNA_HORA,
  })
}

export function useColores() {
  return useQuery({
    queryKey: ['tienda', 'colores'],
    queryFn: () => datos(api.GET('/api/v1/colores/', { params: { query: { tamano: 100 } } })),
    select: (r) => r.results,
    staleTime: UNA_HORA,
  })
}

export type FiltrosCatalogo = {
  search?: string
  categoria_slug?: string
  talla?: number
  color?: number
  precio_min?: number
  precio_max?: number
  disponible?: boolean
  destacado?: boolean
  ordering?: string
}

/** Una lista corta (inicio): una sola página. */
export function useProductos(filtros: FiltrosCatalogo, tamano: number) {
  return useQuery({
    queryKey: ['tienda', 'productos', filtros, tamano],
    queryFn: () =>
      datos(api.GET('/api/v1/productos/', { params: { query: { ...filtros, tamano } } })),
  })
}

/** El catálogo: páginas que se suman con «Ver más productos». */
export function useCatalogo(filtros: FiltrosCatalogo, tamano: number) {
  return useInfiniteQuery({
    queryKey: ['tienda', 'catalogo', filtros, tamano],
    queryFn: ({ pageParam }) =>
      datos(
        api.GET('/api/v1/productos/', {
          params: { query: { ...filtros, tamano, pagina: pageParam } },
        }),
      ),
    initialPageParam: 1,
    getNextPageParam: (ultima, _todas, pagina) => (ultima.next ? pagina + 1 : undefined),
    placeholderData: keepPreviousData,
  })
}

export function useProducto(id: number) {
  return useQuery({
    queryKey: ['tienda', 'producto', id],
    queryFn: () => datos(api.GET('/api/v1/productos/{id}/', { params: { path: { id } } })),
    enabled: Number.isInteger(id) && id > 0,
  })
}

/** Precio y disponibilidad actuales del carrito (no aparta nada). */
export type ProductoPedido = { variacion: number; cantidad: number }

export function useCotizacion(productos: ProductoPedido[], tipoEnvio: TipoEnvio) {
  return useQuery({
    queryKey: ['tienda', 'cotizacion', productos, tipoEnvio],
    queryFn: () =>
      datos(
        api.POST('/api/v1/pedidos/cotizar/', {
          body: { productos, tipo_envio: tipoEnvio },
        }),
      ),
    enabled: productos.length > 0,
    placeholderData: keepPreviousData,
    staleTime: 0,
  })
}

/**
 * Un pedido por su código. Usa el correo guardado en este navegador (pedidos/consultar/);
 * si no lo hay y hay sesión, lo busca entre los pedidos propios.
 * `correo` permite consultarlo con un correo escrito por el cliente.
 */
export function usePedido(
  codigo: string,
  opciones: {
    correo?: string | null
    /** Cada cuánto volver a consultar según el pedido actual (false = no). */
    refrescar?: (pedido: Venta | null | undefined) => number | false
  } = {},
) {
  const { usuario } = useSesion()
  const correo = opciones.correo ?? correoDelPedido(codigo)
  return useQuery({
    queryKey: ['tienda', 'pedido', codigo.toUpperCase(), correo, usuario?.id ?? null],
    queryFn: async (): Promise<Venta | null> => {
      if (correo) {
        return datos(
          api.POST('/api/v1/pedidos/consultar/', { body: { referencia: codigo, correo } }),
        )
      }
      if (usuario) {
        const mios = await datos(
          api.GET('/api/v1/pedidos/', { params: { query: { tamano: 100 } } }),
        )
        return mios.results.find((v) => v.codigo.toUpperCase() === codigo.toUpperCase()) ?? null
      }
      return null
    },
    enabled: Boolean(codigo),
    // El estado del pedido cambia por fuera (webhook, personal): siempre se consulta de nuevo.
    staleTime: 0,
    refetchInterval: (consulta) => opciones.refrescar?.(consulta.state.data) ?? false,
  })
}
