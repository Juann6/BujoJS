import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ScanBarcode, Tag } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import {
  CLAVE_ADMIN,
  claveCompra,
  nombreVariacion,
  useCompra,
  useProveedores,
  useTodasLasVariaciones,
  type Compra as TipoCompra,
  type VariacionAdmin,
} from '../../admin/api'
import { descargarPdf } from '../../api/archivos'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { Selector } from '../../componentes/Selector'
import estilos from '../../estilos/pantallas.module.css'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearFechaHora } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'
import { contiene } from '../../utilidades/texto'
import { DialogoRecibir } from './DialogoRecibir'

type Linea = { variacion: number; cantidad: string; costo: string }

/** A9. Una compra: en borrador se edita, se recibe o se anula; recibida, se imprimen sus etiquetas. */
export function Compra() {
  const id = Number(useParams().id)
  const compra = useCompra(id)
  if (compra.isPending) return <Cargando />
  if (compra.isError)
    return <AvisoError error={compra.error} reintentar={() => void compra.refetch()} />
  return <DetalleCompra key={`${compra.data.id}-${compra.data.estado}`} compra={compra.data} />
}

function DetalleCompra({ compra: c }: { compra: TipoCompra }) {
  const consultas = useQueryClient()
  const proveedores = useProveedores()
  const variaciones = useTodasLasVariaciones()
  const porId = new Map((variaciones.data ?? []).map((v) => [v.id, v]))
  const borrador = c.estado === 'BORRADOR'
  const [proveedor, setProveedor] = useState(String(c.proveedor))
  const [factura, setFactura] = useState(c.numero_factura ?? '')
  const [lineas, setLineas] = useState<Linea[]>(
    c.detalles.map((d) => ({
      variacion: d.variacion,
      cantidad: String(d.cantidad),
      costo: String(Number(d.costo_unitario)),
    })),
  )
  const [buscar, setBuscar] = useState('')
  const [recibiendo, setRecibiendo] = useState(false)
  const [anulando, setAnulando] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [aviso, setAviso] = useState<string>()

  const guardar = useMutation({
    mutationFn: () =>
      datos(
        api.PATCH('/api/v1/compras/{id}/', {
          params: { path: { id: c.id } },
          body: {
            proveedor: Number(proveedor),
            numero_factura: factura.trim(),
            detalles: lineas.map((l) => ({
              variacion: l.variacion,
              cantidad: Number(l.cantidad) || 0,
              costo_unitario: deCentavos(leerPesos(l.costo) ?? 0),
            })),
          },
        }),
      ),
    onSuccess: (actualizada) => {
      consultas.setQueryData(claveCompra(c.id), actualizada)
      setAviso('Borrador guardado.')
    },
  })
  const etiquetas = useMutation({
    mutationFn: () => descargarPdf(`/compras/${c.id}/etiquetas/`, `etiquetas-compra-${c.id}.pdf`),
  })

  const encontradas = buscar.trim()
    ? (variaciones.data ?? [])
        .filter((v) => contiene(`${nombreVariacion(v)} ${v.sku} ${v.codigo_barras ?? ''}`, buscar))
        .slice(0, 8)
    : []
  const total = lineas.reduce(
    (s, l) => s + (Number(l.cantidad) || 0) * (leerPesos(l.costo) ?? 0),
    0,
  )
  const unidades = lineas.reduce((s, l) => s + (Number(l.cantidad) || 0), 0)

  function agregar(v: VariacionAdmin) {
    setAviso(undefined)
    if (lineas.some((l) => l.variacion === v.id)) {
      setLineas(
        lineas.map((l) =>
          l.variacion === v.id ? { ...l, cantidad: String(Number(l.cantidad) + 1) } : l,
        ),
      )
    } else {
      setLineas([
        ...lineas,
        { variacion: v.id, cantidad: '1', costo: String(Number(v.precio_compra ?? 0)) },
      ])
    }
    setBuscar('')
  }
  const cambiar = (i: number, cambio: Partial<Linea>) =>
    setLineas(lineas.map((l, j) => (j === i ? { ...l, ...cambio } : l)))

  return (
    <div className={estilos.pagina}>
      <Link to="/admin/compras">← Compras</Link>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Compra N.º {c.id}</h1>
        <EtiquetaEstado tipo="compra" estado={c.estado} />
        <div className={estilos.acciones}>
          {borrador && (
            <>
              <Link to={`/admin/compras/${c.id}/recibir`} className={estilos.enlaceSecundario}>
                <ScanBarcode size={18} aria-hidden /> Escanear prendas
              </Link>
              <Boton
                variante="secundario"
                onClick={() => guardar.mutate()}
                cargando={guardar.isPending}
              >
                Guardar borrador
              </Boton>
              <Boton
                disabled={unidades === 0 || guardar.isPending}
                onClick={async () => {
                  await guardar.mutateAsync()
                  setRecibiendo(true)
                }}
              >
                Recibir compra
              </Boton>
            </>
          )}
          {c.estado === 'RECIBIDA' && (
            <>
              <Boton
                icono={<Tag size={18} aria-hidden />}
                cargando={etiquetas.isPending}
                onClick={() => etiquetas.mutate()}
              >
                Descargar etiquetas
              </Boton>
              <Link to={`/admin/etiquetas?compra=${c.id}`} className={estilos.enlaceSecundario}>
                Elegir etiquetas
              </Link>
            </>
          )}
          {c.estado !== 'ANULADA' && (
            <Boton variante="peligro" onClick={() => setAnulando(true)}>
              Anular
            </Boton>
          )}
        </div>
      </div>
      <AvisoError error={guardar.error ?? etiquetas.error ?? variaciones.error} />
      {aviso && <Aviso tono="ok">{aviso}</Aviso>}
      {c.estado === 'RECIBIDA' && (
        <Aviso>
          Recibida el {formatearFechaHora(c.fecha_recepcion)}.{' '}
          {c.por_pagar ? 'Está por pagar.' : 'Pagada.'}
        </Aviso>
      )}
      {c.estado === 'ANULADA' && <Aviso>Anulada: {c.motivo_anulacion}</Aviso>}

      <div className={`${estilos.tarjeta} ${estilos.filtros}`}>
        <Selector
          etiqueta="Proveedor"
          value={proveedor}
          disabled={!borrador}
          onChange={(e) => setProveedor(e.target.value)}
          opciones={(proveedores.data ?? []).map((p) => ({ valor: String(p.id), texto: p.nombre }))}
        />
        <Campo
          etiqueta="N.º de factura"
          value={factura}
          disabled={!borrador}
          onChange={(e) => setFactura(e.target.value)}
        />
      </div>

      <section className={estilos.tarjeta} aria-label="Productos de la compra">
        <table className={estilos.rejilla}>
          <caption className="solo-lectores">Productos de la compra</caption>
          <thead>
            <tr>
              <th scope="col">Variación</th>
              <th scope="col">Cantidad</th>
              <th scope="col">Costo unitario</th>
              <th scope="col" className="num">
                Subtotal
              </th>
              {borrador && (
                <th scope="col">
                  <span className="solo-lectores">Acción</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {lineas.map((l, i) => {
              const v = porId.get(l.variacion)
              const nombre = v ? nombreVariacion(v) : `Variación ${l.variacion}`
              return (
                <tr key={l.variacion}>
                  <td>
                    {nombre}
                    <div className={estilos.detalle}>{v?.sku}</div>
                  </td>
                  <td>
                    <input
                      aria-label={`Cantidad de ${nombre}`}
                      inputMode="numeric"
                      disabled={!borrador}
                      value={l.cantidad}
                      onChange={(e) => cambiar(i, { cantidad: e.target.value.replace(/\D/g, '') })}
                    />
                  </td>
                  <td>
                    <input
                      aria-label={`Costo de ${nombre}`}
                      inputMode="numeric"
                      className={estilos.campoCorto}
                      disabled={!borrador}
                      value={l.costo}
                      onChange={(e) => cambiar(i, { costo: e.target.value })}
                    />
                  </td>
                  <td className="num">
                    {formatearPesos(
                      deCentavos((Number(l.cantidad) || 0) * (leerPesos(l.costo) ?? 0)),
                    )}
                  </td>
                  {borrador && (
                    <td>
                      <Boton
                        variante="secundario"
                        aria-label={`Quitar ${nombre}`}
                        onClick={() => setLineas(lineas.filter((_, j) => j !== i))}
                      >
                        Quitar
                      </Boton>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
        {lineas.length === 0 && (
          <p className={estilos.ayuda}>Todavía no hay productos en esta compra.</p>
        )}
        <dl className={estilos.totales}>
          <dt>Unidades</dt>
          <dd>{unidades}</dd>
          <dt className={estilos.fuerte}>Total de la compra (sin IVA)</dt>
          <dd className={estilos.fuerte}>
            {formatearPesos(borrador ? deCentavos(total) : c.total)}
          </dd>
        </dl>
        {borrador && (
          <>
            <Campo
              etiqueta="Agregar producto"
              type="search"
              value={buscar}
              onChange={(e) => setBuscar(e.target.value)}
              ayuda="Nombre, SKU o código de barras."
            />
            {encontradas.length > 0 && (
              <ul className={estilos.resultados} aria-label="Productos encontrados">
                {encontradas.map((v) => (
                  <li key={v.id} className={estilos.resultado}>
                    <div>
                      <span className={estilos.nombre}>{nombreVariacion(v)}</span>
                      <span className={estilos.detalle}>
                        {v.sku} · costo {formatearPesos(v.precio_compra)}
                      </span>
                    </div>
                    <Boton
                      variante="secundario"
                      aria-label={`Agregar ${nombreVariacion(v)}`}
                      onClick={() => agregar(v)}
                    >
                      Agregar
                    </Boton>
                  </li>
                ))}
              </ul>
            )}
            <p className={estilos.ayuda}>
              Cada unidad queda como entrada en el inventario al recibir. Una compra recibida ya no
              se edita; se puede anular con un motivo.
            </p>
          </>
        )}
      </section>

      <DialogoRecibir
        abierto={recibiendo}
        compraId={c.id}
        unidades={unidades}
        alCerrar={() => setRecibiendo(false)}
        alRecibir={() => setRecibiendo(false)}
      />
      <DialogoConfirmacion
        abierto={anulando}
        titulo={`¿Anular la compra N.º ${c.id}?`}
        textoConfirmar="Anular compra"
        peligro
        alCancelar={() => setAnulando(false)}
        alConfirmar={async () => {
          if (!motivo.trim())
            throw new ErrorApi({ estado: 0, codigo: 'validacion', detail: 'Escribe el motivo.' })
          const anulada = await datos(
            api.POST('/api/v1/compras/{id}/anular/', {
              params: { path: { id: c.id } },
              body: { motivo: motivo.trim() },
            }),
          )
          consultas.setQueryData(claveCompra(c.id), anulada)
          void consultas.invalidateQueries({ queryKey: CLAVE_ADMIN })
          setAnulando(false)
        }}
      >
        <p>
          {c.estado === 'RECIBIDA'
            ? 'Se descuentan del inventario las unidades que entraron.'
            : 'El borrador queda anulado.'}
        </p>
        <Campo etiqueta="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      </DialogoConfirmacion>
    </div>
  )
}
