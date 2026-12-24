/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

/**
 * El build de producción exige VITE_API_URL: sin ella el front llamaría a la API local
 * (127.0.0.1) desde el navegador de los clientes. Fuera de localhost debe ser https.
 */
function revisarApiDeProduccion(mode: string) {
  const url = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_URL
  if (!url) {
    throw new Error(
      'Falta VITE_API_URL para el build de producción. Ejemplo:\n' +
        '  VITE_API_URL=https://api.tutienda.com/api/v1 npm run build\n' +
        'o escríbela en un archivo .env.production (no se sube a git).',
    )
  }
  const { protocol, hostname } = new URL(url)
  const local = hostname === 'localhost' || hostname === '127.0.0.1'
  if (protocol !== 'https:' && !local) {
    throw new Error(`VITE_API_URL debe usar https en producción (recibí ${url}).`)
  }
}

export default defineConfig(({ command, mode }) => {
  if (command === 'build' && mode === 'production') revisarApiDeProduccion(mode)
  return {
    plugins: [react()],
    server: { port: 5173, strictPort: true },
    css: { modules: { localsConvention: 'camelCaseOnly' } },
    test: {
      environment: 'jsdom',
      globals: false,
      setupFiles: ['./src/pruebas/preparar.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      css: { modules: { classNameStrategy: 'non-scoped' } },
    },
  }
})
