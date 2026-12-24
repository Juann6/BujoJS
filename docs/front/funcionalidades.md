# Front de Tienda Búho: funcionalidades

21 dic 2026 · @Juan

El front en React tendrá tres aplicaciones sobre la misma API: la tienda en línea, la caja de la tienda física y la administración. Este documento lista sus pantallas, quién las usa y qué rutas de la API consume; los mockups y el mapa de flujos se basan en él.

## Las tres aplicaciones

Las tres comparten un solo proyecto de React, la misma sesión con JWT y el mismo sistema de diseño; cada una vive en su propia ruta y muestra solo lo que el rol permite.

| Aplicación | Ruta | Quién la usa | Dispositivo | Para qué |
| --- | --- | --- | --- | --- |
| Tienda en línea | `/` | Visitantes y clientes | Celular primero | Ver el catálogo, comprar, pagar y seguir pedidos |
| Caja | `/caja` | Vendedores y administradores | Computador en el mostrador | Abrir turno, vender, cobrar, hacer devoluciones y cerrar caja |
| Administración | `/admin` | Administradores | Computador | Catálogo, precios, inventario, compras, pedidos en línea, gastos y reportes |

El panel de Django (`/admin/` del servidor) sigue disponible para soporte técnico, pero el dueño y los vendedores trabajarán solo en estas tres aplicaciones.

## Roles

El front oculta lo que un rol no puede usar, pero la API es la que decide: si responde 403, el front muestra “No tienes permiso para esto” y no reintenta.

| Acción | Visitante | Cliente | Vendedor | Administrador |
| --- | --- | --- | --- | --- |
| Ver catálogo, precios y disponibilidad | Sí | Sí | Sí | Sí |
| Comprar en línea | Sí, sin cuenta | Sí | Sí | Sí |
| Ver sus pedidos | No | Sí | Sí | Sí |
| Abrir y cerrar su turno de caja | No | No | Sí | Sí |
| Vender y cobrar en tienda | No | No | Sí | Sí |
| Hacer devoluciones y cambios | No | No | Sí | Sí |
| Ver ventas de todos los canales | No | No | Sí, sin costos | Sí |
| Despachar pedidos en línea | No | No | Sí | Sí |
| Editar catálogo, precios y descuentos | No | No | No | Sí |
| Inventario, compras y proveedores | No | No | No | Sí |
| Gastos y nómina | No | No | No | Sí |
| Reportes, costos y márgenes | No | No | No | Sí |
| Ver turnos de otros vendedores | No | No | No | Sí |

Al iniciar sesión, el front lee el rol con `GET auth/yo/` y lleva al vendedor a la caja, al administrador a la administración y al cliente a la tienda.

## Pantallas

Son 37 pantallas: 9 de la tienda en línea, 9 de la caja y 19 de la administración. 24 ya tienen lo que necesitan en la API, 9 la usan en parte y 4 dependen de rutas que todavía no existen. El código de cada pantalla (T1, C1, A1…) es el mismo de los mockups.

### Tienda en línea (celular primero)

| Código | Pantalla | Qué hace | Rutas de la API | Estado |
| --- | --- | --- | --- | --- |
| T1 | Inicio | Destacados, novedades y acceso a las categorías | `GET productos/?destacado=true`, `GET categorias/` | Lista |
| T2 | Catálogo | Búsqueda, filtros por categoría, talla, color, precio y disponibilidad, orden por precio y páginas | `GET productos/`, `GET tallas/`, `GET colores/` | Lista |
| T3 | Producto | Fotos, descripción, elegir color y talla, unidades disponibles y descuento vigente | `GET productos/{id}/` | Lista |
| T4 | Carrito | Se guarda en el navegador; al abrirlo vuelve a consultar precio y disponibilidad | `GET productos/{id}/` | Lista |
| T5 | Datos y envío | Nombre, correo, teléfono, recoger en tienda o envío, dirección y costo de envío | `POST pedidos/` | Parcial |
| T6 | Pago | Crea el pedido, aparta las unidades, muestra cuánto tiempo queda y envía a la pasarela | `POST pedidos/`, webhook de la pasarela | Parcial |
| T7 | Pedido confirmado y seguimiento | Resumen, estado y referencia del pago | `GET pedidos/{id}/` | Parcial |
| T8 | Ingresar y crear cuenta | Inicio de sesión, registro y recuperar contraseña | `POST auth/token/`, `POST auth/registro/` | Parcial |
| T9 | Mi cuenta | Datos personales y lista de pedidos | `GET/PATCH auth/yo/`, `GET pedidos/` | Lista |

T5 necesita leer el costo de envío y el monto para envío gratis antes de crear el pedido. T6 depende de la pasarela que se elija. T7 solo funciona con sesión, así que quien compra sin cuenta no puede volver a ver su pedido. T8 no tiene recuperación de contraseña.

### Caja (computador en el mostrador)

| Código | Pantalla | Qué hace | Rutas de la API | Estado |
| --- | --- | --- | --- | --- |
| C1 | Abrir turno | Si el vendedor no tiene turno, pide el efectivo inicial | `GET caja/turnos/actual/`, `POST caja/turnos/` | Lista |
| C2 | Venta | Buscar por nombre, SKU o código de barras, armar la venta y cambiar cantidades | `GET variaciones/?search=`, `POST ventas/`, `POST ventas/{id}/productos/`, `PATCH/DELETE ventas/{id}/productos/{detalle}/` | Parcial |
| C3 | Cobro | Uno o varios pagos, saldo a favor y cambio a devolver en efectivo | `POST ventas/{id}/pagos/`, `GET saldos-a-favor/{codigo}/` | Parcial |
| C4 | Recibo | Comprobante para imprimir o enviar | `GET ventas/{id}/` | Lista |
| C5 | Ventas del turno | Ventas de hoy en tienda y su estado | `GET ventas/?canal=TIENDA&desde=` | Lista |
| C6 | Devolución o cambio | Buscar la venta, elegir productos, reembolso en dinero o saldo a favor, o cambio por otros | `GET ventas/`, `POST devoluciones/` | Lista |
| C7 | Entradas y retiros de efectivo | Registrar dinero que entra o sale de la caja, con motivo | `POST caja/turnos/{id}/movimientos/` | Lista |
| C8 | Cierre de caja | Cierre ciego: cuenta el efectivo sin ver el esperado y deja nota si hay diferencia | `POST caja/turnos/{id}/cerrar/` | Lista |
| C9 | Pedidos por despachar | Pedidos en línea pagados para preparar, enviar y entregar | `GET ventas/?canal=ONLINE&estado=PAGADA`, `POST ventas/{id}/enviar/`, `POST ventas/{id}/entregar/` | Lista |

C2 no permite dar un descuento manual ni marcar si la venta llegó por Instagram, WhatsApp o una feria. C3 agrupa Nequi y Daviplata en Transferencia, y no tiene QR ni Llave por separado.

### Administración (computador)

| Código | Pantalla | Qué hace | Rutas de la API | Estado |
| --- | --- | --- | --- | --- |
| A1 | Inicio | Ventas del día y del mes, ganancia, productos con poco stock y pedidos por despachar | `GET reportes/ventas/`, `GET reportes/ganancia/`, `GET reportes/inventario/`, `GET ventas/?estado=PAGADA` | Lista |
| A2 | Productos | Lista con activos e inactivos, búsqueda y filtros | `GET productos/` | Lista |
| A3 | Producto | Crear o editar el producto, sus variaciones y sus fotos | `productos/`, `variaciones/`, `imagenes/` | Parcial |
| A4 | Precio de una variación | Costo, margen, IVA, descuento y precio final, con el desglose | `GET/PATCH variaciones/{id}/` | Parcial |
| A5 | Descuentos | Crear descuentos por porcentaje o valor fijo, con vigencia | `descuentos/` | Lista |
| A6 | Categorías, colores y tallas | Listas que usa el catálogo | `categorias/`, `colores/`, `tallas/` | Lista |
| A7 | Inventario | Existencias, unidades apartadas, poco stock, historial y ajustes manuales | `GET reportes/inventario/`, `inventario/movimientos/` | Lista |
| A8 | Proveedores | Datos de cada proveedor | `proveedores/` | Lista |
| A9 | Compras | Compra en borrador, recibirla para sumar stock o anularla | `compras/`, `POST compras/{id}/recibir/`, `POST compras/{id}/anular/` | Lista |
| A10 | Ventas y pedidos | Todos los canales, filtros, detalle y cancelación con motivo | `GET ventas/`, `POST ventas/{id}/cancelar/` | Lista |
| A11 | Pagos | Confirmar, rechazar o reembolsar pagos | `pagos/`, `POST pagos/{id}/confirmar/`, `rechazar/`, `reembolsar/` | Lista |
| A12 | Devoluciones | Historial de devoluciones y cambios | `GET devoluciones/` | Lista |
| A13 | Turnos de caja | Turnos de todos los vendedores, diferencias y notas de cierre | `GET caja/turnos/`, `GET reportes/caja/` | Lista |
| A14 | Gastos | Registrar gastos por categoría, con fecha y medio de pago | Ninguna | Falta en la API |
| A15 | Flujo de caja | Entradas y salidas por día, con el datáfono acreditado el día hábil siguiente | Ninguna | Falta en la API |
| A16 | Estado de resultados | Ventas, costo, utilidad bruta, gastos y utilidad del mes | `GET reportes/ganancia/` | Parcial |
| A17 | Reportes | Ventas por canal y periodo, más vendidos y ganancia por producto o categoría | `reportes/ventas/`, `reportes/mas-vendidos/`, `reportes/ganancia/` | Lista |
| A18 | Usuarios | Crear vendedores, cambiar roles y desactivar cuentas | Ninguna | Falta en la API |
| A19 | Configuración de la tienda | Margen, IVA, redondeo, minutos de reserva, días para devolver, envío y alertas | Ninguna | Falta en la API |

A3 y A4 necesitan el campo «Lleva IVA» por producto, que solo edita el administrador, y la talla y color Única. A16 tiene la utilidad bruta, pero le faltan los gastos. A18 y A19 hoy solo se pueden hacer en el panel de Django.

### Inventario más rápido (administración)

Tres pantallas más para cargar inventario sin hacerlo prenda por prenda. Las tres dependen de la etapa 7 de PENDIENTES\_FRONT.md.

| Código | Pantalla | Qué hace | Rutas de la API |
| --- | --- | --- | --- |
| A20 | Variaciones en bloque | Elegir colores y tallas, ver las combinaciones que ya existen y crear las demás con precio y stock inicial | `POST productos/{id}/variaciones/generar/` |
| A21 | Recibir compra con lector | Escanear cada prenda para sumarla a una compra en borrador; un código desconocido ofrece crear el producto | `GET variaciones/por-codigo/{codigo}/`, `POST compras/{id}/escanear/` |
| A22 | Etiquetas | Elegir prendas y copias, ver la etiqueta y descargar el PDF para la impresora | `POST variaciones/etiquetas/`, `GET compras/{id}/etiquetas/` |

## Reglas que el front debe respetar

- **La API calcula todo el dinero.** El front muestra precios, descuentos, IVA y totales tal como llegan y nunca envía un precio. Solo calcula el cambio a devolver en efectivo.
- **Los montos llegan como texto** con dos decimales (`"45900.00"`). Se formatean en pesos colombianos sin decimales (`$45.900`) y no se convierten a número para sumar.
- **Disponibles, no stock.** La tienda muestra `disponibles`, que ya descuenta lo apartado por pedidos en línea. Una talla con 0 disponibles se ve tachada y no se puede elegir.
- **El carrito no aparta unidades.** Solo el pedido (T6) las aparta, durante los minutos de reserva configurados. El front muestra la cuenta regresiva con `reserva_vence_en` y, si vence, ofrece volver a intentar.
- **Sin turno no se cobra.** La caja revisa `GET caja/turnos/actual/` al entrar; si responde 404, lleva a C1.
- **Cierre ciego.** En C8 el vendedor no ve el efectivo esperado hasta después de cerrar. Si hay diferencia, la nota es obligatoria.
- **No se borran ventas.** Solo se cancelan con un motivo, y las devoluciones nunca modifican la venta original.
- **Sesión.** El token de acceso dura 30 minutos y el de renovación 7 días. Ante un 401, el front renueva el token una vez y repite la petición; si falla, vuelve a pedir el ingreso sin perder el carrito.
- **Errores.** Todos los errores llegan con la misma forma: \`detail\` (mensaje para mostrar), \`codigo\` y, si aplica, \`campos\` con el error de cada campo. El front muestra \`detail\` arriba y cada error de \`campos\` junto a su campo; un 429 avisa cuántos segundos esperar (\`espera\_segundos\`). Ningún error deja la pantalla en blanco.
- **Doble clic.** Los botones de cobrar, pagar y confirmar se desactivan mientras esperan respuesta, para no crear ventas ni pagos repetidos.
- **Costos ocultos.** Los costos, márgenes y la nómina solo aparecen para administradores; para los demás, la API ni siquiera los envía.

## Estados y cómo se muestran

Cada estado se muestra como una etiqueta de color con el mismo texto en todas las pantallas. Verde es terminado bien, amarillo espera una acción, rojo es un problema y gris es cerrado sin efecto.

| Objeto | Estado en la API | Etiqueta | Color | Siguiente acción en el front |
| --- | --- | --- | --- | --- |
| Venta | `ABIERTA` | Abierta | Amarillo | Agregar productos o cobrar |
| Venta | `PENDIENTE_PAGO` | Esperando pago | Amarillo | Pagar o esperar la pasarela |
| Venta | `PAGADA` | Pagada | Verde | En línea: preparar y enviar |
| Venta | `ENVIADA` | Enviada | Azul | Marcar como entregada |
| Venta | `ENTREGADA` | Entregada | Verde | Ninguna; permite devolución |
| Venta | `VENCIDA` | Reserva vencida | Gris | Ninguna |
| Venta | `REQUIERE_REEMBOLSO` | Requiere reembolso | Rojo | Reembolsar el pago |
| Venta | `CANCELADA` | Cancelada | Gris | Ninguna; muestra el motivo |
| Pago | `PENDIENTE` | Pendiente | Amarillo | Confirmar o rechazar |
| Pago | `CONFIRMADO` | Confirmado | Verde | Reembolsar si hace falta |
| Pago | `RECHAZADO` | Rechazado | Rojo | Intentar otro pago |
| Pago | `REEMBOLSADO` | Reembolsado | Gris | Ninguna |
| Compra | `BORRADOR` | Borrador | Amarillo | Editar, recibir o anular |
| Compra | `RECIBIDA` | Recibida | Verde | Ninguna |
| Compra | `ANULADA` | Anulada | Gris | Ninguna; muestra el motivo |
| Turno | `ABIERTO` | Abierto | Azul | Movimientos y cierre |
| Turno | `CERRADO` | Cerrado | Gris o rojo | Rojo si quedó diferencia |

Las devoluciones se crean ya confirmadas desde la caja, así que el front no muestra su estado de borrador.

## Lo que falta en la API

Estas rutas o cambios hacen falta para que las 37 pantallas funcionen completas. Los números de mejora son los de la hoja del plan.

| Falta | Pantallas | Mejora |
| --- | --- | --- |
| El precio sigue saliendo del costo y el porcentaje de ganancia, que solo cambia el administrador | A3, A4, T3 | 51 |
| IVA por producto (sí o no), que solo elige el administrador; ninguna ruta de cliente ni de vendedor acepta campos de IVA | A4, A19 | 52 |
| Talla y color Única para productos que no son ropa | A3 | 53 |
| Canales Instagram, WhatsApp y feria; métodos QR, Llave, Nequi y Daviplata por separado | C2, C3, A10, A17 | 54 |
| Descuento manual en caja, con límite para vendedores y registro de quién lo dio | C2 | 55 |
| Gastos por categoría (`gastos/`) | A14 | 56 |
| Flujo de caja (`reportes/flujo-caja/`) | A15 | 57 |
| Estado de resultados con gastos (`reportes/estado-resultados/`) | A16 | 58 |
| Configuración pública: costo de envío, envío gratis desde y minutos de reserva | T5, T6 | Nueva |
| Consultar un pedido sin cuenta, con referencia y correo | T7 | Nueva |
| Recuperar la contraseña por correo | T8 | Nueva |
| Integración con la pasarela de pago: crear el cobro y devolver el enlace de pago | T6 | Nueva |
| Usuarios: crear vendedores, cambiar el rol y desactivar cuentas | A18 | Nueva |
| Leer y cambiar la configuración de la tienda | A19 | Nueva |

Las pantallas que ya están listas se pueden programar desde ahora, en paralelo con estos cambios.

## Decisiones abiertas

- [ ] **Colores y logo de la marca.** Los mockups usan una paleta neutra con los colores en variables, para cambiarlos en un solo lugar cuando el cliente los envíe.
- [ ] **IVA.** Qué productos llevan IVA; el administrador lo marca en cada producto y el cliente nunca lo elige.
- [ ] **Pasarela de pago.** Cuál se usará para la tienda en línea; define cómo funciona T6.
- [ ] **Recibo.** Si basta con un comprobante impreso o enviado por correo, o si hace falta factura electrónica.
- [ ] **Impresora y lector en la caja.** Si habrá lector de código de barras e impresora térmica; el diseño de C2 y C4 los tiene en cuenta, pero conviene saberlo antes de programar.
- [ ] **Dominio y despliegue.** Dónde se publicarán el front y la API.

Los 17 mockups están en [Tienda Búho: mockups del front](https://claude.ai/artifact/EPii38EHaujRSEFbq7oaFS) y los cinco recorridos, en [Tienda Búho: mapa de flujos del front](https://claude.ai/artifact/VZY5e664VHXakBkqoAFTvd).
