/** Pantallas de cada aplicación (códigos de docs/front/funcionalidades.md). */
export type Pantalla = {
  codigo: string
  titulo: string
  /** Ruta relativa a la aplicación ('' = inicio de la aplicación). */
  ruta: string
  fase: number
  /** Texto en el menú; si falta, la pantalla no aparece en el menú. */
  menu?: string
  grupo?: string
}

export const PANTALLAS_TIENDA: Pantalla[] = [
  { codigo: 'T1', titulo: 'Inicio', ruta: '', fase: 2, menu: 'Inicio' },
  { codigo: 'T2', titulo: 'Catálogo', ruta: 'catalogo', fase: 2, menu: 'Catálogo' },
  { codigo: 'T3', titulo: 'Producto', ruta: 'producto/:id', fase: 2 },
  { codigo: 'T4', titulo: 'Carrito', ruta: 'carrito', fase: 2, menu: 'Carrito' },
  { codigo: 'T5', titulo: 'Datos y envío', ruta: 'compra/datos', fase: 2 },
  { codigo: 'T6', titulo: 'Pago', ruta: 'compra/pago', fase: 2 },
  // Wompi devuelve al cliente a /pedido/{codigo} (FRONTEND_URL en la API)
  { codigo: 'T7', titulo: 'Pedido', ruta: 'pedido/:codigo', fase: 2 },
  { codigo: 'T7', titulo: 'Seguir mi pedido', ruta: 'seguimiento', fase: 2 },
  { codigo: 'T6', titulo: 'Pago simulado (desarrollo)', ruta: 'pago-simulado', fase: 2 },
  { codigo: 'T8', titulo: 'Ingresar', ruta: 'ingresar', fase: 1 },
  { codigo: 'T8', titulo: 'Crear cuenta', ruta: 'crear-cuenta', fase: 1 },
  // El correo de recuperación enlaza a /recuperar-clave?uid=…&token=…
  { codigo: 'T8', titulo: 'Recuperar contraseña', ruta: 'recuperar-clave', fase: 1 },
  // También la pide la API cuando la contraseña es temporal (codigo "debe_cambiar_clave")
  { codigo: 'T8', titulo: 'Cambiar contraseña', ruta: 'cambiar-clave', fase: 1 },
  { codigo: 'T9', titulo: 'Mi cuenta', ruta: 'cuenta', fase: 1, menu: 'Cuenta' },
]

export const PANTALLAS_CAJA: Pantalla[] = [
  { codigo: 'C2', titulo: 'Venta', ruta: '', fase: 3, menu: 'Venta' },
  { codigo: 'C1', titulo: 'Abrir turno', ruta: 'abrir-turno', fase: 3 },
  { codigo: 'C3', titulo: 'Cobro', ruta: 'cobro/:id', fase: 3 },
  { codigo: 'C4', titulo: 'Recibo', ruta: 'recibo/:id', fase: 3 },
  { codigo: 'C5', titulo: 'Ventas del turno', ruta: 'ventas', fase: 3, menu: 'Ventas del turno' },
  {
    codigo: 'C6',
    titulo: 'Devolución o cambio',
    ruta: 'devoluciones',
    fase: 3,
    menu: 'Devoluciones',
  },
  {
    codigo: 'C7',
    titulo: 'Entradas y retiros de efectivo',
    ruta: 'efectivo',
    fase: 3,
    menu: 'Efectivo',
  },
  { codigo: 'C9', titulo: 'Pedidos por despachar', ruta: 'pedidos', fase: 3, menu: 'Pedidos' },
  { codigo: 'C8', titulo: 'Cierre de caja', ruta: 'cierre', fase: 3, menu: 'Cierre' },
]

export const PANTALLAS_ADMIN: Pantalla[] = [
  { codigo: 'A1', titulo: 'Inicio', ruta: '', fase: 4, menu: 'Inicio' },
  {
    codigo: 'A2',
    titulo: 'Productos',
    ruta: 'productos',
    fase: 4,
    menu: 'Productos',
    grupo: 'Catálogo',
  },
  { codigo: 'A3', titulo: 'Producto', ruta: 'productos/:id', fase: 4 },
  { codigo: 'A20', titulo: 'Variaciones en bloque', ruta: 'productos/:id/variaciones', fase: 4 },
  { codigo: 'A4', titulo: 'Precio de una variación', ruta: 'variaciones/:id', fase: 4 },
  {
    codigo: 'A5',
    titulo: 'Descuentos',
    ruta: 'descuentos',
    fase: 4,
    menu: 'Descuentos',
    grupo: 'Catálogo',
  },
  {
    codigo: 'A6',
    titulo: 'Categorías, colores y tallas',
    ruta: 'listas',
    fase: 4,
    menu: 'Categorías, colores y tallas',
    grupo: 'Catálogo',
  },
  {
    codigo: 'A7',
    titulo: 'Inventario',
    ruta: 'inventario',
    fase: 4,
    menu: 'Inventario',
    grupo: 'Inventario',
  },
  {
    codigo: 'A9',
    titulo: 'Compras',
    ruta: 'compras',
    fase: 4,
    menu: 'Compras',
    grupo: 'Inventario',
  },
  { codigo: 'A9', titulo: 'Compra', ruta: 'compras/:id', fase: 4 },
  { codigo: 'A21', titulo: 'Recibir compra con lector', ruta: 'compras/:id/recibir', fase: 4 },
  {
    codigo: 'A8',
    titulo: 'Proveedores',
    ruta: 'proveedores',
    fase: 4,
    menu: 'Proveedores',
    grupo: 'Inventario',
  },
  {
    codigo: 'A22',
    titulo: 'Etiquetas',
    ruta: 'etiquetas',
    fase: 4,
    menu: 'Etiquetas',
    grupo: 'Inventario',
  },
  {
    codigo: 'A10',
    titulo: 'Ventas y pedidos',
    ruta: 'ventas',
    fase: 5,
    menu: 'Ventas y pedidos',
    grupo: 'Ventas',
  },
  { codigo: 'A11', titulo: 'Pagos', ruta: 'pagos', fase: 5, menu: 'Pagos', grupo: 'Ventas' },
  {
    codigo: 'A12',
    titulo: 'Devoluciones',
    ruta: 'devoluciones',
    fase: 5,
    menu: 'Devoluciones',
    grupo: 'Ventas',
  },
  {
    codigo: 'A13',
    titulo: 'Turnos de caja',
    ruta: 'turnos',
    fase: 5,
    menu: 'Turnos de caja',
    grupo: 'Ventas',
  },
  { codigo: 'A14', titulo: 'Gastos', ruta: 'gastos', fase: 5, menu: 'Gastos', grupo: 'Finanzas' },
  {
    codigo: 'A15',
    titulo: 'Flujo de caja',
    ruta: 'flujo-caja',
    fase: 5,
    menu: 'Flujo de caja',
    grupo: 'Finanzas',
  },
  {
    codigo: 'A16',
    titulo: 'Estado de resultados',
    ruta: 'estado-resultados',
    fase: 5,
    menu: 'Estado de resultados',
    grupo: 'Finanzas',
  },
  {
    codigo: 'A17',
    titulo: 'Reportes',
    ruta: 'reportes',
    fase: 5,
    menu: 'Reportes',
    grupo: 'Finanzas',
  },
  {
    codigo: 'A18',
    titulo: 'Usuarios',
    ruta: 'usuarios',
    fase: 5,
    menu: 'Usuarios',
    grupo: 'Ajustes',
  },
  {
    codigo: 'A19',
    titulo: 'Configuración de la tienda',
    ruta: 'configuracion',
    fase: 5,
    menu: 'Configuración',
    grupo: 'Ajustes',
  },
]

export function enlace(base: string, ruta: string): string {
  return ruta ? `${base}/${ruta}`.replace(/\/+/g, '/') : base
}
