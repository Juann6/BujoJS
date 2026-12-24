import '@testing-library/jest-dom/vitest'

import { cleanup, configure } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'

import { borrarTokens } from '../api/tokens'
import { recargarCarrito } from '../tienda/carrito'
import { servidor } from './servidor'

// Con toda la suite en paralelo, 1 s de espera para findBy/waitFor a veces no alcanza.
configure({ asyncUtilTimeout: 3000 })

beforeAll(() => servidor.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  servidor.resetHandlers()
  borrarTokens()
  localStorage.clear()
  recargarCarrito()
})
afterAll(() => servidor.close())
