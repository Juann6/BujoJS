import type { components } from '../api/esquema'

export type Usuario = components['schemas']['Usuario']
export type Rol = components['schemas']['RolEnum']

export const ROLES_CAJA: Rol[] = ['VENDEDOR', 'ADMINISTRADOR']
export const ROLES_ADMIN: Rol[] = ['ADMINISTRADOR']

export const NOMBRE_ROL: Record<Rol, string> = {
  ADMINISTRADOR: 'Administrador',
  VENDEDOR: 'Vendedor',
  CLIENTE: 'Cliente',
}

/** A dónde llega cada rol al ingresar. */
export function inicioPorRol(rol: Rol): string {
  if (rol === 'ADMINISTRADOR') return '/admin'
  if (rol === 'VENDEDOR') return '/caja'
  return '/'
}

function empiezaCon(ruta: string, base: string): boolean {
  return ruta === base || ruta.startsWith(`${base}/`) || ruta.startsWith(`${base}?`)
}

/** Si el rol puede abrir una ruta del front (la API vuelve a validar cada petición). */
export function puedeAbrir(rol: Rol, ruta: string): boolean {
  if (empiezaCon(ruta, '/admin')) return ROLES_ADMIN.includes(rol)
  if (empiezaCon(ruta, '/caja')) return ROLES_CAJA.includes(rol)
  return true
}

const RUTAS_DE_SESION = ['/ingresar', '/crear-cuenta', '/recuperar-clave', '/cambiar-clave']

/**
 * A dónde ir después de ingresar. Solo acepta rutas internas (nunca otro sitio) que el rol
 * pueda abrir; si no, lleva al inicio de su rol.
 */
export function destinoSeguro(volver: string | null | undefined, rol: Rol): string {
  if (!volver || !volver.startsWith('/') || volver.startsWith('//') || volver.includes('\\')) {
    return inicioPorRol(rol)
  }
  if (RUTAS_DE_SESION.some((r) => empiezaCon(volver, r))) return inicioPorRol(rol)
  return puedeAbrir(rol, volver) ? volver : inicioPorRol(rol)
}

export function nombreVisible(usuario: Pick<Usuario, 'first_name' | 'username'>): string {
  return usuario.first_name?.trim() || usuario.username
}

/** Conserva ?volver= al pasar entre ingresar y crear cuenta. */
export function conVolver(ruta: string, volver: string | null): string {
  return volver ? `${ruta}?${new URLSearchParams({ volver }).toString()}` : ruta
}
