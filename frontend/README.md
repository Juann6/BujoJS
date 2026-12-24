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
| `npm run build`     | Revisa los tipos y genera `dist/`                                 |
| `npm run lint`      | ESLint, con reglas de accesibilidad                               |
| `npm run typecheck` | TypeScript sin generar archivos                                   |
| `npm test`          | Pruebas con Vitest y MSW                                          |
| `npm run test:e2e`  | Recorridos con Playwright (fase 6)                                |
| `npm run format`    | Formatea con Prettier                                             |
| `npm run api:tipos` | Regenera `src/api/esquema.d.ts` desde `../tiendabuho/esquema.yml` |

Para actualizar los tipos cuando cambie la API, genera primero el esquema desde
`tiendabuho/`:

```bash
python manage.py spectacular --file esquema.yml --validate
```

y luego `npm run api:tipos`. `src/api/esquema.d.ts` se guarda en git para que el
front compile sin el servidor encendido.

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
