import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { ErrorApi } from '../api/errores'
import { AvisoError } from './AvisoError'
import { Boton } from './Boton'
import { Campo } from './Campo'
import { DialogoConfirmacion } from './DialogoConfirmacion'
import { EtiquetaEstado } from './EtiquetaEstado'
import { Selector } from './Selector'
import { Tabla } from './Tabla'

describe('EtiquetaEstado', () => {
  it('usa el texto y el color de la tabla de estados', () => {
    render(
      <>
        <EtiquetaEstado tipo="venta" estado="PENDIENTE_PAGO" />
        <EtiquetaEstado tipo="venta" estado="ENVIADA" />
        <EtiquetaEstado tipo="pago" estado="RECHAZADO" />
        <EtiquetaEstado tipo="compra" estado="ANULADA" />
      </>,
    )
    expect(screen.getByText('Esperando pago')).toHaveAttribute('data-tono', 'espera')
    expect(screen.getByText('Enviada')).toHaveAttribute('data-tono', 'info')
    expect(screen.getByText('Rechazado')).toHaveAttribute('data-tono', 'error')
    expect(screen.getByText('Anulada')).toHaveAttribute('data-tono', 'cerrado')
  })

  it('un turno cerrado con diferencia se ve en rojo', () => {
    render(<EtiquetaEstado tipo="turno" estado="CERRADO" conDiferencia />)
    expect(screen.getByText('Cerrado con diferencia')).toHaveAttribute('data-tono', 'error')
  })

  it('un estado desconocido se muestra tal cual, en gris', () => {
    render(<EtiquetaEstado tipo="venta" estado="NUEVO_ESTADO" />)
    expect(screen.getByText('NUEVO_ESTADO')).toHaveAttribute('data-tono', 'cerrado')
  })
})

describe('Boton', () => {
  it('se desactiva mientras carga, para evitar dobles envíos', async () => {
    const clic = vi.fn()
    render(
      <Boton cargando onClick={clic}>
        Cobrar
      </Boton>,
    )
    const boton = screen.getByRole('button', { name: 'Cobrar' })
    expect(boton).toBeDisabled()
    expect(boton).toHaveAttribute('aria-busy', 'true')
    await userEvent.click(boton)
    expect(clic).not.toHaveBeenCalled()
  })
})

describe('Campo y Selector', () => {
  it('asocian la etiqueta y anuncian el error', () => {
    render(
      <>
        <Campo etiqueta="Correo" error="Escribe un correo válido." />
        <Selector
          etiqueta="Talla"
          opciones={[{ valor: 'M', texto: 'M' }]}
          vacia="Elige una talla"
        />
      </>,
    )
    const correo = screen.getByLabelText('Correo')
    expect(correo).toHaveAttribute('aria-invalid', 'true')
    expect(correo).toHaveAccessibleDescription('Escribe un correo válido.')
    expect(screen.getByLabelText('Talla')).toHaveDisplayValue('Elige una talla')
  })
})

describe('AvisoError', () => {
  it('muestra el detail de la API y el tiempo de espera', () => {
    const error = new ErrorApi({
      estado: 429,
      detail: 'Demasiadas solicitudes.',
      codigo: 'throttled',
      esperaSegundos: 42,
    })
    render(<AvisoError error={error} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Demasiadas solicitudes.')
    expect(screen.getByRole('alert')).toHaveTextContent('Espera 42 segundos')
  })

  it('no muestra nada sin error', () => {
    const { container } = render(<AvisoError error={null} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('Tabla', () => {
  it('tiene título accesible y un mensaje cuando está vacía', () => {
    render(
      <Tabla
        titulo="Ventas del turno"
        columnas={[{ clave: 'n', titulo: 'Venta', celda: (f: { n: number }) => f.n }]}
        filas={[]}
        claveFila={(f) => f.n}
        vacio="Aún no hay ventas."
      />,
    )
    expect(screen.getByRole('table', { name: 'Ventas del turno' })).toBeInTheDocument()
    expect(screen.getByText('Aún no hay ventas.')).toBeInTheDocument()
  })
})

describe('DialogoConfirmacion', () => {
  it('desactiva el botón mientras confirma y muestra el error si falla', async () => {
    let fallar: (e: unknown) => void = () => {}
    const confirmar = vi.fn(
      () =>
        new Promise<void>((_, rechazar) => {
          fallar = rechazar
        }),
    )
    render(
      <DialogoConfirmacion
        abierto
        titulo="¿Anular la compra?"
        alConfirmar={confirmar}
        alCancelar={() => {}}
      >
        Las unidades salen del inventario.
      </DialogoConfirmacion>,
    )
    const boton = screen.getByRole('button', { name: 'Confirmar', hidden: true })
    await userEvent.click(boton)
    expect(boton).toBeDisabled()
    fallar(new ErrorApi({ estado: 400, detail: 'La compra ya está anulada.', codigo: 'invalid' }))
    expect(await screen.findByText('La compra ya está anulada.')).toBeInTheDocument()
    expect(boton).toBeEnabled()
  })
})
