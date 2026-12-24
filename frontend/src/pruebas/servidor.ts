import { setupServer } from 'msw/node'

/** Servidor falso de la API para las pruebas (cada prueba agrega sus respuestas con server.use). */
export const servidor = setupServer()
