import { Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { useCotizacion, type Cotizacion, type ProductoPedido } from '../../tienda/api'
import {
  actualizarPreciosVistos,
  cambiarCantidad,
  MAXIMO_POR_LINEA,
  productosParaApi,
  quitarDelCarrito,
  useCarrito,
  vaciarCarrito,
  type LineaCarrito,
} from '../../tienda/carrito'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from './Carrito.module.css'
import { Cantidad } from './componentes/Cantidad'
import { Foto } from './componentes/Foto'
import t from './componentes/Tienda.module.css'

type Linea = Cotizacion['lineas'][number]

/** Espera un momento antes de recotizar, para no consultar la API en cada clic. */
function useDiferido<T>(valor: T, ms = 350): T {
  const [diferido, setDiferido] = useState(valor)
  useEffect(() => {
    const id = window.setTimeout(() => setDiferido(valor), ms)
    return () => window.clearTimeout(id)
  }, [valor, ms])
  return diferido
}

/** T4: el carrito del navegador, con precio y disponibilidad recién consultados. */
export function Carrito() {
  const navegar = useNavigate()
  const { lineas, unidades } = useCarrito()
  // Solo variación y cantidad deciden la cotización (no el precio visto ni el nombre).
  const clave = JSON.stringify(productosParaApi(lineas))
  const claveDiferida = useDiferido(clave)
  const cotizacion = useCotizacion(JSON.parse(claveDiferida) as ProductoPedido[], 'LOCAL')
  const porVariacion = new Map(cotizacion.data?.lineas.map((l) => [l.variacion, l]) ?? [])
  // Avisos de precio: se calculan contra el precio visto y luego se actualiza el visto.
  const [cambios, setCambios] = useState<{ nombre: string; antes: string; ahora: string }[]>([])

  // Al llegar una cotización nueva se comparan sus precios con los vistos (durante el render)
  // y después se guardan como vistos (efecto, porque escribe en localStorage).
  const datosCotizacion = cotizacion.data
  const [comparada, setComparada] = useState<Cotizacion | undefined>(undefined)
  if (datosCotizacion && datosCotizacion !== comparada) {
    setComparada(datosCotizacion)
    const nuevos = datosCotizacion.lineas.flatMap((l) => {
      const enCarrito = lineas.find((x) => x.variacion === l.variacion)
      return enCarrito && enCarrito.precioVisto !== l.precio_final
        ? [{ nombre: l.producto, antes: enCarrito.precioVisto, ahora: l.precio_final }]
        : []
    })
    if (nuevos.length) setCambios((previos) => [...previos, ...nuevos])
  }
  useEffect(() => {
    if (datosCotizacion) {
      actualizarPreciosVistos(
        new Map(datosCotizacion.lineas.map((l) => [l.variacion, l.precio_final])),
      )
    }
  }, [datosCotizacion])

  if (lineas.length === 0) {
    return (
      <div className={t.pagina}>
        <h1 className={t.tituloPagina}>Carrito</h1>
        <div className={t.vacio}>
          <p>Tu carrito está vacío.</p>
          <Link to="/catalogo" className={`${t.enlaceBoton} ${t.enlacePrincipal}`}>
            Ver el catálogo
          </Link>
        </div>
      </div>
    )
  }

  // Mientras se recotiza tras un cambio, los totales son los anteriores: se marcan como pendientes.
  const actualizando = cotizacion.isFetching || claveDiferida !== clave
  const listo = Boolean(cotizacion.data?.todo_disponible) && !actualizando && !cotizacion.isError

  return (
    <div className={t.pagina}>
      <h1 className={t.tituloPagina}>Carrito ({unidades})</h1>

      {cambios.map((c, i) => (
        <Aviso key={`${c.nombre}-${i}`}>
          El precio de {c.nombre} {bajoOSubio(c.antes, c.ahora)} de {formatearPesos(c.antes)} a{' '}
          {formatearPesos(c.ahora)} desde que lo agregaste.
        </Aviso>
      ))}

      {cotizacion.isError && (
        <AvisoError error={cotizacion.error} reintentar={() => void cotizacion.refetch()} />
      )}

      <div className={estilos.distribucion}>
        <ul className={estilos.lineas} aria-label="Productos en el carrito">
          {lineas.map((l) => (
            <LineaDelCarrito key={l.variacion} linea={l} cotizada={porVariacion.get(l.variacion)} />
          ))}
        </ul>

        <aside className={t.tarjetaBlanca} aria-labelledby="titulo-resumen">
          <h2 id="titulo-resumen" className="solo-lectores">
            Resumen
          </h2>
          {cotizacion.isPending ? (
            <Cargando texto="Calculando…" />
          ) : cotizacion.data ? (
            <dl className={t.resumen} aria-busy={actualizando}>
              <div>
                <dt>Productos</dt>
                <dd>{formatearPesos(cotizacion.data.subtotal)}</dd>
              </div>
              <div>
                <dt>Envío</dt>
                <dd className="muted">Se calcula en el siguiente paso</dd>
              </div>
              <div className={t.total}>
                <dt>Total parcial</dt>
                <dd>{formatearPesos(cotizacion.data.subtotal)}</dd>
              </div>
            </dl>
          ) : null}
          <p className="muted">
            El carrito no aparta las prendas. Se apartan cuando confirmas el pedido, y tienes un
            tiempo limitado para pagar.
          </p>
          {cotizacion.data && !cotizacion.data.todo_disponible && (
            <p className={estilos.problema}>
              Algunos productos ya no tienen las unidades que pediste. Ajusta la cantidad o quítalos
              para continuar.
            </p>
          )}
          <Boton
            tamano="grande"
            anchoCompleto
            disabled={!listo}
            onClick={() => navegar('/compra/datos')}
          >
            Continuar con la compra
          </Boton>
          {cotizacion.isError && (
            <Boton variante="secundario" anchoCompleto onClick={vaciarCarrito}>
              Vaciar el carrito
            </Boton>
          )}
        </aside>
      </div>
    </div>
  )
}

function bajoOSubio(antes: string, ahora: string): string {
  return Number(ahora) < Number(antes) ? 'bajó' : 'cambió'
}

function LineaDelCarrito({
  linea,
  cotizada,
}: {
  linea: LineaCarrito
  cotizada: Linea | undefined
}) {
  const disponibles = cotizada?.disponibles
  const maximo = Math.min(MAXIMO_POR_LINEA, Math.max(1, disponibles ?? MAXIMO_POR_LINEA))
  return (
    <li className={estilos.linea}>
      <Foto src={linea.imagen} alt={linea.nombre} className={estilos.miniatura} />
      <div className={estilos.info}>
        <Link to={`/producto/${linea.producto}`} className={estilos.nombre}>
          {linea.nombre}
        </Link>
        {linea.detalle && <span className="muted">{linea.detalle}</span>}
        {cotizada && !cotizada.alcanza && (
          <span className={estilos.problema}>
            {cotizada.disponibles === 0
              ? 'Agotado: quítalo para continuar.'
              : `Solo ${cotizada.disponibles === 1 ? 'queda 1' : `quedan ${cotizada.disponibles}`}.`}
          </span>
        )}
        <div className={estilos.acciones}>
          <Cantidad
            valor={linea.cantidad}
            maximo={maximo}
            alCambiar={(n) => cambiarCantidad(linea.variacion, n)}
            etiqueta={`Cantidad de ${linea.nombre}`}
          />
          <button
            type="button"
            className={estilos.quitar}
            onClick={() => quitarDelCarrito(linea.variacion)}
          >
            <Trash2 size={18} aria-hidden="true" />
            <span className="solo-lectores">Quitar {linea.nombre}</span>
          </button>
        </div>
      </div>
      <span className={estilos.subtotal}>{cotizada ? formatearPesos(cotizada.subtotal) : '…'}</span>
    </li>
  )
}
