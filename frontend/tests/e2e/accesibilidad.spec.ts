import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

import { ingresar } from './ayuda'

/**
 * Revisión automática (axe, reglas WCAG 2.1 A y AA) de las pantallas principales y del teclado:
 * el primer Tab lleva a «Saltar al contenido» y Enter mueve el foco al contenido.
 * Se corre primero (orden alfabético): no deja turnos abiertos ni datos nuevos.
 */
async function revisar(page: Page, nombre: string) {
  await page.waitForLoadState('networkidle')
  const resultado = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  const graves = resultado.violations.filter((v) =>
    ['serious', 'critical'].includes(v.impact ?? ''),
  )
  const resumen = graves.map(
    (v) =>
      `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`,
  )
  expect(resumen, `Problemas de accesibilidad en ${nombre}`).toEqual([])
}

async function saltarAlContenido(page: Page) {
  await page.keyboard.press('Tab')
  const saltar = page.getByRole('link', { name: 'Saltar al contenido' })
  await expect(saltar).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('#contenido')).toBeFocused()
}

test('tienda: inicio, catálogo, producto, carrito e ingresar @celular', async ({ page }) => {
  await page.goto('/')
  await saltarAlContenido(page)
  await revisar(page, 'inicio')
  await page.goto('/catalogo')
  await revisar(page, 'catálogo')
  await page
    .getByRole('link', { name: /Camiseta búho/ })
    .first()
    .click()
  await expect(page.getByRole('heading', { name: 'Camiseta búho' })).toBeVisible()
  await revisar(page, 'producto')
  await page.goto('/carrito')
  await revisar(page, 'carrito')
  await page.goto('/ingresar')
  await revisar(page, 'ingresar')
  await page.goto('/no-existe')
  await expect(page.getByRole('heading', { name: 'No encontramos esta página' })).toBeVisible()
  await revisar(page, 'página no encontrada')
})

test('caja: abrir turno', async ({ page }) => {
  await ingresar(page, 'vendedor_e2e', '/caja')
  await expect(page.getByLabel('Efectivo en la caja al empezar')).toBeFocused()
  await revisar(page, 'abrir turno')
})

test('administración: inicio, productos, compras y estado de resultados', async ({ page }) => {
  await ingresar(page, 'admin_e2e', '/admin')
  await saltarAlContenido(page)
  for (const [ruta, titulo] of [
    ['/admin', 'inicio'],
    ['/admin/productos', 'productos'],
    ['/admin/compras', 'compras'],
    ['/admin/inventario', 'inventario'],
    ['/admin/estado-resultados', 'estado de resultados'],
    ['/admin/configuracion', 'configuración'],
  ] as const) {
    await page.goto(ruta)
    await revisar(page, titulo)
  }
})
