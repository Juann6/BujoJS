import { createContext, useContext } from 'react'

import type { Usuario } from './roles'

/**
 * - cargando: hay tokens guardados y se está leyendo auth/yo/.
 * - invitado: no hay sesión.
 * - activa: hay usuario.
 * - error: no se pudo leer auth/yo/ (sin conexión o error del servidor).
 */
export type EstadoSesion = 'cargando' | 'invitado' | 'activa' | 'error'

export type Sesion = {
  estado: EstadoSesion
  usuario: Usuario | null
  error: unknown
  /** La sesión venció y no se pudo renovar: se pide el ingreso de nuevo. */
  vencida: boolean
  /** Entre salir y llegar al destino: las guardas esperan en vez de mandar a /ingresar. */
  saliendo: boolean
  ingresar: (usuario: string, clave: string) => Promise<Usuario>
  salir: () => void
  terminarSalida: () => void
  actualizarUsuario: (usuario: Usuario) => void
  recargarUsuario: () => Promise<Usuario>
}

export const CLAVE_YO = ['auth', 'yo'] as const

export const ContextoSesion = createContext<Sesion | null>(null)

export function useSesion(): Sesion {
  const sesion = useContext(ContextoSesion)
  if (!sesion) throw new Error('useSesion debe usarse dentro de ProveedorSesion')
  return sesion
}
