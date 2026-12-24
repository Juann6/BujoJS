import { Banknote, Lock, ReceiptText, ScanBarcode, Truck, Undo2 } from 'lucide-react'
import type { ComponentType } from 'react'
import { NavLink, Outlet } from 'react-router'

import { useSesion } from '../../sesion/contexto'
import { MenuUsuario } from '../../sesion/MenuUsuario'
import { enlace, PANTALLAS_CAJA } from '../pantallas'
import estilos from './EstructuraCaja.module.css'

const ICONOS: Record<string, ComponentType<{ size?: number; 'aria-hidden'?: boolean }>> = {
  C2: ScanBarcode,
  C5: ReceiptText,
  C6: Undo2,
  C7: Banknote,
  C9: Truck,
  C8: Lock,
}

const MENU = PANTALLAS_CAJA.filter((p) => p.menu)

/** Caja: computador en el mostrador, con barra superior. */
export function EstructuraCaja() {
  const { usuario } = useSesion()
  const enlaces = usuario?.rol === 'ADMINISTRADOR' ? [{ a: '/admin', texto: 'Administración' }] : []
  return (
    <div className={estilos.caja}>
      <a href="#contenido" className="saltar-contenido">
        Saltar al contenido
      </a>
      <header className={estilos.barra}>
        <span className={estilos.marca}>Tienda Búho · Caja</span>
        <nav aria-label="Caja" className={estilos.menu}>
          {MENU.map((p) => {
            const Icono = ICONOS[p.codigo] ?? ScanBarcode
            return (
              <NavLink
                key={p.ruta}
                to={enlace('/caja', p.ruta)}
                end={p.ruta === ''}
                className={estilos.enlace}
              >
                <Icono size={18} aria-hidden />
                <span>{p.menu}</span>
              </NavLink>
            )
          })}
        </nav>
        <div className={estilos.usuario}>
          <MenuUsuario tema="oscuro" enlaces={enlaces} />
        </div>
      </header>
      <main id="contenido" className={estilos.contenido} tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  )
}
