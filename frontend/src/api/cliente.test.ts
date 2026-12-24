import { http, HttpResponse } from 'msw/http'
import { describe, expect, it, vi } from 'vitest'

import { servidor } from '../pruebas/servidor'
import { api, datos } from './cliente'
import { API_URL } from './config'
import { ErrorApi, MENSAJE_SIN_PERMISO } from './errores'
import { escucharSesionVencida, guardarTokens, tokenAcceso, tokenRenovacion } from './tokens'

const YO = `${API_URL}/auth/yo/`
const RENOVAR = `${API_URL}/auth/token/renovar/`
const USUARIO = {
  id: 1,
  username: 'ana',
  email: 'ana@correo.com',
  first_name: 'Ana',
  last_name: '',
  rol: 'CLIENTE',
  debe_cambiar_clave: false,
}

describe('cliente de la API', () => {
  it('envía el token de acceso', async () => {
    guardarTokens('acceso-1', 'renovacion-1')
    servidor.use(
      http.get(YO, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer acceso-1'
          ? HttpResponse.json(USUARIO)
          : HttpResponse.json({ detail: 'x', codigo: 'not_authenticated' }, { status: 401 }),
      ),
    )
    const yo = await datos(api.GET('/api/v1/auth/yo/'))
    expect(yo.username).toBe('ana')
  })

  it('ante un 401 renueva el token una vez y repite la petición', async () => {
    guardarTokens('vencido', 'renovacion-1')
    const renovar = vi.fn()
    servidor.use(
      http.post(RENOVAR, async ({ request }) => {
        renovar(await request.json())
        return HttpResponse.json({ access: 'acceso-2' })
      }),
      http.get(YO, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer acceso-2'
          ? HttpResponse.json(USUARIO)
          : HttpResponse.json(
              { detail: 'Token vencido', codigo: 'token_not_valid' },
              { status: 401 },
            ),
      ),
    )
    const yo = await datos(api.GET('/api/v1/auth/yo/'))
    expect(yo.username).toBe('ana')
    expect(renovar).toHaveBeenCalledTimes(1)
    expect(renovar).toHaveBeenCalledWith({ refresh: 'renovacion-1' })
    expect(tokenAcceso()).toBe('acceso-2')
    expect(tokenRenovacion()).toBe('renovacion-1')
  })

  it('si varias peticiones fallan a la vez, todas esperan la misma renovación', async () => {
    guardarTokens('vencido', 'renovacion-1')
    let renovaciones = 0
    servidor.use(
      http.post(RENOVAR, async () => {
        renovaciones += 1
        await new Promise((r) => setTimeout(r, 20))
        return HttpResponse.json({ access: 'acceso-2' })
      }),
      http.get(YO, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer acceso-2'
          ? HttpResponse.json(USUARIO)
          : HttpResponse.json(
              { detail: 'Token vencido', codigo: 'token_not_valid' },
              { status: 401 },
            ),
      ),
    )
    const resultados = await Promise.all([1, 2, 3].map(() => datos(api.GET('/api/v1/auth/yo/'))))
    expect(resultados).toHaveLength(3)
    expect(renovaciones).toBe(1)
  })

  it('si la renovación falla, borra la sesión y avisa', async () => {
    guardarTokens('vencido', 'renovacion-vencida')
    const aviso = vi.fn()
    const dejar = escucharSesionVencida(aviso)
    servidor.use(
      http.post(RENOVAR, () =>
        HttpResponse.json({ detail: 'Token inválido', codigo: 'token_not_valid' }, { status: 401 }),
      ),
      http.get(YO, () =>
        HttpResponse.json({ detail: 'Token vencido', codigo: 'token_not_valid' }, { status: 401 }),
      ),
    )
    const error = await datos(api.GET('/api/v1/auth/yo/')).catch((e: unknown) => e)
    dejar()
    expect(error).toBeInstanceOf(ErrorApi)
    expect((error as ErrorApi).estado).toBe(401)
    expect(aviso).toHaveBeenCalledTimes(1)
    expect(tokenAcceso()).toBeNull()
    expect(tokenRenovacion()).toBeNull()
  })

  it('sin sesión no intenta renovar', async () => {
    const renovar = vi.fn()
    servidor.use(
      http.post(RENOVAR, () => {
        renovar()
        return HttpResponse.json({})
      }),
      http.get(YO, () =>
        HttpResponse.json({ detail: 'Sin sesión', codigo: 'not_authenticated' }, { status: 401 }),
      ),
    )
    await expect(datos(api.GET('/api/v1/auth/yo/'))).rejects.toBeInstanceOf(ErrorApi)
    expect(renovar).not.toHaveBeenCalled()
  })

  it('convierte los errores de validación con sus campos', async () => {
    servidor.use(
      http.post(`${API_URL}/pedidos/cotizar/`, () =>
        HttpResponse.json(
          {
            detail: 'Revisa los datos marcados.',
            codigo: 'invalid',
            campos: { tipo_envio: ['"DOMICILIO" no es una elección válida.'] },
          },
          { status: 400 },
        ),
      ),
    )
    const error = (await datos(
      api.POST('/api/v1/pedidos/cotizar/', {
        body: { productos: [{ variacion: 1, cantidad: 1 }], tipo_envio: 'LOCAL' },
      }),
    ).catch((e: unknown) => e)) as ErrorApi
    expect(error.detail).toBe('Revisa los datos marcados.')
    expect(error.codigo).toBe('invalid')
    expect(error.errorDe('tipo_envio')).toBe('"DOMICILIO" no es una elección válida.')
  })

  it('un 403 genérico muestra «No tienes permiso para esto»; uno con explicación la conserva', async () => {
    servidor.use(
      http.get(`${API_URL}/categorias/`, () =>
        HttpResponse.json(
          {
            detail: 'Como vendedor puedes descontar hasta el 10 % de la línea.',
            codigo: 'permission_denied',
          },
          { status: 403 },
        ),
      ),
      http.get(`${API_URL}/usuarios/`, () =>
        HttpResponse.json(
          { detail: 'You do not have permission.', codigo: 'permission_denied' },
          { status: 403 },
        ),
      ),
      http.get(`${API_URL}/ventas/`, () =>
        HttpResponse.json(
          {
            detail: 'Debes cambiar tu contraseña temporal antes de continuar.',
            codigo: 'debe_cambiar_clave',
          },
          { status: 403 },
        ),
      ),
    )
    const sinPermiso = (await datos(api.GET('/api/v1/usuarios/')).catch(
      (e: unknown) => e,
    )) as ErrorApi
    expect(sinPermiso.detail).toBe(MENSAJE_SIN_PERMISO)
    const conMotivo = (await datos(api.GET('/api/v1/categorias/')).catch(
      (e: unknown) => e,
    )) as ErrorApi
    expect(conMotivo.detail).toContain('puedes descontar hasta el 10 %')
    const temporal = (await datos(api.GET('/api/v1/ventas/')).catch((e: unknown) => e)) as ErrorApi
    expect(temporal.codigo).toBe('debe_cambiar_clave')
    expect(temporal.detail).toContain('contraseña temporal')
  })

  it('un 429 trae los segundos de espera', async () => {
    servidor.use(
      http.post(`${API_URL}/pedidos/consultar/`, () =>
        HttpResponse.json(
          { detail: 'Demasiadas solicitudes.', codigo: 'throttled', espera_segundos: 120 },
          { status: 429 },
        ),
      ),
    )
    const error = (await datos(
      api.POST('/api/v1/pedidos/consultar/', { body: { referencia: 'BUHO-1', correo: 'a@b.co' } }),
    ).catch((e: unknown) => e)) as ErrorApi
    expect(error.esperaSegundos).toBe(120)
  })

  it('sin conexión responde con un error legible', async () => {
    servidor.use(http.get(YO, () => HttpResponse.error()))
    const error = (await datos(api.GET('/api/v1/auth/yo/')).catch((e: unknown) => e)) as ErrorApi
    expect(error.codigo).toBe('sin_conexion')
    expect(error.detail).toContain('No pudimos conectar')
  })
})
