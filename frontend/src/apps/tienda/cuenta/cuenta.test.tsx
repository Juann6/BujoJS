import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw/http'
import { describe, expect, it } from 'vitest'

import { API_URL } from '../../../api/config'
import { tokenAcceso } from '../../../api/tokens'
import { abrirApp, apiDeSesion, conSesionDe, rutaDe, USUARIOS } from '../../../pruebas/app'
import { servidor } from '../../../pruebas/servidor'
import type { Usuario } from '../../../sesion/roles'

describe('crear cuenta', () => {
  async function llenar(persona: ReturnType<typeof userEvent.setup>, clave = 'Clave-Segura-2026') {
    await persona.type(await screen.findByLabelText('Nombre'), 'Sofía')
    await persona.type(screen.getByLabelText('Usuario'), 'sofia')
    await persona.type(screen.getByLabelText('Correo'), 'sofia@correo.com')
    await persona.type(screen.getByLabelText('Contraseña'), clave)
    await persona.type(screen.getByLabelText('Repite la contraseña'), clave)
    await persona.click(screen.getByRole('button', { name: 'Crear cuenta' }))
  }

  it('crea la cuenta, ingresa y vuelve a la tienda', async () => {
    const usuarios: Usuario[] = []
    apiDeSesion(usuarios)
    let cuerpo: Record<string, string> = {}
    servidor.use(
      http.post(`${API_URL}/auth/registro/`, async ({ request }) => {
        cuerpo = (await request.json()) as Record<string, string>
        usuarios.push({
          id: 9,
          username: 'sofia',
          email: 'sofia@correo.com',
          first_name: 'Sofía',
          last_name: '',
          rol: 'CLIENTE',
          debe_cambiar_clave: false,
        })
        return HttpResponse.json({ id: 9, username: 'sofia', rol: 'CLIENTE' }, { status: 201 })
      }),
    )
    const { router } = abrirApp('/crear-cuenta')
    await llenar(userEvent.setup(), 'Clave-Segura-2026')
    await waitFor(() => expect(rutaDe(router)).toBe('/'))
    expect(cuerpo).toEqual({
      username: 'sofia',
      email: 'sofia@correo.com',
      password: 'Clave-Segura-2026',
      first_name: 'Sofía',
      last_name: '',
    })
    expect(tokenAcceso()).toBe('acceso-sofia')
    expect(await screen.findByRole('link', { name: 'Sofía' })).toHaveAttribute('href', '/cuenta')
  })

  it('muestra junto a cada campo el error que devuelve la API', async () => {
    servidor.use(
      http.post(`${API_URL}/auth/registro/`, () =>
        HttpResponse.json(
          {
            detail: 'Revisa los datos marcados.',
            codigo: 'invalid',
            campos: {
              email: ['Ya existe una cuenta con ese correo.'],
              password: ['Esta contraseña es demasiado común.'],
            },
          },
          { status: 400 },
        ),
      ),
    )
    abrirApp('/crear-cuenta')
    await llenar(userEvent.setup())
    expect(await screen.findByText('Ya existe una cuenta con ese correo.')).toBeInTheDocument()
    expect(screen.getByLabelText('Correo')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('Esta contraseña es demasiado común.')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Revisa los datos marcados.')
  })

  it('no envía si las contraseñas no coinciden o son muy cortas', async () => {
    abrirApp('/crear-cuenta')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Usuario'), 'sofia')
    await persona.type(screen.getByLabelText('Correo'), 'sofia@correo.com')
    await persona.type(screen.getByLabelText('Contraseña'), '1234')
    await persona.type(screen.getByLabelText('Repite la contraseña'), '12345')
    await persona.click(screen.getByRole('button', { name: 'Crear cuenta' }))
    expect(await screen.findByText('Debe tener al menos 8 caracteres.')).toBeInTheDocument()
    expect(screen.getByText('Las contraseñas no coinciden.')).toBeInTheDocument()
  })
})

describe('recuperar la contraseña', () => {
  it('pide el enlace con el correo', async () => {
    let correo = ''
    servidor.use(
      http.post(`${API_URL}/auth/recuperar/`, async ({ request }) => {
        correo = ((await request.json()) as { correo: string }).correo
        return HttpResponse.json({
          detail:
            'Si hay una cuenta con ese correo, te enviamos un enlace para cambiar la contraseña.',
        })
      }),
    )
    abrirApp('/recuperar-clave')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Correo de tu cuenta'), 'ana@correo.com')
    await persona.click(screen.getByRole('button', { name: 'Enviar enlace' }))
    expect(await screen.findByText(/te enviamos un enlace/)).toBeInTheDocument()
    expect(correo).toBe('ana@correo.com')
  })

  it('con el enlace del correo guarda la contraseña nueva', async () => {
    let cuerpo: unknown = null
    servidor.use(
      http.post(`${API_URL}/auth/recuperar/confirmar/`, async ({ request }) => {
        cuerpo = await request.json()
        return HttpResponse.json({
          detail: 'Listo: ya puedes iniciar sesión con tu nueva contraseña.',
        })
      }),
    )
    abrirApp('/recuperar-clave?uid=MQ&token=abc-123')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Contraseña nueva'), 'Nueva-Clave-2026')
    await persona.type(screen.getByLabelText('Repite la contraseña'), 'Nueva-Clave-2026')
    await persona.click(screen.getByRole('button', { name: 'Guardar contraseña' }))
    expect(await screen.findByText(/ya puedes iniciar sesión/)).toBeInTheDocument()
    const tarjeta = screen.getByRole('region', { name: 'Elige una contraseña nueva' })
    expect(within(tarjeta).getByRole('link', { name: 'Ingresar' })).toHaveAttribute(
      'href',
      '/ingresar',
    )
    expect(cuerpo).toEqual({ uid: 'MQ', token: 'abc-123', nueva: 'Nueva-Clave-2026' })
  })

  it('si el enlace venció lo dice y ofrece pedir otro', async () => {
    servidor.use(
      http.post(`${API_URL}/auth/recuperar/confirmar/`, () =>
        HttpResponse.json(
          { detail: 'El enlace no es válido o ya venció. Pide uno nuevo.', codigo: 'invalid' },
          { status: 400 },
        ),
      ),
    )
    abrirApp('/recuperar-clave?uid=MQ&token=vencido')
    const persona = userEvent.setup()
    await persona.type(await screen.findByLabelText('Contraseña nueva'), 'Nueva-Clave-2026')
    await persona.type(screen.getByLabelText('Repite la contraseña'), 'Nueva-Clave-2026')
    await persona.click(screen.getByRole('button', { name: 'Guardar contraseña' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('El enlace no es válido o ya venció')
    expect(screen.getByRole('link', { name: 'Pedir un enlace nuevo' })).toBeInTheDocument()
  })
})

describe('mi cuenta', () => {
  const pedido = {
    id: 41,
    codigo: 'BUHO-7MW5A99W',
    estado: 'PAGADA',
    fecha_venta: '2026-12-20T15:30:00-05:00',
    total_venta: '45900.00',
  }

  it('muestra los datos y los pedidos, y guarda los cambios', async () => {
    conSesionDe({ ...USUARIOS.cliente })
    let cambios: unknown = null
    servidor.use(
      http.get(`${API_URL}/pedidos/`, ({ request }) => {
        const url = new URL(request.url)
        expect(url.searchParams.get('pagina')).toBe('1')
        return HttpResponse.json({ count: 1, next: null, previous: null, results: [pedido] })
      }),
      http.patch(`${API_URL}/auth/yo/`, async ({ request }) => {
        cambios = await request.json()
        return HttpResponse.json({ ...USUARIOS.cliente, last_name: 'Gómez' })
      }),
    )
    abrirApp('/cuenta')
    expect(await screen.findByRole('heading', { name: 'Mi cuenta' })).toBeInTheDocument()
    expect(screen.getByLabelText('Nombre')).toHaveValue('Ana')

    const tabla = await screen.findByRole('table', { name: 'Mis pedidos' })
    expect(within(tabla).getByRole('link', { name: 'BUHO-7MW5A99W' })).toHaveAttribute(
      'href',
      '/pedido/BUHO-7MW5A99W',
    )
    expect(within(tabla).getByText('Pagada')).toBeInTheDocument()
    expect(within(tabla).getByText('$ 45.900')).toBeInTheDocument()

    const persona = userEvent.setup()
    const apellido = screen.getByLabelText('Apellido')
    await persona.clear(apellido)
    await persona.type(apellido, 'Gómez')
    await persona.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByText('Guardamos tus datos.')).toBeInTheDocument()
    expect(cambios).toEqual({ first_name: 'Ana', last_name: 'Gómez', email: 'ana@correo.com' })
    expect(screen.getByLabelText('Apellido')).toHaveValue('Gómez')
  })

  it('sin pedidos lo dice', async () => {
    conSesionDe(USUARIOS.cliente)
    servidor.use(
      http.get(`${API_URL}/pedidos/`, () =>
        HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
      ),
    )
    abrirApp('/cuenta')
    expect(await screen.findByText('Todavía no tienes pedidos.')).toBeInTheDocument()
  })

  it('salir cierra la sesión y vuelve a la tienda', async () => {
    conSesionDe(USUARIOS.cliente)
    servidor.use(
      http.get(`${API_URL}/pedidos/`, () =>
        HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
      ),
    )
    const { router } = abrirApp('/cuenta')
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Salir' }))
    await waitFor(() => expect(rutaDe(router)).toBe('/'))
    expect(await screen.findByRole('link', { name: 'Ingresar' })).toBeInTheDocument()
    expect(tokenAcceso()).toBeNull()
  })
})
