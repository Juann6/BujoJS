# Pendientes de la API para el front

Aquí se anota lo que el front necesita y la API todavía no ofrece. El front no
cambia la API: cada punto se resuelve en `tiendabuho/` en su propia etapa.

## Abiertos

Ninguno por ahora. La fase 0 comparó `docs/front/PLAN_FRONT.md` con
`tiendabuho/esquema.yml` y todas las rutas y campos que el plan necesita existen.

## Notas para las próximas fases (no son cambios de la API)

- **Renovar el token:** `POST /api/v1/auth/token/renovar/` devuelve solo `access`
  (no hay rotación del `refresh`). Ya está resuelto en `src/api/cliente.ts`.
- **Contraseña temporal:** un 403 con `codigo: "debe_cambiar_clave"` debe llevar
  a la pantalla de cambiar contraseña (fase 1).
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
