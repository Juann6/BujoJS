/**
 * Cliente de la API con tipos generados desde esquema.yml (npm run api:tipos).
 *
 * - Agrega el token de acceso a cada petición.
 * - Ante un 401 renueva el token UNA sola vez (auth/token/renovar/) y repite la petición.
 *   Si varias peticiones fallan a la vez, todas esperan la misma renovación.
 * - Si la renovación falla, borra la sesión y avisa (escucharSesionVencida) sin tocar el carrito.
 */
import createClient from 'openapi-fetch'

import { API_SERVIDOR, API_URL } from './config'
import { errorDesdeRespuesta, errorSinConexion, type ErrorApi } from './errores'
import type { paths } from './esquema'
import {
  avisarSesionVencida,
  borrarTokens,
  guardarTokens,
  tokenAcceso,
  tokenRenovacion,
} from './tokens'

const RUTAS_SIN_RENOVAR = ['/auth/token/', '/auth/token/renovar/']

let renovando: Promise<boolean> | null = null

/** Pide un token de acceso nuevo. Devuelve false si no hay sesión que renovar. */
export function renovarAcceso(): Promise<boolean> {
  if (renovando) return renovando
  const refresh = tokenRenovacion()
  if (!refresh) return Promise.resolve(false)
  renovando = (async () => {
    try {
      const respuesta = await fetch(`${API_URL}/auth/token/renovar/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh }),
      })
      if (!respuesta.ok) return false
      const datos = (await respuesta.json()) as { access?: string; refresh?: string }
      if (!datos.access) return false
      guardarTokens(datos.access, datos.refresh)
      return true
    } catch {
      return false
    } finally {
      renovando = null
    }
  })()
  return renovando
}

function conToken(peticion: Request): Request {
  const token = tokenAcceso()
  if (!token) return peticion
  const copia = new Request(peticion)
  copia.headers.set('Authorization', `Bearer ${token}`)
  return copia
}

function esRutaSinRenovar(url: string): boolean {
  const ruta = url.startsWith(API_URL) ? url.slice(API_URL.length).split('?')[0] : ''
  return RUTAS_SIN_RENOVAR.includes(ruta ?? '')
}

/** fetch con sesión: se usa en el cliente y sirve para pedir archivos (PDF) con el token. */
export async function fetchConSesion(peticion: Request): Promise<Response> {
  const respaldo = peticion.clone()
  const respuesta = await fetch(conToken(peticion))
  if (respuesta.status !== 401 || esRutaSinRenovar(peticion.url)) return respuesta
  const habiaSesion = Boolean(tokenAcceso() || tokenRenovacion())
  if (await renovarAcceso()) return fetch(conToken(respaldo))
  if (habiaSesion) {
    borrarTokens()
    avisarSesionVencida()
  }
  return respuesta
}

export const api = createClient<paths>({ baseUrl: API_SERVIDOR, fetch: fetchConSesion })

type Resultado<T> = { data?: T; error?: unknown; response: Response }

/**
 * Espera una petición del cliente y devuelve sus datos, o lanza ErrorApi.
 * Pensado para TanStack Query: `queryFn: () => datos(api.GET('/api/v1/productos/'))`.
 */
export async function datos<T>(peticion: Promise<Resultado<T>>): Promise<T> {
  let resultado: Resultado<T>
  try {
    resultado = await peticion
  } catch {
    throw errorSinConexion()
  }
  if (!resultado.response.ok) throw errorDesdeRespuesta(resultado.response.status, resultado.error)
  return resultado.data as T
}

export type { ErrorApi }
