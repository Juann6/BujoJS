import { expect, type Page } from '@playwright/test'

import { API } from '../../playwright.config'

/** Códigos de barras de la API de prueba (servidor_api.py): 77000000 + color (1 negro, 2 blanco) + talla (1 S, 2 M, 3 L). */
export const CODIGO_NEGRO_M = '7700000012'
export const CODIGO_BLANCO_L = '7700000023'

export function clave(): string {
  const valor = process.env.E2E_CLAVE
  if (!valor) throw new Error('Falta E2E_CLAVE: corre las pruebas con npm run test:e2e.')
  return valor
}

/** Ingresa con un usuario de prueba y vuelve a `destino`. */
export async function ingresar(page: Page, usuario: string, destino: string) {
  await page.goto(`/ingresar?${new URLSearchParams({ volver: destino })}`)
  await page.getByLabel('Usuario').fill(usuario)
  await page.getByLabel('Contraseña').fill(clave())
  await page.getByRole('button', { name: 'Ingresar' }).click()
  // Llega a `destino` o a donde esa pantalla lo mande (por ejemplo, abrir el turno de caja).
  await expect(page).not.toHaveURL(/\/ingresar/)
  expect(new URL(page.url()).pathname.startsWith(destino.split('?')[0] ?? destino)).toBeTruthy()
}

/** Aprueba un pago de la pasarela simulada como lo haría la pasarela (webhook con la clave). */
export async function aprobarPago(page: Page, referencia: string, monto: string) {
  const respuesta = await page.request.post(`${API}/pagos/webhook/`, {
    headers: { 'X-Webhook-Secret': process.env.E2E_WEBHOOK_SECRET ?? '' },
    data: { referencia, estado: 'APROBADO', monto },
  })
  expect(respuesta.ok(), await respuesta.text()).toBeTruthy()
}
