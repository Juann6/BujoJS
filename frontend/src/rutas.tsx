import type { ReactElement } from 'react'
import type { RouteObject } from 'react-router'

import { EstructuraAdmin } from './apps/admin/EstructuraAdmin'
import {
  Compra as AdminCompra,
  Compras as AdminCompras,
  Descuentos as AdminDescuentos,
  Etiquetas as AdminEtiquetas,
  Inicio as AdminInicio,
  Inventario as AdminInventario,
  Listas as AdminListas,
  PrecioVariacion as AdminPrecioVariacion,
  Producto as AdminProducto,
  Productos as AdminProductos,
  Proveedores as AdminProveedores,
  RecibirCompra as AdminRecibirCompra,
  VariacionesBloque as AdminVariacionesBloque,
  Ventas as AdminVentas,
  Pagos as AdminPagos,
  Devoluciones as AdminDevoluciones,
  Turnos as AdminTurnos,
  Gastos as AdminGastos,
  FlujoCaja as AdminFlujoCaja,
  EstadoResultados as AdminEstadoResultados,
  Reportes as AdminReportes,
  Usuarios as AdminUsuarios,
  Configuracion as AdminConfiguracion,
} from './apps/admin/perezosas'
import { EstructuraCaja } from './apps/caja/EstructuraCaja'
import {
  AbrirTurno,
  Cierre,
  Cobro,
  Devoluciones,
  Efectivo,
  Pedidos,
  Recibo,
  Venta,
  VentasTurno,
} from './apps/caja/perezosas'
import { PANTALLAS_ADMIN, PANTALLAS_CAJA, PANTALLAS_TIENDA, type Pantalla } from './apps/pantallas'
import { Carrito } from './apps/tienda/Carrito'
import { Catalogo } from './apps/tienda/Catalogo'
import { CambiarClave } from './apps/tienda/cuenta/CambiarClave'
import { CrearCuenta } from './apps/tienda/cuenta/CrearCuenta'
import { Ingresar } from './apps/tienda/cuenta/Ingresar'
import { MiCuenta } from './apps/tienda/cuenta/MiCuenta'
import { RecuperarClave } from './apps/tienda/cuenta/RecuperarClave'
import { DatosEnvio } from './apps/tienda/DatosEnvio'
import { EstructuraTienda } from './apps/tienda/EstructuraTienda'
import { Inicio } from './apps/tienda/Inicio'
import { Pago } from './apps/tienda/Pago'
import { PagoSimulado } from './apps/tienda/PagoSimulado'
import { PedidoConfirmado } from './apps/tienda/PedidoConfirmado'
import { Producto } from './apps/tienda/Producto'
import { Seguimiento } from './apps/tienda/Seguimiento'
import { ErrorRuta, NoEncontrada } from './componentes/ErrorRuta'
import { PantallaPendiente } from './componentes/PantallaPendiente'
import { RequiereSesion } from './sesion/Guardas'
import { Raiz } from './sesion/Raiz'
import { ROLES_ADMIN, ROLES_CAJA } from './sesion/roles'

/** Pantallas ya programadas, por ruta. Las demás muestran «se programa en la fase N». */
type Hechas = Record<string, ReactElement>

const TIENDA: Hechas = {
  '': <Inicio />,
  catalogo: <Catalogo />,
  'producto/:id': <Producto />,
  carrito: <Carrito />,
  'compra/datos': <DatosEnvio />,
  'compra/pago': <Pago />,
  'pedido/:codigo': <PedidoConfirmado />,
  seguimiento: <Seguimiento />,
  'pago-simulado': <PagoSimulado />,
  ingresar: <Ingresar />,
  'crear-cuenta': <CrearCuenta />,
  'recuperar-clave': <RecuperarClave />,
  'cambiar-clave': (
    <RequiereSesion>
      <CambiarClave />
    </RequiereSesion>
  ),
  cuenta: (
    <RequiereSesion>
      <MiCuenta />
    </RequiereSesion>
  ),
}

const CAJA: Hechas = {
  '': <Venta />,
  'abrir-turno': <AbrirTurno />,
  'cobro/:id': <Cobro />,
  'recibo/:id': <Recibo />,
  ventas: <VentasTurno />,
  devoluciones: <Devoluciones />,
  efectivo: <Efectivo />,
  pedidos: <Pedidos />,
  cierre: <Cierre />,
}

const ADMIN: Hechas = {
  '': <AdminInicio />,
  productos: <AdminProductos />,
  'productos/:id': <AdminProducto />,
  'productos/:id/variaciones': <AdminVariacionesBloque />,
  'variaciones/:id': <AdminPrecioVariacion />,
  descuentos: <AdminDescuentos />,
  listas: <AdminListas />,
  inventario: <AdminInventario />,
  compras: <AdminCompras />,
  'compras/:id': <AdminCompra />,
  'compras/:id/recibir': <AdminRecibirCompra />,
  proveedores: <AdminProveedores />,
  etiquetas: <AdminEtiquetas />,
  ventas: <AdminVentas />,
  pagos: <AdminPagos />,
  devoluciones: <AdminDevoluciones />,
  turnos: <AdminTurnos />,
  gastos: <AdminGastos />,
  'flujo-caja': <AdminFlujoCaja />,
  'estado-resultados': <AdminEstadoResultados />,
  reportes: <AdminReportes />,
  usuarios: <AdminUsuarios />,
  configuracion: <AdminConfiguracion />,
}

function hijas(pantallas: Pantalla[], hechas: Hechas = {}): RouteObject[] {
  return [
    ...pantallas.map((p) => {
      const elemento = hechas[p.ruta] ?? (
        <PantallaPendiente codigo={p.codigo} titulo={p.titulo} fase={p.fase} />
      )
      return p.ruta === ''
        ? { index: true, element: elemento }
        : { path: p.ruta, element: elemento }
    }),
    { path: '*', element: <NoEncontrada /> },
  ]
}

/**
 * Las tres aplicaciones dentro de la sesión (Raiz). La caja la usan vendedores y
 * administradores; la administración, solo administradores. La API valida de nuevo cada petición.
 */
export const rutas: RouteObject[] = [
  {
    element: <Raiz />,
    errorElement: <ErrorRuta />,
    children: [
      {
        path: '/caja',
        element: (
          <RequiereSesion roles={ROLES_CAJA}>
            <EstructuraCaja />
          </RequiereSesion>
        ),
        errorElement: <ErrorRuta />,
        children: hijas(PANTALLAS_CAJA, CAJA),
      },
      {
        path: '/admin',
        element: (
          <RequiereSesion roles={ROLES_ADMIN}>
            <EstructuraAdmin />
          </RequiereSesion>
        ),
        errorElement: <ErrorRuta />,
        children: hijas(PANTALLAS_ADMIN, ADMIN),
      },
      {
        path: '/',
        element: <EstructuraTienda />,
        errorElement: <ErrorRuta />,
        children: hijas(PANTALLAS_TIENDA, TIENDA),
      },
    ],
  },
]
