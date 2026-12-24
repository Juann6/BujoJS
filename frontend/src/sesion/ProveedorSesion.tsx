import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { api, datos } from '../api/cliente'
import { ErrorApi } from '../api/errores'
import {
  borrarTokens,
  escucharSesionVencida,
  guardarTokens,
  tokenAcceso,
  tokenRenovacion,
} from '../api/tokens'
import { CLAVE_YO, ContextoSesion, type EstadoSesion, type Sesion } from './contexto'
import type { Usuario } from './roles'

const pedirYo = (): Promise<Usuario> => datos(api.GET('/api/v1/auth/yo/'))

function esClaveTemporal(error: unknown): boolean {
  return error instanceof ErrorApi && error.codigo === 'debe_cambiar_clave'
}

/**
 * Sesión del usuario: lee auth/yo/ al cargar si hay tokens guardados, permite ingresar y salir,
 * y reacciona cuando la sesión vence o la API pide cambiar una contraseña temporal.
 */
export function ProveedorSesion({ children }: { children: ReactNode }) {
  const consultas = useQueryClient()
  const [hayTokens, setHayTokens] = useState(() => Boolean(tokenAcceso() || tokenRenovacion()))
  const [vencida, setVencida] = useState(false)
  const [saliendo, setSaliendo] = useState(false)

  const yo = useQuery({
    queryKey: CLAVE_YO,
    queryFn: pedirYo,
    enabled: hayTokens,
    staleTime: 5 * 60_000,
  })

  // La renovación del token falló: se cierra la sesión sin tocar el carrito (localStorage).
  useEffect(
    () =>
      escucharSesionVencida(() => {
        setHayTokens(false)
        setVencida(true)
        consultas.removeQueries({ queryKey: CLAVE_YO })
      }),
    [consultas],
  )

  // Si cualquier petición responde "debe_cambiar_clave", se relee el usuario y la guarda
  // de la raíz lleva a cambiar la contraseña.
  useEffect(() => {
    const revisar = (error: unknown) => {
      if (esClaveTemporal(error)) void consultas.invalidateQueries({ queryKey: CLAVE_YO })
    }
    const dejarConsultas = consultas.getQueryCache().subscribe((evento) => {
      if (evento.type === 'updated' && evento.action.type === 'error') revisar(evento.action.error)
    })
    const dejarCambios = consultas.getMutationCache().subscribe((evento) => {
      if (evento.type === 'updated' && evento.action.type === 'error') revisar(evento.action.error)
    })
    return () => {
      dejarConsultas()
      dejarCambios()
    }
  }, [consultas])

  const ingresar = useCallback(
    async (usuario: string, clave: string) => {
      const tokens = await datos(
        api.POST('/api/v1/auth/token/', { body: { username: usuario, password: clave } }),
      )
      guardarTokens(tokens.access, tokens.refresh)
      try {
        const yoNuevo = await consultas.fetchQuery({
          queryKey: CLAVE_YO,
          queryFn: pedirYo,
          staleTime: 0,
        })
        setVencida(false)
        setHayTokens(true)
        return yoNuevo
      } catch (error) {
        borrarTokens()
        throw error
      }
    },
    [consultas],
  )

  const salir = useCallback(() => {
    borrarTokens()
    setSaliendo(true)
    setHayTokens(false)
    setVencida(false)
    consultas.clear()
  }, [consultas])

  const terminarSalida = useCallback(() => setSaliendo(false), [])

  const actualizarUsuario = useCallback(
    (usuario: Usuario) => consultas.setQueryData(CLAVE_YO, usuario),
    [consultas],
  )

  const recargarUsuario = useCallback(
    () => consultas.fetchQuery({ queryKey: CLAVE_YO, queryFn: pedirYo, staleTime: 0 }),
    [consultas],
  )

  let estado: EstadoSesion
  if (!hayTokens) estado = 'invitado'
  else if (yo.data) estado = 'activa'
  else if (yo.isError)
    estado = yo.error instanceof ErrorApi && yo.error.estado === 401 ? 'invitado' : 'error'
  else estado = 'cargando'

  const usuario = estado === 'activa' ? (yo.data ?? null) : null

  const sesion = useMemo<Sesion>(
    () => ({
      estado,
      usuario,
      error: yo.error,
      vencida,
      saliendo,
      ingresar,
      salir,
      terminarSalida,
      actualizarUsuario,
      recargarUsuario,
    }),
    [
      estado,
      usuario,
      yo.error,
      vencida,
      saliendo,
      ingresar,
      salir,
      terminarSalida,
      actualizarUsuario,
      recargarUsuario,
    ],
  )

  return <ContextoSesion.Provider value={sesion}>{children}</ContextoSesion.Provider>
}
