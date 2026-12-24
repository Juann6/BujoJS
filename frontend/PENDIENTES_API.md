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
3. **Un administrador recibe las variaciones sin nombres en la caja.**
   `variaciones/por-codigo/{codigo}/` y `variaciones/?search=` responden
   `VariacionAdmin` a un administrador: `producto`, `color` y `talla` llegan
   como ids. En la caja el administrador ve el SKU en lugar del nombre del
   producto (`src/caja/api.ts`, función `paraCaja`). Arreglo sugerido: que
   `VariacionAdminSerializer` incluya `producto_nombre`, `color_nombre` y
   `talla_nombre` (o que `por-codigo` use `VariacionPersonalSerializer`).
4. **La búsqueda de ventas no incluye el código.** `ventas/?search=` busca por
   nombre, correo, teléfono y referencia de pago, pero no por `codigo`
   (`BUHO-XXXXXXXX`). Para devoluciones la caja busca por el número de venta,
   que va en el recibo. Arreglo sugerido: agregar `codigo` a `search_fields` de
   `VentaViewSet`.
5. **La API acepta pagos mayores a lo que falta.** `POST ventas/{id}/pagos/`
   no rechaza un monto mayor al saldo pendiente. La caja registra el efectivo
   hasta lo que falta y calcula el cambio, pero conviene que la API lo valide.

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
