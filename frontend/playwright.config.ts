import { randomBytes } from 'node:crypto'

import { defineConfig, devices } from '@playwright/test'

/**
 * Recorridos completos contra la API real con una base de datos temporal (tests/e2e/servidor_api.py).
 * La contraseña de los usuarios de prueba y la clave del webhook se generan en cada corrida: no
 * quedan escritas en ningún archivo. Los procesos de Playwright heredan estas variables.
 *
 * E2E_PYTHON: el Python con las dependencias de la API (por defecto, "python").
 */
process.env.E2E_CLAVE ??= `Prueba-${randomBytes(9).toString('base64url')}`
process.env.E2E_WEBHOOK_SECRET ??= randomBytes(24).toString('hex')

const PUERTO_FRONT = 5174
const PUERTO_API = 8001
export const FRONT = `http://127.0.0.1:${PUERTO_FRONT}`
export const API = `http://127.0.0.1:${PUERTO_API}/api/v1`

export default defineConfig({
  testDir: './tests/e2e',
  // Al terminar borra la base temporal (el servidor se corta sin poder limpiar).
  globalTeardown: './tests/e2e/limpiar.ts',
  // Los recorridos comparten la base temporal (stock, turnos): uno a la vez.
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  use: { baseURL: FRONT, trace: 'retain-on-failure', locale: 'es-CO' },
  projects: [
    { name: 'computador', use: { ...devices['Desktop Chrome'] } },
    { name: 'celular', use: { ...devices['Pixel 7'] }, grep: /@celular/ },
  ],
  webServer: [
    {
      command: `${process.env.E2E_PYTHON ?? 'python'} tests/e2e/servidor_api.py`,
      url: `${API}/productos/`,
      env: { E2E_PUERTO_API: String(PUERTO_API), E2E_FRONT: FRONT },
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: 'pipe',
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${PUERTO_FRONT} --strictPort`,
      url: FRONT,
      env: { VITE_API_URL: API },
      timeout: 60_000,
      reuseExistingServer: false,
    },
  ],
})
