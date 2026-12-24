import type { RouteObject } from 'react-router'

import { EstructuraAdmin } from './apps/admin/EstructuraAdmin'
import { EstructuraCaja } from './apps/caja/EstructuraCaja'
import { PANTALLAS_ADMIN, PANTALLAS_CAJA, PANTALLAS_TIENDA, type Pantalla } from './apps/pantallas'
import { EstructuraTienda } from './apps/tienda/EstructuraTienda'
import { ErrorRuta, NoEncontrada } from './componentes/ErrorRuta'
import { PantallaPendiente } from './componentes/PantallaPendiente'

function hijas(pantallas: Pantalla[]): RouteObject[] {
  return [
    ...pantallas.map((p) => {
      const elemento = <PantallaPendiente codigo={p.codigo} titulo={p.titulo} fase={p.fase} />
      return p.ruta === ''
        ? { index: true, element: elemento }
        : { path: p.ruta, element: elemento }
    }),
    { path: '*', element: <NoEncontrada /> },
  ]
}

/** Las tres aplicaciones. Las guardas por rol llegan en la fase 1. */
export const rutas: RouteObject[] = [
  {
    path: '/caja',
    element: <EstructuraCaja />,
    errorElement: <ErrorRuta />,
    children: hijas(PANTALLAS_CAJA),
  },
  {
    path: '/admin',
    element: <EstructuraAdmin />,
    errorElement: <ErrorRuta />,
    children: hijas(PANTALLAS_ADMIN),
  },
  {
    path: '/',
    element: <EstructuraTienda />,
    errorElement: <ErrorRuta />,
    children: hijas(PANTALLAS_TIENDA),
  },
]
