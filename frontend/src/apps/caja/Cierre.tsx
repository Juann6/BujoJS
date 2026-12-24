import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router'

import { api, datos } from '../../api/cliente'
import { guardarTurno, useTurno, type Turno } from '../../caja/api'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import { formatearFechaHora } from '../../utilidades/fechas'
import { aCentavos, deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

const BILLETES = [100_000, 50_000, 20_000, 10_000, 5_000, 2_000, 1_000]

function cantidadDe(texto: string | undefined): number {
  const n = Number(texto)
  return Number.isInteger(n) && n > 0 ? n : 0
}

/**
 * C8. Cierre ciego: el vendedor cuenta el efectivo sin ver cuánto debería haber.
 * El esperado y la diferencia aparecen solo después de cerrar (los devuelve la API).
 */
export function Cierre() {
  const consultas = useQueryClient()
  const navegar = useNavigate()
  const turno = useTurno().data
  const campoNota = useRef<HTMLInputElement>(null)
  const [billetes, setBilletes] = useState<Record<number, string>>({})
  const [monedas, setMonedas] = useState('')
  const [nota, setNota] = useState('')
  const [confirmando, setConfirmando] = useState(false)
  const [errorMonedas, setErrorMonedas] = useState<string>()
  const [cerrado, setCerrado] = useState<Turno | null>(null)

  const cerrar = useMutation({
    mutationFn: (contado: number) =>
      datos(
        api.POST('/api/v1/caja/turnos/{id}/cerrar/', {
          params: { path: { id: turno?.id ?? 0 } },
          body: { efectivo_contado: deCentavos(contado), nota: nota.trim() },
        }),
      ),
    onSuccess: setCerrado,
  })

  const centavosMonedas = monedas.trim() ? leerPesos(monedas) : 0
  const total =
    BILLETES.reduce((suma, valor) => suma + cantidadDe(billetes[valor]) * valor * 100, 0) +
    (centavosMonedas ?? 0)

  if (cerrado) {
    const diferencia = aCentavos(cerrado.diferencia)
    return (
      <div className={`${estilos.pagina} ${estilos.angosta}`}>
        <h1 className={estilos.titulo}>Turno cerrado</h1>
        <div className={estilos.tarjeta}>
          <dl className={estilos.totales}>
            <dt>Abierto</dt>
            <dd>{formatearFechaHora(cerrado.fecha_apertura)}</dd>
            <dt>Cerrado</dt>
            <dd>{formatearFechaHora(cerrado.fecha_cierre)}</dd>
            <dt>Efectivo contado</dt>
            <dd>{formatearPesos(cerrado.efectivo_contado)}</dd>
            <dt>Efectivo esperado</dt>
            <dd>{formatearPesos(cerrado.efectivo_esperado)}</dd>
          </dl>
          <p
            className={`${estilos.diferencia} ${diferencia === 0 ? estilos.cuadra : estilos.noCuadra}`}
            role="status"
          >
            {diferencia === 0
              ? 'La caja cuadra.'
              : `${diferencia > 0 ? 'Sobran' : 'Faltan'} ${formatearPesos(deCentavos(Math.abs(diferencia)))}.`}
          </p>
          {cerrado.nota_cierre && <p className={estilos.ayuda}>Nota: {cerrado.nota_cierre}</p>}
          <Boton
            onClick={() => {
              guardarTurno(consultas, null)
              void navegar('/caja/abrir-turno', { replace: true })
            }}
          >
            Listo
          </Boton>
        </div>
      </div>
    )
  }

  function pedirConfirmacion() {
    if (centavosMonedas === null) return setErrorMonedas('Escribe un valor válido.')
    setErrorMonedas(undefined)
    cerrar.reset()
    setConfirmando(true)
  }

  async function confirmar() {
    try {
      await cerrar.mutateAsync(total)
    } catch {
      // El error (por ejemplo, «escribe una nota que explique la diferencia») se ve en la página.
      setConfirmando(false)
      campoNota.current?.focus()
    }
  }

  return (
    <div className={`${estilos.pagina} ${estilos.angosta}`}>
      <h1 className={estilos.titulo}>Cierre de caja</h1>
      <div className={estilos.tarjeta}>
        <p className={estilos.ayuda}>
          Cuenta el efectivo de la caja por billetes. Verás si cuadra después de cerrar el turno.
        </p>
        <div className={estilos.conteo} role="group" aria-label="Conteo de billetes">
          {BILLETES.map((valor) => {
            const id = `billete-${valor}`
            const cantidad = cantidadDe(billetes[valor])
            return (
              <div key={valor} style={{ display: 'contents' }}>
                <label htmlFor={id}>Billetes de {formatearPesos(valor)}</label>
                <input
                  id={id}
                  inputMode="numeric"
                  autoComplete="off"
                  value={billetes[valor] ?? ''}
                  onChange={(e) =>
                    setBilletes({ ...billetes, [valor]: e.target.value.replace(/\D/g, '') })
                  }
                />
                <output htmlFor={id}>{formatearPesos(cantidad * valor)}</output>
              </div>
            )
          })}
        </div>
        <Campo
          etiqueta="Monedas (valor total)"
          inputMode="numeric"
          autoComplete="off"
          value={monedas}
          onChange={(e) => setMonedas(e.target.value)}
          error={errorMonedas}
        />
        <Campo
          ref={campoNota}
          etiqueta="Nota (opcional)"
          ayuda="Obligatoria si lo contado no coincide con lo esperado."
          value={nota}
          onChange={(e) => setNota(e.target.value)}
        />
        <AvisoError error={cerrar.error} />
        <Boton tamano="grande" onClick={pedirConfirmacion}>
          Cerrar turno con {formatearPesos(deCentavos(total))}
        </Boton>
      </div>

      <DialogoConfirmacion
        abierto={confirmando}
        titulo="¿Cerrar el turno?"
        textoConfirmar="Cerrar turno"
        alConfirmar={confirmar}
        alCancelar={() => setConfirmando(false)}
      >
        <p>
          Contaste {formatearPesos(deCentavos(total))} en efectivo. Después de cerrar no se puede
          cambiar.
        </p>
      </DialogoConfirmacion>
    </div>
  )
}
