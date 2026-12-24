# Tienda Búho

Sistema de inventario y ventas para una tienda de ropa. Está hecho con Django y Django REST Framework, y vende por dos canales:

- **En línea (ONLINE):** el cliente arma un pedido y las unidades quedan apartadas mientras paga. Si no paga a tiempo, la reserva vence y las unidades se liberan.
- **Tienda física (TIENDA):** el vendedor cobra en el mostrador dentro de su turno de caja.

El panel de administración de Django sirve para la operación diaria. La API REST (`/api/v1/`) sirve para la tienda en línea y para otras aplicaciones.

## Requisitos

- Python 3.10 o superior
- PostgreSQL 14 o superior (probado con la 17)

## Instalación

Los comandos son para Windows (PowerShell). En Linux o macOS, activa el entorno con `source .venv/bin/activate`.

```powershell
# 1. Entorno virtual y dependencias (desde la raíz del repositorio)
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**2. Base de datos.** Crea un usuario y una base en PostgreSQL, por ejemplo con `psql -U postgres`:

```sql
CREATE USER tiendabuho WITH PASSWORD 'una-contrasena-segura';
CREATE DATABASE tiendabuho OWNER tiendabuho;
```

**3. Variables de entorno.** Copia `tiendabuho/.env.example` a `tiendabuho/.env`, en la misma carpeta que `manage.py`, y complétalo. El archivo `.env` no se sube al repositorio.

| Variable | Qué es |
|---|---|
| `SECRET_KEY` | Clave secreta de Django. Genera una nueva con el comando que indica `.env.example`. |
| `DEBUG` | `True` solo en desarrollo. |
| `ALLOWED_HOSTS` | Dominios permitidos, separados por comas. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Conexión a PostgreSQL. |
| `JWT_MINUTOS_ACCESO` | Duración del token de acceso de la API (por defecto 30 minutos). |
| `JWT_DIAS_RENOVACION` | Duración del token de renovación (por defecto 7 días). |
| `PASARELA_WEBHOOK_SECRET` | Clave compartida con la pasarela de pago. Si está vacía, el webhook queda desactivado. |
| `CORS_ALLOWED_ORIGINS` | Direcciones del frontend que pueden llamar a la API desde el navegador, separadas por comas. Por defecto `http://localhost:5173,http://127.0.0.1:5173` (Vite). |

```powershell
# 4. Tablas, grupos de permisos y datos iniciales
cd tiendabuho
python manage.py migrate          # también crea los grupos "Vendedores" y "Administradores"
python manage.py createsuperuser  # queda con rol ADMINISTRADOR
python crear_colores.py           # opcional: carga la paleta de colores básica

# 5. Servidor de desarrollo
python manage.py runserver
```

Después abre:

- Panel de administración: http://127.0.0.1:8000/admin/
- Documentación de la API: http://127.0.0.1:8000/api/v1/docs/

Los valores del negocio (margen sugerido, IVA predeterminado, redondeo, minutos de reserva, días para devolver, envío sugerido, WhatsApp de la tienda, descuento máximo del vendedor y alertas) se ajustan en el admin, en **Configuración de la tienda**, o con `GET/PATCH tienda/configuracion/completa/` (solo administradores). Los porcentajes van de 0 a 100, salvo el margen por defecto, que llega hasta 99,99 % porque con 100 % el precio sería infinito. Los minutos de reserva y los días para devolver deben ser mayores que 0, y la alerta de margen bajo no puede superar la de margen alto. Queda registrado quién hizo el último cambio y cuándo.

## Comandos principales

Todos se ejecutan desde la carpeta `tiendabuho/`.

| Comando | Para qué |
|---|---|
| `python manage.py test` | Ejecuta todas las pruebas. Usan una base temporal, así que no tocan tus datos. |
| `python manage.py marcar_reservas_vencidas` | Marca como VENCIDA los pedidos en línea cuya reserva ya venció. Prográmalo cada pocos minutos. |
| `python manage.py actualizar_precios` | Recalcula el precio guardado cuando un descuento empieza o termina. Prográmalo una vez al día, poco después de la medianoche. |
| `python manage.py spectacular --file esquema.yml --validate` | Exporta y valida el esquema OpenAPI. |
| `python manage.py check --deploy` | Revisa la configuración antes de publicar en producción. |

Para programar los comandos en Windows, usa el Programador de tareas. En Linux, usa cron.

## API

Todas las rutas empiezan con `/api/v1/`. La documentación interactiva, con cada ruta, filtro y respuesta, está en `/api/v1/docs/`.

### Autenticación (JWT)

1. `POST auth/registro/` crea una cuenta de cliente. Es abierto, con un límite de 10 registros por hora.
2. `POST auth/token/` recibe `username` y `password` y devuelve un token `access` y un token `refresh`.
3. En cada petición, envía el encabezado `Authorization: Bearer <access>`.
4. Cuando el token de acceso venza, pide uno nuevo con `POST auth/token/renovar/`, enviando el token `refresh`.
5. `GET auth/yo/` muestra los datos de tu cuenta y `PATCH auth/yo/` los cambia.
6. **Contraseña olvidada:** `POST auth/recuperar/` con `correo` responde siempre 200, exista o no la cuenta. Si existe, envía un correo con un enlace a `FRONTEND_URL/recuperar-clave?uid=...&token=...`, que vence en `CLAVE_ENLACE_HORAS` horas (2 por defecto). El front envía `uid`, `token` y `nueva` a `POST auth/recuperar/confirmar/`.
7. **Cambiar la contraseña con sesión:** `POST auth/cambiar-clave/` con `actual` y `nueva`. Las tres rutas de contraseña tienen un límite de 10 peticiones por hora. En desarrollo (`DEBUG=True`) el correo se imprime en la consola; en producción se configura con las variables `EMAIL_*` del `.env`.

### Roles

| Rol | Puede |
|---|---|
| Visitante | Ver el catálogo público, sin costos. |
| `CLIENTE` | Lo mismo que el visitante, más crear sus pedidos en línea y ver los suyos. Rol por defecto al registrarse. |
| `VENDEDOR` | Vender en tienda, manejar su turno de caja y registrar devoluciones. Ve todas las ventas de tienda y los pedidos en línea (para despacharlos), pero no los costos. |
| `ADMINISTRADOR` | Todo, incluidos los costos, las compras, los proveedores y los reportes. |

El rol se cambia en `usuarios/` o en el admin. Al guardarlo, el usuario queda en el grupo de permisos que le corresponde, y los vendedores y administradores tienen acceso al panel de Django.

### Usuarios (solo administradores)

- `GET/POST/PATCH usuarios/`, con filtros `?rol=` e `?is_active=` y búsqueda por usuario, nombre o correo. No hay `DELETE`: un usuario se desactiva con `is_active: false`, y desde ese momento no puede iniciar sesión ni usar sus tokens.
- **Crear:** usuario, nombre, correo, rol y una contraseña temporal. El usuario creado así, o al que un administrador le cambia la contraseña en el panel, queda con `debe_cambiar_clave: true`. Hasta que la cambie, la API solo le deja ver `GET auth/yo/` y usar `POST auth/cambiar-clave/` (lo demás responde 403 con `codigo: "debe_cambiar_clave"`), y el panel lo lleva a cambiarla.
- **Editar:** nombre, correo, rol e `is_active`. El usuario y la contraseña no se cambian desde aquí.
- **Reglas:** nadie cambia su propio rol ni se desactiva a sí mismo; la tienda nunca se queda sin un administrador activo (los superusuarios cuentan); y un vendedor con un turno de caja abierto no se desactiva hasta cerrarlo.

### Rutas principales

| Área | Rutas |
|---|---|
| Catálogo | `categorias/`, `colores/`, `tallas/`, `productos/`, `variaciones/`, `imagenes/`, `descuentos/` |
| Inventario rápido | `productos/{id}/variaciones/generar/`, `variaciones/por-codigo/{codigo}/`, `variaciones/etiquetas/`, `compras/{id}/escanear/`, `compras/{id}/etiquetas/` |
| Tienda en línea (sin sesión) | `tienda/configuracion/`, `pedidos/cotizar/`, `pedidos/` (crear), `pedidos/consultar/`, `pedidos/{id}/pagar/` |
| Ventas | `pedidos/` (en línea), `ventas/` (tienda), `pagos/`, `saldos-a-favor/` |
| Operación | `inventario/movimientos/`, `proveedores/`, `compras/`, `devoluciones/`, `caja/turnos/` |
| Administración (solo administradores) | `usuarios/`, `tienda/configuracion/completa/`, `gastos/`, `categorias-gasto/` |
| Reportes (solo administradores) | `reportes/ventas/`, `reportes/mas-vendidos/`, `reportes/ganancia/`, `reportes/inventario/`, `reportes/caja/`, `reportes/flujo-caja/`, `reportes/estado-resultados/` |

Los montos de dinero se devuelven como texto con dos decimales (por ejemplo `"45900.00"`) para no perder precisión.

### Errores

Todos los errores tienen la misma forma:

```json
{
  "detail": "Revisa los datos marcados.",
  "codigo": "invalid",
  "campos": { "email_cliente": ["Este campo es requerido."] }
}
```

- `detail` siempre está y es un texto listo para mostrar.
- `codigo` siempre está y sirve para decidir qué hacer. Los más comunes son `invalid` (400), `not_authenticated` y `token_not_valid` (401), `no_active_account` (401, usuario o contraseña incorrectos), `permission_denied` (403), `not_found` (404) y `throttled` (429, con `espera_segundos`).
- `campos` solo aparece cuando el error es de campos concretos, para mostrarlo junto a cada campo del formulario. En las listas, como los productos de un pedido, la clave es la posición: `campos.productos["0"].cantidad`.

## Conectar un frontend (React)

La lista de rutas nuevas para el front, con permisos y ejemplos de respuesta, está en [docs/RUTAS_FRONT.md](docs/RUTAS_FRONT.md).

1. Arranca la API con `python manage.py runserver` (queda en `http://127.0.0.1:8000`).
2. Crea el frontend, por ejemplo con Vite: `npm create vite@latest tienda-front -- --template react-ts`. Vite usa el puerto 5173, que la API ya permite por CORS. Si usas otro puerto, agrégalo a `CORS_ALLOWED_ORIGINS` en el `.env`.
3. Llama a la API con su dirección completa (`http://127.0.0.1:8000/api/v1/...`) y envía el token en el encabezado `Authorization: Bearer <access>`. No se usan cookies.
4. Cuando una petición responda 401 con `codigo: "token_not_valid"`, pide un token nuevo con `auth/token/renovar/` y repite la petición. Si la renovación también falla, manda al usuario a iniciar sesión.
5. Para tener los tipos de TypeScript de toda la API, genéralos desde el esquema: `npx openapi-typescript http://127.0.0.1:8000/api/v1/esquema/ -o src/api/esquema.d.ts`.

### Tienda en línea

- `GET tienda/configuracion/`: envío sugerido, envío gratis desde, minutos de reserva, días para devolver, WhatsApp de la tienda y el mensaje del envío por zona. Nunca trae IVA ni costos.
- `POST pedidos/cotizar/`: recibe `productos` (`variacion`, `cantidad`) y `tipo_envio`. Devuelve el precio vigente y las unidades disponibles de cada línea, el subtotal, el envío (sugerido y `envio_por_confirmar` si es a domicilio) y el total. No aparta unidades ni crea nada. Límite: 120 por hora.
- Cada pedido tiene un **código público** (`codigo`, por ejemplo `BUHO-7F3K9Q2M`) que va en la respuesta al crearlo.
- `POST pedidos/consultar/` con `referencia` (el código) y `correo`: devuelve el pedido. Si no coinciden, responde 404 con el mismo mensaje en ambos casos. Límite: 10 por hora.
- `POST pedidos/{id}/pagar/`: devuelve `url_pago`, el enlace de la pasarela a donde se lleva al cliente. El dueño con sesión no envía nada; un invitado envía `referencia` (el código) y `correo`. Solo para pedidos pendientes de pago, con la reserva vigente y el envío confirmado. Usa el pago pendiente del pedido; si la pasarela lo rechazó, crea uno nuevo.

### Pasarela de pago (Wompi)

`PASARELA` en el `.env` elige la pasarela:
- `simulada` (por defecto): el enlace de pago lleva al front (`FRONTEND_URL/pago-simulado?referencia=...`), y el pago se aprueba o rechaza llamando al webhook con la clave. Sirve para desarrollar el front sin cuenta en Wompi.
- `wompi`: usa el Web Checkout de Wompi con la firma de integridad. Pon en el `.env` las llaves de tu cuenta (`PASARELA_WOMPI_LLAVE_PUBLICA`, `PASARELA_WOMPI_SECRETO_INTEGRIDAD`, `PASARELA_WOMPI_SECRETO_EVENTOS`). Con `PASARELA_MODO_PRUEBAS=True` solo se aceptan llaves y eventos de pruebas. Al terminar el pago, Wompi devuelve al cliente a `FRONTEND_URL/pedido/{codigo}`.

### Webhook de pagos

La pasarela confirma o rechaza los pagos con `POST pagos/webhook/`. Cada petición debe traer la clave `PASARELA_WEBHOOK_SECRET`, en el encabezado `X-Webhook-Secret` o en la URL (`?clave=...`). En el panel de Wompi, registra como URL de eventos `https://TU-DOMINIO/api/v1/pagos/webhook/?clave=TU-CLAVE`. Los eventos de Wompi además deben traer una firma válida, y el monto debe coincidir con el del pago. Si la pasarela envía dos veces el mismo pago, la segunda vez no se aplica.

## Reglas del negocio

- **Productos inactivos:** nunca se venden. Un pedido web, una venta en caja, agregar un producto, un cambio o el panel responden con error si el producto está inactivo, también para el administrador. Si un producto se desactiva cuando ya está en una venta abierta, no se le pueden sumar unidades, pero sí bajar la cantidad o quitarlo. La cotización también los rechaza.
- **Stock:** las unidades disponibles son el stock menos las apartadas por pedidos en línea vigentes. Cada cambio de stock queda registrado como un movimiento de inventario.
- **Pagos:** registrar el mismo pago dos veces no lo cobra dos veces. Al confirmar una venta, sus precios y costos quedan fijos.
- **Costos:** el costo promedio ponderado se recalcula al recibir una compra. Es distinto del precio de compra que se escribe a mano.
- **Precio de venta:** se calcula con el costo y el % de ganancia de cada variación: precio sin IVA = (precio de compra + costos fijos) / (1 − % de ganancia). Con costo $70.000 y 30 %, el precio sin IVA es $100.000. Si una variación nueva no trae %, toma el margen por defecto de la configuración. Solo un administrador cambia el costo, los costos fijos y el %, y cada cambio queda en el historial de precios con el usuario y la fecha.
- **IVA:** cada producto tiene la casilla **Aplica IVA**, marcada por defecto, y sus variaciones la heredan. Cada variación tiene su tarifa (por defecto la de la configuración, 19 %), que el administrador puede cambiar para una referencia con otra tarifa. Marcada, se suma el IVA: $100.000 → $119.000. Sin marcar, el cliente paga $100.000 y la venta no lleva IVA. Solo el administrador decide el IVA: si un pedido, una venta en caja o un pago trae un campo de IVA (`aplica_iva`, `iva`, `iva_porcentaje`, `iva_monto`, `total_iva`, `modo_iva`, `impuesto`, `impuestos`), la API responde 400. Cambiar la casilla recalcula el precio de las variaciones, pero no altera las ventas pasadas.
- **Precio final:** (precio sin IVA − descuento vigente) + IVA si aplica, redondeado según la configuración. La tienda pública muestra `precio_final`, `precio_antes_descuento` (para el precio tachado) y el descuento; nunca costos, porcentajes ni márgenes.
- **Margen:** (precio sin IVA − costo por unidad vendida) / precio sin IVA. El costo por unidad vendida es el costo promedio más los costos fijos, el mismo que queda guardado en cada venta.
- **Productos sin opciones:** para velas, aretes y similares se usan el color y la talla **Única**. Si todas las variaciones de un producto son Única/Única, el producto trae `tiene_opciones: false` y el front oculta los selectores.
- **Variaciones en bloque:** `POST productos/{id}/variaciones/generar/` (solo administradores) recibe `colores` y `tallas` (listas de ids), `costo` (precio de compra sin IVA), `porcentaje_ganancia` opcional (por defecto, el margen de la configuración) y `stock_inicial`: un número para todas las combinaciones o una lista `[{color, talla, stock}]`. Crea todas las combinaciones que no existan y omite las que ya existen; si una falla, no se crea ninguna. El IVA lo decide el producto. Con `?simular=true` devuelve la vista previa sin guardar. El stock inicial queda como movimiento de entrada "Inventario inicial".
- **Códigos de barras:** si una variación no tiene `codigo_barras`, recibe su SKU, que se imprime en Code 128. El código del proveedor se respeta si se escribe. Un código no puede repetirse ni ser el SKU de otra variación (y al revés), para que el lector nunca encuentre dos productos. `GET variaciones/por-codigo/{codigo}/` (personal) busca por código o SKU sin distinguir mayúsculas; si no existe responde 404 con `codigo: "codigo_no_encontrado"` y `codigo_leido`. La caja usa esta ruta al escanear y luego agrega la variación a la venta.
- **Etiquetas:** `POST variaciones/etiquetas/` (personal) recibe `[{variacion, copias}]` y devuelve un PDF con el nombre del producto, el color y la talla (si no son "Única"), el precio final vigente y el código de barras; máximo 1.000 etiquetas por PDF. `GET compras/{id}/etiquetas/` imprime una etiqueta por cada unidad de una compra recibida. El formato (rollo térmico, una por página, o carta en cuadrícula) y el tamaño (50 × 25 mm por defecto) se cambian en la configuración.
- **Recibir con lector:** `POST compras/{id}/escanear/` (solo administradores, compras en borrador) recibe `codigo` y `cantidad` (1 por defecto). Si el producto ya está en la compra suma la cantidad; si no, agrega la línea con el costo de su última compra recibida (o su precio de compra si nunca se compró). Responde con la línea, las unidades totales y el total. Un código desconocido responde 404 y no cambia la compra. Se pueden comprar productos inactivos.
- **Compras:** pasan por borrador, recibida o anulada. Al recibir una compra, el stock sube. Por defecto queda pagada el día en que se recibe (`POST compras/{id}/recibir/` con `medio_pago` y, si se quiere, `fecha_pago`). Con `"pagada": false` queda como cuenta por pagar (`GET compras/?por_pagar=true`) y se paga después con `POST compras/{id}/pagar/` (`medio_pago` obligatorio, `fecha_pago` opcional y nunca futura). `fecha_limite_pago` es opcional y sirve para ver las compras vencidas.
- **Gastos:** `gastos/` registra arriendo, servicios, nómina y demás con fecha, categoría, valor, medio de pago, proveedor opcional y comprobante (PDF, JPG o PNG de máximo 5 MB, enviado como `multipart/form-data`). No se borran: se anulan con `POST gastos/{id}/anular/` y un `motivo`. Las categorías (`categorias-gasto/`) traen 8 iniciales; una con gastos no se borra, se desactiva. La categoría Nómina está marcada con `es_nomina`. Gastos y reportes financieros solo los ve un administrador.
- **Flujo de caja:** `reportes/flujo-caja/?desde=&hasta=` (máximo 366 días) muestra el dinero que entra y sale por día, con el saldo acumulado. Entradas: pagos confirmados en la fecha en que se acredita el dinero; tarjeta y Wompi el día hábil siguiente (sin sábados, domingos ni festivos de Colombia), los demás el mismo día. El saldo a favor y el crédito por cambio no son dinero nuevo. Salidas: gastos vigentes, compras pagadas (en su fecha de pago) y reembolsos en dinero. Los retiros de efectivo de la caja no cuentan como salida: un gasto pagado con la caja se registra como gasto con medio "efectivo". También muestra las cuentas por pagar y cuántas están vencidas.
- **Estado de resultados:** `reportes/estado-resultados/?mes=AAAA-MM` (por defecto, el mes actual), sin IVA y con el mes anterior para comparar: ventas por categoría menos devoluciones, ingresos por envíos, costo de ventas (lo que vuelve al stock recupera su costo; lo dañado queda como pérdida), utilidad bruta, gastos por categoría y utilidad operacional. Una venta cuenta en el mes en que se pagó y una devolución en el mes en que se confirmó.
- **Devoluciones y cambios:** solo dentro del plazo configurado, y nunca modifican la venta original. El reembolso puede ser en dinero o en saldo a favor, y el saldo a favor sirve para pagar. Un cambio puede cobrar la diferencia, pero no la reembolsa. El envío no se devuelve.
- **Caja:** cada vendedor necesita un turno abierto para cobrar en tienda. Los retiros y los ingresos de efectivo llevan un motivo. El cierre es ciego: el vendedor cuenta el efectivo sin ver el valor esperado, y si hay diferencia debe escribir una nota.
- **Métodos de pago:** efectivo, tarjeta, Nequi, Daviplata, QR y llave (Bre-B) son de la tienda; transferencia bancaria, pasarela y saldo a favor también se usan en línea. El resumen del turno y `reportes/caja/` muestran el total de cada método, pero solo el efectivo cuenta para el cierre.
- **Origen de la venta:** `origen` dice por dónde llegó la venta: `TIENDA_FISICA`, `WEB`, `INSTAGRAM`, `WHATSAPP`, `FERIA` u `OTRO`. Los pedidos en línea son siempre `WEB` (también los de clientes que llegan por Instagram o WhatsApp y compran en la página). En la caja el vendedor elige otro origen al crear la venta o con `PATCH ventas/{id}/` mientras esté abierta. Se puede filtrar `GET ventas/?origen=` y `reportes/ventas/` agrupa por origen.
- **Descuento manual en caja:** `PATCH ventas/{id}/productos/{detalle_id}/` con `descuento_manual` (monto para toda la línea, con IVA) y `motivo` (obligatorio), solo en ventas de tienda abiertas. Se suma al descuento automático. Un vendedor puede descontar hasta el % de la configuración (10 % por defecto) de lo que paga el cliente por la línea; si lo supera, la API responde 403. El administrador no tiene límite, pero la línea nunca queda por debajo de $0. El descuento se reparte entre el precio sin IVA y el IVA, y el administrador ve siempre el valor real de la prenda sin IVA (`precio_sin_iva_con_descuento`, `subtotal_sin_iva`). `reportes/ventas/` lista cada descuento con quién lo dio y por qué; los reportes de ganancia y más vendidos ya lo restan, y una devolución reembolsa lo que realmente se pagó.
- **Envío por zona:** el costo del envío depende de la zona. Un pedido en línea con envío a domicilio queda con `envio_por_confirmar: true` y un `mensaje_envio` que le pide al cliente escribir al WhatsApp de la tienda (se configura en el admin). Mientras tanto muestra el costo sugerido de la configuración, pero no se puede pagar. El personal confirma el costo con `POST ventas/{id}/envio/`; eso renueva la reserva y el pago pendiente pasa a cubrir productos + envío. En la tienda el vendedor también puede escribir el costo de envío de la zona.

## Estructura

```
requirements.txt
tiendabuho/
├── manage.py
├── crear_colores.py         # carga la paleta de colores básica
├── .env.example
├── tiendabuho/              # settings y URLs del proyecto
├── usuarios/                # usuario con rol, registro y datos de la cuenta
└── productos/
    ├── models/              # un archivo por modelo
    ├── admin/               # un archivo por modelo del admin
    ├── serializers/         # serializadores de la API
    ├── api/                 # vistas, permisos, filtros, paginación y URLs
    ├── pasarelas/           # Wompi y la pasarela simulada
    ├── finanzas.py          # días hábiles y fecha de acreditación del dinero
    ├── etiquetas.py         # PDF de etiquetas con código de barras
    ├── management/commands/ # comandos programables
    ├── migrations/
    └── tests/
```
