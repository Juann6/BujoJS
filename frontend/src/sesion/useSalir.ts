import { useCallback } from 'react'
import { useNavigate } from 'react-router'

import { useSesion } from './contexto'

/**
 * Sale de la sesión y va a `destino`. Mientras navega, las guardas no mandan a
 * /ingresar?volver=… (la sesión ya se borró a propósito).
 */
export function useSalir(): (destino: string) => Promise<void> {
  const { salir, terminarSalida } = useSesion()
  const navegar = useNavigate()
  return useCallback(
    async (destino: string) => {
      salir()
      try {
        await navegar(destino, { replace: true })
      } finally {
        terminarSalida()
      }
    },
    [navegar, salir, terminarSalida],
  )
}
