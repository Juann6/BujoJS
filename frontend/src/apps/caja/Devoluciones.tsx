import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { api, datos } from '../../api/cliente'
import {
  claveVenta,
  CLAVE_TURNO,
  detalleDe,
  NOMBRE_METODO,
  useVentaCaja,
  type Devolucion,
  type VentaCaja,
} from '../../caja/api'
import { guardarVentaActual } from '../../caja/ventaActual'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { Selector } from '../../componentes/Selector'
import { useSesion } from '../../sesion/contexto'
import { formatearFechaHora } from '../../utilidades/fechas'
import { useFocoInicial } from '../../utilidades/foco'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

const DEVOLVIBLES = ['PAGADA', 'ENVIADA', 'ENTREGADA']
const METODOS_REEMBOLSO = [
  'EFECTIVO',
  'TARJETA',
  'TRANSFERENCIA',
  'NEQUI',
  'DAVIPLATA',
  'QR',
  'LLAVE',
] as const

type Tipo = 'DEVOLUCION' | 'CAMBIO'
type Forma = 'REEMBOLSO' | 'SALDO_A_FAVOR'
type MetodoReembolso = (typeof METODOS_REEMBOLSO)[number]

/** C6. Devoluciones y cambios: se buscan por el número de venta del recibo. */
export function Devoluciones() {
  const campoBusqueda = useFocoInicial<HTMLInputElement>()
  const [busqueda, setBusqueda] = useState('')
  const [ventaId, setVentaId] = useState<number | null>(null)
  const [hecha, setHecha] = useState<Devolucion | null>(null)
  const venta = useVentaCaja(ventaId)
  const buscar = useMutation({
    mutationFn: (texto: string) =>
      datos(api.GET('/api/v1/ventas/', { params: { query: { search: texto, tamano: 10 } } })),
  })

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    const texto = busqueda.trim()
    if (!texto) return
    setHecha(null)
    const numero = /^(?:n\.?º?|#)?\s*(\d+)$/i.exec(texto)
    if (numero) {
      buscar.reset()
      setVentaId(Number(numero[1]))
    } else {
      setVentaId(null)
      buscar.mutate(texto)
    }
  }

  if (hecha) return <Resultado devolucion={hecha} alTerminar={() => setHecha(null)} />

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Devolución o cambio</h1>
      <form role="search" className={`${estilos.tarjeta} ${estilos.enLinea}`} onSubmit={enviar}>
        <Campo
          etiqueta="Número de venta"
          ayuda="Está en el recibo («Venta N.º 123»). También puedes buscar por nombre, teléfono o correo del cliente."
          ref={campoBusqueda}
          autoComplete="off"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
        <Boton type="submit" variante="secundario" cargando={buscar.isPending}>
          Buscar
        </Boton>
      </form>
      <AvisoError error={buscar.error} />
      {buscar.data && (
        <ListaVentas ventas={buscar.data.results} alElegir={(v) => setVentaId(v.id)} />
      )}
      {ventaId !== null &&
        (venta.isPending ? (
          <Cargando />
        ) : venta.isError ? (
          <AvisoError error={venta.error} />
        ) : (
          <FormularioDevolucion key={venta.data.id} venta={venta.data} alTerminar={setHecha} />
        ))}
    </div>
  )
}

function ListaVentas({
  ventas,
  alElegir,
}: {
  ventas: VentaCaja[]
  alElegir: (v: VentaCaja) => void
}) {
  if (ventas.length === 0) return <Aviso>No encontramos ventas con esa búsqueda.</Aviso>
  return (
    <ul className={estilos.resultados} aria-label="Ventas encontradas">
      {ventas.map((v) => (
        <li key={v.id} className={estilos.resultado}>
          <div>
            <span className={estilos.nombre}>
              Venta N.º {v.id} · {v.nombre_cliente || 'Cliente de mostrador'}
            </span>
            <span className={estilos.detalle}>
              {formatearFechaHora(v.fecha_venta)} · {formatearPesos(v.total_venta)}
            </span>
          </div>
          <EtiquetaEstado tipo="venta" estado={v.estado} />
          <Boton variante="secundario" onClick={() => alElegir(v)}>
            Elegir
          </Boton>
        </li>
      ))}
    </ul>
  )
}

function FormularioDevolucion({
  venta,
  alTerminar,
}: {
  venta: VentaCaja
  alTerminar: (d: Devolucion) => void
}) {
  const consultas = useQueryClient()
  const [cantidades, setCantidades] = useState<Record<number, string>>({})
  const [noReingresa, setNoReingresa] = useState<Record<number, boolean>>({})
  const [tipo, setTipo] = useState<Tipo>('DEVOLUCION')
  const [forma, setForma] = useState<Forma>('REEMBOLSO')
  const [metodo, setMetodo] = useState<MetodoReembolso>('EFECTIVO')
  const [motivo, setMotivo] = useState('')
  const [aviso, setAviso] = useState<string>()

  const registrar = useMutation({
    mutationFn: (lineas: { detalle_venta: number; cantidad: number; reingresa_stock: boolean }[]) =>
      datos(
        api.POST('/api/v1/devoluciones/', {
          body: {
            venta: venta.id,
            tipo,
            motivo: motivo.trim(),
            forma_reembolso: tipo === 'DEVOLUCION' ? forma : '',
            metodo_reembolso: tipo === 'DEVOLUCION' && forma === 'REEMBOLSO' ? metodo : '',
            lineas,
          },
        }),
      ),
    onSuccess: (devolucion) => {
      void consultas.invalidateQueries({ queryKey: claveVenta(venta.id) })
      void consultas.invalidateQueries({ queryKey: CLAVE_TURNO })
      alTerminar(devolucion)
    },
  })

  if (!DEVOLVIBLES.includes(venta.estado)) {
    return (
      <Aviso>
        La venta N.º {venta.id} está «{venta.estado.toLowerCase().replace('_', ' ')}». Solo se
        devuelven ventas pagadas, enviadas o entregadas.
      </Aviso>
    )
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    const lineas = venta.detalles
      .map((d) => ({
        detalle_venta: d.id,
        cantidad: Number(cantidades[d.id] || 0),
        reingresa_stock: !noReingresa[d.id],
        maximo: d.cantidad,
      }))
      .filter((l) => l.cantidad > 0)
    if (lineas.length === 0)
      return setAviso('Escribe cuántas unidades se devuelven de al menos un producto.')
    if (lineas.some((l) => !Number.isInteger(l.cantidad) || l.cantidad > l.maximo)) {
      return setAviso('Una cantidad es mayor que la vendida.')
    }
    if (!motivo.trim()) return setAviso('Escribe el motivo.')
    setAviso(undefined)
    registrar.mutate(
      lineas.map((l) => ({
        detalle_venta: l.detalle_venta,
        cantidad: l.cantidad,
        reingresa_stock: l.reingresa_stock,
      })),
    )
  }

  return (
    <form className={estilos.dosColumnas} onSubmit={enviar} noValidate>
      <section className={estilos.tarjeta} aria-label={`Productos de la venta ${venta.id}`}>
        <div className={estilos.encabezado}>
          <h2 className={estilos.subtitulo}>
            Venta N.º {venta.id} · {formatearFechaHora(venta.fecha_venta)}
          </h2>
          <EtiquetaEstado tipo="venta" estado={venta.estado} />
        </div>
        <ul className={estilos.lineas}>
          {venta.detalles.map((d) => (
            <li key={d.id} className={estilos.linea}>
              <div>
                <div className={estilos.nombre}>{d.producto}</div>
                <div className={estilos.detalle}>
                  {[detalleDe(d.color, d.talla), d.sku].filter(Boolean).join(' · ')} · vendidas{' '}
                  {d.cantidad} · {formatearPesos(d.subtotal)}
                </div>
              </div>
              <Campo
                etiqueta={`Unidades a devolver de ${d.producto} ${detalleDe(d.color, d.talla)}`.trim()}
                className={estilos.angosta}
                inputMode="numeric"
                autoComplete="off"
                placeholder="0"
                value={cantidades[d.id] ?? ''}
                onChange={(e) =>
                  setCantidades({ ...cantidades, [d.id]: e.target.value.replace(/\D/g, '') })
                }
              />
              <label className={`${estilos.casilla} ${estilos.controlesLinea}`}>
                <input
                  type="checkbox"
                  checked={!noReingresa[d.id]}
                  onChange={(e) => setNoReingresa({ ...noReingresa, [d.id]: !e.target.checked })}
                />
                Vuelve al inventario (desmárcalo si llegó dañado)
              </label>
            </li>
          ))}
        </ul>
      </section>

      <aside className={`${estilos.tarjeta} ${estilos.formulario}`}>
        <fieldset className={estilos.metodos}>
          <legend>¿Qué quiere el cliente?</legend>
          <label className={estilos.metodo}>
            <input
              type="radio"
              name="tipo"
              checked={tipo === 'DEVOLUCION'}
              onChange={() => setTipo('DEVOLUCION')}
            />
            Devolución
          </label>
          <label className={estilos.metodo}>
            <input
              type="radio"
              name="tipo"
              checked={tipo === 'CAMBIO'}
              onChange={() => setTipo('CAMBIO')}
            />
            Cambio
          </label>
        </fieldset>
        {tipo === 'CAMBIO' ? (
          <p className={estilos.ayuda}>
            Se abre una venta nueva con el valor devuelto como crédito. Ahí escaneas lo que se lleva
            y cobras la diferencia, si la hay.
          </p>
        ) : (
          <>
            <fieldset className={estilos.metodos}>
              <legend>¿Cómo se le devuelve?</legend>
              <label className={estilos.metodo}>
                <input
                  type="radio"
                  name="forma"
                  checked={forma === 'REEMBOLSO'}
                  onChange={() => setForma('REEMBOLSO')}
                />
                Dinero
              </label>
              <label className={estilos.metodo}>
                <input
                  type="radio"
                  name="forma"
                  checked={forma === 'SALDO_A_FAVOR'}
                  onChange={() => setForma('SALDO_A_FAVOR')}
                />
                Saldo a favor
              </label>
            </fieldset>
            {forma === 'REEMBOLSO' && (
              <Selector
                etiqueta="Método de reembolso"
                opciones={METODOS_REEMBOLSO.map((m) => ({
                  valor: m,
                  texto: NOMBRE_METODO[m] ?? m,
                }))}
                value={metodo}
                onChange={(e) => setMetodo(e.target.value as MetodoReembolso)}
                ayuda={metodo === 'EFECTIVO' ? 'Sale del efectivo de tu turno.' : undefined}
              />
            )}
          </>
        )}
        <Campo etiqueta="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        {aviso && <AvisoError error={aviso} />}
        <AvisoError error={registrar.error} />
        <Boton type="submit" tamano="grande" cargando={registrar.isPending}>
          {tipo === 'CAMBIO' ? 'Registrar cambio' : 'Registrar devolución'}
        </Boton>
      </aside>
    </form>
  )
}

function Resultado({
  devolucion: d,
  alTerminar,
}: {
  devolucion: Devolucion
  alTerminar: () => void
}) {
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const siguiente = useFocoInicial<HTMLButtonElement>()
  const efectivo = d.forma_reembolso === 'REEMBOLSO' && d.metodo_reembolso === 'EFECTIVO'

  return (
    <div className={`${estilos.pagina} ${estilos.angosta}`}>
      <h1 className={estilos.titulo}>
        {d.tipo === 'CAMBIO' ? 'Cambio registrado' : 'Devolución registrada'}
      </h1>
      <div className={estilos.tarjeta}>
        <dl className={estilos.totales}>
          <dt>Venta</dt>
          <dd>N.º {d.venta}</dd>
          <dt className={estilos.fuerte}>Valor devuelto</dt>
          <dd className={estilos.fuerte}>{formatearPesos(d.valor_total)}</dd>
        </dl>
        {efectivo && (
          <Aviso tono="ok">Entrega {formatearPesos(d.valor_total)} en efectivo al cliente.</Aviso>
        )}
        {d.forma_reembolso === 'REEMBOLSO' && !efectivo && (
          <Aviso>
            Devuelve {formatearPesos(d.valor_total)} por{' '}
            {NOMBRE_METODO[d.metodo_reembolso ?? ''] ?? d.metodo_reembolso}.
          </Aviso>
        )}
        {d.saldo_a_favor && (
          <Aviso tono="ok">
            Código del saldo a favor: <strong>{d.saldo_a_favor}</strong>. Anótalo para el cliente:
            lo usa como método de pago en su próxima compra.
          </Aviso>
        )}
        <div className={estilos.acciones}>
          {d.venta_nueva ? (
            <Boton
              ref={siguiente}
              onClick={() => {
                if (usuario && d.venta_nueva) guardarVentaActual(usuario.username, d.venta_nueva)
                void navegar('/caja')
              }}
            >
              Armar la venta del cambio
            </Boton>
          ) : (
            <Boton ref={siguiente} onClick={alTerminar}>
              Otra devolución
            </Boton>
          )}
        </div>
      </div>
    </div>
  )
}
