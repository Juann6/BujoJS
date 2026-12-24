# Rutas nuevas para conectar el front (etapas 1 a 7)

Lista de las 34 rutas que se agregaron a la API para el front en React, y de los campos nuevos en rutas que ya existían. Los ejemplos son respuestas reales de la API, recortadas con `…` donde se repiten datos.

La referencia completa e interactiva está en `GET /api/v1/docs/` (Swagger) y el esquema OpenAPI en `GET /api/v1/esquema/`, con el servidor corriendo. Sirve para generar los tipos de TypeScript, por ejemplo con `npx openapi-typescript http://localhost:8000/api/v1/esquema/ -o src/api/tipos.ts`.

## Antes de empezar

- **Base:** todas las rutas empiezan por `/api/v1/`.
- **Sesión:** `POST auth/token/` con `username` y `password` devuelve `access` (30 minutos) y `refresh` (7 días). Se envía `Authorization: Bearer <access>`. `POST auth/token/renovar/` con `refresh` renueva el `access`.
- **Montos:** siempre llegan como texto con dos decimales (`"119000.00"`), para no perder precisión. Conviértelos con una librería decimal o muéstralos tal cual; no hagas cuentas con `Number`.
- **Errores:** todos tienen la misma forma. `codigo` es estable y sirve para decidir qué hacer; `campos` solo aparece en errores de validación.

  ```json
  {"detail": "Revisa los datos marcados.", "codigo": "invalid", "campos": {"tipo_envio": ["\"DOMICILIO\" no es una elección válida."]}}
  ```

- **Contraseña temporal:** un usuario creado por un administrador entra con una contraseña temporal. Mientras no la cambie, `GET auth/yo/` responde con `"debe_cambiar_clave": true` y cualquier otra ruta responde **403** con `"codigo": "debe_cambiar_clave"`. El front debe llevarlo a la pantalla de cambio (`POST auth/cambiar-clave/`).

**Permisos que aparecen en la lista**

| Permiso | Quién |
|---|---|
| Público | Cualquiera, sin sesión |
| Con sesión | Cualquier usuario que inició sesión |
| Personal | Vendedores y administradores |
| Administrador | Solo administradores |

## Resumen

| Método | Ruta | Permiso | Para qué |
|---|---|---|---|
| GET | `tienda/configuracion/` | Público | Datos públicos: envío, WhatsApp, reservas y devoluciones |
| POST | `pedidos/cotizar/` | Público | Calcular el carrito sin crear nada |
| POST | `pedidos/consultar/` | Público | Ver un pedido con su código y el correo |
| POST | `pedidos/{id}/pagar/` | Público | Obtener el enlace de pago (Wompi) |
| POST | `ventas/{id}/envio/` | Personal | Confirmar el costo del envío según la zona |
| PATCH | `ventas/{id}/` | Personal | Cambiar el origen de una venta de tienda abierta |
| POST | `auth/recuperar/` | Público | Pedir el correo para recuperar la contraseña |
| POST | `auth/recuperar/confirmar/` | Público | Cambiar la contraseña con el enlace del correo |
| POST | `auth/cambiar-clave/` | Con sesión | Cambiar la contraseña propia |
| GET, POST | `usuarios/` | Administrador | Listar y crear usuarios |
| GET, PATCH | `usuarios/{id}/` | Administrador | Ver y editar un usuario |
| GET, PATCH | `tienda/configuracion/completa/` | Administrador | Ver y cambiar toda la configuración |
| GET, POST | `categorias-gasto/` | Administrador | Listar y crear categorías de gasto |
| GET, PUT, PATCH, DELETE | `categorias-gasto/{id}/` | Administrador | Ver, editar o borrar una categoría (con gastos no se borra) |
| GET, POST | `gastos/` | Administrador | Listar y registrar gastos |
| GET, PATCH | `gastos/{id}/` | Administrador | Ver y editar un gasto |
| POST | `gastos/{id}/anular/` | Administrador | Anular un gasto (no se borran) |
| POST | `compras/{id}/pagar/` | Administrador | Pagar una compra que quedó por pagar |
| GET | `reportes/flujo-caja/` | Administrador | Dinero que entra y sale por día |
| GET | `reportes/estado-resultados/` | Administrador | Estado de resultados del mes |
| POST | `productos/{id}/variaciones/generar/` | Administrador | Crear todas las combinaciones color × talla |
| GET | `variaciones/por-codigo/{codigo}/` | Personal | Buscar una variación con el lector |
| POST | `variaciones/etiquetas/` | Personal | PDF de etiquetas con código de barras |
| POST | `compras/{id}/escanear/` | Administrador | Agregar un producto a una compra con el lector |
| GET | `compras/{id}/etiquetas/` | Administrador | PDF con una etiqueta por unidad de una compra recibida |

## Tienda en línea

### `GET tienda/configuracion/` · Público

```json
{
  "costo_envio_fijo": "0.00",
  "envio_gratis_desde": null,
  "minutos_reserva": 30,
  "dias_devolucion": 30,
  "whatsapp_tienda": "+573001234567",
  "mensaje_envio": "El costo del envío depende de tu zona. Escríbenos al WhatsApp +573001234567 para confirmarlo; cuando lo confirmemos podrás pagar el pedido."
}
```

### `POST pedidos/cotizar/` · Público

Calcula el carrito con los precios y la disponibilidad de ese momento. No aparta unidades. `tipo_envio` es `LOCAL` (recoger en tienda) o `ENVIO`. Un producto inactivo responde 400.

```json
{"productos": [{"variacion": 1, "cantidad": 2}], "tipo_envio": "ENVIO"}
```

```json
{
  "lineas": [
    {"variacion": 1, "producto": "Buzo flor", "color": "Negro", "talla": "M", "cantidad": 2,
     "precio_antes_descuento": "119000.00", "precio_final": "119000.00", "subtotal": "238000.00",
     "disponibles": 8, "alcanza": true}
  ],
  "subtotal": "238000.00",
  "tipo_envio": "ENVIO",
  "costo_envio": "0.00",
  "envio_por_confirmar": true,
  "mensaje_envio": "El costo del envío depende de tu zona. Escríbenos al WhatsApp …",
  "total": "238000.00",
  "todo_disponible": true
}
```

### Crear el pedido: `POST pedidos/` (ruta existente, respuesta con campos nuevos)

Con `tipo_envio: "ENVIO"` el pedido queda con `envio_por_confirmar: true` y **no se puede pagar** hasta que el personal confirme el costo. El front muestra `mensaje_envio` y el botón de WhatsApp. Guarda el `codigo`: el cliente lo necesita para consultar y pagar.

```json
{"nombre_cliente": "Ana Gómez", "email_cliente": "ana@correo.com", "telefono_cliente": "3001112233",
 "tipo_envio": "ENVIO", "direccion_envio": "Cra 10 # 20-30", "ciudad_envio": "Bogotá",
 "productos": [{"variacion": 1, "cantidad": 1}]}
```

```json
{
  "id": 1, "codigo": "BUHO-7MW5A99W", "canal": "ONLINE", "origen": "WEB", "estado": "PENDIENTE_PAGO",
  "subtotal": "100000.00", "total_iva": "19000.00", "costo_envio": "0.00",
  "costo_envio_confirmado": false, "envio_por_confirmar": true,
  "mensaje_envio": "El costo del envío depende de tu zona. …",
  "total_venta": "119000.00", "saldo_pendiente": "119000.00",
  "reserva_vence_en": "2026-12-24T09:04:43.907077-05:00",
  "detalles": [ … ],
  "pagos": [{"id": 1, "metodo": "PASARELA", "monto": "119000.00", "estado": "PENDIENTE",
             "referencia": "PAGO-7A5088032BDD4150", "url_pago": "", "referencia_pasarela": ""}]
}
```

Las unidades quedan apartadas `minutos_reserva` minutos (`reserva_vence_en`). Cuando el personal confirma el envío, la reserva vuelve a empezar.

### `POST ventas/{id}/envio/` · Personal

El vendedor o el administrador escribe el costo del envío de la zona. Desde ahí el pedido se puede pagar, y el pago pendiente pasa a cubrir productos más envío. Responde con la venta completa.

```json
{"costo_envio": "12000"}
```

```json
{"id": 1, "codigo": "BUHO-7MW5A99W", "costo_envio": "12000.00", "costo_envio_confirmado": true,
 "envio_por_confirmar": false, "mensaje_envio": "", "total_venta": "131000.00", "saldo_pendiente": "131000.00", … }
```

### `POST pedidos/{id}/pagar/` · Público

Devuelve el enlace de pago de la pasarela. El front redirige al cliente a `url_pago`. Sin sesión hay que enviar el código del pedido y el correo; un cliente con sesión solo puede pagar sus pedidos.

```json
{"referencia": "BUHO-7MW5A99W", "correo": "ana@correo.com"}
```

```json
{"pedido": "BUHO-7MW5A99W", "referencia": "PAGO-7A5088032BDD4150", "monto": "131000.00",
 "pasarela": "simulada", "url_pago": "http://localhost:5173/pago-simulado?referencia=PAGO-7A5088032BDD4150&pedido=BUHO-7MW5A99W&monto=131000.00"}
```

Con `PASARELA=simulada` (desarrollo), `url_pago` apunta a `FRONTEND_URL/pago-simulado`, una pantalla que el front puede usar para simular el pago. Con `PASARELA=wompi` apunta al checkout de Wompi. Si el envío no está confirmado, responde 400:

```json
{"detail": "El costo del envío aún no está confirmado. El costo del envío depende de tu zona. Escríbenos al WhatsApp …", "codigo": "invalid"}
```

### `POST pedidos/consultar/` · Público

El cliente ve su pedido con el código y el correo. Limitado a 10 consultas por hora.

```json
{"referencia": "BUHO-7MW5A99W", "correo": "ana@correo.com"}
```

Responde con el pedido completo, igual que al crearlo.

## Caja

### `PATCH ventas/{id}/` · Personal

Cambia por dónde llegó una venta de tienda que sigue abierta. `origen` puede ser `TIENDA_FISICA`, `INSTAGRAM`, `WHATSAPP`, `FERIA` u `OTRO` (`WEB` es solo para pedidos en línea). También se puede enviar `origen` al crear la venta (`POST ventas/`).

```json
{"origen": "INSTAGRAM"}
```

Responde con la venta completa (`"origen": "INSTAGRAM"`).

### Descuento manual: `PATCH ventas/{id}/productos/{detalle_id}/` (ruta existente, campos nuevos)

`descuento_manual` es un monto para toda la línea, con IVA, y `motivo` es obligatorio. Un vendedor puede descontar hasta el porcentaje de la configuración (10 % por defecto); el administrador no tiene límite.

```json
{"descuento_manual": "10000", "motivo": "Cliente frecuente"}
```

```json
{"id": 2, "total_venta": "109000.00", …,
 "detalles": [{"id": 2, "producto": "Buzo flor", "cantidad": 1, "precio_final": "119000.00",
               "total_bruto": "119000.00", "descuento_manual": "10000.00", "descuento_manual_sin_iva": "8403.36",
               "descuento_manual_motivo": "Cliente frecuente", "descuento_manual_por": "vendedor1",
               "precio_sin_iva_con_descuento": "91596.64", "subtotal_sin_iva": "91596.64", "subtotal": "109000.00"}]}
```

Si el vendedor se pasa del límite, responde **403**:

```json
{"detail": "Como vendedor puedes descontar hasta el 10 % de la línea ($11,900). Para un descuento mayor, pídeselo a un administrador.", "codigo": "permission_denied"}
```

## Cuenta y contraseña

### `POST auth/recuperar/` · Público

Siempre responde 200, exista o no la cuenta, para no revelar qué correos están registrados. El correo trae un enlace a `FRONTEND_URL/recuperar-clave?uid=…&token=…`, que vence en 2 horas.

```json
{"correo": "vendedor@tienda.co"}
```

```json
{"detail": "Si hay una cuenta con ese correo, te enviamos un enlace para cambiar la contraseña."}
```

### `POST auth/recuperar/confirmar/` · Público

La pantalla `/recuperar-clave` del front lee `uid` y `token` de la URL y los envía con la contraseña nueva. Cada enlace sirve una sola vez.

```json
{"uid": "Mg", "token": "…", "nueva": "Nueva-Clave-2026"}
```

```json
{"detail": "Listo: ya puedes iniciar sesión con tu nueva contraseña."}
```

### `POST auth/cambiar-clave/` · Con sesión

También es la ruta para salir de la contraseña temporal.

```json
{"actual": "clave-actual", "nueva": "Otra-Clave-2026"}
```

```json
{"detail": "Tu contraseña cambió."}
```

Las tres rutas permiten 10 peticiones por hora. Si se pasa, responden **429** con `espera_segundos`.

## Administración

### `GET, POST usuarios/` · Administrador

Filtros: `?rol=VENDEDOR`, `?is_active=true`, `?search=`. Al crear, `password` es la contraseña temporal; el usuario tendrá que cambiarla al entrar.

```json
{"username": "caja2", "first_name": "Laura", "last_name": "Pérez", "email": "laura@tienda.co",
 "rol": "VENDEDOR", "password": "Temporal-2026"}
```

```json
{"id": 3, "username": "caja2", "first_name": "Laura", "last_name": "Pérez", "email": "laura@tienda.co",
 "rol": "VENDEDOR", "is_active": true, "debe_cambiar_clave": true, "last_login": null,
 "date_joined": "2026-12-24T08:34:45.508142-05:00"}
```

### `GET, PATCH usuarios/{id}/` · Administrador

Para desactivar: `{"is_active": false}`. Enviar `password` pone una contraseña temporal nueva. Reglas que el front debe mostrar como error:
- nadie cambia su propio rol ni se desactiva a sí mismo;
- la tienda nunca se queda sin un administrador activo;
- un vendedor con turno de caja abierto no se puede desactivar:

```json
{"detail": "Revisa los datos marcados.", "codigo": "invalid",
 "campos": {"is_active": ["Tiene un turno de caja abierto: ciérralo antes de desactivarlo."]}}
```

### `GET, PATCH tienda/configuracion/completa/` · Administrador

```json
{
  "actualizado_por": null, "margen_default": "20.00", "iva_porcentaje": "19.00", "unidad_redondeo": "100.00",
  "minutos_reserva": 30, "dias_devolucion": 30, "costo_envio_fijo": "0.00", "envio_gratis_desde": null,
  "whatsapp_tienda": "+573001234567", "descuento_max_vendedor": "10.00",
  "alerta_margen_bajo": "10.00", "alerta_margen_alto": "30.00", "alerta_stock_bajo": 10,
  "etiqueta_formato": "ROLLO", "etiqueta_ancho_mm": "50.0", "etiqueta_alto_mm": "25.0",
  "fecha_actualizacion": "2026-12-24T08:34:42.442859-05:00"
}
```

Límites: porcentajes de 0 a 100 (el margen por defecto hasta 99,99), la alerta de margen bajo no puede ser mayor que la alta, `etiqueta_formato` es `ROLLO` u `HOJA`.

## Finanzas (solo administradores)

### `GET, POST categorias-gasto/`

```json
{"count": 8, "next": null, "previous": null, "results": [
  {"id": 1, "nombre": "Arriendo", "es_nomina": false, "activa": true},
  {"id": 4, "nombre": "Nómina", "es_nomina": true, "activa": true}, … ]}
```

Crear: `{"nombre": "Transporte"}`. Una categoría con gastos no se borra; se desactiva con `{"activa": false}`.

### `GET, POST gastos/` · `GET, PATCH gastos/{id}/`

Filtros: `?desde=AAAA-MM-DD&hasta=`, `?categoria=`, `?medio_pago=`, `?anulado=false`, `?proveedor=`. `medio_pago` puede ser `EFECTIVO`, `TRANSFERENCIA`, `TARJETA`, `NEQUI`, `DAVIPLATA` u `OTRO`. Con comprobante (PDF, JPG o PNG de hasta 5 MB) se envía como `multipart/form-data`.

```json
{"fecha": "2026-12-24", "categoria": 4, "descripcion": "Quincena Laura", "valor": "675000", "medio_pago": "TRANSFERENCIA"}
```

```json
{"id": 1, "fecha": "2026-12-24", "categoria": 4, "categoria_nombre": "Nómina", "es_nomina": true,
 "descripcion": "Quincena Laura", "valor": "675000.00", "medio_pago": "TRANSFERENCIA",
 "proveedor": null, "proveedor_nombre": null, "comprobante": null, "registrado_por": "admin",
 "anulado": false, "motivo_anulacion": "", "fecha_anulacion": null, "anulado_por": null, …}
```

### `POST gastos/{id}/anular/`

```json
{"motivo": "Registrado dos veces"}
```

Responde con el gasto (`"anulado": true`). Un gasto anulado ya no se edita.

### Compras: recibir sin pagar y pagar después

`POST compras/{id}/recibir/` (ruta existente) ahora acepta `pagada` (por defecto `true`), `medio_pago` y `fecha_pago`. Con `{"pagada": false}` la compra queda por pagar; aparece en `GET compras/?por_pagar=true`.

`POST compras/{id}/pagar/`:

```json
{"medio_pago": "TRANSFERENCIA"}
```

```json
{"id": 1, "estado": "RECIBIDA", "total": "195000.00", "fecha_limite_pago": "2027-01-23",
 "fecha_pago": "2026-12-24", "medio_pago": "TRANSFERENCIA", "pagada_por": 1, "por_pagar": false, …}
```

`fecha_pago` es opcional (por defecto hoy) y no puede ser futura. Al crear o editar una compra se puede enviar `fecha_limite_pago`.

### `GET reportes/flujo-caja/?desde=&hasta=`

Máximo 366 días. Tarjeta y Wompi entran el día hábil siguiente (sin festivos de Colombia); los demás medios, el mismo día. Los retiros de efectivo de la caja no cuentan como salida.

```json
{
  "desde": "2026-12-23", "hasta": "2026-12-28",
  "totales": {"entradas": "0.00", "salidas": "3195000.00", "neto": "-3195000.00"},
  "entradas_por_metodo": {},
  "salidas_por_categoria": {"Arriendo": "3000000.00", "Compras a proveedores": "195000.00"},
  "cuentas_por_pagar": {"compras": 0, "total": "0.00", "vencidas": 0, "total_vencido": "0.00"},
  "dias": [
    {"fecha": "2026-12-23", "entradas": "0.00", "salidas": "0.00", "neto": "0.00", "saldo_acumulado": "0.00"},
    {"fecha": "2026-12-24", "entradas": "0.00", "salidas": "3195000.00", "neto": "-3195000.00", "saldo_acumulado": "-3195000.00"}, …
  ]
}
```

### `GET reportes/estado-resultados/?mes=AAAA-MM`

Sin IVA. Por defecto, el mes actual. `mes_anterior` trae los mismos campos para comparar.

```json
{
  "mes": "2026-12",
  "actual": {
    "desde": "2026-12-01", "hasta": "2026-12-31",
    "ventas_por_categoria": [ {"categoria": "Ropa", "ventas_brutas": "…", "devoluciones": "…", "costo_ventas": "…", "ventas_netas": "…", "utilidad_bruta": "…"} ],
    "ventas_brutas": "0.00", "devoluciones": "0.00", "ventas_netas": "0.00", "ingresos_envios": "0.00",
    "ingresos_totales": "0.00", "costo_ventas": "0.00", "utilidad_bruta": "0.00", "margen_bruto_porcentaje": "0.00",
    "gastos_por_categoria": [{"categoria": "Arriendo", "es_nomina": false, "total": "3000000.00"}],
    "total_gastos": "3000000.00", "utilidad_operacional": "-3000000.00", "margen_operacional_porcentaje": "0.00"
  },
  "mes_anterior": {"mes": "2026-11", "desde": "2026-11-01", "hasta": "2026-11-30", … }
}
```

## Inventario rápido

### `POST productos/{id}/variaciones/generar/` · Administrador

`stock_inicial` puede ser un número para todas las combinaciones o una lista `[{"color": 2, "talla": 3, "stock": 5}]`. Si no llega `porcentaje_ganancia`, usa el margen por defecto. Agrega `?simular=true` para la vista previa sin guardar.

```json
{"colores": [2, 3], "tallas": [3, 4], "costo": "70000", "porcentaje_ganancia": "45", "stock_inicial": 3}
```

Vista previa (`?simular=true`, 200):

```json
{"simulado": true,
 "crear": [{"color": 2, "color_nombre": "Negro", "talla": 3, "talla_nombre": "S", "stock": 3},
           {"color": 2, "color_nombre": "Negro", "talla": 4, "talla_nombre": "L", "stock": 3}, …],
 "omitidas": []}
```

Creación real (201; 200 si todas ya existían): `creadas` trae cada variación completa, con `sku`, `codigo_barras`, precios y desglose; `omitidas` trae las que ya existían, con su `sku`.

```json
{"simulado": false, "creadas": [{"id": 2, "sku": "BUHO-000002", "codigo_barras": "BUHO-000002", "stock": 3, "precio_final": "…", …}, …], "omitidas": []}
```

### `GET variaciones/por-codigo/{codigo}/` · Personal

Busca por código de barras o SKU, sin distinguir mayúsculas. La caja la usa al escanear y luego agrega la variación a la venta con la ruta que ya existe. Así responde a un vendedor, sin costos. Al administrador le llega con costos, márgenes y desglose, y con `producto`, `color` y `talla` como ids.

```json
{"id": 1, "producto": {"id": 1, "nombre": "Buzo flor"}, "sku": "BUHO-000001", "codigo_barras": "BUHO-000001",
 "color": {"id": 2, "nombre": "Negro", "codigo_hex": "#660E41"}, "talla": {"id": 2, "nombre": "M"},
 "precio_antes_descuento": "119000.00", "precio_final": "119000.00", "descuento": null, "stock": 11, "disponibles": 10}
```

Si no existe, **404**. El front puede ofrecer crear el producto con `codigo_leido`:

```json
{"detail": "No hay ningún producto con el código «ABC-999».", "codigo": "codigo_no_encontrado", "codigo_leido": "ABC-999"}
```

### `POST compras/{id}/escanear/` · Administrador

Solo en compras en borrador. Escanear la misma prenda otra vez suma la cantidad en la misma línea. Una línea nueva toma el costo de la última compra recibida.

```json
{"codigo": "BUHO-000001", "cantidad": 1}
```

```json
{"linea": {"id": 2, "variacion": 1, "sku": "BUHO-000001", "cantidad": 1, "costo_unitario": "65000.00", "subtotal": "65000.00"},
 "producto": "Buzo flor", "color": "Negro", "talla": "M", "unidades_totales": 1, "lineas": 1, "total": "65000.00"}
```

Un código desconocido responde el mismo 404 de `por-codigo` y no cambia la compra.

### `POST variaciones/etiquetas/` · Personal y `GET compras/{id}/etiquetas/` · Administrador

Las dos devuelven un PDF (`Content-Type: application/pdf`), no JSON. Máximo 1.000 etiquetas por PDF. La de compras exige que la compra esté recibida e imprime una etiqueta por unidad.

```json
[{"variacion": 1, "copias": 2}, {"variacion": 5, "copias": 1}]
```

En el front hay que pedirlas como archivo, con `responseType: 'blob'` en axios o `await res.blob()` con fetch, y abrir el resultado con `URL.createObjectURL(blob)`. Si la etiqueta configurada es demasiado pequeña, responden 400 en JSON.

## Campos nuevos en rutas que ya existían

| Dónde | Campos nuevos |
|---|---|
| Productos (`productos/`) | `aplica_iva` (escritura, solo administrador); `tiene_opciones` (lectura: `false` si todo es color y talla Única, para ocultar los selectores) |
| Variaciones (catálogo y personal) | `precio_antes_descuento` |
| Ventas y pedidos | `codigo`, `origen`, `costo_envio_confirmado`, `envio_por_confirmar`, `mensaje_envio` |
| Líneas de venta (`detalles`) | `total_bruto`, `descuento_manual`, `descuento_manual_sin_iva`, `descuento_manual_motivo`, `descuento_manual_por`, `precio_sin_iva_con_descuento`, `subtotal_sin_iva` |
| Pagos | `url_pago`, `referencia_pasarela`; métodos nuevos `NEQUI`, `DAVIPLATA`, `QR`, `LLAVE` |
| Compras | `fecha_limite_pago` (escritura); `fecha_pago`, `medio_pago`, `pagada_por`, `por_pagar` (lectura); filtro `?por_pagar=true` |
| Usuario (`auth/yo/`) | `debe_cambiar_clave` |
| Ventas en tienda (`POST ventas/`) | `origen` |
| Reportes existentes | `reportes/ventas/` agrupa por origen y lista los descuentos manuales; `reportes/caja/` muestra el total de cada método de pago |
