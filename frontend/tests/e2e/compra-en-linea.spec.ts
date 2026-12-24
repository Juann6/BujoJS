import { expect, test } from '@playwright/test'

import { aprobarPago } from './ayuda'

test('compra en línea sin cuenta: carrito, datos, pago y confirmación @celular', async ({
  page,
}) => {
  await page.goto('/catalogo')
  await page
    .getByRole('link', { name: /Camiseta búho/ })
    .first()
    .click()
  await expect(page.getByRole('heading', { name: 'Camiseta búho' })).toBeVisible()

  await page.getByRole('radio', { name: /Blanco/ }).check()
  await page.getByRole('radio', { name: 'L', exact: true }).check()
  await page.getByRole('button', { name: 'Agregar al carrito' }).click()
  await page.getByRole('link', { name: 'Ver el carrito' }).first().click()

  await expect(page.getByRole('heading', { name: 'Carrito' })).toBeVisible()
  await page.getByRole('button', { name: 'Continuar con la compra' }).click()

  await expect(page.getByRole('heading', { name: 'Tus datos' })).toBeVisible()
  await page.getByLabel('Nombre completo').fill('Laura Prueba')
  await page.getByLabel('Correo').fill('laura.prueba@example.com')
  await page.getByLabel('Celular').fill('3001234567')
  await page.getByText('Recoger en la tienda').click()
  await page.getByRole('button', { name: 'Confirmar pedido e ir a pagar' }).click()

  await expect(page.getByRole('heading', { name: 'Paga tu pedido' })).toBeVisible()
  await page.getByRole('button', { name: 'Pagar ahora' }).click()

  // La pasarela simulada devuelve al front con la referencia y el monto.
  await expect(page).toHaveURL(/\/pago-simulado\?/)
  const parametros = new URL(page.url()).searchParams
  const pedido = parametros.get('pedido') ?? ''
  await aprobarPago(page, parametros.get('referencia') ?? '', parametros.get('monto') ?? '')

  await page.goto(`/pedido/${pedido}`)
  await expect(page.getByRole('heading', { name: '¡Pago recibido!' })).toBeVisible({
    timeout: 20_000,
  })
  await expect(page.getByText(`Pedido N.º ${pedido}`)).toBeVisible()

  // Sin desplazamiento lateral, también en el celular.
  const anchoExtra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(anchoExtra).toBeLessThanOrEqual(0)
})
