import { ShoppingBag } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { useProducto, type ProductoDetalle, type VariacionPublica } from '../../tienda/api'
import { agregarAlCarrito, MAXIMO_POR_LINEA, useCarrito } from '../../tienda/carrito'
import { formatearPesos } from '../../utilidades/pesos'
import { Cantidad } from './componentes/Cantidad'
import { Foto } from './componentes/Foto'
import { Precio } from './componentes/Precio'
import t from './componentes/Tienda.module.css'
import estilos from './Producto.module.css'

/** Pocas unidades: se avisa cuántas quedan. */
const POCAS = 5

/** T3: fotos, precio, color y talla, unidades disponibles y agregar al carrito. */
export function Producto() {
  const { id } = useParams()
  const producto = useProducto(Number(id))

  if (producto.isPending) return <Cargando texto="Cargando el producto…" />
  if (producto.isError) {
    if (producto.error instanceof ErrorApi && producto.error.estado === 404) {
      return (
        <div className={t.vacio}>
          <h1 className={t.tituloPagina}>Este producto ya no está disponible</h1>
          <Link to="/catalogo">Ver el catálogo</Link>
        </div>
      )
    }
    return <AvisoError error={producto.error} reintentar={() => void producto.refetch()} />
  }
  return <Ficha key={producto.data.id} producto={producto.data} />
}

function colorDe(v: VariacionPublica) {
  return v.color
}

function Ficha({ producto }: { producto: ProductoDetalle }) {
  const { lineas } = useCarrito()
  const variaciones = producto.variaciones
  // Colores en el orden en que aparecen
  const colores = variaciones
    .map(colorDe)
    .filter((c, i, todos) => todos.findIndex((x) => x.id === c.id) === i)

  const [colorId, setColorId] = useState<number | null>(() => {
    if (!producto.tiene_opciones) return variaciones[0]?.color.id ?? null
    const conUnidades = variaciones.filter((v) => v.disponibles > 0).map((v) => v.color.id)
    const unicos = [...new Set(variaciones.map((v) => v.color.id))]
    return unicos.length === 1 ? (unicos[0] ?? null) : (conUnidades[0] ?? null)
  })
  const delColor = variaciones.filter((v) => v.color.id === colorId)
  const [variacionId, setVariacionId] = useState<number | null>(() => {
    if (!producto.tiene_opciones) return variaciones[0]?.id ?? null
    const opciones = variaciones.filter((v) => v.color.id === colorId)
    return opciones.length === 1 && opciones[0] && opciones[0].disponibles > 0
      ? opciones[0].id
      : null
  })
  const [cantidad, setCantidad] = useState(1)
  const [agregado, setAgregado] = useState<string | null>(null)

  const elegida = variaciones.find((v) => v.id === variacionId) ?? null
  const enCarrito = lineas.find((l) => l.variacion === variacionId)?.cantidad ?? 0
  const maximo = elegida ? Math.min(MAXIMO_POR_LINEA, elegida.disponibles - enCarrito) : 1
  const fotos = producto.imagenes.length
    ? producto.imagenes.map((i) => ({ id: i.id, src: i.imagen }))
    : [{ id: 0, src: producto.imagen_principal }]
  const tallasUnicas = new Set(variaciones.map((v) => v.talla.id)).size

  const elegirColor = (id: number) => {
    setColorId(id)
    const opciones = variaciones.filter((v) => v.color.id === id)
    setVariacionId(
      opciones.length === 1 && opciones[0] && opciones[0].disponibles > 0 ? opciones[0].id : null,
    )
    setCantidad(1)
    setAgregado(null)
  }

  const agregar = () => {
    if (!elegida || maximo < 1) return
    const detalle = producto.tiene_opciones
      ? [elegida.color.nombre, `Talla ${elegida.talla.nombre}`].join(' · ')
      : ''
    agregarAlCarrito({
      variacion: elegida.id,
      cantidad,
      producto: producto.id,
      nombre: producto.nombre,
      detalle,
      imagen: producto.imagen_principal,
      precioVisto: elegida.precio_final,
    })
    setAgregado(
      cantidad === 1
        ? `Agregaste ${producto.nombre} al carrito.`
        : `Agregaste ${cantidad} unidades de ${producto.nombre} al carrito.`,
    )
    setCantidad(1)
  }

  return (
    <article className={estilos.ficha}>
      <div className={estilos.galeria} aria-label="Fotos del producto">
        {fotos.map((f, i) => (
          <Foto
            key={f.id}
            src={f.src}
            alt={fotos.length > 1 ? `${producto.nombre}, foto ${i + 1}` : producto.nombre}
            className={estilos.fotoGrande}
          />
        ))}
      </div>

      <div className={estilos.datos}>
        <p className="muted">{producto.categoria.nombre}</p>
        <h1 className={t.tituloPagina}>{producto.nombre}</h1>
        <div className={estilos.precio}>
          {elegida ? (
            <Precio final={elegida.precio_final} antes={elegida.precio_antes_descuento} grande />
          ) : (
            <Precio final={producto.precio_desde} desde={producto.tiene_opciones} grande />
          )}
          {elegida?.descuento && <Descuento descuento={elegida.descuento} />}
        </div>

        {!producto.disponible && (
          <Aviso>Por ahora no hay unidades de este producto. Vuelve pronto.</Aviso>
        )}

        {producto.tiene_opciones && producto.disponible && (
          <>
            {colores.length > 1 && (
              <fieldset className={estilos.opciones}>
                <legend>
                  Color:{' '}
                  <strong>{colores.find((c) => c.id === colorId)?.nombre ?? 'elige uno'}</strong>
                </legend>
                <div className={estilos.listaOpciones}>
                  {colores.map((c) => {
                    const sinUnidades = variaciones
                      .filter((v) => v.color.id === c.id)
                      .every((v) => v.disponibles === 0)
                    return (
                      <label
                        key={c.id}
                        className={`${estilos.opcion} ${sinUnidades ? estilos.sinUnidades : ''}`}
                      >
                        <input
                          type="radio"
                          name="color"
                          value={c.id}
                          checked={colorId === c.id}
                          disabled={sinUnidades}
                          onChange={() => elegirColor(c.id)}
                        />
                        {c.codigo_hex && (
                          <span
                            className={estilos.muestra}
                            style={{ background: c.codigo_hex }}
                            aria-hidden="true"
                          />
                        )}
                        {c.nombre}
                        {sinUnidades && <span className="solo-lectores"> (agotado)</span>}
                      </label>
                    )
                  })}
                </div>
              </fieldset>
            )}
            {colores.length === 1 && (
              <p>
                Color: <strong>{colores[0]?.nombre}</strong>
              </p>
            )}
            {colorId !== null && (tallasUnicas > 1 || delColor.length > 1) && (
              <fieldset className={estilos.opciones}>
                <legend>Talla</legend>
                <div className={estilos.listaOpciones}>
                  {delColor.map((v) => (
                    <label
                      key={v.id}
                      className={`${estilos.opcion} ${estilos.talla} ${v.disponibles === 0 ? estilos.sinUnidades : ''}`}
                    >
                      <input
                        type="radio"
                        name="talla"
                        value={v.id}
                        checked={variacionId === v.id}
                        disabled={v.disponibles === 0}
                        onChange={() => {
                          setVariacionId(v.id)
                          setCantidad(1)
                          setAgregado(null)
                        }}
                      />
                      {v.talla.nombre}
                      {v.disponibles === 0 && <span className="solo-lectores"> (agotada)</span>}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
          </>
        )}

        {elegida && elegida.disponibles > 0 && elegida.disponibles <= POCAS && (
          <p className={estilos.pocas}>
            {elegida.disponibles === 1 ? 'Queda 1' : `Quedan ${elegida.disponibles}`}
            {producto.tiene_opciones ? ` en talla ${elegida.talla.nombre}` : ''}
          </p>
        )}

        {producto.disponible && (
          <div className={estilos.compra}>
            <Cantidad
              valor={cantidad}
              maximo={Math.max(1, maximo)}
              alCambiar={setCantidad}
              etiqueta={`Cantidad de ${producto.nombre}`}
              desactivado={!elegida || maximo < 1}
            />
            <Boton
              tamano="grande"
              className={estilos.agregar}
              icono={<ShoppingBag size={20} aria-hidden="true" />}
              disabled={!elegida || maximo < 1}
              onClick={agregar}
            >
              Agregar al carrito
            </Boton>
          </div>
        )}
        {producto.tiene_opciones && producto.disponible && !elegida && (
          <p className="muted">Elige {colorId === null ? 'el color y la talla' : 'la talla'}.</p>
        )}
        {elegida && maximo < 1 && enCarrito > 0 && (
          <p className="muted">Ya tienes en el carrito todas las unidades disponibles.</p>
        )}
        {agregado && (
          <Aviso tono="ok">
            <p>{agregado}</p>
            <Link to="/carrito">Ver el carrito</Link>
          </Aviso>
        )}

        {producto.descripcion && (
          <section className={estilos.descripcion} aria-labelledby="titulo-descripcion">
            <h2 id="titulo-descripcion">Descripción</h2>
            <p>{producto.descripcion}</p>
          </section>
        )}
      </div>
    </article>
  )
}

function Descuento({ descuento }: { descuento: Record<string, unknown> }) {
  const tipo = String(descuento.tipo ?? '')
  const valor = String(descuento.valor ?? '')
  const texto =
    tipo === 'PORCENTAJE'
      ? `−${Number(valor).toLocaleString('es-CO', { maximumFractionDigits: 2 })} %`
      : `−${formatearPesos(valor)}`
  return (
    <span className={estilos.descuento}>
      {texto}
      {descuento.nombre ? ` · ${String(descuento.nombre)}` : ''}
    </span>
  )
}
