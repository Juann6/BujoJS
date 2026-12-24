import { Home, LayoutGrid, ShoppingBag, User } from 'lucide-react'
import type { ComponentType } from 'react'
import { Link, NavLink, Outlet } from 'react-router'

import { useSesion } from '../../sesion/contexto'
import { inicioPorRol, nombreVisible } from '../../sesion/roles'
import { useCarrito } from '../../tienda/carrito'
import { enlace, PANTALLAS_TIENDA } from '../pantallas'
import estilos from './EstructuraTienda.module.css'

const ICONOS: Record<string, ComponentType<{ size?: number; 'aria-hidden'?: boolean }>> = {
  T1: Home,
  T2: LayoutGrid,
  T4: ShoppingBag,
  T9: User,
}

const MENU = PANTALLAS_TIENDA.filter((p) => p.menu)

/** Tienda en línea: celular primero, con barra inferior; en pantallas anchas el menú va arriba. */
export function EstructuraTienda() {
  const { usuario, estado } = useSesion()
  const { unidades } = useCarrito()
  const contador = (codigo: string) =>
    codigo === 'T4' && unidades > 0 ? (
      <span className={estilos.contador}>
        <span className="solo-lectores">: </span>
        {unidades > 99 ? '99+' : unidades}
        <span className="solo-lectores"> {unidades === 1 ? 'producto' : 'productos'}</span>
      </span>
    ) : null
  const inicioPersonal = usuario && usuario.rol !== 'CLIENTE' ? inicioPorRol(usuario.rol) : null
  return (
    <div className={estilos.tienda}>
      <a href="#contenido" className="saltar-contenido">
        Saltar al contenido
      </a>
      <header className={estilos.encabezado}>
        <Link to="/" className={estilos.marca}>
          Tienda Búho
        </Link>
        <nav aria-label="Tienda" className={estilos.menuSuperior}>
          {MENU.map((p) => (
            <NavLink
              key={p.ruta}
              to={enlace('/', p.ruta)}
              end={p.ruta === ''}
              className={estilos.enlace}
            >
              {p.menu}
              {contador(p.codigo)}
            </NavLink>
          ))}
        </nav>
        <div className={estilos.sesion}>
          {inicioPersonal && (
            <Link to={inicioPersonal} className={estilos.enlace}>
              {inicioPersonal === '/admin' ? 'Administración' : 'Caja'}
            </Link>
          )}
          {usuario ? (
            <Link to="/cuenta" className={estilos.enlace}>
              <span className={estilos.nombre}>{nombreVisible(usuario)}</span>
            </Link>
          ) : (
            estado !== 'cargando' && (
              <Link to="/ingresar" className={estilos.enlace}>
                Ingresar
              </Link>
            )
          )}
        </div>
      </header>
      <main id="contenido" className={estilos.contenido} tabIndex={-1}>
        <Outlet />
      </main>
      <footer className={estilos.pie}>
        <Link to="/seguimiento">Seguir mi pedido</Link>
        <span className="muted">Tienda Búho</span>
      </footer>
      <nav aria-label="Tienda (barra inferior)" className={estilos.barraInferior}>
        {MENU.map((p) => {
          const Icono = ICONOS[p.codigo] ?? Home
          return (
            <NavLink
              key={p.ruta}
              to={enlace('/', p.ruta)}
              end={p.ruta === ''}
              className={estilos.pestana}
            >
              <span className={estilos.icono}>
                <Icono size={22} aria-hidden />
                {contador(p.codigo)}
              </span>
              <span>{p.menu}</span>
            </NavLink>
          )
        })}
      </nav>
    </div>
  )
}
