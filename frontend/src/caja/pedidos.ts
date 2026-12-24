/** Pedidos en línea que atiende la caja (C9). */
import { useQuery } from '@tanstack/react-query'

import { api, datos } from '../api/cliente'

export const CLAVE_PEDIDOS = ['caja', 'pedidos'] as const

/** Pedidos pagados que esperan despacho o entrega: el número que se ve en el menú. */
export function usePedidosPorDespachar(activo = true) {
  return useQuery({
    queryKey: [...CLAVE_PEDIDOS, 'conteo'],
    queryFn: () =>
      datos(
        api.GET('/api/v1/ventas/', {
          params: { query: { canal: 'ONLINE', estado: 'PAGADA', tamano: 1 } },
        }),
      ),
    select: (pagina) => pagina.count,
    enabled: activo,
    refetchInterval: 60_000,
  })
}
