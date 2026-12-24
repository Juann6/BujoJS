import { ShieldAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, Navigate, Outlet, useLocation } from 'react-router'

import { AvisoError } from '../componentes/AvisoError'
import { Cargando } from '../componentes/Cargando'
import { useSesion } from './contexto'
import estilos from './Guardas.module.css'
import { inicioPorRol, type Rol } from './roles'

function rutaActual(ubicacion: { pathname: string; search: string }): string {
  return ubicacion.pathname + ubicacion.search
}

/**
 * Exige sesión (y, si se indica, uno de los roles). Sin sesión lleva a /ingresar y vuelve
 * después; con un rol que no corresponde muestra «No tienes permiso».
 */
export function RequiereSesion({ roles, children }: { roles?: Rol[]; children: ReactNode }) {
  const { estado, usuario, vencida, saliendo, error, recargarUsuario } = useSesion()
  const ubicacion = useLocation()

  if (estado === 'cargando') return <Cargando />
  if (estado === 'error') {
    return (
      <div className={estilos.pagina}>
        <AvisoError error={error} reintentar={() => void recargarUsuario().catch(() => {})} />
      </div>
    )
  }
  if (!usuario && saliendo) return null
  if (!usuario) {
    const parametros = new URLSearchParams({ volver: rutaActual(ubicacion) })
    if (vencida) parametros.set('vencida', '1')
    return <Navigate replace to={`/ingresar?${parametros.toString()}`} />
  }
  if (roles && !roles.includes(usuario.rol)) return <SinPermiso rol={usuario.rol} />
  return children
}

export function SinPermiso({ rol }: { rol: Rol }) {
  const inicio = inicioPorRol(rol)
  const texto =
    inicio === '/admin'
      ? 'Ir a la administración'
      : inicio === '/caja'
        ? 'Ir a la caja'
        : 'Ir a la tienda'
  return (
    <main className={estilos.pagina}>
      <section className={estilos.tarjeta} aria-labelledby="titulo-sin-permiso">
        <ShieldAlert size={28} aria-hidden="true" />
        <h1 id="titulo-sin-permiso">No tienes permiso</h1>
        <p className="muted">Tu cuenta no puede abrir esta parte de la tienda.</p>
        <Link to={inicio}>{texto}</Link>
      </section>
    </main>
  )
}

/** Con una contraseña temporal, toda ruta lleva a cambiarla (la API tampoco deja hacer nada más). */
export function GuardaClaveTemporal() {
  const { usuario } = useSesion()
  const ubicacion = useLocation()
  if (usuario?.debe_cambiar_clave && ubicacion.pathname !== '/cambiar-clave') {
    const parametros = new URLSearchParams({ volver: rutaActual(ubicacion) })
    return <Navigate replace to={`/cambiar-clave?${parametros.toString()}`} />
  }
  return <Outlet />
}
