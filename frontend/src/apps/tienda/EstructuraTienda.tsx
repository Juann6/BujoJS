import { Home, LayoutGrid, ShoppingBag, User } from 'lucide-react'
import type { ComponentType } from 'react'
import { Link, NavLink, Outlet } from 'react-router'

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
            </NavLink>
          ))}
        </nav>
      </header>
      <main id="contenido" className={estilos.contenido} tabIndex={-1}>
        <Outlet />
      </main>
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
              <Icono size={22} aria-hidden />
              <span>{p.menu}</span>
            </NavLink>
          )
        })}
      </nav>
    </div>
  )
}
