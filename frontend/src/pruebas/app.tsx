import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { API_URL } from '../api/config'
import { guardarTokens } from '../api/tokens'
import { crearClienteConsultas } from '../consultas'
import { rutas } from '../rutas'
import type { Usuario } from '../sesion/roles'
import { apiBasicaDeCaja } from './caja'
import { servidor } from './servidor'

export const USUARIOS: Record<'cliente' | 'vendedor' | 'admin', Usuario> = {
  cliente: {
    id: 1,
    username: 'ana',
    email: 'ana@correo.com',
    first_name: 'Ana',
    last_name: 'Ríos',
    rol: 'CLIENTE',
    debe_cambiar_clave: false,
  },
  vendedor: {
    id: 2,
    username: 'vendedor1',
    email: 'vende@correo.com',
    first_name: 'Luis',
    last_name: '',
    rol: 'VENDEDOR',
    debe_cambiar_clave: false,
  },
  admin: {
    id: 3,
    username: 'buhoadmin',
    email: 'admin@correo.com',
    first_name: 'Marta',
    last_name: '',
    rol: 'ADMINISTRADOR',
    debe_cambiar_clave: false,
  },
}

export const CLAVE_CORRECTA = 'Clave-Segura-2026'

/**
 * API de prueba para la sesión: auth/token/ acepta a los usuarios dados con CLAVE_CORRECTA
 * y auth/yo/ devuelve al dueño del token. `usuarios` se puede cambiar durante la prueba.
 * Incluye un turno de caja abierto, para que el personal pueda abrir la caja.
 */
export function apiDeSesion(usuarios: Usuario[]) {
  apiBasicaDeCaja()
  const porToken = (cabecera: string | null) =>
    usuarios.find((u) => cabecera === `Bearer acceso-${u.username}`)
  servidor.use(
    http.post(`${API_URL}/auth/token/`, async ({ request }) => {
      const { username, password } = (await request.json()) as Record<string, string>
      const usuario = usuarios.find((u) => u.username === username)
      if (!usuario || password !== CLAVE_CORRECTA) {
        return HttpResponse.json(
          {
            detail: 'La combinación de credenciales no tiene una cuenta activa',
            codigo: 'no_active_account',
          },
          { status: 401 },
        )
      }
      return HttpResponse.json({
        access: `acceso-${usuario.username}`,
        refresh: `renovacion-${usuario.username}`,
      })
    }),
    http.post(`${API_URL}/auth/token/renovar/`, async ({ request }) => {
      const { refresh } = (await request.json()) as { refresh: string }
      const usuario = usuarios.find((u) => refresh === `renovacion-${u.username}`)
      return usuario
        ? HttpResponse.json({ access: `acceso-${usuario.username}` })
        : HttpResponse.json(
            { detail: 'El token no es válido', codigo: 'token_not_valid' },
            { status: 401 },
          )
    }),
    http.get(`${API_URL}/auth/yo/`, ({ request }) => {
      const usuario = porToken(request.headers.get('Authorization'))
      return usuario
        ? HttpResponse.json(usuario)
        : HttpResponse.json(
            { detail: 'Las credenciales no se proveyeron.', codigo: 'not_authenticated' },
            { status: 401 },
          )
    }),
  )
}

/** Deja una sesión guardada como si el usuario ya hubiera ingresado antes. */
export function conSesionDe(usuario: Usuario) {
  apiDeSesion([usuario])
  guardarTokens(`acceso-${usuario.username}`, `renovacion-${usuario.username}`)
}

/** Abre la aplicación completa en una dirección. */
export function abrirApp(direccion: string) {
  const consultas = crearClienteConsultas()
  consultas.setDefaultOptions({
    queries: { ...consultas.getDefaultOptions().queries, retry: false },
    mutations: { retry: false },
  })
  const router = createMemoryRouter(rutas, { initialEntries: [direccion] })
  render(
    <QueryClientProvider client={consultas}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { router, consultas }
}

/** Ruta actual con su consulta (?volver=…). */
export function rutaDe(router: ReturnType<typeof createMemoryRouter>): string {
  return router.state.location.pathname + router.state.location.search
}
