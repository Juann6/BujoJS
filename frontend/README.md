# Tienda Búho — front

Front en React de Tienda Búho: tienda en línea (`/`), caja (`/caja`) y
administración (`/admin`) en una sola aplicación.

El plan está en [`../docs/front/PLAN_FRONT.md`](../docs/front/PLAN_FRONT.md) y las
rutas de la API en [`../docs/RUTAS_FRONT.md`](../docs/RUTAS_FRONT.md).

## Requisitos

- Node 22 o más reciente.
- La API corriendo en `http://127.0.0.1:8000` (ver el README del repositorio).

## Primeros pasos

```bash
npm install
cp .env.example .env   # opcional: cambia VITE_API_URL si la API está en otra dirección
npm run dev            # http://localhost:5173
```

## Comandos

| Comando             | Qué hace                                                          |
| ------------------- | ----------------------------------------------------------------- |
| `npm run dev`       | Servidor de desarrollo en el puerto 5173                          |
| `npm run build`     | Revisa los tipos y genera `dist/` (exige `VITE_API_URL`)          |
| `npm run lint`      | ESLint, con reglas de accesibilidad                               |
| `npm run typecheck` | TypeScript sin generar archivos                                   |
| `npm test`          | Pruebas con Vitest y MSW                                          |
| `npm run test:e2e`  | Recorridos y accesibilidad con Playwright, contra una base aparte |
| `npm run format`    | Formatea con Prettier                                             |
| `npm run api:tipos` | Regenera `src/api/esquema.d.ts` desde `../tiendabuho/esquema.yml` |

Para actualizar los tipos cuando cambie la API, genera primero el esquema desde
`tiendabuho/`:

```bash
python manage.py spectacular --file esquema.yml --validate
```

y luego `npm run api:tipos`. `src/api/esquema.d.ts` se guarda en git para que el
front compile sin el servidor encendido.

## Recorridos con Playwright

Prueban la aplicación completa contra la API de verdad: compra en línea (también en
celular), venta en caja con cierre de turno, compra a proveedor con etiquetas y una
revisión de accesibilidad (axe, WCAG 2.1 AA) de las pantallas principales.

No tocan tu base de datos: `tests/e2e/servidor_api.py` crea una base temporal
`e2e_<DB_NAME>` en el mismo PostgreSQL, carga usuarios y productos de prueba, levanta
la API en el puerto 8001 y el front en el 5174, y al terminar borra la base. La
contraseña de los usuarios de prueba y la clave del webhook se generan en cada corrida.

Requisitos: el usuario de PostgreSQL del `.env` de la API necesita permiso `CREATEDB`,
y PostgreSQL 13 o más reciente.

```powershell
npx playwright install chromium   # solo la primera vez
..\.venv\Scripts\activate          # el entorno de la API (desde frontend/)
npm run test:e2e
```

Sin activar el entorno, indica el Python de la API con
`$env:E2E_PYTHON = "..\.venv\Scripts\python"`. Si una corrida se corta a la mitad y
queda la base temporal: `python tests/e2e/servidor_api.py --borrar`.

## Publicar (build de producción)

El build necesita la dirección pública de la API, con `https`:

```powershell
$env:VITE_API_URL = "https://api.tutienda.com/api/v1"
npm run build
```

(o escríbela en `.env.production`, que no se sube a git). Sin ella, o con `http`
fuera de `localhost`, el build se detiene con un mensaje. Para probar el build en tu
computador: `$env:VITE_API_URL = "http://127.0.0.1:8000/api/v1"`, luego `npm run build` y
`npm run preview`.

Al publicar `dist/`:

- El servidor web debe responder `index.html` para cualquier ruta que no sea un
  archivo (por ejemplo `/caja/cierre` o `/admin/productos/3`), porque las rutas las
  maneja React.
- En el `.env` de la API de producción, agrega el dominio del front a
  `CORS_ALLOWED_ORIGINS` y ponlo en `FRONTEND_URL` (de ahí salen los enlaces de los
  correos y la vuelta desde la pasarela de pago).
- Los archivos de `dist/assets/` llevan un código en el nombre: se pueden guardar en
  caché mucho tiempo; `index.html` no.

## Errores y conexión

- Sin internet aparece una franja «Sin conexión a internet»; al volver, las
  pantallas se actualizan solas.
- Si la API no responde (502, 503 o 504), los avisos lo dicen así en lugar de un
  error genérico.
- Si una parte de la aplicación no se puede descargar (por ejemplo, después de
  publicar una versión nueva), la página ofrece recargar.
- Las direcciones que no existen muestran «No encontramos esta página».

## Estructura

- `src/api/`: cliente tipado (`openapi-fetch`), tokens, errores, y `archivos.ts` para PDFs y fotos.
- `src/tienda/`: carrito en el navegador, pedidos guardados, filtros y consultas de la tienda.
- `src/caja/`: turno, venta actual del vendedor y consultas de la caja. Las pantallas de la caja
  (`src/apps/caja/`) se descargan aparte (`perezosas.ts`), así la tienda en el celular no las carga.
- `src/admin/`: consultas y tipos de la administración (productos, variaciones, compras, reportes;
  `finanzas.ts`: ventas, gastos, flujo de caja, estado de resultados, usuarios y configuración).
  Sus pantallas (`src/apps/admin/`) también se descargan aparte.
- `src/sesion/`: sesión (ingresar, salir, sesión vencida), guardas por rol y contraseña temporal.
- `src/componentes/`: botones, campos, tablas, estados, diálogos.
- `src/apps/`: la estructura y las pantallas de tienda, caja y administración.
- `src/estilos/`: variables de diseño (`tokens.css`) y estilos globales.
- `src/utilidades/`: formato de pesos y fechas.

Lo que el front necesita de la API y todavía no existe se anota en
[`PENDIENTES_API.md`](PENDIENTES_API.md).
