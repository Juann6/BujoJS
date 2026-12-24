import { QueryClient } from '@tanstack/react-query'

import { ErrorApi } from './api/errores'

/** No reintenta errores que no se arreglan solos (4xx); sí los de conexión o del servidor. */
export function crearClienteConsultas(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (intentos, error) =>
          !(error instanceof ErrorApi && error.estado >= 400 && error.estado < 500) && intentos < 2,
      },
      mutations: { retry: false },
    },
  })
}
