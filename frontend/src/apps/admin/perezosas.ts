/** Pantallas de la administración, descargadas aparte: ni la tienda ni la caja las necesitan. */
import { lazy } from 'react'

export const Inicio = lazy(() => import('./Inicio').then((m) => ({ default: m.Inicio })))
export const Productos = lazy(() => import('./Productos').then((m) => ({ default: m.Productos })))
export const Producto = lazy(() => import('./Producto').then((m) => ({ default: m.Producto })))
export const VariacionesBloque = lazy(() =>
  import('./VariacionesBloque').then((m) => ({ default: m.VariacionesBloque })),
)
export const PrecioVariacion = lazy(() =>
  import('./PrecioVariacion').then((m) => ({ default: m.PrecioVariacion })),
)
export const Descuentos = lazy(() =>
  import('./Descuentos').then((m) => ({ default: m.Descuentos })),
)
export const Listas = lazy(() => import('./Listas').then((m) => ({ default: m.Listas })))
export const Inventario = lazy(() =>
  import('./Inventario').then((m) => ({ default: m.Inventario })),
)
export const Compras = lazy(() => import('./Compras').then((m) => ({ default: m.Compras })))
export const Compra = lazy(() => import('./Compra').then((m) => ({ default: m.Compra })))
export const RecibirCompra = lazy(() =>
  import('./RecibirCompra').then((m) => ({ default: m.RecibirCompra })),
)
export const Proveedores = lazy(() =>
  import('./Proveedores').then((m) => ({ default: m.Proveedores })),
)
export const Etiquetas = lazy(() => import('./Etiquetas').then((m) => ({ default: m.Etiquetas })))
export const Ventas = lazy(() => import('./Ventas').then((m) => ({ default: m.Ventas })))
export const Pagos = lazy(() => import('./Pagos').then((m) => ({ default: m.Pagos })))
export const Devoluciones = lazy(() =>
  import('./Devoluciones').then((m) => ({ default: m.Devoluciones })),
)
export const Turnos = lazy(() => import('./Turnos').then((m) => ({ default: m.Turnos })))
export const Gastos = lazy(() => import('./Gastos').then((m) => ({ default: m.Gastos })))
export const FlujoCaja = lazy(() => import('./FlujoCaja').then((m) => ({ default: m.FlujoCaja })))
export const EstadoResultados = lazy(() =>
  import('./EstadoResultados').then((m) => ({ default: m.EstadoResultados })),
)
export const Reportes = lazy(() => import('./Reportes').then((m) => ({ default: m.Reportes })))
export const Usuarios = lazy(() => import('./Usuarios').then((m) => ({ default: m.Usuarios })))
export const Configuracion = lazy(() =>
  import('./Configuracion').then((m) => ({ default: m.Configuracion })),
)
