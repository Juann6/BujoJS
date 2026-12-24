import { Banknote, Lock, ReceiptText, ScanBarcode, Truck, Undo2 } from 'lucide-react'
import { Suspense, type ComponentType } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router'

import { useTurno } from '../../caja/api'
import { usePedidosPorDespachar } from '../../caja/pedidos'
import { AvisoError } from '../../componentes/AvisoError'
import { Cargando } from '../../componentes/Cargando'
import { useSesion } from '../../sesion/contexto'
import { MenuUsuario } from '../../sesion/MenuUsuario'
import { formatearHora } from '../../tienda/pedido'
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
const ABRIR_TURNO = '/caja/abrir-turno'

/**
 * Caja: computador en el mostrador, con barra superior.
 * Sin turno abierto solo se puede abrir uno (la API rechaza los cobros sin turno).
 */
export function EstructuraCaja() {
  const { usuario } = useSesion()
  const { pathname } = useLocation()
  const turno = useTurno()
  const conTurno = Boolean(turno.data)
  const pedidos = usePedidosPorDespachar(conTurno)
  const enAbrirTurno = pathname === ABRIR_TURNO
  const enlaces = usuario?.rol === 'ADMINISTRADOR' ? [{ a: '/admin', texto: 'Administración' }] : []

  let contenido
  if (turno.isPending) contenido = <Cargando texto="Revisando tu turno de caja…" />
  else if (turno.isError)
    contenido = <AvisoError error={turno.error} reintentar={() => void turno.refetch()} />
  else if (!conTurno && !enAbrirTurno) contenido = <Navigate to={ABRIR_TURNO} replace />
  else if (conTurno && enAbrirTurno) contenido = <Navigate to="/caja" replace />
  else
    contenido = (
      <Suspense fallback={<Cargando />}>
        <Outlet />
      </Suspense>
    )

  return (
    <div className={estilos.caja}>
      <a href="#contenido" className="saltar-contenido">
        Saltar al contenido
      </a>
      <header className={estilos.barra}>
        <span className={estilos.marca}>Tienda Búho · Caja</span>
        {conTurno && (
          <nav aria-label="Caja" className={estilos.menu}>
            {MENU.map((p) => {
              const Icono = ICONOS[p.codigo] ?? ScanBarcode
              const pendientes = p.codigo === 'C9' ? (pedidos.data ?? 0) : 0
              return (
                <NavLink
                  key={p.ruta}
                  to={enlace('/caja', p.ruta)}
                  end={p.ruta === ''}
                  className={estilos.enlace}
                >
                  <Icono size={18} aria-hidden />
                  <span>{p.menu}</span>
                  {pendientes > 0 && (
                    <span className={estilos.contador}>
                      <span className="solo-lectores">: </span>
                      {pendientes}
                      <span className="solo-lectores"> por despachar</span>
                    </span>
                  )}
                </NavLink>
              )
            })}
          </nav>
        )}
        <div className={estilos.usuario}>
          {turno.data && (
            <span className={estilos.turno}>
              Turno desde {formatearHora(turno.data.fecha_apertura)}
            </span>
          )}
          <MenuUsuario tema="oscuro" enlaces={enlaces} />
        </div>
      </header>
      <main id="contenido" className={estilos.contenido} tabIndex={-1}>
        {contenido}
      </main>
    </div>
  )
}
