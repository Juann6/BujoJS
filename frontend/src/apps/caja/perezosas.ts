/** Pantallas de la caja, descargadas aparte: la tienda en el celular no las necesita. */
import { lazy } from 'react'

export const AbrirTurno = lazy(() =>
  import('./AbrirTurno').then((m) => ({ default: m.AbrirTurno })),
)
export const Venta = lazy(() => import('./Venta').then((m) => ({ default: m.Venta })))
export const Cobro = lazy(() => import('./Cobro').then((m) => ({ default: m.Cobro })))
export const Recibo = lazy(() => import('./Recibo').then((m) => ({ default: m.Recibo })))
export const VentasTurno = lazy(() =>
  import('./VentasTurno').then((m) => ({ default: m.VentasTurno })),
)
export const Devoluciones = lazy(() =>
  import('./Devoluciones').then((m) => ({ default: m.Devoluciones })),
)
export const Efectivo = lazy(() => import('./Efectivo').then((m) => ({ default: m.Efectivo })))
export const Pedidos = lazy(() => import('./Pedidos').then((m) => ({ default: m.Pedidos })))
export const Cierre = lazy(() => import('./Cierre').then((m) => ({ default: m.Cierre })))
