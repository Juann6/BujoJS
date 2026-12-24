import { expect, test } from '@playwright/test'

import { CODIGO_NEGRO_M, ingresar } from './ayuda'

test('venta en caja con lector y cierre de turno', async ({ page }) => {
  await ingresar(page, 'vendedor_e2e', '/caja')

  // Sin turno abierto, la caja pide el efectivo inicial.
  await expect(page).toHaveURL(/\/caja\/abrir-turno$/)
  await page.getByLabel('Efectivo en la caja al empezar').fill('100.000')
  await page.getByRole('button', { name: 'Abrir turno' }).click()

  const buscador = page.getByLabel('Escanea o busca un producto')
  await expect(buscador).toBeFocused()
  // Dos lecturas seguidas del lector: el mismo código dos veces.
  await page.keyboard.type(`${CODIGO_NEGRO_M}\n${CODIGO_NEGRO_M}\n`)
  const lineas = page.getByRole('list', { name: 'Productos de la venta' })
  await expect(lineas.getByRole('group', { name: /Cantidad de Camiseta búho/ })).toContainText('2')

  // F9 cobra; Enter con el campo vacío cobra el valor exacto en efectivo.
  await page.keyboard.press('F9')
  await expect(page).toHaveURL(/\/caja\/cobro\/\d+$/)
  await expect(page.getByLabel('Efectivo recibido')).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: /^Venta N\.º \d+ cobrada$/ })).toBeVisible()

  // Cierre: 100.000 de base + 2 camisetas de 47.600 = 195.200 en efectivo.
  await page.goto('/caja/cierre')
  await page.getByLabel('Monedas (valor total)').fill('195.200')
  await page.getByRole('button', { name: /^Cerrar turno con/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar turno' }).click()
  await expect(page.getByRole('heading', { name: 'Turno cerrado' })).toBeVisible()
  await expect(page.getByText('La caja cuadra.')).toBeVisible()
})
