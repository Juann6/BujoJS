import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'

import { borrarTokens } from '../api/tokens'
import { recargarCarrito } from '../tienda/carrito'
import { servidor } from './servidor'

beforeAll(() => servidor.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  servidor.resetHandlers()
  borrarTokens()
  localStorage.clear()
  recargarCarrito()
})
afterAll(() => servidor.close())
