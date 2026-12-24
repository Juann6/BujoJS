import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'

import {
  claveVariacionesDe,
  nombreVariacion,
  useDescuentos,
  type Desglose,
  type VariacionAdmin,
} from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import estilos from '../../estilos/pantallas.module.css'
import { formatearPesos } from '../../utilidades/pesos'

const claveVariacion = (id: number) => ['admin', 'variacion', id] as const

/** A4. Costo, ganancia, IVA y descuento de una variación, con el desglose que calcula la API. */
export function PrecioVariacion() {
  const id = Number(useParams().id)
  const variacion = useQuery({
    queryKey: claveVariacion(id),
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/variaciones/{id}/', { params: { path: { id } } }),
      )) as unknown as VariacionAdmin,
    enabled: Number.isInteger(id),
  })
  if (variacion.isPending) return <Cargando />
  if (variacion.isError)
    return <AvisoError error={variacion.error} reintentar={() => void variacion.refetch()} />
  return <FormularioPrecio key={variacion.data.fecha_actualizacion} variacion={variacion.data} />
}

/** Un número decimal de la API ("30.00") como se escribe en el campo ("30"). */
const comoTexto = (valor: string | null | undefined) => (valor ? String(Number(valor)) : '')

function FormularioPrecio({ variacion: v }: { variacion: VariacionAdmin }) {
  const consultas = useQueryClient()
  const descuentos = useDescuentos()
  const [costo, setCosto] = useState(comoTexto(v.precio_compra))
  const [costoFijo, setCostoFijo] = useState(comoTexto(v.costo_fijo_unitario))
  const [ganancia, setGanancia] = useState(comoTexto(v.porcentaje_ganancia))
  const [iva, setIva] = useState(comoTexto(v.iva_porcentaje))
  const [descuento, setDescuento] = useState(
    v.descuento_aplicado ? String(v.descuento_aplicado) : '',
  )
  const [codigo, setCodigo] = useState(v.codigo_barras ?? '')
  const [guardado, setGuardado] = useState(false)
  const guardar = useMutation({
    mutationFn: async () => {
      const decimal = (texto: string) => texto.replace(/\./g, '').replace(',', '.') || '0'
      const cuerpo = {
        precio_compra: decimal(costo),
        costo_fijo_unitario: decimal(costoFijo),
        porcentaje_ganancia: ganancia.replace(',', '.') || '0',
        iva_porcentaje: iva.replace(',', '.') || '0',
        descuento_aplicado: descuento ? Number(descuento) : null,
        codigo_barras: codigo.trim() || null,
      }
      const actualizada = await datos(
        api.PATCH('/api/v1/variaciones/{id}/', {
          params: { path: { id: v.id } },
          body: cuerpo as never,
        }),
      )
      return actualizada as unknown as VariacionAdmin
    },
    onSuccess: (actualizada) => {
      consultas.setQueryData(claveVariacion(v.id), actualizada)
      void consultas.invalidateQueries({ queryKey: claveVariacionesDe(v.producto) })
      setGuardado(true)
    },
  })
  const error = (campo: string) =>
    guardar.error instanceof ErrorApi ? guardar.error.errorDe(campo) : undefined
  const d = (v.desglose ?? {}) as Desglose

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    setGuardado(false)
    guardar.mutate()
  }

  return (
    <div className={estilos.pagina}>
      <Link to={`/admin/productos/${v.producto}`}>← {v.producto_nombre}</Link>
      <h1 className={estilos.titulo}>Precio · {nombreVariacion(v)}</h1>
      <p className={estilos.ayuda}>
        SKU {v.sku} · stock {v.stock ?? 0} · disponibles {v.disponibles}
      </p>
      <div className={estilos.dosColumnas}>
        <form className={`${estilos.tarjeta} ${estilos.formulario}`} onSubmit={enviar} noValidate>
          <Campo
            etiqueta="Costo de compra (sin IVA)"
            inputMode="numeric"
            value={costo}
            onChange={(e) => setCosto(e.target.value)}
            error={error('precio_compra')}
          />
          <Campo
            etiqueta="Costo fijo por unidad"
            inputMode="numeric"
            value={costoFijo}
            onChange={(e) => setCostoFijo(e.target.value)}
            ayuda="Empaque, etiquetas, logística."
            error={error('costo_fijo_unitario')}
          />
          <Campo
            etiqueta="Porcentaje de ganancia"
            inputMode="decimal"
            value={ganancia}
            onChange={(e) => setGanancia(e.target.value)}
            ayuda="Margen: % del precio sin IVA que queda como ganancia."
            error={error('porcentaje_ganancia')}
          />
          <Campo
            etiqueta="% de IVA de esta referencia"
            inputMode="decimal"
            value={iva}
            onChange={(e) => setIva(e.target.value)}
            ayuda={
              v.aplica_iva
                ? 'El producto lleva IVA.'
                : 'El producto no lleva IVA: esta tarifa no se cobra.'
            }
            error={error('iva_porcentaje')}
          />
          <Selector
            etiqueta="Descuento"
            vacia="Sin descuento"
            value={descuento}
            onChange={(e) => setDescuento(e.target.value)}
            opciones={(descuentos.data ?? []).map((x) => ({
              valor: String(x.id),
              texto: `${x.nombre} (${x.tipo === 'PORCENTAJE' ? `${Number(x.valor)} %` : formatearPesos(x.valor)})${x.vigente ? '' : ' · no vigente'}`,
            }))}
            error={error('descuento_aplicado')}
          />
          <Campo
            etiqueta="Código de barras"
            value={codigo}
            onChange={(e) => setCodigo(e.target.value)}
            ayuda="Vacío = se usa el SKU."
            error={error('codigo_barras')}
          />
          <AvisoError error={guardar.error} />
          {guardado && <Aviso tono="ok">Precio guardado.</Aviso>}
          <Boton type="submit" cargando={guardar.isPending}>
            Guardar precio
          </Boton>
        </form>
        <aside className={estilos.tarjeta} aria-label="Desglose del precio">
          <h2 className={estilos.subtitulo}>Desglose</h2>
          <dl className={estilos.totales}>
            <dt>Costo total</dt>
            <dd>{formatearPesos(d.costo_total as string)}</dd>
            <dt>Costo promedio de compras</dt>
            <dd>{formatearPesos(v.costo_promedio)}</dd>
            <dt>Ganancia</dt>
            <dd>{formatearPesos(d.ganancia_monto as string)}</dd>
            <dt>Precio sin IVA</dt>
            <dd>{formatearPesos(d.precio_sin_iva as string)}</dd>
            {d.descuento_aplicado && (
              <>
                <dt>Descuento ({String(d.descuento_aplicado)})</dt>
                <dd>−{formatearPesos(d.descuento_monto as string)}</dd>
              </>
            )}
            <dt>IVA</dt>
            <dd>{v.aplica_iva ? formatearPesos(d.iva_monto as string) : 'No aplica'}</dd>
            <dt className={estilos.fuerte}>Precio al cliente</dt>
            <dd className={estilos.fuerte}>{formatearPesos(v.precio_final)}</dd>
            <dt>Margen real</dt>
            <dd>{Number(v.margen_real_porcentaje)} %</dd>
          </dl>
          <p className={estilos.ayuda}>
            Lo calcula la API al guardar, con el redondeo de la configuración.
          </p>
        </aside>
      </div>
    </div>
  )
}
