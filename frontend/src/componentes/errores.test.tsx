import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  AvisoUsuario,
  errorDesdeRespuesta,
  MENSAJE_API_NO_RESPONDE,
  MENSAJE_GENERICO,
  mensajeDeError,
} from '../api/errores'
import { AvisoError } from './AvisoError'
import { AvisoSinConexion } from './AvisoSinConexion'

describe('mensajes cuando la API falla', () => {
  it('un 502, 503 o 504 sin cuerpo dice que la tienda no responde', () => {
    for (const estado of [502, 503, 504])
      expect(errorDesdeRespuesta(estado, null).detail).toBe(MENSAJE_API_NO_RESPONDE)
    expect(errorDesdeRespuesta(500, null).detail).toBe(MENSAJE_GENERICO)
    expect(errorDesdeRespuesta(503, { detail: 'En mantenimiento.' }).detail).toBe(
      'En mantenimiento.',
    )
  })

  it('un AvisoUsuario se muestra tal cual y otro error, con el texto genérico', () => {
    expect(mensajeDeError(new AvisoUsuario('Escribe el motivo.'))).toBe('Escribe el motivo.')
    expect(mensajeDeError(new Error('detalle interno'))).toBe(MENSAJE_GENERICO)
    render(<AvisoError error={new AvisoUsuario('Escribe el motivo.')} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Escribe el motivo.')
  })
})

describe('AvisoSinConexion', () => {
  afterEach(() => vi.restoreAllMocks())

  it('aparece al perder la conexión y se va al volver', () => {
    const enLinea = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    render(<AvisoSinConexion />)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    enLinea.mockReturnValue(false)
    act(() => {
      window.dispatchEvent(new Event('offline'))
    })
    expect(screen.getByRole('status')).toHaveTextContent('Sin conexión a internet')
    enLinea.mockReturnValue(true)
    act(() => {
      window.dispatchEvent(new Event('online'))
    })
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })
})
