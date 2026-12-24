import { useQueryClient } from '@tanstack/react-query'
import { ScanBarcode } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'

import {
  claveCompra,
  nombreVariacion,
  useCompra,
  useProveedores,
  useTodasLasVariaciones,
  type Escaneo,
} from '../../admin/api'
import { descargarPdf } from '../../api/archivos'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import estilos from '../../estilos/pantallas.module.css'
import { detalleDe } from '../../caja/api'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearPesos } from '../../utilidades/pesos'
import { DialogoRecibir } from './DialogoRecibir'

/**
 * A21. Cada lectura del lector suma una unidad a la compra en borrador. Un código desconocido
 * ofrece crear el producto con ese código. Al recibir, se pueden descargar las etiquetas.
 */
export function RecibirCompra() {
  const id = Number(useParams().id)
  const consultas = useQueryClient()
  const compra = useCompra(id)
  const proveedores = useProveedores()
  const variaciones = useTodasLasVariaciones()
  const entrada = useRef<HTMLInputElement>(null)
  const cola = useRef<Promise<void>>(Promise.resolve())
  const [texto, setTexto] = useState('')
  const [pendientes, setPendientes] = useState(0)
  const [ultimo, setUltimo] = useState<Escaneo | null>(null)
  const [nombres, setNombres] = useState<Record<number, string>>({})
  const [desconocido, setDesconocido] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [costos, setCostos] = useState<Record<number, string>>({})
  const [guardandoCostos, setGuardandoCostos] = useState(false)
  const [imprimir, setImprimir] = useState(true)
  const [recibiendo, setRecibiendo] = useState(false)
  const [recibida, setRecibida] = useState(false)

  const borrador = compra.data?.estado === 'BORRADOR'
  useEffect(() => {
    if (!borrador) return
    entrada.current?.focus()
    function alTeclear(e: KeyboardEvent) {
      const destino = e.target instanceof HTMLElement ? e.target : null
      if (destino?.closest('input, textarea, select, dialog, [contenteditable="true"]')) return
      if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey)
        entrada.current?.focus()
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [borrador])

  async function escanear(codigo: string) {
    try {
      const respuesta = (await datos(
        api.POST('/api/v1/compras/{id}/escanear/', {
          params: { path: { id } },
          body: { codigo, cantidad: 1 },
        }),
      )) as unknown as Escaneo
      setUltimo(respuesta)
      setDesconocido(null)
      setNombres((n) => ({
        ...n,
        [respuesta.linea.variacion]: [
          respuesta.producto,
          detalleDe(respuesta.color, respuesta.talla),
        ]
          .filter(Boolean)
          .join(' · '),
      }))
      await consultas.invalidateQueries({ queryKey: claveCompra(id) })
    } catch (e) {
      if (e instanceof ErrorApi && e.estado === 404) {
        setUltimo(null)
        setDesconocido(codigo)
      } else {
        throw e
      }
    }
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    const codigo = texto.trim()
    if (!codigo) return
    setTexto('')
    setPendientes((n) => n + 1)
    setError(null)
    cola.current = cola.current
      .then(() => escanear(codigo))
      .catch((e: unknown) => setError(e))
      .finally(() => {
        setPendientes((n) => n - 1)
        entrada.current?.focus()
      })
  }

  if (compra.isPending) return <Cargando />
  if (compra.isError)
    return <AvisoError error={compra.error} reintentar={() => void compra.refetch()} />
  const c = compra.data
  const porId = new Map((variaciones.data ?? []).map((v) => [v.id, v]))
  const nombreDe = (variacion: number) => {
    const v = porId.get(variacion)
    return nombres[variacion] ?? (v ? nombreVariacion(v) : `Variación ${variacion}`)
  }
  const unidades = c.detalles.reduce((s, d) => s + d.cantidad, 0)
  const proveedor = proveedores.data?.find((p) => p.id === c.proveedor)?.nombre

  async function guardarCostos() {
    setGuardandoCostos(true)
    setError(null)
    try {
      const actualizada = await datos(
        api.PATCH('/api/v1/compras/{id}/', {
          params: { path: { id } },
          body: {
            detalles: c.detalles.map((d) => ({
              variacion: d.variacion,
              cantidad: d.cantidad,
              costo_unitario:
                costos[d.variacion] !== undefined
                  ? deCentavos(leerPesos(costos[d.variacion] ?? '') ?? 0)
                  : d.costo_unitario,
            })),
          } as never,
        }),
      )
      consultas.setQueryData(claveCompra(id), actualizada)
      setCostos({})
    } catch (e) {
      setError(e)
    } finally {
      setGuardandoCostos(false)
    }
  }

  return (
    <div className={estilos.pagina}>
      <Link to={`/admin/compras/${id}`}>← Compra N.º {id}</Link>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>
          Recibir compra N.º {id}
          {proveedor ? ` · ${proveedor}` : ''}
        </h1>
        <EtiquetaEstado tipo="compra" estado={c.estado} />
      </div>
      {recibida && (
        <Aviso tono="ok">
          Compra recibida: {unidades} unidades entraron al inventario.{' '}
          <Link to={`/admin/etiquetas?compra=${id}`}>Elegir etiquetas</Link>
        </Aviso>
      )}
      {!borrador && <AvisoError error={error} />}
      {!borrador && !recibida && (
        <Aviso>Esta compra ya no está en borrador: no se puede escanear.</Aviso>
      )}
      <div className={estilos.dosColumnas}>
        <div className={estilos.formulario}>
          {borrador && (
            <section className={estilos.tarjeta} aria-label="Escanear">
              <form role="search" className={estilos.enLinea} onSubmit={enviar}>
                <Campo
                  ref={entrada}
                  etiqueta="Escanea cada prenda"
                  ayuda="Cada lectura suma una unidad."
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
                  Sumar
                </Boton>
              </form>
              {pendientes > 0 && <Cargando texto="Sumando…" />}
              {ultimo && (
                <Aviso tono="ok">
                  +1 {nombreDe(ultimo.linea.variacion)}. Ahora van {ultimo.linea.cantidad} en esta
                  compra.
                </Aviso>
              )}
              {desconocido && (
                <div className={estilos.tarjeta} role="alert">
                  <p>
                    Código no encontrado: <strong>{desconocido}</strong>
                  </p>
                  <div className={estilos.acciones}>
                    <Link
                      to={`/admin/productos/nuevo?codigo=${encodeURIComponent(desconocido)}&compra=${id}`}
                      className={estilos.enlaceBoton}
                    >
                      Crear producto con este código
                    </Link>
                    <Boton
                      variante="secundario"
                      onClick={() => {
                        setDesconocido(null)
                        entrada.current?.focus()
                      }}
                    >
                      Ignorar
                    </Boton>
                  </div>
                </div>
              )}
              <AvisoError error={error} />
            </section>
          )}
          <section className={estilos.tarjeta} aria-label="Productos de la compra">
            <table className={estilos.rejilla}>
              <caption className="solo-lectores">Productos de la compra</caption>
              <thead>
                <tr>
                  <th scope="col">Variación</th>
                  <th scope="col" className="num">
                    Cantidad
                  </th>
                  <th scope="col">Costo unitario</th>
                  <th scope="col" className="num">
                    Subtotal
                  </th>
                </tr>
              </thead>
              <tbody>
                {c.detalles.map((d) => (
                  <tr key={d.id}>
                    <td>
                      {nombreDe(d.variacion)}
                      <div className={estilos.detalle}>{d.sku}</div>
                    </td>
                    <td className="num">{d.cantidad}</td>
                    <td>
                      <input
                        aria-label={`Costo de ${nombreDe(d.variacion)}`}
                        className={estilos.campoCorto}
                        inputMode="numeric"
                        disabled={!borrador}
                        value={costos[d.variacion] ?? String(Number(d.costo_unitario))}
                        onChange={(e) => setCostos({ ...costos, [d.variacion]: e.target.value })}
                      />
                    </td>
                    <td className="num">{formatearPesos(d.subtotal)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {c.detalles.length === 0 && <p className={estilos.ayuda}>Escanea la primera prenda.</p>}
            {borrador && Object.keys(costos).length > 0 && (
              <Boton
                variante="secundario"
                cargando={guardandoCostos}
                onClick={() => void guardarCostos()}
              >
                Guardar costos
              </Boton>
            )}
            <p className={estilos.ayuda}>
              El costo de cada línea toma el último costo de compra de esa prenda; puedes cambiarlo
              antes de recibir.
            </p>
          </section>
        </div>
        <aside className={estilos.tarjeta} aria-label="Resumen de la compra">
          <dl className={estilos.totales}>
            <dt>Unidades</dt>
            <dd>{unidades}</dd>
            <dt className={estilos.fuerte}>Total (sin IVA)</dt>
            <dd className={estilos.fuerte}>{formatearPesos(c.total)}</dd>
          </dl>
          {borrador && (
            <>
              <Casilla
                etiqueta={`Descargar ${unidades} etiquetas al recibir`}
                checked={imprimir}
                onChange={(e) => setImprimir(e.target.checked)}
              />
              <Boton
                tamano="grande"
                anchoCompleto
                disabled={unidades === 0 || pendientes > 0 || Object.keys(costos).length > 0}
                onClick={() => setRecibiendo(true)}
              >
                Recibir {unidades} unidades
              </Boton>
              {Object.keys(costos).length > 0 && (
                <p className={estilos.ayuda}>Guarda los costos antes de recibir.</p>
              )}
            </>
          )}
        </aside>
      </div>
      <DialogoRecibir
        abierto={recibiendo}
        compraId={id}
        unidades={unidades}
        alCerrar={() => setRecibiendo(false)}
        alRecibir={async () => {
          setRecibiendo(false)
          setRecibida(true)
          if (!imprimir) return
          try {
            await descargarPdf(`/compras/${id}/etiquetas/`, `etiquetas-compra-${id}.pdf`)
          } catch (e) {
            setError(e)
          }
        }}
      />
    </div>
  )
}
