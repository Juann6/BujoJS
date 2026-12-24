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
