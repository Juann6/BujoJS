import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw/http'
import { describe, expect, it } from 'vitest'

import { API_URL } from '../api/config'
import { guardarTokens, tokenAcceso, tokenRenovacion } from '../api/tokens'
import {
  abrirApp,
  apiDeSesion,
  CLAVE_CORRECTA,
  conSesionDe,
  rutaDe,
  USUARIOS,
} from '../pruebas/app'
import { servidor } from '../pruebas/servidor'

async function ingresar(usuario: string, clave = CLAVE_CORRECTA) {
  const persona = userEvent.setup()
  await persona.type(await screen.findByLabelText('Usuario'), usuario)
  await persona.type(screen.getByLabelText('Contraseña'), clave)
  await persona.click(screen.getByRole('button', { name: 'Ingresar' }))
  return persona
}

describe('ingresar y redirección por rol', () => {
  it.each([
    ['cliente', USUARIOS.cliente, '/', 'Tienda'],
    ['vendedor', USUARIOS.vendedor, '/caja', 'Caja'],
    ['administrador', USUARIOS.admin, '/admin', 'Administración'],
  ] as const)('un %s llega a su aplicación', async (_, usuario, destino, menu) => {
    apiDeSesion(Object.values(USUARIOS))
    const { router } = abrirApp('/ingresar')
    await ingresar(usuario.username)
    expect(await screen.findByRole('navigation', { name: menu })).toBeInTheDocument()
    expect(rutaDe(router)).toBe(destino)
    expect(tokenAcceso()).toBe(`acceso-${usuario.username}`)
    expect(tokenRenovacion()).toBe(`renovacion-${usuario.username}`)
  })

  it('con datos incorrectos muestra el mensaje de la API y borra la contraseña', async () => {
    apiDeSesion([USUARIOS.cliente])
    abrirApp('/ingresar')
    await ingresar('ana', 'equivocada')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'La combinación de credenciales no tiene una cuenta activa',
    )
    expect(screen.getByLabelText('Contraseña')).toHaveValue('')
    expect(tokenRenovacion()).toBeNull()
  })

  it('valida los campos antes de enviar', async () => {
    abrirApp('/ingresar')
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Ingresar' }))
    expect(await screen.findByText('Escribe tu usuario.')).toBeInTheDocument()
    expect(screen.getByText('Escribe tu contraseña.')).toBeInTheDocument()
  })
})

describe('guardas de ruta', () => {
  it('un vendedor que abre /admin ve «No tienes permiso»', async () => {
    conSesionDe(USUARIOS.vendedor)
    abrirApp('/admin')
    expect(await screen.findByRole('heading', { name: 'No tienes permiso' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a la caja' })).toHaveAttribute('href', '/caja')
    expect(screen.queryByRole('navigation', { name: 'Administración' })).not.toBeInTheDocument()
  })

  it('un cliente que abre /caja ve «No tienes permiso»', async () => {
    conSesionDe(USUARIOS.cliente)
    abrirApp('/caja')
    expect(await screen.findByRole('heading', { name: 'No tienes permiso' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a la tienda' })).toHaveAttribute('href', '/')
  })

  it('un administrador también puede usar la caja', async () => {
    conSesionDe(USUARIOS.admin)
    abrirApp('/caja')
    expect(await screen.findByRole('navigation', { name: 'Caja' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Administración' })).toHaveAttribute('href', '/admin')
  })

  it('sin sesión lleva a ingresar y después vuelve a la página pedida', async () => {
    apiDeSesion([USUARIOS.vendedor])
    const { router } = abrirApp('/caja/ventas')
    await waitFor(() => expect(router.state.location.pathname).toBe('/ingresar'))
    expect(router.state.location.search).toBe('?volver=%2Fcaja%2Fventas')
    await ingresar('vendedor1')
    expect(await screen.findByRole('heading', { name: 'Ventas del turno' })).toBeInTheDocument()
    expect(rutaDe(router)).toBe('/caja/ventas')
  })

  it('si la página pedida no es para su rol, lo lleva a su inicio', async () => {
    apiDeSesion([USUARIOS.vendedor])
    const { router } = abrirApp('/ingresar?volver=%2Fadmin%2Fgastos')
    await ingresar('vendedor1')
    await waitFor(() => expect(rutaDe(router)).toBe('/caja'))
  })

  it('al recargar con la sesión guardada renueva el token y sigue adentro', async () => {
    apiDeSesion([USUARIOS.admin])
    guardarTokens('acceso-vencido', 'renovacion-buhoadmin')
    abrirApp('/admin')
    expect(await screen.findByRole('navigation', { name: 'Administración' })).toBeInTheDocument()
    expect(tokenAcceso()).toBe('acceso-buhoadmin')
  })

  it('si la sesión venció y no se puede renovar, pide ingresar de nuevo', async () => {
    apiDeSesion([USUARIOS.vendedor])
    guardarTokens('acceso-vencido', 'renovacion-vencida')
    const { router } = abrirApp('/caja')
    expect(await screen.findByText(/Tu sesión venció/)).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/ingresar')
    expect(tokenRenovacion()).toBeNull()
  })

  it('/cuenta sin sesión pide ingresar', async () => {
    const { router } = abrirApp('/cuenta')
    expect(await screen.findByRole('heading', { name: 'Ingresar' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('?volver=%2Fcuenta')
  })
})

describe('contraseña temporal', () => {
  it('obliga a cambiarla y después lleva a su aplicación', async () => {
    const vendedor = { ...USUARIOS.vendedor, debe_cambiar_clave: true }
    const usuarios = [vendedor]
    apiDeSesion(usuarios)
    let cuerpo: unknown = null
    servidor.use(
      http.post(`${API_URL}/auth/cambiar-clave/`, async ({ request }) => {
        cuerpo = await request.json()
        vendedor.debe_cambiar_clave = false
        return HttpResponse.json({ detail: 'Tu contraseña cambió.' })
      }),
    )
    const { router } = abrirApp('/ingresar')
    const persona = await ingresar('vendedor1')
    expect(await screen.findByText(/Tu contraseña es temporal/)).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/cambiar-clave')

    // Mientras sea temporal, cualquier otra ruta vuelve a cambiar la contraseña
    await router.navigate('/caja/ventas')
    await waitFor(() => expect(router.state.location.pathname).toBe('/cambiar-clave'))

    await persona.type(screen.getByLabelText('Contraseña temporal'), CLAVE_CORRECTA)
    await persona.type(screen.getByLabelText('Contraseña nueva'), 'Otra-Clave-2027')
    await persona.type(screen.getByLabelText('Repite la contraseña nueva'), 'Otra-Clave-2027')
    await persona.click(screen.getByRole('button', { name: 'Cambiar contraseña' }))

    expect(await screen.findByRole('heading', { name: 'Ventas del turno' })).toBeInTheDocument()
    expect(cuerpo).toEqual({ actual: CLAVE_CORRECTA, nueva: 'Otra-Clave-2027' })
  })

  it('«No soy yo: salir» cierra la sesión sin volver a cambiar la contraseña', async () => {
    conSesionDe({ ...USUARIOS.vendedor, debe_cambiar_clave: true })
    const { router } = abrirApp('/caja')
    await userEvent.setup().click(await screen.findByRole('button', { name: 'No soy yo: salir' }))
    expect(await screen.findByRole('heading', { name: 'Ingresar' })).toBeInTheDocument()
    expect(rutaDe(router)).toBe('/ingresar')
    expect(tokenRenovacion()).toBeNull()
  })

  it('si la API responde «debe_cambiar_clave», lleva a cambiar la contraseña', async () => {
    const cliente = { ...USUARIOS.cliente }
    conSesionDe(cliente)
    servidor.use(
      http.get(`${API_URL}/pedidos/`, () => {
        cliente.debe_cambiar_clave = true
        return HttpResponse.json(
          {
            detail: 'Debes cambiar tu contraseña temporal antes de continuar.',
            codigo: 'debe_cambiar_clave',
          },
          { status: 403 },
        )
      }),
    )
    const { router } = abrirApp('/cuenta')
    await waitFor(() => expect(router.state.location.pathname).toBe('/cambiar-clave'))
    expect(await screen.findByText(/Tu contraseña es temporal/)).toBeInTheDocument()
  })
})

describe('salir', () => {
  it('desde la caja borra la sesión y vuelve a ingresar', async () => {
    conSesionDe(USUARIOS.vendedor)
    const { router } = abrirApp('/caja')
    const persona = userEvent.setup()
    expect(await screen.findByText('Luis')).toBeInTheDocument()
    await persona.click(screen.getByRole('button', { name: 'Salir' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ingresar'))
    expect(tokenAcceso()).toBeNull()
    expect(tokenRenovacion()).toBeNull()
  })
})
