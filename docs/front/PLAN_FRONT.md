# Plan del front: Tienda Búho

Front en React para la API de Tienda Búho. Son tres aplicaciones dentro de un mismo proyecto:

| Aplicación | Ruta | Quién la usa | Dispositivo |
| --- | --- | --- | --- |
| Tienda en línea | `/` | Visitantes y clientes | Celular primero |
| Caja | `/caja` | Vendedores y administradores | Computador en el mostrador |
| Administración | `/admin` | Administradores | Computador |

Las pantallas se identifican con códigos (T1–T9 para la tienda, C1–C9 para la caja y A1–A22 para la administración). Están descritas en `docs/front/funcionalidades.md` y dibujadas en `docs/front/mockups/`.

## Cómo trabajar

- Lee este archivo completo antes de empezar. Luego haz **una fase a la vez**, en orden.
- Antes de crear archivos, di qué vas a hacer y qué librerías vas a instalar.
- **La API es la fuente de verdad.** Antes de programar una pantalla, revisa sus rutas en el esquema OpenAPI (`tiendabuho/esquema.yml`, o `/api/v1/docs/` con el servidor encendido). Si una ruta o un campo no coincide con este plan, avísame en lugar de inventarlo.
- Al terminar cada fase, ejecuta `npm run lint`, `npm run typecheck`, `npm test` y `npm run build`. Resume lo que hiciste y espera mi confirmación.
- No hagas commits ni push sin preguntarme.
- No cambies la API desde aquí. Si el front necesita algo que la API no tiene, anótalo en `frontend/PENDIENTES_API.md` y dímelo.

## Tecnología

- **Vite + React + TypeScript**, en la carpeta `frontend/` del mismo repositorio.
- **React Router** para las rutas de las tres aplicaciones.
- **TanStack Query** para leer y guardar datos de la API (caché, reintentos y estados de carga).
- **openapi-typescript** para generar los tipos desde `esquema.yml`, y **openapi-fetch** como cliente. Agrega el script `npm run api:tipos`, que regenera los tipos cuando cambia la API.
- **React Hook Form + Zod** para los formularios.
- **CSS Modules** y las variables de `src/estilos/tokens.css` (parte de `docs/front/buho.css`). Sin librerías de componentes pesadas.
- **lucide-react** para los íconos.
- **Vitest + Testing Library + MSW** para pruebas de componentes, y **Playwright** para recorridos completos.
- Usa las versiones estables actuales de cada librería.

## Reglas que el front debe respetar

- **El dinero lo calcula la API.** El front muestra los precios, descuentos, IVA y totales tal como llegan, y nunca envía un precio. Para eso existe `pedidos/cotizar/`. Lo único que calcula el front es el cambio a devolver en efectivo en la caja.
- **Los montos llegan como texto** (`"45900.00"`). Se muestran con `Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })`, desde una sola función `formatearPesos` en `src/utilidades/`. No se suman montos en el front.
- **El IVA no lo elige nadie en la tienda ni en la caja.** Solo la administración muestra la casilla «Lleva IVA» de cada producto.
- **Disponibles, no stock.** La tienda muestra `disponibles`. Una talla con 0 disponibles se ve tachada y no se puede elegir.
- **El carrito vive en el navegador** y no aparta unidades. Al abrirlo, se vuelve a cotizar para mostrar precios y disponibilidad actuales.
- **Sesión con JWT.** El token de acceso va en memoria. Ante un 401, el cliente renueva el token una sola vez y repite la petición; si falla, pide ingresar de nuevo sin perder el carrito. Por ahora el token de renovación puede ir en `localStorage`; antes de publicar revisaremos si conviene moverlo a una cookie `httpOnly`.
- **Errores.** La API responde con `detail`, `codigo` y `campos`. Muestra `detail` arriba del formulario y cada error de `campos` junto a su campo. Un 403 muestra «No tienes permiso para esto». Ningún error deja la pantalla en blanco.
- **Sin dobles envíos.** Los botones de pagar, cobrar y confirmar se desactivan mientras esperan respuesta.
- **Roles.** Al ingresar, lee `GET auth/yo/` y lleva al vendedor a `/caja`, al administrador a `/admin` y al cliente a `/`. Las rutas de caja y administración están protegidas por rol, aunque la API también valida.
- **Accesible:** botones y enlaces reales, `label` en cada campo, contraste suficiente y uso completo con teclado. Áreas táctiles de al menos 44 px.
- **Idioma:** todo el texto visible en español de Colombia.

## Estructura

```
frontend/
├── src/
│   ├── api/            # cliente, tipos generados, manejo de tokens y errores
│   ├── apps/
│   │   ├── tienda/     # pantallas T1–T9
│   │   ├── caja/       # pantallas C1–C9
│   │   └── admin/      # pantallas A1–A22
│   ├── componentes/    # botones, campos, etiquetas de estado, tablas, avisos
│   ├── estilos/        # tokens.css y estilos globales
│   ├── sesion/         # contexto de sesión, guardas por rol
│   └── utilidades/     # formatearPesos, fechas, etc.
├── tests/e2e/          # Playwright
└── .env.example        # VITE_API_URL=http://127.0.0.1:8000/api/v1
```

## Fase 0: Base del proyecto

- Crea el proyecto en `frontend/` con Vite, React y TypeScript, y configura ESLint, Prettier y los scripts `lint`, `typecheck`, `test`, `build` y `api:tipos`.
- La dirección de la API sale de `VITE_API_URL`. Crea `.env.example` y agrega `.env` al `.gitignore`.
- Revisa que Django permita peticiones desde `http://localhost:5173` (CORS). Si no lo permite, dime qué cambiar en la API, pero no lo cambies tú.
- Genera los tipos desde `esquema.yml` y crea el cliente de la API con renovación del token y manejo de errores.
- Crea `tokens.css` con las variables de `docs/front/buho.css`. Los colores de la marca son provisionales: deben cambiarse solo ahí.
- Crea los componentes base: botón, campo, selector, etiqueta de estado (con los colores de la tabla de estados de `docs/front/funcionalidades.md`), aviso de error, tabla y diálogo de confirmación.
- Crea las tres estructuras de página: la tienda con barra inferior en celular, la caja con barra superior y la administración con menú lateral.

**Lista cuando:** `npm run dev` abre las tres aplicaciones vacías con su estructura, y una prueba confirma que `formatearPesos("45900.00")` muestra `$ 45.900`.

## Fase 1: Sesión y cuentas (T8, T9)

- Ingresar, crear cuenta, recuperar y cambiar la contraseña, y Mi cuenta.
- Redirección por rol y guardas de ruta.

**Lista cuando:** un cliente, un vendedor y un administrador ingresan y cada uno llega a su aplicación; un vendedor que abre `/admin` ve «No tienes permiso».

## Fase 2: Tienda en línea (T1–T7)

- Inicio, catálogo con búsqueda, filtros (categoría, talla, color, precio, disponibilidad), orden y páginas, y ficha de producto. Si `tiene_opciones` es falso, oculta los selectores de talla y color.
- Carrito en el navegador, recotizado al abrirlo y al cambiar cantidades.
- Datos y envío, con el costo de envío de `tienda/configuracion/`.
- Pago: crea el pedido, muestra la cuenta regresiva de la reserva y lleva a la pasarela. Si la reserva vence, ofrece volver a intentarlo.
- Pedido confirmado y seguimiento, también sin cuenta (`pedidos/consultar/`).

**Lista cuando:** una compra completa funciona en el entorno de pruebas de la pasarela, el total coincide con el de la API y la tienda se usa sin desplazamiento lateral en una pantalla de 360 px.

## Fase 3: Caja (C1–C9)

- Abrir turno: si `GET caja/turnos/actual/` responde 404, pide el efectivo inicial.
- Venta: un campo siempre enfocado para buscar o escanear. El lector funciona como teclado y termina con Enter; al leer un código, busca con `variaciones/por-codigo/` y agrega la prenda. Origen de la venta y descuento manual con su motivo.
- Cobro con uno o varios métodos, saldo a favor y cálculo del cambio en efectivo.
- Recibo para imprimir con `window.print()` y una hoja de estilos para impresora térmica.
- Ventas del turno, devoluciones y cambios, entradas y retiros de efectivo, pedidos por despachar y cierre ciego.

**Lista cuando:** se completa una venta solo con teclado y lector, el cobro mixto suma bien, y el cierre no muestra el efectivo esperado hasta confirmar.

## Fase 4: Administración, catálogo e inventario (A1–A9, A20–A22)

- Inicio con indicadores, productos, producto con variaciones y fotos, precio (costo, porcentaje de ganancia y «Lleva IVA»), descuentos, categorías, colores y tallas.
- Inventario con existencias, movimientos y ajustes; proveedores; compras en borrador, recibidas y anuladas.
- Variaciones en bloque, recibir compra con lector y etiquetas en PDF.

**Lista cuando:** se crea un producto con 9 variaciones en bloque, se recibe una compra escaneando y se descargan sus etiquetas.

## Fase 5: Administración, ventas, finanzas y ajustes (A10–A19)

- Ventas y pedidos con filtros por canal y origen, pagos, devoluciones y turnos de caja.
- Gastos, flujo de caja, estado de resultados y reportes.
- Usuarios y configuración de la tienda.

**Lista cuando:** los totales del estado de resultados coinciden con los de la API para el mismo mes, y la nómina solo aparece para administradores.

## Fase 6: Calidad y preparación para publicar

- Pruebas de Playwright para tres recorridos: compra en línea, venta en caja con cierre de turno, y compra a proveedor con etiquetas.
- Revisión de accesibilidad con teclado y lector de pantalla en las pantallas principales.
- Páginas de error (404 y sin conexión) y mensajes cuando la API no responde.
- Build de producción con `VITE_API_URL` de producción y un README de `frontend/` con la instalación y los comandos.

**Lista cuando:** pasan las pruebas de la hoja «Checklist fase 2» del plan del proyecto.
