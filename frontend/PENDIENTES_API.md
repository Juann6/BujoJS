# Pendientes de la API para el front

Aquí se anota lo que el front necesita y la API todavía no ofrece. El front no
cambia la API: cada punto se resuelve en `tiendabuho/` en su propia etapa.

## Abiertos

1. **El esquema de `POST pedidos/` declara la respuesta equivocada.** Dice
   `PedidoEnLinea` (solo los datos enviados), pero la API devuelve la `Venta`
   completa (`id`, `codigo`, `reserva_vence_en`, `pagos`…), porque
   `PedidoEnLineaSerializer.to_representation` usa `VentaSerializer`. El front
   la trata como `Venta` (`src/apps/tienda/DatosEnvio.tsx`). Arreglo sugerido en
   la API: `@extend_schema(responses={201: VentaSerializer})` en
   `PedidoViewSet.create`, y luego `npm run api:tipos`.

2. **Otras respuestas de la caja difieren del esquema.** El front ya las maneja
   con una conversión de tipo; conviene corregir el esquema y luego
   `npm run api:tipos`:
   - `POST ventas/` declara `VentaTienda`, pero devuelve la `Venta` completa
     (`src/apps/caja/Venta.tsx`). Además marca `nombre_cliente` como
     obligatorio aunque el serializador tiene `default="Cliente de mostrador"`;
     el front lo envía con ese valor.
   - `DELETE ventas/{id}/productos/{detalle_id}/` declara 204, pero devuelve 200
     con la `Venta`.
3. **La búsqueda de ventas no incluye el código.** `ventas/?search=` busca por
   nombre, correo, teléfono y referencia de pago, pero no por `codigo`
   (`BUHO-XXXXXXXX`). Para devoluciones la caja busca por el número de venta,
   que va en el recibo. Arreglo sugerido: agregar `codigo` a `search_fields` de
   `VentaViewSet`.
4. **La API acepta pagos mayores a lo que falta.** `POST ventas/{id}/pagos/`
   no rechaza un monto mayor al saldo pendiente. La caja registra el efectivo
   hasta lo que falta y calcula el cambio, pero conviene que la API lo valide.
5. **El esquema de la administración no coincide con lo que recibe el
   administrador** (fase 4). El front usa conversiones de tipo; conviene
   corregir el esquema y luego `npm run api:tipos`:
   - `variaciones/` y `variaciones/{id}/` declaran `VariacionPersonal`, pero a
     un administrador le responden (y le aceptan) `VariacionAdmin`.
   - `POST compras/{id}/escanear/`, `POST productos/{id}/variaciones/generar/`
     y los `reportes/` (también `estado-resultados`, `flujo-caja` y `caja`) no
     declaran su respuesta; el front los tipa a mano en `src/admin/api.ts` y
     `src/admin/finanzas.ts`; `POST variaciones/etiquetas/`
     no declara su cuerpo.
   - `PATCH compras/{id}/` marca `numero_factura` como obligatorio aunque es una
     edición parcial.
   - `activo` y `aplica_iva` de `ProductoLista`/`ProductoDetalle` figuran como
     obligatorios (son de solo lectura), pero solo llegan a administradores.
6. **`productos/` no filtra por `activo`.** La lista de productos de la
   administración separa activos e inactivos solo en la página que tiene a la
   vista. Arreglo sugerido: agregar `activo` a `filterset_fields`.

7. **`reportes/caja/?usuario=` espera el id del usuario**, no el nombre de
   usuario, y el esquema no lo dice. La pantalla de turnos lo elige de una
   lista de vendedores y administradores.

## Resueltos

- **Nombres en las variaciones del administrador** y **`activo`/`aplica_iva`
  para el administrador** (fase 4): la API ahora los envía solo a
  administradores (`VariacionAdminSerializer` y `ProductoListaSerializer`). La
  caja muestra el nombre del producto también a un administrador.

## Notas para las próximas fases (no son cambios de la API)

- **Renovar el token:** `POST /api/v1/auth/token/renovar/` devuelve solo `access`
  (no hay rotación del `refresh`). Ya está resuelto en `src/api/cliente.ts`.
- **Contraseña temporal:** un 403 con `codigo: "debe_cambiar_clave"` lleva a
  `/cambiar-clave` (hecho en la fase 1).
- **Carrito (T4):** el resumen se pide a `POST pedidos/cotizar/`; `tipo_envio`
  es `LOCAL` o `ENVIO`.
- **Envío por zona (T5/T6):** un pedido con `ENVIO` queda con
  `envio_por_confirmar` y no se puede pagar hasta que el personal confirme el
  costo con `ventas/{id}/envio/`; la pantalla muestra el WhatsApp de la
  configuración pública.
- **Pago (T6):** `pedidos/{id}/pagar/` devuelve `url_pago`; el front debe
  ofrecer `/pedido/{codigo}`, `/recuperar-clave?uid=&token=` y `/pago-simulado`.
- **Seguimiento sin cuenta (T7):** `POST pedidos/consultar/` con `referencia` y
  `correo`; el front guarda el correo localmente al comprar para consultar el
  pedido al volver de Wompi.
- **Caja (fase 3):** sin turno, `GET caja/turnos/actual/` responde 404 y la caja
  lleva a abrir uno. Mientras el turno está abierto, `resumen` llega `null` a un
  vendedor (cierre ciego); el esperado y la diferencia llegan en la respuesta de
  `cerrar/`. Un 403 con explicación propia (el límite de descuento del
  vendedor) se muestra tal cual; solo el 403 genérico se cambia por
  «No tienes permiso para esto».
- **Administración (fase 4):** las etiquetas en PDF (`variaciones/etiquetas/` y
  `compras/{id}/etiquetas/`) y la subida de fotos (multipart) van por
  `src/api/archivos.ts`. Un código desconocido al recibir una compra (404 de
  `escanear/`) ofrece crear el producto con ese código.
- **Ventas, finanzas y ajustes (fase 5):** todas las rutas de A10 a A19 ya
  existen en la API (gastos, categorías de gasto, flujo de caja, estado de
  resultados, usuarios y configuración); la columna «Falta en la API» de
  `docs/front/funcionalidades.md` quedó desactualizada. El estado de resultados
  muestra los valores tal como los calcula la API, sin sumar nada en el front.
  Gastos, reportes y usuarios son solo para administradores en la API.
