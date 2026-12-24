import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import {
  nombreVariacion,
  useCompra,
  useTodasLasVariaciones,
  type VariacionAdmin,
} from '../../admin/api'
import { descargarPdf } from '../../api/archivos'
import { api, datos } from '../../api/cliente'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import estilos from '../../estilos/pantallas.module.css'
import { detalleDe } from '../../caja/api'
import { formatearPesos } from '../../utilidades/pesos'
import { contiene } from '../../utilidades/texto'

const MAXIMO = 500
type Fila = { variacion: number; copias: string }

/**
 * A22. Elegir prendas y copias, ver cómo queda la etiqueta y descargar el PDF.
 * `?compra=` trae una etiqueta por cada unidad de esa compra.
 */
export function Etiquetas() {
  const [busqueda] = useSearchParams()
  const compraId = Number(busqueda.get('compra'))
  const compra = useCompra(compraId)
  const variaciones = useTodasLasVariaciones()
  if (variaciones.isPending || (compraId > 0 && compra.isPending)) return <Cargando />
  const error = variaciones.error ?? compra.error
  if (error) return <AvisoError error={error} />
  const inicial: Fila[] = (compra.data?.detalles ?? []).map((d) => ({
    variacion: d.variacion,
    copias: String(d.cantidad),
  }))
  return (
    <Seleccion
      key={compraId || 'libre'}
      variaciones={variaciones.data ?? []}
      inicial={inicial}
      compraId={compraId || null}
    />
  )
}

function Seleccion({
  variaciones,
  inicial,
  compraId,
}: {
  variaciones: VariacionAdmin[]
  inicial: Fila[]
  compraId: number | null
}) {
  const [filas, setFilas] = useState<Fila[]>(inicial)
  const [buscar, setBuscar] = useState('')
  const formato = useQuery({
    queryKey: ['admin', 'configuracion'],
    queryFn: () => datos(api.GET('/api/v1/tienda/configuracion/completa/')),
  })
  const porId = new Map(variaciones.map((v) => [v.id, v]))
  const total = filas.reduce((s, f) => s + (Number(f.copias) || 0), 0)
  const descargar = useMutation({
    mutationFn: () =>
      descargarPdf(
        '/variaciones/etiquetas/',
        compraId ? `etiquetas-compra-${compraId}.pdf` : 'etiquetas.pdf',
        filas
          .filter((f) => Number(f.copias) > 0)
          .map((f) => ({ variacion: f.variacion, copias: Number(f.copias) })),
      ),
  })
  const encontradas = buscar.trim()
    ? variaciones
        .filter((v) => contiene(`${nombreVariacion(v)} ${v.sku} ${v.codigo_barras ?? ''}`, buscar))
        .slice(0, 8)
    : []
  const primera = filas[0] ? porId.get(filas[0].variacion) : undefined
  const config = formato.data as
    { etiqueta_formato?: string; etiqueta_ancho_mm?: string; etiqueta_alto_mm?: string } | undefined

  function agregar(v: VariacionAdmin) {
    setFilas(
      filas.some((f) => f.variacion === v.id)
        ? filas.map((f) =>
            f.variacion === v.id ? { ...f, copias: String((Number(f.copias) || 0) + 1) } : f,
          )
        : [...filas, { variacion: v.id, copias: '1' }],
    )
    setBuscar('')
  }

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Imprimir etiquetas</h1>
      {compraId && (
        <p className={estilos.ayuda}>
          Desde la <Link to={`/admin/compras/${compraId}`}>compra N.º {compraId}</Link> · una
          etiqueta por prenda recibida
        </p>
      )}
      <div className={estilos.dosColumnas}>
        <section className={estilos.tarjeta} aria-label="Etiquetas a imprimir">
          <Campo
            etiqueta="Agregar prendas"
            type="search"
            value={buscar}
            onChange={(e) => setBuscar(e.target.value)}
            ayuda="Nombre, SKU o código de barras."
          />
          {encontradas.length > 0 && (
            <ul className={estilos.resultados} aria-label="Prendas encontradas">
              {encontradas.map((v) => (
                <li key={v.id} className={estilos.resultado}>
                  <div>
                    <span className={estilos.nombre}>{nombreVariacion(v)}</span>
                    <span className={estilos.detalle}>{v.codigo_barras || v.sku}</span>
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
          <table className={estilos.rejilla}>
            <caption className="solo-lectores">Etiquetas a imprimir</caption>
            <thead>
              <tr>
                <th scope="col">Variación</th>
                <th scope="col">Código</th>
                <th scope="col" className="num">
                  Precio
                </th>
                <th scope="col">Copias</th>
                <th scope="col">
                  <span className="solo-lectores">Acción</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {filas.map((f, i) => {
                const v = porId.get(f.variacion)
                const nombre = v ? nombreVariacion(v) : `Variación ${f.variacion}`
                return (
                  <tr key={f.variacion}>
                    <td>{nombre}</td>
                    <td>{v?.codigo_barras || v?.sku}</td>
                    <td className="num">{formatearPesos(v?.precio_final)}</td>
                    <td>
                      <input
                        aria-label={`Copias de ${nombre}`}
                        inputMode="numeric"
                        value={f.copias}
                        onChange={(e) =>
                          setFilas(
                            filas.map((x, j) =>
                              j === i ? { ...x, copias: e.target.value.replace(/\D/g, '') } : x,
                            ),
                          )
                        }
                      />
                    </td>
                    <td>
                      <Boton
                        variante="secundario"
                        aria-label={`Quitar ${nombre}`}
                        onClick={() => setFilas(filas.filter((_, j) => j !== i))}
                      >
                        Quitar
                      </Boton>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {filas.length === 0 && (
            <p className={estilos.ayuda}>Agrega las prendas que vas a etiquetar.</p>
          )}
          <p>
            <strong>Total: {total} etiquetas</strong>
          </p>
          <p className={estilos.ayuda}>
            El precio impreso es el vigente hoy. Si cambia el precio o termina un descuento, vuelve
            a imprimir las etiquetas de esas prendas.
          </p>
        </section>
        <aside className={`${estilos.tarjeta} ${estilos.formulario}`} aria-label="Vista previa">
          <h2 className={estilos.subtitulo}>Vista previa</h2>
          {primera ? (
            <div className={estilos.etiquetaVista} aria-hidden="true">
              <span>BÚHO</span>
              <strong>{formatearPesos(primera.precio_final)}</strong>
              <span>
                {primera.producto_nombre}
                <br />
                {detalleDe(primera.color_nombre, primera.talla_nombre)}
              </span>
              <div className={estilos.barras} />
              <span>{primera.codigo_barras || primera.sku}</span>
            </div>
          ) : (
            <p className={estilos.ayuda}>Aquí verás la primera etiqueta.</p>
          )}
          <p className={estilos.ayuda}>
            Tamaño:{' '}
            {config?.etiqueta_formato === 'HOJA'
              ? 'hoja carta adhesiva'
              : `rollo térmico ${Number(config?.etiqueta_ancho_mm ?? 50)} × ${Number(config?.etiqueta_alto_mm ?? 25)} mm`}
            . Se cambia en Configuración.
          </p>
          {total > MAXIMO && (
            <AvisoError error={`Se pueden imprimir máximo ${MAXIMO} etiquetas a la vez.`} />
          )}
          <AvisoError error={descargar.error} />
          {descargar.isSuccess && <Aviso tono="ok">PDF descargado.</Aviso>}
          <Boton
            tamano="grande"
            disabled={total === 0 || total > MAXIMO}
            cargando={descargar.isPending}
            onClick={() => descargar.mutate()}
          >
            Descargar PDF para imprimir
          </Boton>
        </aside>
      </div>
    </div>
  )
}
