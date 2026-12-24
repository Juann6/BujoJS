import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Minus, Plus, ScanBarcode, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import {
  buscarPorCodigo,
  buscarVariaciones,
  claveVenta,
  detalleDe,
  ORIGENES,
  useAccionVenta,
  useVentaCaja,
  type Detalle,
  type Origen,
  type VariacionCaja,
  type VentaCaja,
} from '../../caja/api'
import { guardarVentaActual, leerVentaActual, olvidarVentaActual } from '../../caja/ventaActual'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import { Selector } from '../../componentes/Selector'
import { useSesion } from '../../sesion/contexto'
import { unidades } from '../../tienda/pedido'
import { aCentavos, deCentavos, leerPesos } from '../../utilidades/dinero'
import { useFocoInicial } from '../../utilidades/foco'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

type CambioLinea =
  | { detalle: number; quitar: true }
  | { detalle: number; cantidad: number }
  | { detalle: number; descuento_manual: string; motivo: string }

/**
 * C2. Venta en el mostrador. El campo de búsqueda siempre tiene el foco: el lector de
 * códigos escribe como un teclado y termina con Enter. Los códigos se atienden en orden,
 * aunque se escaneen muy rápido. F9 lleva al cobro.
 */
export function Venta() {
  const { usuario } = useSesion()
  const vendedor = usuario?.username ?? ''
  const consultas = useQueryClient()
  const navegar = useNavigate()
  const [ventaId, setVentaId] = useState<number | null>(() => leerVentaActual(vendedor))
  const venta = useVentaCaja(ventaId)
  // Una venta ya pagada o cancelada no se sigue armando: el próximo producto abre otra.
  const actual = venta.data?.estado === 'ABIERTA' ? venta.data : null

  const entrada = useRef<HTMLInputElement>(null)
  const botonCobrar = useRef<HTMLButtonElement>(null)
  const idActual = useRef<number | null>(null)
  const cola = useRef<Promise<void>>(Promise.resolve())
  const [texto, setTexto] = useState('')
  const [pendientes, setPendientes] = useState(0)
  const [resultados, setResultados] = useState<VariacionCaja[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [origenNuevo, setOrigenNuevo] = useState<Origen>('TIENDA_FISICA')
  const [cancelando, setCancelando] = useState(false)
  const [motivoCancelar, setMotivoCancelar] = useState('')

  useEffect(() => {
    idActual.current = actual?.id ?? null
  }, [actual?.id])

  // Si se escribe con el foco fuera de un campo (por ejemplo, el lector tras un clic), vuelve al buscador.
  useEffect(() => {
    entrada.current?.focus()
    function alTeclear(e: KeyboardEvent) {
      if (e.key === 'F9') {
        e.preventDefault()
        botonCobrar.current?.click()
        return
      }
      const destino = e.target instanceof HTMLElement ? e.target : null
      if (destino?.closest('input, textarea, select, dialog, [contenteditable="true"]')) return
      if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        entrada.current?.focus()
      }
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [])

  const enfocar = () => entrada.current?.focus()

  function recordar(nueva: VentaCaja) {
    consultas.setQueryData(claveVenta(nueva.id), nueva)
    if (nueva.id !== idActual.current) {
      idActual.current = nueva.id
      guardarVentaActual(vendedor, nueva.id)
      setVentaId(nueva.id)
    }
  }

  async function agregarVariacion(variacion: VariacionCaja) {
    const id = idActual.current
    const nueva = id
      ? await datos(
          api.POST('/api/v1/ventas/{id}/productos/', {
            params: { path: { id } },
            body: { variacion: variacion.id, cantidad: 1 },
          }),
        )
      : // La API responde la venta completa (el esquema solo declara los datos enviados).
        ((await datos(
          api.POST('/api/v1/ventas/', {
            body: {
              nombre_cliente: 'Cliente de mostrador',
              origen: origenNuevo,
              productos: [{ variacion: variacion.id, cantidad: 1 }],
            },
          }),
        )) as unknown as VentaCaja)
    recordar(nueva)
    const { nombre, detalle } = variacion
    setAviso(`Agregado: ${nombre}${detalle ? ` (${detalle})` : ''}.`)
    setResultados(null)
  }

  async function atenderCodigo(codigo: string) {
    const variacion = await buscarPorCodigo(codigo)
    if (variacion) return agregarVariacion(variacion)
    const lista = await buscarVariaciones(codigo)
    setResultados(lista)
    if (lista.length === 0) setAviso(`No encontramos productos con «${codigo}».`)
  }

  /** Atiende las tareas una tras otra: dos escaneos seguidos no crean dos ventas. */
  function enCola(tarea: () => Promise<void>) {
    setPendientes((n) => n + 1)
    setError(null)
    setAviso(null)
    cola.current = cola.current
      .then(tarea)
      .catch((e: unknown) => setError(e))
      .finally(() => {
        setPendientes((n) => n - 1)
        enfocar()
      })
  }

  function buscar(evento: FormEvent) {
    evento.preventDefault()
    const codigo = texto.trim()
    if (!codigo) return
    setTexto('')
    enCola(() => atenderCodigo(codigo))
  }

  const editar = useAccionVenta(async (cambio: CambioLinea) => {
    const id = idActual.current ?? 0
    const path = { id, detalle_id: String(cambio.detalle) }
    if ('quitar' in cambio) {
      // La API responde 200 con la venta (el esquema dice 204).
      return (await datos(
        api.DELETE('/api/v1/ventas/{id}/productos/{detalle_id}/', { params: { path } }),
      )) as unknown as VentaCaja
    }
    const body =
      'cantidad' in cambio
        ? { cantidad: cambio.cantidad }
        : { descuento_manual: cambio.descuento_manual, motivo: cambio.motivo }
    return datos(
      api.PATCH('/api/v1/ventas/{id}/productos/{detalle_id}/', { params: { path }, body }),
    )
  })

  const cambiarOrigen = useAccionVenta((origen: Origen) =>
    datos(
      api.PATCH('/api/v1/ventas/{id}/', {
        params: { path: { id: idActual.current ?? 0 } },
        body: { origen },
      }),
    ),
  )

  const cancelar = useMutation({
    mutationFn: (motivo: string) =>
      datos(
        api.POST('/api/v1/ventas/{id}/cancelar/', {
          params: { path: { id: idActual.current ?? 0 } },
          body: { motivo },
        }),
      ),
    onSuccess: (cancelada) => {
      consultas.setQueryData(claveVenta(cancelada.id), cancelada)
      olvidarVentaActual(vendedor)
      idActual.current = null
      setVentaId(null)
      setCancelando(false)
      setMotivoCancelar('')
      setAviso('Venta cancelada. Las unidades volvieron al inventario.')
      enfocar()
    },
  })

  async function confirmarCancelacion() {
    const motivo = motivoCancelar.trim()
    if (!motivo) {
      throw new ErrorApi({ estado: 0, codigo: 'validacion', detail: 'Escribe el motivo.' })
    }
    await cancelar.mutateAsync(motivo)
  }

  function cambiarLinea(cambio: CambioLinea) {
    setError(null)
    setAviso(null)
    editar.mutate(cambio, { onSettled: enfocar })
  }

  const errorVisible = error ?? editar.error ?? cambiarOrigen.error
  const lineas = actual?.detalles ?? []
  const ocupado = pendientes > 0 || editar.isPending

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Venta</h1>
        {actual && <span className={estilos.ayuda}>Venta N.º {actual.id}</span>}
      </div>
      <div className={estilos.dosColumnas}>
        <div className={estilos.tarjeta}>
          <form role="search" className={estilos.enLinea} onSubmit={buscar}>
            <Campo
              ref={entrada}
              etiqueta="Escanea o busca un producto"
              ayuda="Código de barras, SKU o nombre. Enter para buscar."
              autoComplete="off"
              spellCheck={false}
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
            />
            <Boton
              type="submit"
              variante="secundario"
              icono={<ScanBarcode size={18} aria-hidden />}
            >
              Buscar
            </Boton>
          </form>
          {pendientes > 0 && <Cargando texto="Agregando…" />}
          {aviso && <Aviso tono={aviso.startsWith('No ') ? 'info' : 'ok'}>{aviso}</Aviso>}
          <AvisoError error={errorVisible} />
          {resultados && resultados.length > 0 && (
            <section aria-label="Resultados de la búsqueda">
              <ul className={estilos.resultados}>
                {resultados.map((v) => (
                  <li key={v.id} className={estilos.resultado}>
                    <div>
                      <span className={estilos.nombre}>{v.nombre}</span>
                      <span className={estilos.detalle}>
                        {[v.detalle, v.sku].filter(Boolean).join(' · ')} · {v.disponibles}{' '}
                        disponibles
                      </span>
                    </div>
                    <span className="num">{formatearPesos(v.precio_final)}</span>
                    <Boton
                      variante="secundario"
                      disabled={v.disponibles < 1}
                      aria-label={`Agregar ${v.nombre} ${v.detalle}`}
                      onClick={() => enCola(() => agregarVariacion(v))}
                    >
                      {v.disponibles < 1 ? 'Agotado' : 'Agregar'}
                    </Boton>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <h2 className={estilos.subtitulo}>Productos de la venta</h2>
          {venta.isPending && ventaId !== null ? (
            <Cargando />
          ) : lineas.length === 0 ? (
            <p className={estilos.ayuda}>Escanea el primer producto para empezar la venta.</p>
          ) : (
            <ul className={estilos.lineas} aria-label="Productos de la venta">
              {lineas.map((d) => (
                <LineaVenta key={d.id} detalle={d} ocupado={ocupado} alCambiar={cambiarLinea} />
              ))}
            </ul>
          )}
        </div>

        <aside className={estilos.tarjeta} aria-label="Resumen de la venta">
          <Selector
            etiqueta="Origen de la venta"
            opciones={ORIGENES}
            value={actual?.origen ?? origenNuevo}
            disabled={cambiarOrigen.isPending}
            onChange={(e) => {
              const origen = e.target.value as Origen
              if (actual) cambiarOrigen.mutate(origen)
              else setOrigenNuevo(origen)
            }}
          />
          <dl className={estilos.totales}>
            <dt>Productos</dt>
            <dd>{actual ? unidades(actual) : 0}</dd>
            <dt>Subtotal sin IVA</dt>
            <dd>{formatearPesos(actual?.subtotal ?? 0)}</dd>
            <dt>IVA</dt>
            <dd>{formatearPesos(actual?.total_iva ?? 0)}</dd>
            {actual && aCentavos(actual.total_pagado) > 0 && (
              <>
                <dt>Pagado</dt>
                <dd>{formatearPesos(actual.total_pagado)}</dd>
              </>
            )}
            <dt className={estilos.fuerte}>Total</dt>
            <dd className={estilos.fuerte}>{formatearPesos(actual?.total_venta ?? 0)}</dd>
          </dl>
          <Boton
            ref={botonCobrar}
            tamano="grande"
            anchoCompleto
            disabled={!actual || lineas.length === 0 || ocupado}
            onClick={() => actual && void navegar(`/caja/cobro/${actual.id}`)}
          >
            Cobrar {formatearPesos(actual?.saldo_pendiente ?? 0)} (F9)
          </Boton>
          {actual && (
            <Boton variante="secundario" anchoCompleto onClick={() => setCancelando(true)}>
              Cancelar venta
            </Boton>
          )}
        </aside>
      </div>

      <DialogoConfirmacion
        abierto={cancelando}
        titulo="¿Cancelar esta venta?"
        textoConfirmar="Cancelar venta"
        textoCancelar="Volver"
        peligro
        alConfirmar={confirmarCancelacion}
        alCancelar={() => {
          setCancelando(false)
          enfocar()
        }}
      >
        <p>
          Las unidades vuelven al inventario. Si ya hubo pagos, la API los marca para reembolso.
        </p>
        <Campo
          etiqueta="Motivo"
          value={motivoCancelar}
          onChange={(e) => setMotivoCancelar(e.target.value)}
        />
      </DialogoConfirmacion>
    </div>
  )
}

type PropsLinea = {
  detalle: Detalle
  ocupado: boolean
  alCambiar: (cambio: CambioLinea) => void
}

function LineaVenta({ detalle: d, ocupado, alCambiar }: PropsLinea) {
  const [editando, setEditando] = useState(false)
  const [monto, setMonto] = useState('')
  const [motivo, setMotivo] = useState('')
  const [aviso, setAviso] = useState<string>()
  const campoDescuento = useFocoInicial<HTMLInputElement>(editando)
  const tieneDescuento = aCentavos(d.descuento_manual) > 0
  const nombre = `${d.producto} ${detalleDe(d.color, d.talla)}`.trim()

  function guardarDescuento(evento: FormEvent) {
    evento.preventDefault()
    const centavos = leerPesos(monto)
    if (centavos === null || centavos === 0) return setAviso('Escribe el valor del descuento.')
    if (!motivo.trim()) return setAviso('Escribe el motivo del descuento.')
    setAviso(undefined)
    setEditando(false)
    alCambiar({ detalle: d.id, descuento_manual: deCentavos(centavos), motivo: motivo.trim() })
  }

  return (
    <li className={estilos.linea}>
      <div>
        <div className={estilos.nombre}>{d.producto}</div>
        <div className={estilos.detalle}>
          {[detalleDe(d.color, d.talla), d.sku].filter(Boolean).join(' · ')} ·{' '}
          {formatearPesos(d.precio_final)} c/u
        </div>
      </div>
      <div className={estilos.importe}>{formatearPesos(d.subtotal)}</div>
      {tieneDescuento && (
        <div className={estilos.descuento}>
          Descuento −{formatearPesos(d.descuento_manual)}: {d.descuento_manual_motivo}
        </div>
      )}
      <div className={estilos.controlesLinea}>
        <div className={estilos.cantidad} role="group" aria-label={`Cantidad de ${nombre}`}>
          <button
            type="button"
            aria-label="Una menos"
            disabled={ocupado || d.cantidad <= 1}
            onClick={() => alCambiar({ detalle: d.id, cantidad: d.cantidad - 1 })}
          >
            <Minus size={16} aria-hidden />
          </button>
          <output aria-live="polite">{d.cantidad}</output>
          <button
            type="button"
            aria-label="Una más"
            disabled={ocupado}
            onClick={() => alCambiar({ detalle: d.id, cantidad: d.cantidad + 1 })}
          >
            <Plus size={16} aria-hidden />
          </button>
        </div>
        <Boton
          variante="secundario"
          aria-expanded={editando}
          aria-label={`Descuento de ${nombre}`}
          onClick={() => {
            setEditando(!editando)
            setMonto(tieneDescuento ? String(aCentavos(d.descuento_manual) / 100) : '')
            setMotivo(d.descuento_manual_motivo)
          }}
        >
          Descuento
        </Boton>
        <Boton
          variante="secundario"
          aria-label={`Quitar ${nombre}`}
          icono={<Trash2 size={16} aria-hidden />}
          disabled={ocupado}
          onClick={() => alCambiar({ detalle: d.id, quitar: true })}
        >
          Quitar
        </Boton>
      </div>
      {editando && (
        <form className={estilos.formDescuento} onSubmit={guardarDescuento} noValidate>
          <Campo
            etiqueta="Descuento para la línea (con IVA)"
            inputMode="numeric"
            ref={campoDescuento}
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
            error={aviso?.includes('valor') ? aviso : undefined}
          />
          <Campo
            etiqueta="Motivo"
            value={motivo}
            onChange={(e) => setMotivo(e.target.value)}
            error={aviso?.includes('motivo') ? aviso : undefined}
          />
          <div className={estilos.acciones}>
            <Boton type="submit">Aplicar</Boton>
            {tieneDescuento && (
              <Boton
                variante="secundario"
                onClick={() => {
                  setEditando(false)
                  alCambiar({ detalle: d.id, descuento_manual: '0.00', motivo: '' })
                }}
              >
                Quitar descuento
              </Boton>
            )}
          </div>
        </form>
      )}
    </li>
  )
}
