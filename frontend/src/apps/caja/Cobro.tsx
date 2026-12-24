import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useParams } from 'react-router'

import { api, datos } from '../../api/cliente'
import {
  NOMBRE_METODO,
  useAccionVenta,
  useVentaCaja,
  type MetodoPago,
  type SaldoAFavor,
} from '../../caja/api'
import { olvidarVentaActual } from '../../caja/ventaActual'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { useSesion } from '../../sesion/contexto'
import { aCentavos, deCentavos, leerPesos } from '../../utilidades/dinero'
import { useFocoInicial } from '../../utilidades/foco'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

/** En la caja no se cobra con la pasarela: esa es solo para la tienda en línea. */
const METODOS: MetodoPago[] = [
  'EFECTIVO',
  'TARJETA',
  'TRANSFERENCIA',
  'NEQUI',
  'DAVIPLATA',
  'QR',
  'LLAVE',
  'SALDO_A_FAVOR',
]

/** Lo que el recibo muestra del último pago en efectivo. */
export type EfectivoRecibido = { recibido: string; cambio: string }

type Cobrar = { metodo: MetodoPago; monto: number; referencia: string; vale: string }

/**
 * C3. Cobro con uno o varios métodos. La API no rechaza un pago mayor a lo que falta,
 * así que el efectivo se registra hasta lo que falta y el cambio lo calcula la caja.
 */
export function Cobro() {
  const { id } = useParams()
  const idVenta = Number(id)
  const valido = Number.isInteger(idVenta) && idVenta > 0
  const venta = useVentaCaja(valido ? idVenta : null)
  const { usuario } = useSesion()
  const [metodo, setMetodo] = useState<MetodoPago>('EFECTIVO')
  const [monto, setMonto] = useState('')
  const [referencia, setReferencia] = useState('')
  const [vale, setVale] = useState('')
  const [saldo, setSaldo] = useState<SaldoAFavor | null>(null)
  const [aviso, setAviso] = useState<string>()
  const [registrado, setRegistrado] = useState<string>()
  const [efectivoUltimo, setEfectivoUltimo] = useState<EfectivoRecibido | null>(null)
  const campoMonto = useFocoInicial<HTMLInputElement>(venta.isSuccess)

  const buscarVale = useMutation({
    mutationFn: (codigo: string) =>
      datos(api.GET('/api/v1/saldos-a-favor/{codigo}/', { params: { path: { codigo } } })),
    onSuccess: setSaldo,
    onError: () => setSaldo(null),
  })

  const pagar = useAccionVenta(
    async ({ metodo, monto, referencia, vale }: Cobrar) =>
      datos(
        api.POST('/api/v1/ventas/{id}/pagos/', {
          params: { path: { id: idVenta } },
          body: {
            metodo,
            monto: deCentavos(monto),
            confirmar: true,
            ...(referencia ? { referencia } : {}),
            ...(metodo === 'SALDO_A_FAVOR' ? { saldo_a_favor: vale } : {}),
          },
        }),
      ),
    (pagada) => {
      if (aCentavos(pagada.saldo_pendiente) === 0 && usuario) olvidarVentaActual(usuario.username)
    },
  )

  if (!valido) return <Navigate to="/caja" replace />
  if (venta.isPending) return <Cargando />
  if (venta.isError) {
    return <AvisoError error={venta.error} reintentar={() => void venta.refetch()} />
  }
  const v = venta.data
  const falta = aCentavos(v.saldo_pendiente)
  if (falta === 0 && v.estado !== 'ABIERTA')
    // Pagada: al recibo, con el efectivo recibido y el cambio del último pago.
    return <Navigate to={`/caja/recibo/${v.id}`} replace state={efectivoUltimo} />

  const escrito = leerPesos(monto)
  const disponibleVale = saldo ? aCentavos(saldo.saldo) : 0
  const cambio = metodo === 'EFECTIVO' && escrito !== null && escrito > falta ? escrito - falta : 0

  function elegir(nuevo: MetodoPago) {
    setMetodo(nuevo)
    setAviso(undefined)
    setMonto('')
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    setRegistrado(undefined)
    if (monto.trim() && escrito === null) return setAviso('Escribe un valor válido.')
    let aCobrar = escrito ?? falta
    if (metodo === 'EFECTIVO') {
      aCobrar = Math.min(aCobrar, falta)
    } else if (aCobrar > falta) {
      return setAviso(
        `No puedes cobrar más de lo que falta (${formatearPesos(deCentavos(falta))}).`,
      )
    }
    if (metodo === 'SALDO_A_FAVOR') {
      if (!saldo) return setAviso('Busca primero el código del saldo a favor.')
      if (escrito === null) aCobrar = Math.min(disponibleVale, falta)
      if (aCobrar > disponibleVale) return setAviso('El saldo a favor no alcanza para ese valor.')
    }
    if (aCobrar <= 0) return setAviso('Escribe un valor mayor que cero.')
    setAviso(undefined)
    const efectivo: EfectivoRecibido | null =
      metodo === 'EFECTIVO'
        ? { recibido: deCentavos(escrito ?? falta), cambio: deCentavos(cambio) }
        : null
    setEfectivoUltimo(efectivo)
    pagar.mutate(
      { metodo, monto: aCobrar, referencia: referencia.trim(), vale: saldo?.codigo ?? '' },
      {
        onSuccess: (pagada) => {
          if (aCentavos(pagada.saldo_pendiente) === 0) return // la guarda de arriba lleva al recibo
          setRegistrado(
            `Pago de ${formatearPesos(deCentavos(aCobrar))} registrado. Falta ${formatearPesos(pagada.saldo_pendiente)}.`,
          )
          setMonto('')
          setReferencia('')
          setSaldo(null)
          setVale('')
        },
      },
    )
  }

  const etiquetaMonto =
    metodo === 'EFECTIVO' ? 'Efectivo recibido' : `Valor con ${NOMBRE_METODO[metodo]}`

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Cobro · Venta N.º {v.id}</h1>
        <Link to="/caja">Volver a la venta</Link>
      </div>
      <div className={estilos.dosColumnas}>
        <form className={`${estilos.tarjeta} ${estilos.formulario}`} onSubmit={enviar} noValidate>
          <fieldset className={estilos.metodos}>
            <legend>Método de pago</legend>
            {METODOS.map((m) => (
              <label key={m} className={estilos.metodo}>
                <input
                  type="radio"
                  name="metodo"
                  value={m}
                  checked={metodo === m}
                  onChange={() => elegir(m)}
                />
                {NOMBRE_METODO[m]}
              </label>
            ))}
          </fieldset>

          {metodo === 'SALDO_A_FAVOR' && (
            <div className={estilos.enLinea}>
              <Campo
                etiqueta="Código del saldo a favor"
                autoComplete="off"
                value={vale}
                onChange={(e) => {
                  setVale(e.target.value)
                  setSaldo(null)
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    if (vale.trim()) buscarVale.mutate(vale.trim())
                  }
                }}
              />
              <Boton
                variante="secundario"
                cargando={buscarVale.isPending}
                disabled={!vale.trim()}
                onClick={() => buscarVale.mutate(vale.trim())}
              >
                Buscar
              </Boton>
            </div>
          )}
          <AvisoError error={buscarVale.error} />
          {saldo && (
            <Aviso tono="ok">
              Saldo a favor de {saldo.nombre_cliente || 'cliente'}: {formatearPesos(saldo.saldo)}{' '}
              disponibles.
            </Aviso>
          )}

          <Campo
            etiqueta={etiquetaMonto}
            inputMode="numeric"
            autoComplete="off"
            ref={campoMonto}
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
            placeholder={formatearPesos(deCentavos(falta))}
            ayuda={
              metodo === 'EFECTIVO'
                ? 'Vacío = el valor exacto que falta.'
                : 'Vacío = todo lo que falta. Para un pago mixto, escribe solo esta parte.'
            }
            error={aviso}
          />
          {metodo !== 'EFECTIVO' && metodo !== 'SALDO_A_FAVOR' && (
            <Campo
              etiqueta="Referencia (opcional)"
              autoComplete="off"
              value={referencia}
              onChange={(e) => setReferencia(e.target.value)}
              ayuda="Número de aprobación o comprobante."
            />
          )}
          {cambio > 0 && (
            <div className={estilos.cambio} role="status">
              <span>Cambio para el cliente</span>
              <strong>{formatearPesos(deCentavos(cambio))}</strong>
            </div>
          )}
          <AvisoError error={pagar.error} />
          {registrado && <Aviso tono="ok">{registrado}</Aviso>}
          <Boton type="submit" tamano="grande" cargando={pagar.isPending}>
            Registrar pago
          </Boton>
        </form>

        <aside className={estilos.tarjeta} aria-label="Resumen del cobro">
          <dl className={estilos.totales}>
            <dt>Total</dt>
            <dd>{formatearPesos(v.total_venta)}</dd>
            <dt>Pagado</dt>
            <dd>{formatearPesos(v.total_pagado)}</dd>
            <dt className={estilos.fuerte}>Falta</dt>
            <dd className={estilos.fuerte}>{formatearPesos(v.saldo_pendiente)}</dd>
          </dl>
          {v.pagos.length > 0 && (
            <>
              <h2 className={estilos.subtitulo}>Pagos</h2>
              <ul className={estilos.lineas} aria-label="Pagos registrados">
                {v.pagos.map((p) => (
                  <li key={p.id} className={estilos.linea}>
                    <div>
                      <div className={estilos.nombre}>{NOMBRE_METODO[p.metodo] ?? p.metodo}</div>
                      <EtiquetaEstado tipo="pago" estado={p.estado} />
                    </div>
                    <div className={estilos.importe}>{formatearPesos(p.monto)}</div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </aside>
      </div>
    </div>
  )
}
