# Recorridos con Playwright

- `compra-en-linea.spec.ts`: compra sin cuenta, pago con la pasarela simulada y confirmación (computador y celular).
- `caja.spec.ts`: abrir turno, venta con lector, cobro en efectivo y cierre que cuadra.
- `compra-proveedor.spec.ts`: compra escaneando, código desconocido, recibir y PDF de etiquetas.
- `accesibilidad.spec.ts`: axe (WCAG 2.1 AA) en las pantallas principales y «Saltar al contenido».
- `servidor_api.py`: API con una base temporal aparte; `limpiar.ts` la borra al terminar.

Cómo correrlos: ver «Recorridos con Playwright» en el README de `frontend/`.
