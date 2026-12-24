import { readFile } from 'node:fs/promises'

import { expect, test } from '@playwright/test'

import { CODIGO_BLANCO_L, CODIGO_NEGRO_M, ingresar } from './ayuda'

test('compra a proveedor escaneando y descarga de sus etiquetas', async ({ page }) => {
  await ingresar(page, 'admin_e2e', '/admin/compras')

  await page.getByRole('button', { name: 'Nueva compra' }).click()
  await page.getByLabel('Proveedor').selectOption({ label: 'Textiles E2E' })
  await page.getByLabel('N.º de factura').fill('FAC-E2E-1')
  await page.getByRole('button', { name: 'Crear y escanear' }).click()

  await expect(page).toHaveURL(/\/admin\/compras\/\d+\/recibir$/)
  const lector = page.getByLabel(/^Escanea cada prenda/)
  await expect(lector).toBeFocused()
  await page.keyboard.type(`${CODIGO_NEGRO_M}\n${CODIGO_NEGRO_M}\n${CODIGO_BLANCO_L}\n`)
  await expect(page.getByText(/Ahora van 1 en esta compra/)).toBeVisible()
  const resumen = page.getByRole('complementary', { name: 'Resumen de la compra' })
  await expect(resumen).toContainText('3')

  // Un código que no existe ofrece crear el producto.
  await lector.fill('NO-EXISTE-1')
  await lector.press('Enter')
  await expect(page.getByRole('alert')).toContainText('Código no encontrado: NO-EXISTE-1')
  await page.getByRole('button', { name: 'Ignorar' }).click()

  await page.getByRole('button', { name: 'Recibir 3 unidades' }).click()
  const descarga = page.waitForEvent('download')
  await page.getByRole('dialog').getByRole('button', { name: 'Recibir compra' }).click()
  const archivo = await descarga
  expect(archivo.suggestedFilename()).toMatch(/^etiquetas-compra-\d+\.pdf$/)
  const contenido = await readFile(await archivo.path())
  expect(contenido.subarray(0, 5).toString()).toBe('%PDF-')
  await expect(page.getByText(/Compra recibida: 3 unidades/)).toBeVisible()
})
